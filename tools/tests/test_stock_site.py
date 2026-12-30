# SPDX-License-Identifier: BSD-3-Clause
"""Synthetic package bytes only. No package, installer, signer or native runs."""
import base64
import hashlib
import importlib.util
import io
import json
from pathlib import Path
import re
import subprocess
import tarfile
import unittest

from tools.tests.test_package_closure import package

ROOT = Path(__file__).resolve().parents[2]
spec = importlib.util.spec_from_file_location("stock_site", ROOT / "tools/stock_site.py")
stock = importlib.util.module_from_spec(spec)
spec.loader.exec_module(stock)


class StockSiteTests(unittest.TestCase):
    setup_member = "libexec/archive-indexer/setup"
    setup_bytes = b"reviewed inactive setup image"

    def inputs(self, *, with_setup=False):
        contents = "@depend local/libsample:=:libsample-1.0\n"
        members = []
        if with_setup:
            contents += f"@cwd /usr/local\n@bin {self.setup_member}\n"
            members.append((self.setup_member, self.setup_bytes, tarfile.REGTYPE))
        data = {"libsample-1.0.tgz": package("libsample-1.0"),
                "archive-indexer-1.0.tgz": package("archive-indexer-1.0", contents, members=members)}
        return data, {n: hashlib.sha256(v).hexdigest() for n, v in data.items()}, {
            "libsample-1.0.tgz": "openbsd", "archive-indexer-1.0.tgz": "consumer"}

    def test_separately_pinned_consumer_public_key(self):
        public = b"untrusted comment: fixture\n" + base64.b64encode(b"Ed" + bytes(40)) + b"\n"
        pin = hashlib.sha256(public).hexdigest()
        def render(name, raw, digest):
            return stock.site_set(*self.inputs(), architecture="amd64", root_package="archive-indexer-1.0.tgz",
                                  consumer_key=(name, raw, digest))
        archive, report = render("sample-pkg.pub", public, pin)
        self.assertEqual(report["consumer_key"]["sha256"], pin)
        with tarfile.open(fileobj=io.BytesIO(archive), mode="r:gz") as site:
            key = site.getmember("etc/signify/sample-pkg.pub")
            self.assertEqual((key.uid, key.gid, key.mode), (0, 0, 0o444))
            self.assertEqual(site.extractfile(key).read(), public)
        for name, raw, digest in (("openbsd-80-pkg.pub", public, pin), ("../key-pkg.pub", public, pin),
                                  ("sample-pkg.pub", public, "0" * 64),
                                  ("sample-pkg.pub", b"secret", hashlib.sha256(b"secret").hexdigest())):
            with self.subTest(name=name, digest=digest), self.assertRaises(ValueError):
                render(name, raw, digest)

    def test_measured_deterministic_stock_bootstrap(self):
        inputs = self.inputs()
        blob, report = stock.site_set(*inputs, architecture="amd64", root_package="archive-indexer-1.0.tgz")
        self.assertEqual(blob, stock.site_set(*inputs, architecture="amd64", root_package="archive-indexer-1.0.tgz")[0])
        self.assertEqual(report["package_bytes"], sum(map(len, inputs[0].values())))
        self.assertEqual(report["site_archive_bytes"], len(blob))
        self.assertIsNone(report["installed_unpacked_bytes"])
        with tarfile.open(fileobj=io.BytesIO(blob), mode="r:gz") as archive:
            embedded = json.loads(archive.extractfile("var/db/bootweave/closure.json").read())
            self.assertEqual(embedded, {key: value for key, value in report.items()
                                        if key != "site_archive_bytes"})
            self.assertEqual(report["status"], "source-unqualified")
            self.assertEqual(report["root_package"], "archive-indexer-1.0.tgz")
            self.assertIsNone(report["setup"])
            self.assertIsNone(report["stock_sets_bytes"])
            self.assertEqual(report["dependency_completeness"], "not established")
            self.assertEqual({item["name"]: (item["sha256"], item["authority"])
                              for item in report["packages"]},
                             {name: (inputs[1][name], inputs[2][name]) for name in inputs[0]})
            script = archive.extractfile("install.site").read().decode()
            self.assertIn("setup_path=''\n", script)
            self.assertIn("/usr/sbin/pkg_add -I '/var/db/bootweave/packages/archive-indexer-1.0.tgz' '/var/db/bootweave/packages/libsample-1.0.tgz' 3<&-", script)
            self.assertNotIn("@PACKAGES@", script)
            self.assertNotIn("@CHECKSUMS@", script)
            for name, digest in inputs[1].items():
                self.assertIn(f"'SHA256 (/var/db/bootweave/packages/{name}) = {digest}'", script)
            self.assertLess(script.index("/bin/sha256 -c"), script.index("/usr/sbin/pkg_add -I"))
            self.assertNotIn("@SETUP_", script)
            self.assertEqual(archive.getmember("install.site").mode, 0o500)
            for name, data in inputs[0].items():
                self.assertEqual(archive.extractfile("var/db/bootweave/packages/"+name).read(), data)

    def test_refuses_injection_changed_and_incomplete_inventory(self):
        for name in ("../x.tgz", "x;id.tgz", "x'bad.tgz", "https://x/x.tgz", "-x.tgz", "x y.tgz"):
            with self.assertRaises(ValueError):
                stock.site_set({name: b"x"}, {name: hashlib.sha256(b"x").hexdigest()}, {name: "consumer"}, architecture="amd64", root_package=name)
        data, hashes, authority = self.inputs()
        for changed in ({}, {**hashes, "archive-indexer-1.0.tgz": "0"*64}):
            with self.assertRaises(ValueError):
                stock.site_set(data, changed, authority, architecture="amd64", root_package="archive-indexer-1.0.tgz")
        with self.assertRaises(ValueError):
            stock.site_set(data, hashes, {k: "trusted-because-caller-said-so" for k in data}, architecture="amd64", root_package="archive-indexer-1.0.tgz")

        # The author recipe must not turn a trust label into admission or
        # silently drop an unresolved dependency from the selected root.
        root_name = "archive-indexer-1.0.tgz"
        for rejected_trust in ({root_name: "consumer"},
                               {name: "openbsd" for name in data}):
            with self.assertRaises(ValueError):
                stock.site_set(data, hashes, rejected_trust, architecture="amd64",
                               root_package=root_name)
        with self.assertRaises(ValueError):
            stock.site_set({root_name: data[root_name]}, {root_name: hashes[root_name]},
                           {root_name: "consumer"}, architecture="amd64", root_package=root_name)

    def test_assembles_package_with_declared_absolute_regular_rcscript(self):
        data, hashes, trust = self.inputs()
        path, body = "/etc/rc.d/libsample", b"inert rc-script bytes"
        data["libsample-1.0.tgz"] = package("libsample-1.0", "@rcscript "+path+"\n",
                                           data=b"", members=[(path, body, tarfile.REGTYPE)])
        hashes["libsample-1.0.tgz"] = hashlib.sha256(data["libsample-1.0.tgz"]).hexdigest()
        blob, report = stock.site_set(data, hashes, trust, architecture="amd64",
                                      root_package="archive-indexer-1.0.tgz")
        self.assertEqual(report["packing_list_closure"]["dependency_order"],
                         ["libsample-1.0.tgz", "archive-indexer-1.0.tgz"])
        self.assertEqual(report["packing_list_closure"]["regular_member_bytes"],
                         len(body)+len(b"inert product bytes"))
        with tarfile.open(fileobj=io.BytesIO(blob), mode="r:gz") as archive:
            self.assertEqual(archive.extractfile("var/db/bootweave/packages/libsample-1.0.tgz").read(),
                             data["libsample-1.0.tgz"])
            self.assertIn(b"setup_path=''\n", archive.extractfile("install.site").read())

    def setup(self):
        return {"package": "archive-indexer-1.0.tgz",
                "path": "/usr/local/libexec/archive-indexer/setup",
                "sha256": hashlib.sha256(self.setup_bytes).hexdigest(), "arguments": ["initialize"]}

    def test_unrelated_consumer_setup_is_digest_bound_and_literal(self):
        data, hashes, trust = self.inputs(with_setup=True)
        setup = self.setup()
        setup["arguments"] = ["$(id)", "a'b", ";echo", "`id`", "--prepare", "@CHECKSUMS@"]
        blob, report = stock.site_set(data, hashes, trust, architecture="amd64",
                                     root_package=setup["package"], setup=setup)
        self.assertEqual(report["setup"], setup)
        with tarfile.open(fileobj=io.BytesIO(blob), mode="r:gz") as archive:
            script = archive.extractfile("install.site").read().decode()
        self.assertIn('/bin/sha256 -q "$setup_path"', script)
        self.assertIn("setup_package=archive-indexer-1.0\n", script)
        self.assertLess(script.index('bw_info -qL "$setup_package"'),
                        script.index('/bin/sha256 -q "$setup_path"'))
        self.assertIn("0:0:500:1:*|0:0:555:1:*", script)
        self.assertNotIn("@SETUP_", script)
        self.assertIn("--prepare @CHECKSUMS@ 3<&-", script)
        syntax = subprocess.run(["/bin/sh", "-n"], input=script, text=True,
                                capture_output=True, timeout=2, check=False)
        self.assertEqual((syntax.returncode, syntax.stderr), (0, ""))
        # Execute only the rendered argv with a builtin receiver. No target
        # command, stat, hash tool or environment loader can run in this test.
        literals = stock.setup_literals(setup, data, trust)
        body = "capture() { printf '%s\\n' \"$@\"; }\n" + "capture " + literals["@SETUP_PATH@"] + " " + literals["@SETUP_ARGUMENTS@"] + "\n"
        result = subprocess.run(["/bin/sh", "-s"], input=body, text=True,
                                capture_output=True, timeout=2, check=False)
        self.assertEqual((result.returncode, result.stdout.splitlines(), result.stderr),
                         (0, [setup["path"]]+setup["arguments"], ""))

    def test_invalid_extension_refuses_before_archive_creation(self):
        bad = [dict(self.setup(), extra=True), dict(self.setup(), package="libsample-1.0.tgz"),
               dict(self.setup(), sha256="0"*63), dict(self.setup(), arguments=["x"]*9),
               dict(self.setup(), arguments=["x"*129]), dict(self.setup(), arguments=["a\nb"]),
               dict(self.setup(), arguments="initialize")]
        for path in ("/bin/sh", "/usr/local/libexec/../bin/x", "/usr/local/libexec//x",
                     "/usr/local/libexec/x';id", "/usr/local/libexec/./x"):
            bad.append(dict(self.setup(), path=path))
        for setup in bad:
            with self.subTest(setup=setup), self.assertRaises(ValueError):
                stock.site_set(*self.inputs(), architecture="amd64",
                               root_package="archive-indexer-1.0.tgz", setup=setup)

    def test_setup_must_match_selected_package_member(self):
        setup = self.setup()
        name = setup["package"]
        _, report = stock.site_set(*self.inputs(with_setup=True), architecture="amd64",
                                  root_package=name, setup=setup)
        self.assertEqual(report["setup"], setup)
        member = self.setup_member
        matching = f"@cwd /usr/local\n@bin {member}\n"
        ordinary = (member, self.setup_bytes, tarfile.REGTYPE)
        dependency = "@depend local/libsample:=:libsample-1.0\n"
        variants = (
            ("wrong bytes", matching, [(member, b"different setup image", tarfile.REGTYPE)]),
            ("missing member", matching, []),
            ("missing declaration", "@cwd /usr/local\n", [ordinary]),
            ("wrong prefix", f"@cwd /opt\n{member}\n", [ordinary]),
            ("not a regular file", matching, [(member, b"", tarfile.SYMTYPE)]),
        )
        for label, contents, members in variants:
            with self.subTest(label=label):
                data, hashes, trust = self.inputs()
                data[name] = package(name.removesuffix(".tgz"), dependency + contents, members=members)
                hashes[name] = hashlib.sha256(data[name]).hexdigest()
                with self.assertRaisesRegex(ValueError, "setup (entry|member)"):
                    stock.site_set(data, hashes, trust, architecture="amd64",
                                   root_package=name, setup=setup)

    def test_actual_bootstrap_control_flow_stops_without_retry(self):
        # Test-copy only: replace EVERY effectful function with fixed shell
        # builtins. The real coordinator body runs; no package/OS/root function
        # can execute. This is not a provider or switch in the installed entry.
        source = stock.TEMPLATE.read_text()
        body = source.split("\nsetup_path=@SETUP_PATH@\n")[0] + '''
fault=$1
setup_seen=
exec 3</dev/null 7</dev/null
setup_channel_closed() { ! ( : <&7 ) 2>/dev/null; }
stat() {
    setup_channel_closed || return 90
    if [ "$fault" = target ] && [ -n "$setup_seen" ]; then printf '42:52\\n';
    else printf '42:12\\n'; fi
}
bw_prepare() { setup_channel_closed || return 90; printf 'prepare\\n'; if [ "$fault" = prepare ]; then return 1; fi; }
bw_packages() { setup_channel_closed || return 90; printf 'packages\\n'; if [ "$fault" = packages ]; then return 1; fi; }
bw_setup() { : <&7 || return 90; setup_seen=1; printf 'setup\\n'; if [ "$fault" = setup ]; then return 1; fi; }
bw_log() { setup_channel_closed || return 90; printf 'log:%s:%s\\n' "$1" "$2"; }
bw_bootstrap
'''
        body = body.replace("/usr/bin/stat -f '%d:%i'", "stat")
        prefix = "prepare\nlog:packages:started\npackages\n"
        expected = {
            "prepare": (1, "prepare\nlog:prepare:failed\n"),
            "packages": (1, prefix+"log:packages:failed\n"),
            "setup": (1, prefix+"log:setup:started\nsetup\nlog:setup:failed\n"),
            "target": (1, prefix+"log:setup:started\nsetup\n"),
            "none": (0, prefix+"log:setup:started\nsetup\nlog:setup:completed\n"),
        }
        for fault, (code, output) in expected.items():
            result = subprocess.run(["/bin/sh", "-s", "--", fault], input=body,
                                    env={"PATH": "/usr/bin:/bin", "LC_ALL": "C"},
                                    text=True, capture_output=True, timeout=2, check=False)
            self.assertEqual((result.returncode, result.stdout, result.stderr), (code, output, ""))

    def test_setup_channel_reaches_only_mock_entry(self):
        # Keep the real setup function, with the package inspection and entry
        # replaced by builtins. A read-only /dev/null stands in for the channel.
        source = stock.TEMPLATE.read_text().split("\nsetup_path=@SETUP_PATH@\n")[0]
        data, _, trust = self.inputs()
        for field, value in stock.setup_literals(self.setup(), data, trust).items():
            source = source.replace(field, value)
        entry = "bw_env LANG=C TZ=UTC"
        self.assertEqual(source.count(entry), 1)
        source = source.replace(entry, "mock_entry")
        body = source + '''
exec 7</dev/null
bw_setup_identity() {
    if ( : <&7 ) 2>/dev/null; then return 90; fi
    printf 'same\\n'
}
mock_entry() { : <&7; }
bw_setup
'''
        result = subprocess.run(["/bin/sh", "-s"], input=body, text=True,
                                capture_output=True, timeout=2, check=False)
        self.assertEqual((result.returncode, result.stdout, result.stderr), (0, "", ""))

    def test_standalone_entry_refuses_without_inherited_root_and_channel(self):
        result = subprocess.run(["/bin/sh", str(stock.TEMPLATE)], capture_output=True,
                                env={"PATH": "/usr/bin:/bin", "LC_ALL": "C"}, timeout=2, check=False)
        self.assertEqual((result.returncode, result.stdout, result.stderr), (77, b"", b""))

    def test_runtime_source_still_fits_approved_review_envelope(self):
        c = sum(p.stat().st_size for p in (ROOT/"src").rglob("*") if p.suffix in (".c", ".h"))
        shell = sum(p.stat().st_size for p in (ROOT/"installer/stock").rglob("*") if p.is_file())
        # Charge every Bootweave-added line of the stock OpenBSD ramdisk delta.
        patch = (ROOT/"installer/ramdisk80.patch").read_bytes().splitlines(keepends=True)
        shell += sum(len(line[1:]) for line in patch if line.startswith(b"+") and not line.startswith(b"+++ "))
        self.assertLessEqual(c + shell, 256*1024)
        driver = ["stock_supervisor.c", "stock_target.c", "stock_target.h", "stock_media.c", "stock_media.h"]
        self.assertLessEqual(sum((ROOT/"src"/n).stat().st_size for n in driver) + shell, 24*1024)
        relay = driver + ["stock_relay.h"]
        self.assertLessEqual(sum((ROOT/"src"/n).stat().st_size for n in relay) + shell, 28*1024)
        entry = ["trusted_start.c", "trusted_start.h", "entry_platform.c", "entry_native.c",
                 "entry_openbsd.c", "entry_cli.c", "private_entry.h", "private_cli.h",
                 "private_limits.h", "private_start_material.h", "main.c", "install_entry.c",
                 "install_platform.c", "private_install.h", "install_profile.h"]
        # Charge the retained controller's private gate only when this exact
        # source includes it. A required missing header still fails stat below.
        if re.search(r'^\s*#\s*include\s*"private_install_gate\.h"',
                     (ROOT/"src/install_platform.c").read_text(), re.MULTILINE):
            entry.append("private_install_gate.h")
        self.assertLessEqual(sum((ROOT/"src"/n).stat().st_size for n in entry) + shell, 24*1024)
