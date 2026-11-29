# SPDX-License-Identifier: BSD-3-Clause
"""OpenBSD authenticated inspection research; trusted test context, no CLI API."""
import base64
from contextlib import contextmanager
from dataclasses import dataclass
import errno
import fcntl
import hashlib
import os
from pathlib import Path
import re
import resource
import select
import selectors
import signal
import stat
import subprocess
import sys
import tempfile
import time

ROOT = Path(__file__).resolve().parents[2]
VERIFIER = Path('/usr/bin/signify')
# Supplied by the admitted OpenBSD test owner from its authenticated exact base
# artifact, never computed from an arbitrary candidate and called publisher trust.
# Missing/malformed identity fails _pin before any verifier invocation.
VERIFIER_SHA256 = os.environ.get('BOOTWEAVE_NATIVE_SIGNIFY_SHA256')
INPUT_CAP = 1048576
RECORD_CAP = 2048
OUTPUT_CAP = 4096
CHILD_SECONDS = 15
INPUT_SECONDS = 10
WORKFLOW_SECONDS = 45
CHILD_RSS_CAP = 32 * 1024 * 1024
ENVIRONMENT = {'LC_ALL': 'C', 'LANG': 'C', 'PATH': ''}
CATEGORIES = frozenset(('context', 'input', 'identity', 'signature', 'inspection',
                        'tools', 'io', 'deadline', 'output', 'resource',
                        'interrupted', 'cleanup'))
METRICS = {'child_peak_rss_bytes': 0, 'reaped_children': 0}
_UNRESOLVED_CHILDREN = []


class Failure(Exception):
    def __init__(self, category):
        if category not in CATEGORIES:
            category = 'io'
        self.category = category
        super().__init__(f'Authenticated inspection stopped: {category}.')


@dataclass(frozen=True)
class Context:
    expected_length: int
    expected_sha256: str
    public_key: bytes


@dataclass(frozen=True)
class Inspector:
    # Supplied by trusted development tooling, never operator/payload input.
    executable: Path
    sha256: str


@dataclass(frozen=True)
class Result:
    completed: bool
    verified: bool
    category: str
    summary: bytes = b''


@dataclass(frozen=True)
class ChildResult:
    status: int
    stdout: bytes
    stderr: bytes
    rss_bytes: int


@dataclass
class _WaitState:
    consumed: bool = False
    lost: bool = False
    stop_attempted: bool = False
    rss: object = None
    stop_errno: object = None


@dataclass(frozen=True)
class _BornChild:
    process: object
    pid: int
    wait: _WaitState


def _check(deadline, cancelled):
    if cancelled[0]:
        raise Failure('interrupted')
    if time.monotonic() >= deadline:
        raise Failure('deadline')


def _record(data, decoded_size):
    if type(data) is not bytes or not 0 < len(data) <= RECORD_CAP:
        return False
    lines = data.split(b'\n')
    if (len(lines) != 3 or lines[2] or not lines[0].startswith(b'untrusted comment: ')
            or not 19 < len(lines[0]) < 1024 or b'\0' in lines[0]):
        return False
    try:
        decoded = base64.b64decode(lines[1], validate=True)
    except ValueError:
        return False
    return (len(decoded) == decoded_size and decoded[:2] == b'Ed'
            and base64.b64encode(decoded) == lines[1])


def _digest(value):
    return type(value) is str and re.fullmatch(r'[0-9a-f]{64}', value) is not None


def _pin(executable, expected):
    if not isinstance(executable, Path) or not executable.is_absolute() or not _digest(expected):
        raise Failure('tools')
    flags = os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK
    fd = os.open(executable, flags)
    try:
        observed = os.fstat(fd)
        expected_uid = 0 if executable == VERIFIER else os.getuid()
        if (not stat.S_ISREG(observed.st_mode) or observed.st_uid != expected_uid
                or observed.st_mode & 0o022 or not observed.st_mode & 0o100
                or not 0 < observed.st_size <= INPUT_CAP):
            raise Failure('tools')
        data = bytearray()
        while len(data) <= INPUT_CAP:
            part = os.read(fd, min(8192, INPUT_CAP + 1 - len(data)))
            if not part:
                break
            data.extend(part)
        if hashlib.sha256(data).hexdigest() != expected or len(data) != observed.st_size:
            raise Failure('tools')
    finally:
        os.close(fd)


