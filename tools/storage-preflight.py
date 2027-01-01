#!/usr/bin/env python3
# SPDX-License-Identifier: BSD-3-Clause
"""Bound ordinary development output before allocation; never deletes existing data."""
from contextlib import contextmanager
import hashlib
import importlib.util
import json
import os
import stat
from pathlib import Path
import shutil
import sys

_spec = importlib.util.spec_from_file_location('storage_guard', Path(__file__).with_name('storage_guard.py'))
guard = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(guard)


# The private #94 inventory stays outside Git. Only these exact bytes can
# designate evidence. A checkout without the inventory gets no exemption.
EVIDENCE_SHA256 = 'a7a9e4974f76947a73948df7d2f746d1d7f868bb4db536173f579d5bfb15484e'
EVIDENCE_LIMIT = 6_500_000_000


def reserve_bytes(total):
    # Workstation floor without imposing a 200 GB requirement on a small guest.
    return min(200_000_000_000, total // 10)


def identity(info):
    return (info.st_dev, info.st_ino, info.st_mode, info.st_nlink, info.st_size,
            info.st_blocks, info.st_mtime_ns, info.st_ctime_ns)


@contextmanager
def checked_file(path, info):
    if not stat.S_ISREG(info.st_mode) or info.st_nlink != 1:
        raise ValueError('expected a regular evidence file with one link')
    fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    with os.fdopen(fd, 'rb') as stream:
        if identity(os.fstat(fd)) != identity(info):
            raise ValueError('evidence changed before verification')
        yield stream
        if identity(os.fstat(fd)) != identity(info) or identity(path.lstat()) != identity(info):
            raise ValueError('evidence changed during verification')


def evidence_pins(cache):
    inventory = cache / 'pr94-evidence.json'
    if cache.is_symlink():
        return {}
    try:
        info = inventory.lstat()
    except FileNotFoundError:
        return {}
    with checked_file(inventory, info) as stream:
        data = stream.read(4097)
    if len(data) > 4096 or hashlib.sha256(data).hexdigest() != EVIDENCE_SHA256:
        raise ValueError('unrecognized historical evidence inventory')
    records = json.loads(data)
    return {cache / name: pin for name, pin in records.items()}


def allocation(roots, cache):
    pins = evidence_pins(cache)
    measured = {}
    development = evidence = 0
    for path, info in guard.allocated_entries(roots):
        if path in pins:
            inode, size, digest = pins[path]
            if (info.st_ino, info.st_size) != (inode, size):
                raise ValueError('historical overlay identity mismatch')
            with checked_file(path, info) as stream:
                if hashlib.file_digest(stream, 'sha256').hexdigest() != digest:
                    raise ValueError('historical overlay digest mismatch')
            measured[path] = identity(info)
            evidence += info.st_blocks * 512
        else:
            development += info.st_blocks * 512
    for path in pins:
        try:
            current = identity(path.lstat())
        except FileNotFoundError:
            current = None
        if current != measured.get(path):
            raise ValueError('historical overlay changed during accounting')
    return development, evidence


def preflight(root):
    try:
        root = root.resolve(strict=True)
        roots = []
        filesystems = []
        cache = root / '.tools'
        outputs = [cache, root / 'bin']
        # Host bootstrap writes into these caches even if they are redirected.
        # Ordinary children are already measured by the recursive allocation walk.
        outputs.extend(path for path in (cache / 'bin', cache / 'venv') if path.is_symlink())
        for output in outputs:
            try:
                output.lstat()
            except FileNotFoundError:
                # Future output will be allocated on its parent filesystem.
                filesystems.append(root)
            else:
                target = output.resolve(strict=True)
                roots.append(target)
                filesystems.append(target)
        if len({path.stat().st_dev for path in filesystems}) != 1:
            raise ValueError('output roots on different filesystems require separate reviewed budgets')
        used, evidence = allocation(roots, cache)
        disk = shutil.disk_usage(filesystems[0])
        reserve = reserve_bytes(disk.total)
        problems = guard.check_capacity(used, disk.free, 2_000_000_000, 20_000_000_000, reserve)
        if evidence > EVIDENCE_LIMIT:
            problems.append(f'evidence budget exceeded: {evidence} allocated > {EVIDENCE_LIMIT} bytes')
        print(f'output_allocated_bytes={used} free_bytes={disk.free} peak_bytes=2000000000 '
              f'budget_bytes=20000000000 reserve_bytes={reserve} '
              f'evidence_allocated_bytes={evidence} evidence_budget_bytes={EVIDENCE_LIMIT} '
              f'total_allocated_bytes={used + evidence}')
        for problem in problems:
            print(problem, file=sys.stderr)
        return 1 if problems else 0
    except (OSError, ValueError) as error:
        print(f'storage preflight unavailable: {error}', file=sys.stderr)
        return 2


if __name__ == '__main__':
    raise SystemExit(preflight(Path(__file__).resolve().parents[1]))
