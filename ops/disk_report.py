#!/usr/bin/env python3
"""Report disk usage: total, free, and the largest directories/files in a tree."""
from __future__ import annotations

import os
import shutil
import sys
from pathlib import Path

root = Path(sys.argv[1]) if len(sys.argv) > 1 else Path(".")

usage = shutil.disk_usage(root)
print(f"disk total : {usage.total / 1e9:.2f} GB")
print(f"disk used  : {usage.used  / 1e9:.2f} GB")
print(f"disk free  : {usage.free  / 1e9:.3f} GB")
print(f"free %     : {100 * usage.free / usage.total:.2f}%")
print()

def dir_size(p: Path) -> int:
    total = 0
    for dirpath, _dirnames, filenames in os.walk(p, onerror=lambda e: None):
        for name in filenames:
            fp = Path(dirpath) / name
            try:
                st = fp.lstat()
            except OSError:
                continue
            if not fp.is_symlink():
                total += st.st_size
    return total

sizes = []
for child in root.iterdir():
    if child.is_symlink():
        continue
    try:
        if child.is_dir():
            sizes.append((dir_size(child), child.name + "/"))
        else:
            sizes.append((child.stat().st_size, child.name))
    except OSError:
        continue

sizes.sort(reverse=True)
print("largest entries in this project:")
for size, name in sizes[:15]:
    print(f"  {size / 1e6:10.2f} MB  {name}")
print(f"\nproject total: {sum(s for s, _ in sizes) / 1e6:.1f} MB")