def _capture(fd, deadline, cancelled):
    if type(fd) is not int or fd < 0 or os.isatty(fd):
        raise Failure('input')
    original = fcntl.fcntl(fd, fcntl.F_GETFL)
    parts, length = [], 0
    try:
        fcntl.fcntl(fd, fcntl.F_SETFL, original | os.O_NONBLOCK)
        while True:
            _check(deadline, cancelled)
            if not select.select([fd], [], [], min(.1, max(0, deadline - time.monotonic())))[0]:
                continue
            try:
                part = os.read(fd, min(8192, INPUT_CAP + 1 - length))
            except BlockingIOError:
                continue
            if not part:
                if not length:
                    raise Failure('input')
                return b''.join(parts)
            length += len(part)
            if length > INPUT_CAP:
                raise Failure('input')
            parts.append(part)
    finally:
        try:
            fcntl.fcntl(fd, fcntl.F_SETFL, original)
        except OSError:
            raise Failure('cleanup') from None


def _limits():
    resource.setrlimit(resource.RLIMIT_CORE, (0, 0))
    resource.setrlimit(resource.RLIMIT_CPU, (CHILD_SECONDS, CHILD_SECONDS))
    resource.setrlimit(resource.RLIMIT_FSIZE, (1048576, 1048576))
    resource.setrlimit(resource.RLIMIT_DATA, (CHILD_RSS_CAP, CHILD_RSS_CAP))
    resource.setrlimit(resource.RLIMIT_RSS, (CHILD_RSS_CAP, CHILD_RSS_CAP))
    os.umask(0o077)


def _exited(owner):
    """Observe our child without consuming the kernel-held leader reservation."""
    if owner.wait.lost:
        raise Failure('cleanup')
    if owner.wait.consumed:
        return True
    try:
        observed = os.waitid(os.P_PID, owner.pid, os.WEXITED | os.WNOHANG | os.WNOWAIT)
    except InterruptedError:
        return False
    except BaseException:
        owner.wait.lost = True
        raise
    if observed is None or observed.si_pid == 0:
        return False
    if observed.si_pid != owner.pid:
        owner.wait.lost = True
        raise Failure('cleanup')
    return True


def _stop_owned_group(owner, deadline=None):
    # The strong born Popen binding has never been waited/polled. No sampled
    # PID/argv observation can restore authority after wait consumption/loss.
    if owner.wait.consumed or owner.wait.lost or owner.wait.stop_attempted:
        return
    owner.wait.stop_attempted = True
    try:
        os.killpg(owner.pid, signal.SIGKILL)
    except ProcessLookupError:
        pass
    except PermissionError as error:
        owner.wait.stop_errno = error.errno
        # No observer repairs a refused signal. Keep the original failure and
        # one-attempt latch; no ps, PID reconstruction or platform exception.
        raise


def _reap(owner):
    if owner.wait.consumed:
        return owner.wait.rss
    if owner.wait.lost:
        raise Failure('cleanup')
    try:
        pid, status, usage = os.wait4(owner.pid, os.WNOHANG)
    except InterruptedError:
        return None
    except BaseException:
        owner.wait.lost = True
        raise
    if not pid:
        return None
    # Latch before status/RSS conversion or any refusal can raise.
    owner.wait.consumed = True
    METRICS['reaped_children'] += 1
    if pid != owner.pid:
        owner.wait.lost = True
        raise Failure('cleanup')
    owner.process.returncode = os.waitstatus_to_exitcode(status)
    if type(usage.ru_maxrss) is not int or usage.ru_maxrss <= 0:
        raise Failure('resource')
    rss = usage.ru_maxrss * 1024  # OpenBSD reports KiB, not Darwin bytes.
    owner.wait.rss = rss
    METRICS['child_peak_rss_bytes'] = max(METRICS['child_peak_rss_bytes'], rss)
    return rss


def _terminal_reap(owner, deadline):
    while True:
        measured = _reap(owner)
        if owner.wait.consumed:
            return measured
        if time.monotonic() >= deadline:
            raise Failure('cleanup')
        time.sleep(min(.01, max(0, deadline - time.monotonic())))


