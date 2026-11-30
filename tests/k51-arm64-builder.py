#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""The offline builder must refuse to overwrite source or another build."""
from pathlib import Path
import subprocess
import tempfile
import unittest

BUILDER = Path(__file__).resolve().parents[1] / 'tools/k51/build-arm64-candidate'


class OutputIsolation(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary.cleanup)
        self.root = Path(self.temporary.name)
        self.source = self.root / 'source'
        self.source.mkdir()
        self.baseline = self.root / 'baseline.config'
        self.baseline.write_text('CONFIG_ARM=y\n'
                                 'CONFIG_ARCH_MTK_PROJECT="muse6762_dh30x_r"\n')
        self.sentinel = self.source / 'keep'
        self.sentinel.write_text('existing source\n')

    def reject(self, output, message):
        result = subprocess.run([
            str(BUILDER), '--kernel-dir', str(self.source),
            '--kernel-out', str(output), '--baseline', str(self.baseline),
            '--clang-dir', str(self.root / 'missing-clang'),
            '--binutils-dir', str(self.root / 'missing-cross'),
            '--arm-binutils-dir', str(self.root / 'missing-arm'),
            '--configure-only',
        ], text=True, capture_output=True, timeout=10)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn(message, result.stderr)
        self.assertEqual(self.sentinel.read_text(), 'existing source\n')
        self.assertEqual(self.baseline.read_text(), 'CONFIG_ARM=y\n'
                         'CONFIG_ARCH_MTK_PROJECT="muse6762_dh30x_r"\n')

    def test_source_directory(self):
        self.reject(self.source, 'separate from the source')

    def test_source_child(self):
        self.reject(self.source / 'out', 'separate from the source')
        self.assertFalse((self.source / 'out').exists())

    def test_source_ancestor(self):
        self.reject(self.root, 'separate from the source')

    def test_unrelated_output(self):
        output = self.root / 'other-build'
        output.mkdir()
        (output / '.config').write_text('existing configuration\n')
        self.reject(output, 'without our marker')
        self.assertEqual((output / '.config').read_text(), 'existing configuration\n')

    def test_symlink_to_source(self):
        link = self.root / 'output-link'
        link.symlink_to(self.source, target_is_directory=True)
        self.reject(link, 'separate from the source')


if __name__ == '__main__':
    unittest.main()
