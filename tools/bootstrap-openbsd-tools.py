#!/usr/bin/env python3
# SPDX-License-Identifier: BSD-3-Clause
"""Check already-admitted OpenBSD development tools; never fetch/install them."""
import os
from pathlib import Path
import platform
import stat
import subprocess
import sys

ROOT = Path(__file__).resolve().parent.parent
ENV = {"PATH": "/bin:/sbin:/usr/bin:/usr/sbin:/usr/local/bin", "LANG": "C", "LC_ALL": "C"}


def main():
    if platform.system() != "OpenBSD" or platform.release() != "8.0":
        raise SystemExit("Development tools/validation require an authorized OpenBSD8.0 target")
    if os.getuid() == 0 or os.getuid() != os.geteuid() or os.getgid() != os.getegid():
        raise SystemExit("Development checks require the admitted unprivileged test owner")
    if platform.python_version() != (ROOT / ".python-version").read_text().strip():
        raise SystemExit("Python does not match the pinned development version")
    # Base cc may be a stock alias. Authentic installation/package provenance
    # must be admitted separately; root ownership and version are not trust.
    for name in ("/usr/bin/cc", "/usr/bin/signify", "/usr/sbin/pkg_add",
                 "/usr/local/bin/shellcheck", "/usr/local/bin/gitleaks"):
        item = Path(name).stat()
        if (not stat.S_ISREG(item.st_mode) or item.st_uid != 0
                or item.st_mode & 0o022 or not os.access(name, os.X_OK)):
            raise SystemExit("Missing or unsafe admitted OpenBSD tool: " + name)
    import yaml
    if yaml.__version__ != "6.0.3":
        raise SystemExit("The existing PyYAML6.0.3 development dependency is required")
    for command, expected in ((["/usr/local/bin/shellcheck", "--version"], "version: 0.11.0"),
                              (["/usr/local/bin/gitleaks", "version"], "8.30.1")):
        result = subprocess.run(command, env=ENV, stdin=subprocess.DEVNULL,
                                capture_output=True, text=True, timeout=10, check=True)
        if result.stderr or expected not in result.stdout.splitlines():
            raise SystemExit("Admitted development-tool version mismatch: " + command[0])
    scratch = ROOT / ".tools"
    if scratch.is_symlink():
        raise SystemExit("Test workspace cannot be a symlink")
    subprocess.run([sys.executable, "-B", str(ROOT / "tools/storage-preflight.py")], check=True)
    scratch.mkdir(mode=0o700, exist_ok=True)
    item = scratch.stat()
    if not stat.S_ISDIR(item.st_mode) or item.st_uid != os.getuid() or stat.S_IMODE(item.st_mode) != 0o700:
        raise SystemExit("Existing test workspace requires admitted owner and0700 mode; no automatic repair")
    print("Installed OpenBSD development tools checked; no download or installation")


if __name__ == "__main__":
    main()
