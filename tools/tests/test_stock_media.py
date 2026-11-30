# SPDX-License-Identifier: BSD-3-Clause
"""Exercise argument routing and refusal with inert command doubles."""

import hashlib
from pathlib import Path
import shlex
import subprocess
import tempfile
import unittest


ROOT = Path(__file__).resolve().parents[2]
STOCK_FILES = ("bsd", "bsd.mp", "bsd.rd", "base80.tgz", "comp80.tgz", "man80.tgz")


class StockMediaTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        work = Path(temp.name).resolve()
        self.media = work / "media"
        self.sets = self.media / "8.0" / "amd64"
        self.sets.mkdir(parents=True)
        self.manifest = self.media / "bootweave" / "SHA256.sig"
        self.manifest.parent.mkdir()
        self.manifest.write_bytes(b"inert companion manifest\n")
        self.manifest_pin = hashlib.sha256(self.manifest.read_bytes()).hexdigest()
        self.key = work / "companion.pub"
        self.key.write_bytes(b"inert consumer public file\n")
        self.key_pin = hashlib.sha256(self.key.read_bytes()).hexdigest()
        self.publisher = work / "base.pub"
        self.publisher.write_bytes(b"inert release public file\n")
        for name in (*STOCK_FILES, "stock-supervisor", "site80.tgz", "SHA256.sig"):
            (self.sets / name).write_text("inert artifact\n")
        self.calls = work / "calls"
        self.staging = work / "staging"
        self.staging.mkdir()
        self.script = (ROOT / "tools/stock-media-check.sh").read_text()
        # The doubles exercise only shell routing. No real verifier, package
        # commands, disk device or mount operation is used.
        self.script = self.script.replace(
            "publisher_key=/etc/signify/openbsd-80-base.pub",
            f"publisher_key={shlex.quote(str(self.publisher))}",
        )
        self.script = self.script.replace("set -f\n", "set -f\n" + f"""
calls={shlex.quote(str(self.calls))}
uname() {{ echo 'OpenBSD 8.0 amd64 amd64'; }}
sha256() {{
    IFS= read -r input || return 1
    case "$input" in
        'inert consumer public file') echo {self.key_pin} ;;
        'inert release public file') echo {hashlib.sha256(self.publisher.read_bytes()).hexdigest()} ;;
        'inert companion manifest') echo {self.manifest_pin} ;;
        *) return 1 ;;
    esac
}}
signify() {{
    printf '%s|%s\\n' "$PWD" "$*" >> "$calls"
    case "$3" in
        */base.pub) [ "$fault" != publisher ] ;;
        */companion.pub) [ "$fault" != companion ] ;;
        *) return 1 ;;
    esac
}}
""")

    def verify(self, *, fault="", key_pin=None, manifest_pin=None, stage=False):
        args = [
            str(self.media), str(self.key), key_pin or self.key_pin,
            manifest_pin or self.manifest_pin,
        ]
        if stage:
            args.append(str(self.staging))
        return subprocess.run(
            ["/bin/sh", "-s", "--", *args], env={"fault": fault},
            input=self.script, text=True, capture_output=True, timeout=15,
            check=False,
        )

    def test_routes_the_two_signatures_to_distinct_keys(self):
        result = self.verify()
        self.assertEqual((result.returncode, result.stdout, result.stderr),
                         (0, "Bootweave media verified.\n", ""))
        self.assertEqual(self.calls.read_text().splitlines(), [
            f"{self.sets}|-Cq -p {self.publisher} -x SHA256.sig {' '.join(STOCK_FILES)}",
            f"{self.sets}|-Cq -p {self.key} -x {self.manifest} stock-supervisor site80.tgz",
        ])

    def test_refuses_early_if_pins_or_files_do_not_match(self):
        for options in ({"key_pin": "0" * 64}, {"manifest_pin": "1" * 64}):
            self.assertEqual(self.verify(**options).returncode, 78)
            self.assertFalse(self.calls.exists())
        (self.sets / "bsd").unlink()
        (self.sets / "bsd").symlink_to("bsd.mp")
        self.assertEqual(self.verify().returncode, 78)
        self.assertFalse(self.calls.exists())

    def test_stops_at_first_verifier_failure(self):
        for fault, calls in (("publisher", 1), ("companion", 2)):
            with self.subTest(fault=fault):
                self.calls.unlink(missing_ok=True)
                result = self.verify(fault=fault)
                self.assertEqual((result.returncode, result.stdout), (78, ""))
                self.assertIn("verification failed", result.stderr)
                self.assertEqual(len(self.calls.read_text().splitlines()), calls)

    def test_projects_exact_sets_and_verifies_the_staged_site(self):
        (self.sets / "extra.tgz").write_bytes(b"ignored outside fixed inventory")
        result = self.verify(stage=True)
        self.assertEqual((result.returncode, result.stderr), (0, ""))
        staged = Path(result.stdout.strip())
        sets = staged / "8.0" / "amd64"
        companion = staged / "bootweave"
        self.assertEqual(staged.parent, self.staging)
        self.assertEqual({entry.name for entry in sets.iterdir()}, {*STOCK_FILES, "SHA256.sig"})
        self.assertEqual({entry.name for entry in companion.iterdir()},
                         {"stock-supervisor", "site80.tgz", "SHA256.sig"})
        self.assertEqual((companion / "site80.tgz").read_bytes(), (self.sets / "site80.tgz").read_bytes())
        self.assertEqual((companion / "SHA256.sig").read_bytes(), self.manifest.read_bytes())
        self.assertEqual(self.calls.read_text().splitlines(), [
            f"{sets}|-Cq -p {self.publisher} -x SHA256.sig {' '.join(STOCK_FILES)}",
            f"{companion}|-Cq -p {self.key} -x {companion / 'SHA256.sig'} stock-supervisor site80.tgz",
        ])
        self.media = staged
        self.assertEqual(self.verify().returncode, 0)
        self.calls.unlink()
        (sets / "site80.tgz").write_bytes(b"inert misplaced site")
        self.assertEqual(self.verify().returncode, 78)
        self.assertFalse(self.calls.exists())

    def test_retires_staging_after_verification_failure(self):
        result = self.verify(stage=True, fault="companion")
        self.assertEqual((result.returncode, result.stdout), (78, ""))
        self.assertEqual(list(self.staging.iterdir()), [])
