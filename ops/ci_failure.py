"""Count what the gate loses when the SKU step stops, from ci.yml itself.

A failing step ends the job: every step after it never runs. That is worth saying
on the PR only with the real count and the real names, so they come from the
workflow file rather than from the log's step list (which is rendered, not source).

    python3 ops/ci_failure.py --blocked
"""
from __future__ import annotations

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
WORKFLOW = ROOT / ".github" / "workflows" / "ci.yml"
STOP_AT = "Verify single-number and SKU identity contracts"


def main() -> int:
    text = WORKFLOW.read_text(encoding="utf-8")
    names = re.findall(r"^\s*-\s+name:\s*(.+?)\s*$", text, flags=re.MULTILINE)
    if STOP_AT not in names:
        print(f"[UNVERIFIED] step {STOP_AT!r} is not in ci.yml; names read: {len(names)}")
        return 1
    index = names.index(STOP_AT)
    before = names[:index]
    blocked = names[index + 1:]
    print(f"steps in ci.yml          : {len(names)}")
    print(f"ran before the stop      : {len(before)}")
    print(f"stopped at               : {STOP_AT}")
    print(f"never ran                : {len(blocked)}")
    print()
    for name in blocked:
        print(f"  - {name}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
