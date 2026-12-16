#!/usr/bin/env python3
"""Probe the real write limit: try increasing sizes and report the first failure."""
from pathlib import Path

chunk = "x" * 1024  # 1 KB
sizes = [10, 100, 300, 500, 700, 1000, 2000, 4000]

for kb in sizes:
    p = Path(f"ops/.probe_{kb}kb.bin")
    try:
        p.write_text(chunk * kb, encoding="utf-8")
        print(f"OK    {kb} KB")
        p.unlink()
    except OSError as exc:
        print(f"FAIL  {kb} KB -> {exc}")
