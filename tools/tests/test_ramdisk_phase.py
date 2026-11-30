# SPDX-License-Identifier: BSD-3-Clause
"""Check stock installer confirmation, archive delivery and phase acknowledgements."""
import io
import os
from pathlib import Path
import socket
import subprocess
import tarfile
import tempfile
import termios
import unittest


ROOT = Path(__file__).resolve().parents[2]
DELTA = (ROOT / "installer/ramdisk80.patch").read_text().splitlines()
ADDED = "\n".join(line[1:] for line in DELTA if line.startswith("+") and not line.startswith("+++"))


class RamdiskPhaseTests(unittest.TestCase):
    def test_confirmation_before_target_open(self):
        with tempfile.TemporaryDirectory() as work:
            binary = Path(work) / "confirm"
            subprocess.run(["/usr/bin/cc", "-std=c99", "-Wall", "-Wextra", "-Werror", "-pedantic",
                            ROOT / "src/stock_supervisor.c", ROOT / "tests/stock_confirmation.c",
                            "-o", binary], check=True, timeout=90)
            for line, stdin_tty, stdout_tty, expected in (
                (b"install wd0\n", True, True, 79),
                (b"install wd1\n", True, True, 78),
                (b"install wd0 extra\n", True, True, 78),
                (b"\n", True, True, 78),
                (None, True, True, 78),
                (b"install wd0\n", False, True, 78),
                (b"install wd0\n", True, False, 78),
            ):
                with self.subTest(line=line, stdin_tty=stdin_tty, stdout_tty=stdout_tty):
                    master, slave = os.openpty()
                    try:
                        if stdin_tty:
                            eof = termios.tcgetattr(slave)[6][termios.VEOF]
                            os.write(master, line if line is not None else eof)
                        result = subprocess.run([binary], stdin=slave if stdin_tty else None,
                                                input=None if stdin_tty else line,
                                                stdout=slave if stdout_tty else subprocess.PIPE,
                                                timeout=5, check=False)
                        self.assertEqual(result.returncode, expected)
                    finally:
                        os.close(slave)
                        os.close(master)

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
