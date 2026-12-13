# SPDX-License-Identifier: BSD-3-Clause
"""Build site80.tgz for the archive indexer from already authenticated inputs."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import stat
import sys
import tempfile

HERE = Path(__file__).resolve().parent
if __name__ == "__main__":
    # The documented -I invocation excludes the caller's working directory.
    sys.path.insert(0, str(HERE.parents[1]))

from tools.stock_site import site_set


def assemble(consumer, openbsd, key, setup_sha256):
    """Each artifact is (filename, immutable bytes, independently supplied pin)."""
    packages, expected, authority = {}, {}, {}
    for domain, entries in (("consumer", consumer), ("openbsd", openbsd)):
        for name, data, pin in entries:
            if name in packages:
                raise ValueError("duplicate package name")
            packages[name], expected[name], authority[name] = data, pin, domain

    config = json.loads((HERE / "archive-indexer.json").read_bytes())
    config["setup"]["sha256"] = setup_sha256
    return site_set(packages, expected, authority, **config, consumer_key=key)


def read_artifact(pair, *, public_key=False):
    path, pin = Path(pair[0]), pair[1]
    if not stat.S_ISREG(path.lstat().st_mode):
        raise ValueError("expected regular input")
    flags = os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK
    with os.fdopen(os.open(path, flags), "rb") as stream:
        if not stat.S_ISREG(os.fstat(stream.fileno()).st_mode):
            raise ValueError("expected regular input")
        # The site contract accepts at most 1024 public-key bytes.
        data = stream.read(1025) if public_key else stream.read()
    return path.name, data, pin


def publish(directory, data):
    """Publish without replacing a concurrent writer's file or following a link."""
    info = directory.lstat()
    if not stat.S_ISDIR(info.st_mode) or info.st_uid != os.geteuid() or info.st_mode & 0o077:
        raise ValueError("expected private output directory")
    with tempfile.NamedTemporaryFile(dir=directory, prefix=".site-", delete_on_close=False) as stage:
        stage.write(data)
        stage.flush()
        os.fsync(stage.fileno())
        stage.close()
        os.link(stage.name, directory / "site80.tgz")


def main():
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False, exit_on_error=False)
    for option in ("consumer", "openbsd", "key"):
        parser.add_argument("--" + option, metavar=("FILE", "SHA256"), nargs=2,
                            action="append", required=option != "openbsd", default=[])
    parser.add_argument("--setup-sha256", action="append", required=True)
    parser.add_argument("directory", type=Path, help="existing private output directory")
    try:
        args = parser.parse_args()
        if len(args.key) != 1 or len(args.setup_sha256) != 1:
            raise ValueError("expected one public key and one setup digest")
        blob, report = assemble(
            map(read_artifact, args.consumer), map(read_artifact, args.openbsd),
            read_artifact(args.key[0], public_key=True), args.setup_sha256[0])
    except (argparse.ArgumentError, OSError, ValueError):
        sys.exit("Site refused. Check arguments, input files, dependency closure and trusted digests.")
    try:
        publish(args.directory, blob)
    except FileExistsError:
        sys.exit("Site refused. Keep the existing site80.tgz and choose a fresh output directory.")
    except (OSError, ValueError):
        sys.exit("Publication failed. Inspect the private output directory before retrying.")
    print(f"site80.tgz  {len(report['packages'])} packages  {len(blob)} bytes  SHA256 {hashlib.sha256(blob).hexdigest()}")


if __name__ == "__main__":
    main()
