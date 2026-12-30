# SPDX-License-Identifier: BSD-3-Clause
"""Check stock installer confirmation, archive delivery and phase acknowledgements."""
import io
import os
from pathlib import Path
import select
import signal
import socket
import subprocess
import sys
import tarfile
import tempfile
import termios
import time
import unittest


ROOT = Path(__file__).resolve().parents[2]
DELTA = (ROOT / "installer/ramdisk80.patch").read_text().splitlines()
ADDED = "\n".join(line[1:] for line in DELTA if line.startswith("+") and not line.startswith("+++"))


def build_confirmation(binary):
    subprocess.run(["/usr/bin/cc", "-std=c99", "-Wall", "-Wextra", "-Werror", "-pedantic",
                    ROOT / "src/stock_supervisor.c", ROOT / "tests/stock_confirmation.c",
                    "-o", binary], check=True, timeout=90)


class RamdiskPhaseTests(unittest.TestCase):
    def test_confirmation_before_target_open(self):
        with tempfile.TemporaryDirectory() as work:
            binary = Path(work) / "confirm"
            build_confirmation(binary)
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

    def test_stock_console_prompt(self):
        # Run serially and stop at the first failure. The original preloaded
        # input cases above remain independent of these prompt-first cases.
        self.assertNotIn(0, (os.getuid(), os.geteuid()))
        with tempfile.TemporaryDirectory() as work:
            binary = Path(work) / "confirm"
            build_confirmation(binary)
            for rows, cols in ((24, 80), (12, 40)):
                for term in ("vt100", None, "bw-unsupported"):
                    for name, data, expected in (
                        ("confirm", b"install wd0\n", 79),
                        ("blank", b"\n", 78),
                        ("eof", b"", 78),
                        ("wrong", b"install wd1\n", 78),
                        ("extra", b"install wd0 extra\n", 78),
                        ("incomplete", b"install wd0", 78),
                        ("interrupt", b"install wd", -signal.SIGTERM),
                        ("escape", b"install \x1b[0mwd0\n", 78),
                        ("nul", b"install wd0\x00\n", 78),
                    ):
                        self.check_console(binary, (rows, cols), term, name, data, expected)
        self.assertFalse(os.path.lexists(work))

    def check_console(self, binary, window, term, name, data, expected):
        label = f"{window[1]}x{window[0]} term={term or 'absent'} case={name}"
        env = {"LC_ALL": "C"}
        if term is not None:
            env["TERM"] = term
        master, slave = os.openpty()
        try:
            os.set_blocking(master, False)
            termios.tcsetwinsize(slave, window)
            # Do not count driver echo as supervisor output. Keep canonical
            # input so VEOF terminates a partial record without adding LF.
            attrs = termios.tcgetattr(slave)
            self.assertTrue(attrs[3] & termios.ICANON)
            attrs[3] &= ~(termios.ECHO | termios.ECHONL)
            termios.tcsetattr(slave, termios.TCSANOW, attrs)
            termios.tcflush(slave, termios.TCIOFLUSH)
            before = termios.tcgetattr(slave)
            self.assertEqual(termios.tcgetwinsize(slave), window)
            if name in ("eof", "incomplete"):
                data += before[6][termios.VEOF] * (2 if data else 1)
            self.assertLessEqual(len(data), 1024)
            start = time.monotonic()
            with subprocess.Popen([binary], cwd=binary.parent, env=env, stdin=slave,
                                  stdout=slave, stderr=slave) as child:
                try:
                    prompt, usage = self.exchange_console(child, master, data, name,
                                                          start + 5, label)
                finally:
                    if child.returncode is None:
                        child.kill()
            elapsed = time.monotonic() - start
            self.assertEqual(termios.tcgetattr(slave), before, label)
            self.assertEqual(termios.tcgetwinsize(slave), window, label)
        finally:
            os.close(slave)
            os.close(master)

        lines = prompt.splitlines()
        width = max(map(len, lines))
        self.assertEqual(len(lines), 3, label)
        self.assertLessEqual(width, min(40, window[1]), label)
        self.assertTrue(all(32 <= byte <= 126 for line in lines for byte in line), label)
        print(f"console {label} bytes={len(prompt)} width={width} fits={width <= window[1]} "
              f"target={b'wd0' in lines[0]} phrase={b'install wd0' in lines[2]} "
              f"overwrite={b'overwrite' in lines[0]} cancel={b'cancel' in lines[1]} "
              f"exit={child.returncode} ms={elapsed * 1000:.1f} rss_kib={usage.ru_maxrss}",
              file=sys.stderr, flush=True)
        self.assertLessEqual(elapsed, 5, label)
        self.assertGreater(usage.ru_maxrss, 0, label)
        self.assertLessEqual(usage.ru_maxrss, 32 * 1024, label)
        self.assertEqual(child.returncode, expected, label)

    def exchange_console(self, child, master, data, name, deadline, label):
        # The parent holds the slave for the settings check, so use wait4
        # for termination and per-child RSS instead of waiting for PTY EOF.
        prompt = (b"Installing will overwrite disk wd0.\n"
                  b"Press Enter on a blank line to cancel.\n"
                  b"To continue, type install wd0\n")
        variants = (prompt, prompt.replace(b"\n", b"\r\n"))
        output = bytearray()
        sent = False
        while (remaining := deadline - time.monotonic()) > 0:
            ready = select.select([master], [], [], min(0.01, remaining))[0]
            pid, status, usage = os.wait4(child.pid, os.WNOHANG)
            if pid:
                child.returncode = os.waitstatus_to_exitcode(status)
                self.assertTrue(sent, f"{label} exited before input")
                self.assertFalse(select.select([master], [], [], 0)[0],
                                 f"{label} trailing output")
                return bytes(output), usage
            if not ready:
                continue
            self.assertFalse(sent, f"{label} unexpected output after input")
            self.assertLess(len(output), 65536, f"{label} output overflow")
            chunk = os.read(master, min(4096, 65536 - len(output)))
            self.assertTrue(chunk, label)
            output.extend(chunk)
            # A PTY can split a line or CRLF across reads. Never reply to
            # the warning alone, or to an incomplete confirmation phrase.
            self.assertTrue(any(v.startswith(output) for v in variants),
                            f"{label} unexpected prompt")
            if output in variants:
                self.assertLess(time.monotonic(), deadline, label)
                self.assertEqual(os.write(master, data), len(data), label)
                if name == "interrupt":
                    os.kill(child.pid, signal.SIGTERM)
                sent = True
        self.fail(f"{label} exceeded the console deadline")

    def test_supervisor_phase_order_and_completion(self):
        # Each failure must stop at the expected operation. In particular,
        # failed setup must never acknowledge the installer's final S.
        path = "open media sets site before grant granted after acknowledged installed".split()
        # Most faults occur in the named operation. Protocol faults instead
        # identify the last operation allowed before the peer must be refused.
        cases = {name: name for name in path}
        cases.update({"order": "open", "early": "before", "wrong": "granted",
                      "release-media": "installed", "release-target": "installed",
                      "success": "installed"})
        cases.update({"prompt-error": None, "prompt-short": None})
        with tempfile.TemporaryDirectory() as work:
            binary = Path(work) / "protocol"
            subprocess.run(["/usr/bin/cc", "-std=c99", "-Wall", "-Wextra", "-Werror", "-pedantic",
                            ROOT / "tests/stock_protocol.c", "-o", binary],
                           cwd=work, check=True, timeout=90)
            for scenario, last in cases.items():
                with self.subTest(scenario=scenario):
                    master, slave = os.openpty()
                    try:
                        # Output failures must refuse without waiting for input.
                        if last is not None:
                            os.write(master, b"install wd0\n")
                        result = subprocess.run([binary, scenario], cwd=work, stdin=slave,
                                                stdout=slave, stderr=subprocess.PIPE,
                                                text=True, timeout=10, check=False)
                    finally:
                        os.close(slave)
                        os.close(master)
                    if last is None:
                        self.assertEqual(result.stderr.splitlines(), [scenario])
                        self.assertEqual(result.returncode, 78)
                        continue
                    expected = path[:path.index(last) + 1]
                    if scenario not in ("open", "success", "release-media", "release-target"):
                        expected.append("Bootweave installation or commissioning incomplete.")
                    expected.extend(["release-media", "release-target"])
                    self.assertEqual(result.stderr.splitlines(), expected)
                    self.assertEqual(result.returncode, 0 if scenario == "success" else 78)

    def test_opt_in_relay(self):
        with tempfile.TemporaryDirectory() as work:
            binary = Path(work) / "relay"
            subprocess.run(["/usr/bin/cc", "-std=c99", "-Wall", "-Wextra", "-Werror", "-pedantic",
                            "-DBW_LAUNCH_RELAY", "-DBW_RELAY_SECONDS=2",
                            ROOT / "tests/stock_protocol.c", "-o", binary],
                           cwd=work, check=True, timeout=90)
            good = b"ab" * 96 + b"\n"
            cases = {"success": good, "uppercase": good.upper(), "short": good[2:],
                     "long": b"ab" + good, "syntax": b"g" + good[1:], "lost": good,
                     "rights": good, "extra": good, "drift": good, "stall": b"",
                     "two-lines": good + b"extra\n",
                     "timeout": b"", "queued": good, "early": good, "wrong": good}
            for name, response in cases.items():
                with self.subTest(name=name):
                    master, slave = os.openpty()
                    try:
                        with subprocess.Popen([binary, name], cwd=work, stdin=slave,
                                              stdout=slave, stderr=subprocess.PIPE) as result:
                            try:
                                os.write(master, b"install wd0\n" + (good if name == "queued" else b""))
                                terminal = bytearray()
                                end = time.monotonic() + 8
                                sent = False
                                while result.poll() is None and time.monotonic() < end:
                                    if not select.select([master], [], [], 0.02)[0]:
                                        continue
                                    terminal.extend(os.read(master, 4096))
                                    self.assertLess(len(terminal), 8192)
                                    if b"BW_LAUNCH_CHALLENGE " in terminal and not sent:
                                        os.write(master, response)
                                        sent = True
                                errors = result.communicate(timeout=1)[1]
                            finally:
                                if result.poll() is None:
                                    result.kill()
                                result.wait(timeout=2)
                        terminal = terminal.replace(b"\r", b"")
                    finally:
                        os.close(slave)
                        os.close(master)
                    lines = errors.splitlines()
                    self.assertEqual(result.returncode, 0 if name == "success" else 78)
                    self.assertEqual(lines[-2:], [b"release-media", b"release-target"])
                    self.assertEqual(b"grant" in lines, name in ("success", "wrong"))
                    self.assertEqual(b"installed" in lines, name == "success")
                    if name == "success":
                        tag, = [v[4:] for v in lines if v.startswith(b"tag ")]
                        self.assertIn(b"BW_LAUNCH_ENDPOINT " + tag + b" ", terminal)
                        self.assertIn(b"BW_LAUNCH_CHALLENGE 01" + b"00" * 31 + b"\n", terminal)
                        self.assertLess(lines.index(b"relayed"), lines.index(b"grant"))

    def exchange(self, phase, reply):
        function = ADDED[ADDED.index("bw_stage()"):ADDED.index("\n}") + 2]
        parent, child = socket.socketpair()
        with parent, child:
            parent.settimeout(5)
            script = f'exec 7<&{child.fileno()}\n{function}\nbw_stage "$1"'
            args = ["/bin/ksh", "-c", script, "phase", phase]
            with subprocess.Popen(args, pass_fds=(child.fileno(),)) as proc:
                child.close()
                try:
                    self.assertEqual(parent.recv(1), phase.encode("ascii"))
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
        for phase in "MBS":
            with self.subTest(phase=phase):
                self.assertEqual(self.exchange(phase, phase.encode("ascii") + b"\n"), 0)

    def test_failed_or_wrong_phase_stops_stock(self):
        for phase in "MBS":
            other = [p.encode("ascii") + b"\n" for p in "MBS" if p != phase]
            for reply in (b"", phase.encode("ascii"), *other):
                with self.subTest(phase=phase, reply=reply):
                    self.assertEqual(self.exchange(phase, reply), 78)
