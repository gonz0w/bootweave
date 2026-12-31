# SPDX-License-Identifier: BSD-3-Clause
"""Portable metadata/limit checks; no product build, VM or retained output."""
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

TOOLS = Path(__file__).resolve().parents[1]


class StoragePreflightTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        spec = importlib.util.spec_from_file_location('preflight', TOOLS / 'storage-preflight.py')
        cls.tool = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(cls.tool)

    def test_large_host_reserve(self):
        self.assertEqual(self.tool.reserve_bytes(2_000_000_000_000), 200_000_000_000)

    def test_small_guest_reserve(self):
        self.assertEqual(self.tool.reserve_bytes(40_000_000_000), 4_000_000_000)

    def test_independent_budgets(self):
        disk = SimpleNamespace(total=2_000_000_000_000, free=202_000_000_000)
        with tempfile.TemporaryDirectory() as td, patch.object(self.tool.shutil, 'disk_usage', return_value=disk):
            for development, evidence, expected in (
                (18_000_000_000, 6_500_000_000, 0),
                (18_000_000_001, 0, 1),
                (0, 6_500_000_001, 1),
            ):
                with self.subTest(development=development, evidence=evidence), patch.object(
                        self.tool, 'allocation', return_value=(development, evidence)):
                    self.assertEqual(self.tool.preflight(Path(td)), expected)
            disk.free -= 1
            self.assertEqual(self.tool.preflight(Path(td)), 1)

    def seal(self, cache, path):
        pin = [path.stat().st_ino, path.stat().st_size, hashlib.sha256(path.read_bytes()).hexdigest()]
        data = json.dumps({str(path.relative_to(cache)): pin}).encode()
        (cache / 'pr94-evidence.json').write_bytes(data)
        return patch.object(self.tool, 'EVIDENCE_SHA256', hashlib.sha256(data).hexdigest())

    def test_exact_evidence_only(self):
        with tempfile.TemporaryDirectory() as td:
            cache = Path(td) / '.tools'
            path = cache / 'history/run/disk.qcow2'
            path.parent.mkdir(parents=True)
            path.write_bytes(b'kept')
            other = path.with_name('extra.qcow2')
            other.write_bytes(b'kept')
            with self.seal(cache, path):
                total = self.tool.guard.allocated_bytes([cache])
                size = path.stat().st_blocks * 512
                self.assertGreater(size, 0)
                self.assertEqual(self.tool.allocation([cache, cache], cache), (total - size, size))
                self.assertEqual(path.read_bytes(), b'kept')
                path.unlink()
                self.assertEqual(self.tool.allocation([cache], cache),
                                 (self.tool.guard.allocated_bytes([cache]), 0))
                self.assertEqual(other.read_bytes(), b'kept')

    def test_invalid_evidence_stops_allocation(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            cache = root / '.tools'
            cache.mkdir(parents=True)
            path = cache / 'disk'
            source = root / 'source'
            source.write_bytes(b'kept')
            path.write_bytes(b'kept')
            with self.seal(cache, path):
                for data in (b'edit', b'truncated'):
                    path.write_bytes(data)
                    self.assertEqual(self.tool.preflight(root), 2)
                shutil.copyfile(source, cache / 'copy')
                (cache / 'copy').replace(path)
                self.assertEqual(self.tool.preflight(root), 2)
                path.unlink()
                path.symlink_to(source)
                self.assertEqual(self.tool.preflight(root), 2)
                path.unlink()
                os.link(source, path)
                self.assertEqual(self.tool.preflight(root), 2)
                self.assertEqual(source.read_bytes(), b'kept')

    def test_hard_link_to_pinned_inode_refuses(self):
        with tempfile.TemporaryDirectory() as td:
            cache = Path(td) / '.tools'
            cache.mkdir()
            path = cache / 'disk'
            path.write_bytes(b'kept')
            with self.seal(cache, path):
                os.link(path, cache / 'alias')
                self.assertEqual(self.tool.preflight(Path(td)), 2)

    def test_inventory_cannot_expand_its_own_scope(self):
        with tempfile.TemporaryDirectory() as td:
            cache = Path(td) / '.tools'
            cache.mkdir()
            manifest = cache / 'pr94-evidence.json'
            manifest.write_bytes(b'{}')
            self.assertEqual(self.tool.preflight(Path(td)), 2)
            manifest.rename(cache / 'other')
            manifest.symlink_to('other')
            self.assertEqual(self.tool.preflight(Path(td)), 2)

    def test_replacement_during_hash_refuses(self):
        with tempfile.TemporaryDirectory() as td:
            cache = Path(td) / '.tools'
            cache.mkdir()
            path = cache / 'disk'
            path.write_bytes(b'kept')
            digest = hashlib.file_digest

            def replace(stream, algorithm):
                result = digest(stream, algorithm)
                path.rename(cache / 'moved')
                path.write_bytes(b'kept')
                return result

            with self.seal(cache, path), patch.object(self.tool.hashlib, 'file_digest', replace):
                self.assertEqual(self.tool.preflight(Path(td)), 2)

    def test_peak_exceeds_cache_budget(self):
        with tempfile.TemporaryDirectory() as td:
            with patch.object(self.tool, 'allocation', return_value=(19_000_000_000, 0)), patch.object(self.tool.shutil, 'disk_usage', return_value=SimpleNamespace(total=2_000_000_000_000, free=900_000_000_000)):
                self.assertEqual(self.tool.preflight(Path(td)), 1)

    def test_preserves_existing_file(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            (root / '.tools').mkdir()
            marker = root / '.tools' / 'source'
            marker.write_text('keep')
            with patch.object(self.tool.shutil, 'disk_usage', return_value=SimpleNamespace(total=2_000_000_000_000, free=1)):
                self.assertEqual(self.tool.preflight(root), 1)
            self.assertEqual(marker.read_text(), 'keep')

    def test_sufficient_space(self):
        with tempfile.TemporaryDirectory() as td:
            with patch.object(self.tool.shutil, 'disk_usage', return_value=SimpleNamespace(total=40_000_000_000, free=10_000_000_000)):
                self.assertEqual(self.tool.preflight(Path(td)), 0)

    def test_clean_checkout_stays_clean(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            with patch.object(self.tool.shutil, 'disk_usage', return_value=SimpleNamespace(total=40_000_000_000, free=10_000_000_000)):
                self.assertEqual(self.tool.preflight(root), 0)
            self.assertEqual(list(root.iterdir()), [])

    def test_dangling_output_refuses(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            (root / 'bin').symlink_to(root / 'missing')
            self.assertEqual(self.tool.preflight(root), 2)

    def test_nested_cache_links_are_counted_once(self):
        with tempfile.TemporaryDirectory() as td:
            base = Path(td)
            root = base / 'work'
            cache = root / '.tools'
            cache.mkdir(parents=True)
            external = base / 'shared'
            external.mkdir()
            (external / 'allocated').write_bytes(b'x' * 8192)
            for name in ('bin', 'venv'):
                (cache / name).symlink_to(external, target_is_directory=True)
            expected = self.tool.guard.allocated_bytes([cache, external])
            with patch.object(self.tool.guard, 'check_capacity', return_value=[]) as capacity:
                self.assertEqual(self.tool.preflight(root), 0)
            self.assertEqual(capacity.call_args.args[0], expected)

    def test_bad_index_stops_before_content_walk(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            tools = root / 'tools'
            tools.mkdir()
            for filename in ('check-repo.py', 'storage_guard.py'):
                shutil.copyfile(TOOLS / filename, tools / filename)
            subprocess.run(['git', 'init', '-q'], cwd=root, check=True)
            (root / 'staged.img').touch()
            subprocess.run(['git', 'add', 'staged.img'], cwd=root, check=True)
            # Make any attempted content walk observable, regardless of file order.
            probe = ("from pathlib import Path\nfrom unittest.mock import patch\n"
                     "import runpy, sys\n"
                     "with patch.object(Path, 'rglob', side_effect=AssertionError('content walk')):\n"
                     "    runpy.run_path(sys.argv[1], run_name='__main__')\n")
            result = subprocess.run([sys.executable, '-B', '-c', probe, str(tools / 'check-repo.py')],
                                    cwd=root, capture_output=True, text=True)
            self.assertNotEqual(result.returncode, 0)
            self.assertIn('staged.img', result.stderr)
            self.assertNotIn('AssertionError: content walk', result.stderr)

    def test_direct_bootstrap_and_source_check_are_wired(self):
        self.assertIn('storage-preflight.py', (TOOLS / 'bootstrap-tools.py').read_text())
        self.assertIn('storage-preflight.py', (TOOLS / 'bootstrap-openbsd-tools.py').read_text())
        self.assertIn('storage_guard.py', (TOOLS / 'check-repo.py').read_text())

    def test_make_default_is_preserved(self):
        lines = (TOOLS.parent / 'Makefile').read_text().splitlines()
        targets = [line.split(':', 1)[0] for line in lines if ':' in line and not line.startswith(('.', '\t', '#', ' ')) and ':=' not in line]
        self.assertEqual(targets[0], 'build')