def _run(argv, data, directory, deadline, cancelled):
    """Trusted-only child supervision shared by the experiment and fixture tests."""
    if not sys.platform.startswith('openbsd'):
        raise Failure('tools')
    _check(deadline, cancelled)
    now = time.monotonic()
    terminal_deadline = min(deadline, now + CHILD_SECONDS)
    deadline = terminal_deadline - min(1, (terminal_deadline - now) / 4)
    if (not hasattr(os, 'waitid') or not hasattr(os, 'WNOWAIT')
            or signal.getsignal(signal.SIGCHLD) != signal.SIG_DFL):
        raise Failure('tools')
    process = owner = None
    selector = selectors.DefaultSelector()
    output, errors = bytearray(), bytearray()
    sent, rss, exited = 0, None, False
    try:
        process = subprocess.Popen(argv, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                   stderr=subprocess.PIPE, cwd=directory, env=ENVIRONMENT,
                                   close_fds=True, start_new_session=True, preexec_fn=_limits)
        owner = _BornChild(process, process.pid, _WaitState())
        for stream in (process.stdin, process.stdout, process.stderr):
            os.set_blocking(stream.fileno(), False)
        if data:
            selector.register(process.stdin, selectors.EVENT_WRITE, 'input')
        else:
            process.stdin.close()
        selector.register(process.stdout, selectors.EVENT_READ, 'output')
        selector.register(process.stderr, selectors.EVENT_READ, 'error')
        while selector.get_map() or not exited:
            _check(deadline, cancelled)
            for key, _ in selector.select(min(.1, max(0, deadline - time.monotonic()))):
                if key.data == 'input':
                    try:
                        sent += os.write(key.fd, data[sent:sent + 8192])
                    except BlockingIOError:
                        continue
                    except BrokenPipeError:
                        raise Failure('io') from None
                    if sent == len(data):
                        selector.unregister(key.fileobj)
                        key.fileobj.close()
                else:
                    try:
                        part = os.read(key.fd, min(8192, OUTPUT_CAP + 1 - len(output) - len(errors)))
                    except BlockingIOError:
                        continue
                    if not part:
                        selector.unregister(key.fileobj)
                        key.fileobj.close()
                    else:
                        (output if key.data == 'output' else errors).extend(part)
                        if len(output) + len(errors) > OUTPUT_CAP:
                            raise Failure('output')
            if not exited:
                exited = _exited(owner)
                # A terminal child cannot consume pending input, even if the
                # selector never reports a write event for the closed pipe.
                if exited and sent != len(data):
                    raise Failure('io')
        _stop_owned_group(owner, terminal_deadline)
        rss = _terminal_reap(owner, terminal_deadline)
        if rss is None or rss > CHILD_RSS_CAP:
            raise Failure('resource')
        return ChildResult(process.returncode, bytes(output), bytes(errors), rss)
    finally:
        primary = sys.exc_info()[1]
        failures = []
        actions = [('selector-close', selector.close)]
        if owner is not None:
            actions += [('stop-owned-group', lambda: _stop_owned_group(owner, terminal_deadline)),
                        ('reap-owned-child', lambda: _terminal_reap(owner, terminal_deadline))]
            actions += [(name + '-close', stream.close) for name, stream in (
                ('stdin', process.stdin), ('stdout', process.stdout), ('stderr', process.stderr))]
        for name, action in actions:
            try:
                action()
            except BaseException as error:
                failures.append(name + ':' + type(error).__name__)
        if owner is not None and not owner.wait.consumed:
            # Keep the born handle; never let an implicit destructor turn an
            # uncertain terminal receipt into an unrecorded consuming poll.
            _UNRESOLVED_CHILDREN.append(owner)
        if failures:
            if primary is not None:
                primary.add_note('Authenticated cleanup stages failed: ' + ', '.join(failures))
            else:
                raise Failure('cleanup')


def _write(directory, name, data):
    fd = os.open(directory / name, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600)
    with os.fdopen(fd, 'wb') as stream:
        stream.write(data)


def _summary(data):
    found = re.fullmatch(rb'Inspection passed: ([0-9]{1,3}) members, ([0-9]{1,3}) files, '
                         rb'([0-9]{1,6}) content bytes\.\n', data)
    if found is None:
        return False
    members, files, content = map(int, found.groups())
    return 1 <= files <= members <= 128 and content <= 524288


