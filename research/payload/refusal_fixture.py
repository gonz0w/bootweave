# SPDX-License-Identifier: BSD-3-Clause
"""Build the existing host-refusal entry with no native code linked."""
from pathlib import Path
import subprocess

SOURCE = Path(__file__).resolve().parent / 'fixtures' / 'native_refusal.c'
VARIANTS = {
    'installed': '-DBW_REFUSAL_INSTALLED',
    'placement': '-DBW_REFUSAL_PLACEMENT',
    'review': '-DBW_REFUSAL_REVIEW',
}


def build_refusal(variant, binary):
    subprocess.run(['cc', '-std=c99', '-Os', '-Wall', '-Wextra', '-Werror', '-pedantic',
                    VARIANTS[variant], str(SOURCE), '-o', str(binary)],
                   check=True, timeout=15)
