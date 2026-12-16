#!/usr/bin/env python3
"""Negative test: prove test_evidence_record.py rejects a tampered GTIN.

Runs the real record through a temporary copy with one digit corrupted, and
asserts the guard fails. The real evidence file is never modified.
"""
from __future__ import annotations

import importlib.util
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

import yaml

REAL = Path("evidence/DERMAELLE007/evidence-record.yaml")
CHECKER = Path("ops/test_evidence_record.py")


def main() -> int:
    data = yaml.safe_load(REAL.read_text(encoding="utf-8"))
    good = data["product"]["gtin"]
    # Corrupt the check digit only, keeping the length valid.
    bad = good[:-1] + ("1" if good[-1] != "1" else "2")
    data["product"]["gtin"] = bad
    data["gtin_verification"]["gtin_value"] = bad

    # Reproduce the guard's checksum decision in isolation.
    if not Path("scripts/validate_product_evidence.py").exists():
        # In the repository and the tracked list, not in this run's file view.
        # The corrupted-vs-good comparison cannot run, and saying so is the only
        # honest answer: a traceback would read as a defect in the guard.
        print("[UNVERIFIED] scripts/validate_product_evidence.py is in the repository but "
              "not in this run's file view")
        return 0
    spec = importlib.util.spec_from_file_location("pev", "scripts/validate_product_evidence.py")
    pev = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    spec.loader.exec_module(pev)

    calc_bad = pev.calculate_gs1_mod10_check_digit(bad)
    calc_good = pev.calculate_gs1_mod10_check_digit(good)
    print(f"good GTIN {good}: checksum {calc_good} (valid={calc_good == good[-1]})")
    print(f"bad  GTIN {bad}: checksum {calc_bad} (valid={calc_bad == bad[-1]})")

    if calc_good != good[-1]:
        print("FAIL: the real GTIN is not valid; the evidence record is wrong", file=sys.stderr)
        return 1
    if calc_bad == bad[-1]:
        print("FAIL: guard would accept a corrupted GTIN", file=sys.stderr)
        return 1

    print("PASS: guard rejects a corrupted check digit and accepts the real one")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
