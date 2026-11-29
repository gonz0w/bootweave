#!/usr/bin/env python3
# SPDX-License-Identifier: BSD-3-Clause
"""Stage the prepared CD tree and a private OpenBSD 8.0 amd64 ramdisk overlay."""
import argparse
import hashlib
import os
from pathlib import Path
import shutil
import subprocess
import tempfile

ROOT = Path(__file__).resolve().parents[1]
ORIGINAL = "9e0244de4115a571aa91ea81c340f09d916f3467cda8d055033ec09bcc769d60"
PATCHED = "04bd0966d62ec0f3ca0e5ad72accc9a4072bd1659aa513ea0e68f0de1a28539d"
SETS = ("bsd", "bsd.mp", "bsd.rd", "base80.tgz", "comp80.tgz", "man80.tgz")


def digest(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def write_installer(source, script):
    shutil.copyfile(source, script)
    if digest(script) != ORIGINAL:
        raise ValueError("stock install.sub differs from the 8.0 amd64 ramdisk")
    with (ROOT / "installer/ramdisk80.patch").open("rb") as delta:
        subprocess.run(["/usr/bin/patch", "-s", str(script)], stdin=delta, check=True)
    script.with_suffix(".orig").unlink(missing_ok=True)
    if digest(script) != PATCHED:
        raise ValueError("unexpected patched ramdisk entry")
    script.chmod(0o500)


def prepare(args):
    # Fresh private output. Only the completed pair of directories is published.
    output = Path(tempfile.mkdtemp(prefix="bootweave-ramdisk.", dir=args.parent))
    try:
        checker = ROOT / "tools/stock-media-check.sh"
        result = subprocess.run(["/bin/sh", checker, args.media, args.key,
                                 args.key_pin, args.manifest_pin, output],
                                check=True, stdout=subprocess.PIPE, text=True)
        stage = Path(result.stdout.rstrip("\n"))
        if stage.parent != output:
            raise ValueError("unexpected prepared-media location")
        companion = stage / "bootweave"
        if digest(companion / "stock-supervisor") != digest(args.supervisor):
            raise ValueError("signed supervisor differs from the reviewed native build")
        if digest(companion / "site80.tgz") != digest(args.site_archive):
            raise ValueError("signed site differs from the reviewed generic site archive")
        overlay = output / "ramdisk"
        overlay.mkdir(mode=0o700)
        entry = overlay / "bootweave"
        entry.mkdir(mode=0o700)
        write_installer(args.stock_script, entry / "install")
        shutil.copyfile(companion / "stock-supervisor", entry / "stock-supervisor")
        (entry / "stock-supervisor").chmod(0o500)
        sets = stage / "8.0/amd64"
        files = [sets / name for name in SETS] + [companion / "site80.tgz"]
        (entry / "media.pins").write_text("".join(digest(p) + "\n" for p in files))
        subprocess.run(["/usr/bin/signify", "-Veq", "-p", "/etc/signify/openbsd-80-base.pub",
                        "-x", sets / "SHA256.sig", "-m", entry / "stock.SHA256"], check=True)
        (overlay / "install").symlink_to("bootweave/stock-supervisor")
        stage.rename(output / "media")
    except BaseException:
        shutil.rmtree(output)
        raise
    return output


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for field in ("media", "key", "key_pin", "manifest_pin", "stock_script", "supervisor", "site_archive", "parent"):
        parser.add_argument(field, type=str if field.endswith("_pin") else Path)
    args = parser.parse_args()
    os.umask(0o077)
    print(prepare(args))
