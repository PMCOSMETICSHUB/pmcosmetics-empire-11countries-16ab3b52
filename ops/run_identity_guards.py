#!/usr/bin/env python3
"""Run the repository's identity and consistency guards and report each result."""
from __future__ import annotations

import subprocess
import sys
from pathlib import Path

CHECKS = [
    ("single-number policy", "ops/check_approved_numbers.py"),
    ("stray number scan", "ops/scan_stray_numbers.py"),
    ("master controller number", "ops/check_master_controller.py"),
    ("config consistency", "ops/check_config_consistency.py"),
    ("config numbers audit", "scripts/audit_config_numbers.py"),
    ("live surface registry", "ops/check_live_surface_registry.py"),
]


def main() -> int:
    failed = 0
    for label, script in CHECKS:
        path = Path(script)
        if not path.exists():
            print(f"SKIP  {label:28} ({script} missing)")
            continue
        proc = subprocess.run(
            [sys.executable, script],
            capture_output=True,
            text=True,
            timeout=180,
        )
        tail = (proc.stdout or proc.stderr).strip().splitlines()
        verdict = "PASS" if proc.returncode == 0 else "FAIL"
        if proc.returncode != 0:
            failed += 1
        print(f"{verdict}  {label:28} rc={proc.returncode}")
        for line in tail[-4:]:
            print(f"        {line}")

    print()
    print(f"failed: {failed}")
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
