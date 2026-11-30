# SPDX-License-Identifier: BSD-3-Clause
"""Compiler and object inspection for the two admitted fixture lanes."""
import os
from pathlib import Path
import re
import sys

ROOT = Path(__file__).resolve().parents[1]
OPENBSD = sys.platform.startswith("openbsd")
ASAN_LANE = "BOOTWEAVE_SANITIZER_LANE"


def require_lane():
    if os.getuid() == 0:
        raise RuntimeError("Sanitizer fixtures require an unprivileged test owner")
    if OPENBSD and os.uname().release == "8.0" and ASAN_LANE not in os.environ:
        return
    if sys.platform == "darwin" and os.environ.get(ASAN_LANE) == "asan":
        return
    raise RuntimeError("Use the admitted OpenBSD UBSan or Darwin ASan guest lane")


def sanitizer_flags():
    flags = (["-fsanitize=undefined", "-fsanitize-trap=all"] if OPENBSD
             else ["-fsanitize=address,undefined"])
    return flags + ["-fno-omit-frame-pointer", "-g"]


def refusal_source(name):
    directory = "tests" if OPENBSD else "src"
    return ROOT / directory / (("fixture_" if OPENBSD else "") + name + ".c")


def symbols(execute, path, *, exported=False):
    """Normalize object-tool names to the fixture's existing Mach-O spelling."""
    if not OPENBSD:
        output = execute(["/usr/bin/nm", "-gU" if exported else "-u", str(path)])
        return {line.split()[-1] for line in output.decode().splitlines()
                if line.strip() and "asan" not in line and "ubsan" not in line}

    args = ["/usr/bin/nm", "-P", "-g"] if exported else ["/usr/bin/nm", "-P", "-u"]
    result = set()
    for line in execute(args + [str(path)]).decode().splitlines():
        name, kind, *_ = line.split()
        if kind == "F":  # OpenBSD nm includes the ELF file symbol.
            continue
        if exported and kind in ("U", "w", "v"):
            continue
        if name.lstrip("_").startswith(("asan_", "ubsan_")):
            continue
        if kind == "W" and re.fullmatch(r"__retguard_[0-9]+", name):
            continue
        result.add("_" + {"__errno": "__error"}.get(name, name))
    return result
