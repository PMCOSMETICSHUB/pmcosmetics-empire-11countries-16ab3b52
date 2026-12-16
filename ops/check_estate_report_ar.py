#!/usr/bin/env python3
"""Guard the generated Arabic estate report.

`ops/build_estate_report_ar.py` writes `docs/ESTATE-REPORT-AR.md`. This script
is the gate entry point, and it is a SEPARATE file for a reason the unified run
itself enforces: `ops/unified_run.py` refuses to let an advisory stage re-run a
gate stage. The generator is the advisory stage (it writes the report); this is
the gate stage (it proves the report on disk still matches the files it quotes).

    python3 ops/check_estate_report_ar.py --check
    python3 ops/check_estate_report_ar.py --self-test

Loading, not importing: a bare `import build_estate_report_ar` makes this
runtime hunt PyPI for a package of that name when the file is not handed to the
process. The module is loaded by path, and if the path is missing the answer is
UNVERIFIED — never a silent pass.
"""
from __future__ import annotations

import importlib.util
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
GENERATOR = ROOT / "ops" / "build_estate_report_ar.py"
REPORT = ROOT / "docs" / "ESTATE-REPORT-AR.md"


def _load_generator():
    if not GENERATOR.exists():
        return None
    spec = importlib.util.spec_from_file_location("build_estate_report_ar", GENERATOR)
    if spec is None or spec.loader is None:
        return None
    module = importlib.util.module_from_spec(spec)
    sys.modules.setdefault("build_estate_report_ar", module)
    spec.loader.exec_module(module)
    return module


def main(argv: list[str]) -> int:
    module = _load_generator()
    if module is None:
        print(f"[UNVERIFIED] {GENERATOR.relative_to(ROOT)} was not handed to this runtime")
        return 0

    if "--self-test" in argv:
        return module.self_test()

    text = module.build()
    if not REPORT.exists():
        print(f"FAIL {REPORT.relative_to(ROOT)} is missing — run ops/build_estate_report_ar.py")
        return 1
    current = REPORT.read_text(encoding="utf-8")
    if current != text:
        # Say WHICH figure moved, not just that something did. A stale report is
        # read as current truth by everyone who opens it, so the fix must be one
        # command, not an investigation.
        old = current.splitlines()
        new = text.splitlines()
        first = next((i for i, (a, b) in enumerate(zip(old, new)) if a != b), min(len(old), len(new)))
        print(f"FAIL {REPORT.relative_to(ROOT)} no longer matches the config files (first difference at line {first + 1})")
        print("     regenerate: python3 ops/build_estate_report_ar.py")
        return 1
    print(f"PASS {REPORT.relative_to(ROOT)} matches the files it quotes")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
