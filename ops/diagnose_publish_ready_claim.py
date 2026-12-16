#!/usr/bin/env python3
"""Diagnostic (not a gate): would the Publish-Ready label survive the real rules?

validate_product_evidence.py only enforces BR006-BR009 when a record is
publishable, and the global gate is CLOSED, so those rules never run today.
This applies them directly to DERMAELLE007 and reports the outcome.

Exit code is informational, so this does NOT fail CI:
  0 = label survives the rules
  0 = label does not survive (printed as a finding)

It is deliberately not wired into `verify`. It documents a known evidence gap
rather than enforcing a new one, and a permanently red gate trains people to
ignore red.
"""
from __future__ import annotations

import importlib.util
import io
from contextlib import redirect_stderr
from pathlib import Path

import yaml

RECORD = Path("evidence/DERMAELLE007/evidence-record.yaml")

RULES = [
    ("BR001 GTIN evidence", "require_gtin_evidence"),
    ("BR006/7/8/9 publish evidence", "require_publish_evidence"),
]


def load_validator():
    spec = importlib.util.spec_from_file_location("pev", "scripts/validate_product_evidence.py")
    module = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    spec.loader.exec_module(module)
    return module


def run_rule(fn, record):
    buf = io.StringIO()
    try:
        with redirect_stderr(buf):
            fn(record, str(RECORD))
        return True, ""
    except SystemExit:
        msg = buf.getvalue().strip()
        msg = msg.split("FAIL: ")[-1] if "FAIL: " in msg else msg
        return False, msg.strip()


def main() -> int:
    pev = load_validator()
    record = yaml.safe_load(RECORD.read_text(encoding="utf-8"))

    print("Applying the publish-only rules that the CLOSED gate short-circuits:\n")
    blockers = []
    for label, attr in RULES:
        fn = getattr(pev, attr, None)
        if fn is None:
            print(f"  {label:<32} -> rule not found in validator")
            continue
        passed, msg = run_rule(fn, record)
        if passed:
            print(f"  {label:<32} -> satisfied")
        else:
            print(f"  {label:<32} -> BLOCKS: {msg[:150]}")
            blockers.append(label)

    print()
    if blockers:
        print(f"FINDING: the 'Publish-Ready' label on DERMAELLE007 is not supported by evidence.")
        print(f"         First blocking rule: {blockers[0]}")
        print("         Nothing catches this today because gate=CLOSED short-circuits the rules.")
        return 0

    print("RESULT: DERMAELLE007 satisfies all publish-evidence rules")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
