# SPDX-License-Identifier: BSD-3-Clause
"""Exercise the author recipe with inert packages and a format-only public key."""
import base64
import hashlib
import importlib.util
import io
import json
from pathlib import Path
import subprocess
import sys
import tarfile
import tempfile
import unittest
from unittest import mock

from tools.tests.test_package_closure import package

SCRIPT = Path(__file__).resolve().parents[2] / "examples/stock-site/build.py"
spec = importlib.util.spec_from_file_location("stock_example", SCRIPT)
example = importlib.util.module_from_spec(spec)
spec.loader.exec_module(example)


def digest(data):
    return hashlib.sha256(data).hexdigest()


def artifact(name, data):
    return name, data, digest(data)


SETUP = b"inert setup member"
ROOT = artifact("archive-indexer-1.0.tgz", package(
    "archive-indexer-1.0",
    "@depend local/libsample:=:libsample-1.0\n@cwd /usr/local\n@bin libexec/archive-indexer/setup\n",
    members=[("libexec/archive-indexer/setup", SETUP, tarfile.REGTYPE)]))
LIB = artifact("libsample-1.0.tgz", package("libsample-1.0"))
KEY = artifact("indexer-pkg.pub", b"untrusted comment: fixture\n" + base64.b64encode(b"Ed" + bytes(40)) + b"\n")


class ExampleMetadataTests(unittest.TestCase):
    def test_deterministic_site_and_inventory(self):
        inputs = ([ROOT], [LIB], KEY, digest(SETUP))
        blob, report = example.assemble(*inputs)
        self.assertEqual(example.assemble(*inputs), (blob, report))
        with tarfile.open(fileobj=io.BytesIO(blob), mode="r:gz") as site:
            manifest = json.load(site.extractfile("var/db/bootweave/closure.json"))
            self.assertEqual(site.extractfile("etc/signify/" + KEY[0]).read(), KEY[1])
            for name, data, _ in (ROOT, LIB):
                self.assertEqual(site.extractfile("var/db/bootweave/packages/" + name).read(), data)
        self.assertEqual(dict(manifest, site_archive_bytes=len(blob)), report)
        self.assertEqual(manifest["packages"], [
            {"name": name, "bytes": len(raw), "sha256": pin, "authority": domain}
            for (name, raw, pin), domain in [(ROOT, "consumer"), (LIB, "openbsd")]])
        self.assertEqual(manifest["setup"], {
            "package": ROOT[0], "path": "/usr/local/libexec/archive-indexer/setup",
            "arguments": ["initialize"], "sha256": digest(SETUP)})
        self.assertEqual(manifest["consumer_key"]["sha256"], KEY[2])

    def test_refuses_ambiguous_or_changed_inputs(self):
        bad = "0" * 64
        changed = (ROOT[0], ROOT[1] + b"changed", ROOT[2])
        for reason, consumer, system, key, setup in (
                ("package", [changed], [LIB], KEY, digest(SETUP)),
                ("setup", [ROOT], [LIB], KEY, bad),
                ("key", [ROOT], [LIB], (*KEY[:2], bad), digest(SETUP)),
                ("closure", [ROOT], [], KEY, digest(SETUP)),
                ("duplicate", [ROOT, ROOT], [LIB], KEY, digest(SETUP)),
                ("conflicting trust", [ROOT], [LIB, ROOT], KEY, digest(SETUP)),
                ("wrong root trust", [LIB], [ROOT], KEY, digest(SETUP))):
            with self.subTest(reason=reason), self.assertRaises(ValueError):
                example.assemble(consumer, system, key, setup)


class ExamplePublicationTests(unittest.TestCase):
    def setUp(self):
        scratch = tempfile.TemporaryDirectory()
        self.addCleanup(scratch.cleanup)
        self.work = Path(scratch.name)
        self.out = self.work / "output"
        self.out.mkdir(mode=0o700)
        self.site = self.out / "site80.tgz"
        for name, data, _ in (ROOT, LIB, KEY):
            (self.work / name).write_bytes(data)

    def invoke(self, *extra):
        return subprocess.run([
            sys.executable, "-IB", str(SCRIPT), "--consumer", ROOT[0], ROOT[2],
            "--openbsd", LIB[0], LIB[2], "--key", KEY[0], KEY[2],
            "--setup-sha256", digest(SETUP), *extra, str(self.out)],
            cwd=self.work, capture_output=True, timeout=30)

    def test_documented_command_and_no_overwrite(self):
        result = self.invoke()
        self.assertEqual((result.returncode, result.stderr), (0, b""))
        self.assertEqual(list(self.out.iterdir()), [self.site])
        data = self.site.read_bytes()
        self.assertEqual(data, example.assemble([ROOT], [LIB], KEY, digest(SETUP))[0])
        self.assertIn(digest(data).encode(), result.stdout)
        self.assertEqual(self.site.stat().st_mode & 0o077, 0)
        self.site.write_bytes(b"prior output")
        self.assertNotEqual(self.invoke().returncode, 0)
        self.assertEqual(self.site.read_bytes(), b"prior output")
        self.assertEqual(list(self.out.iterdir()), [self.site])

    def test_refusal_leaves_destination_absent(self):
        for extra in [("--key", KEY[0], KEY[2]), ("--setup-sha256", digest(SETUP))]:
            self.assertNotEqual(self.invoke(*extra).returncode, 0)
        (self.work / ROOT[0]).write_bytes(b"changed")
        result = self.invoke()
        self.assertNotEqual(result.returncode, 0)
        self.assertEqual(result.stdout, b"")
        self.assertEqual(list(self.out.iterdir()), [])

    def test_indirect_inputs_and_shared_output_directory_refuse(self):
        source = self.work / ROOT[0]
        original = source.rename(self.work / "original")
        source.symlink_to(original)
        self.assertNotEqual(self.invoke().returncode, 0)
        source.unlink()
        original.rename(source)
        self.out.chmod(0o755)
        self.assertNotEqual(self.invoke().returncode, 0)
        self.assertEqual(list(self.out.iterdir()), [])

    def test_failure_before_link_and_dangling_destination(self):
        with mock.patch.object(example.os, "fsync", side_effect=OSError), self.assertRaises(OSError):
            example.publish(self.out, b"unpublished")
        self.assertEqual(list(self.out.iterdir()), [])
        other = self.work / "missing"
        self.site.symlink_to(other)
        self.assertNotEqual(self.invoke().returncode, 0)
        self.assertTrue(self.site.is_symlink())
        self.assertFalse(other.exists())
        self.assertEqual(list(self.out.iterdir()), [self.site])