def _postconditions(directory, public_key, signature):
    if sorted(p.name for p in directory.iterdir()) != ['selected.pub', 'supplied.sig']:
        raise Failure('cleanup')
    for name, expected in (('selected.pub', public_key), ('supplied.sig', signature)):
        fd = os.open(directory / name, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
        try:
            item = os.fstat(fd)
            if (not stat.S_ISREG(item.st_mode) or item.st_uid != os.getuid()
                    or stat.S_IMODE(item.st_mode) != 0o600 or item.st_size != len(expected)
                    or os.read(fd, RECORD_CAP + 1) != expected):
                raise Failure('cleanup')
        finally:
            os.close(fd)


def _validate_retained_directory(retained_directory):
    if (not isinstance(retained_directory, Path) or not retained_directory.is_absolute()
            or '..' in retained_directory.parts):
        raise Failure('context')
    try:
        relative = retained_directory.relative_to(ROOT / '.tools')
    except ValueError:
        raise Failure('context') from None
    if len(relative.parts) < 2:
        raise Failure('context')
    for ancestor in reversed((retained_directory.parent, *retained_directory.parent.parents)):
        if not stat.S_ISDIR(ancestor.lstat().st_mode):
            raise Failure('context')
    parent = retained_directory.parent.lstat()
    if parent.st_uid != os.getuid() or stat.S_IMODE(parent.st_mode) != 0o700:
        raise Failure('context')
    try:
        retained_directory.lstat()
    except FileNotFoundError:
        pass
    else:
        raise Failure('context')


@contextmanager
def _workspace(retained_directory):
    if retained_directory is None:
        with tempfile.TemporaryDirectory(prefix='payload-auth-', dir=ROOT / '.tools') as owned:
            yield Path(owned)
        return
    _validate_retained_directory(retained_directory)
    retained_directory.mkdir(mode=0o700)  # Exclusive; no reuse or cleanup path.
    before = retained_directory.lstat()
    if (not stat.S_ISDIR(before.st_mode) or before.st_uid != os.getuid()
            or stat.S_IMODE(before.st_mode) != 0o700):
        raise Failure('cleanup')
    try:
        yield retained_directory
    finally:
        after = retained_directory.lstat()
        if (not stat.S_ISDIR(after.st_mode) or after.st_dev != before.st_dev
                or after.st_ino != before.st_ino or after.st_uid != before.st_uid
                or after.st_gid != before.st_gid or after.st_mode != before.st_mode):
            raise Failure('cleanup')


def inspect_authenticated(source_fd, signature, context, inspector, *, retained_directory=None):
    """Called only by the trusted host harness; not a public/runtime interface."""
    verified = False
    handlers, cancelled = {}, [False]
    result = Result(False, False, 'context')
    deadline = time.monotonic() + WORKFLOW_SECONDS
    try:
        if (not sys.platform.startswith('openbsd') or type(context) is not Context or type(inspector) is not Inspector
                or type(context.expected_length) is not int
                or not 0 < context.expected_length <= INPUT_CAP
                or not _digest(context.expected_sha256) or not _record(context.public_key, 42)):
            raise Failure('context')
        if not _record(signature, 74):
            raise Failure('signature')
        if retained_directory is not None:
            _validate_retained_directory(retained_directory)
        for sig in (signal.SIGINT, signal.SIGTERM, signal.SIGHUP, signal.SIGPIPE):
            previous = signal.getsignal(sig)
            signal.signal(sig, signal.SIG_IGN if sig == signal.SIGPIPE
                          else lambda *_: cancelled.__setitem__(0, True))
            handlers[sig] = previous
        _pin(VERIFIER, VERIFIER_SHA256)
        _pin(inspector.executable, inspector.sha256)
        snapshot = _capture(source_fd, min(deadline, time.monotonic() + INPUT_SECONDS), cancelled)
        if (len(snapshot) != context.expected_length
                or hashlib.sha256(snapshot).hexdigest() != context.expected_sha256):
            raise Failure('identity')
        # Only public-key/signature snapshots go to files. Payload bytes remain
        # in one retained immutable object used for both child input pipes.
        with _workspace(retained_directory) as directory:
            _write(directory, 'selected.pub', context.public_key)
            _write(directory, 'supplied.sig', signature)
            checked = _run((str(VERIFIER), '-V', '-q', '-p', 'selected.pub',
                            '-x', 'supplied.sig', '-m', '-'), snapshot, directory, deadline, cancelled)
            if checked.status != 0 or checked.stdout or checked.stderr:
                raise Failure('signature')
            _postconditions(directory, context.public_key, signature)
            verified = True
            inspected = _run((str(inspector.executable),), snapshot, directory, deadline, cancelled)
            if inspected.status != 0 or inspected.stderr or not _summary(inspected.stdout):
                raise Failure('inspection')
            _postconditions(directory, context.public_key, signature)
            _check(deadline, cancelled)
            result = Result(True, True, 'passed', inspected.stdout)
    except Failure as failure:
        result = Result(False, verified, failure.category)
    except (OSError, ValueError, subprocess.SubprocessError):
        result = Result(False, verified, 'io')
    finally:
        for sig, handler in handlers.items():
            signal.signal(sig, handler)
    if result.completed:
        try:
            _check(deadline, cancelled)
            rss = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
            if type(rss) is not int or not 0 < rss * 1024 <= 64 * 1024 * 1024:
                raise Failure('resource')
        except Failure as failure:
            return Result(False, verified, failure.category)
    return result


if __name__ == '__main__':
    # A path/key/expectation supplied by an operator is not trusted test context.
    sys.stderr.write('Host authentication research requires trusted test context.\n')
    raise SystemExit(2 if len(sys.argv) != 1 else 77)
