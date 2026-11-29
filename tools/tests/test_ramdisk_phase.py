# SPDX-License-Identifier: BSD-3-Clause
"""Exercise only the ramdisk phase protocol on a local socket pair."""
import io
from pathlib import Path
import socket
import subprocess
import tarfile
import tempfile
import unittest


ROOT = Path(__file__).resolve().parents[2]
DELTA = (ROOT / "installer/ramdisk80.patch").read_text().splitlines()
ADDED = "\n".join(line[1:] for line in DELTA if line.startswith("+") and not line.startswith("+++"))


class RamdiskPhaseTests(unittest.TestCase):
    def exchange(self, reply):
        function = ADDED[ADDED.index("bw_stage()"):ADDED.index("\n}") + 2]
        parent, child = socket.socketpair()
        with parent, child:
            parent.settimeout(5)
            script = f"exec 7<&{child.fileno()}\n{function}\nbw_stage S"
            with subprocess.Popen(["/bin/ksh", "-c", script], pass_fds=(child.fileno(),)) as proc:
                child.close()
                try:
                    self.assertEqual(parent.recv(1), b"S")
                    parent.sendall(reply)
                    parent.shutdown(socket.SHUT_WR)
                    return proc.wait(timeout=5)
                finally:
                    if proc.poll() is None:
                        proc.kill()

    def test_archive_uses_held_directory(self):
        with tempfile.TemporaryDirectory() as work:
            files = Path(work)
            (files / "input").write_bytes(b"abc")
            with tarfile.open(files / "fixture.tgz", "w:gz") as archive:
                member = tarfile.TarInfo("member")
                member.size = 3
                archive.addfile(member, io.BytesIO(b"abc"))
            subprocess.run(["/usr/bin/cc", "-std=c99", "-Wall", "-Wextra", "-Werror", "-pedantic",
                            ROOT / "tests/stock_media_io.c", ROOT / "src/stock_target.c",
                            "-o", "check"], cwd=work, check=True, timeout=90)
            subprocess.run(["./check"], cwd=work, check=True, timeout=10)

    def test_acknowledged_site_delivery(self):
        self.assertEqual(self.exchange(b"S\n"), 0)

    def test_failed_or_wrong_phase_stops_stock(self):
        for reply in (b"", b"B\n"):
            self.assertEqual(self.exchange(reply), 78)
