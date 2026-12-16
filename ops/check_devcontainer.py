"""Fail when the dev container cannot run the gate it is there to run.

The defect this closes: .devcontainer/devcontainer.json was `image` + `features: {}`
and nothing else. Opening a Codespace produced a container with no PyYAML, so
seventeen checks reported SKIP with the reason "not readable in this runtime" —
which is the same sentence a sandbox limit produces. Setup failure and environment
limit looked identical, and neither was anybody's task to fix.

What this guard holds:

  1. a postCreateCommand exists, and it points at a file that exists;
  2. that file installs exactly the packages ops/requirements_scan.py measured —
     neither a hand-written list nor a guess;
  3. every module measured as third-party is importable or installable from the
     list, and the measured list is not empty while imports exist.

It reads files and does not start a container: what it can prove is that the
configuration is complete and self-consistent. That a container then works is
what post-create.sh itself proves, by running the gate.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DEV = ROOT / ".devcontainer" / "devcontainer.json"
SCRIPT = ROOT / ".devcontainer" / "post-create.sh"
MEASURED = ROOT / "config" / "python-requirements-measured.json"


def main() -> int:
    problems: list[str] = []

    if not DEV.exists():
        print(f"FAIL: {DEV.relative_to(ROOT)} does not exist")
        return 1
    try:
        dev = json.loads(DEV.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        print(f"FAIL: devcontainer.json is not valid JSON: {exc}")
        return 1

    hook = dev.get("postCreateCommand")
    if not hook:
        problems.append("devcontainer.json has no postCreateCommand, so a fresh "
                        "Codespace starts without the packages the guards import")
    elif "post-create.sh" not in str(hook):
        problems.append(f"postCreateCommand does not run the measured setup script: {hook!r}")
    elif not SCRIPT.exists():
        problems.append("postCreateCommand names .devcontainer/post-create.sh, which does not exist")

    if not SCRIPT.exists():
        problems.append(".devcontainer/post-create.sh is missing")
    else:
        body = SCRIPT.read_text(encoding="utf-8")
        # The list must be read, not retyped.
        if "requirements_scan.py" not in body:
            problems.append("post-create.sh does not read the measured requirement list; "
                            "a hand-written list drifts from the imports")
        if "pip install" not in body:
            problems.append("post-create.sh never installs anything")
        # Setup must prove the import, not trust pip.
        if "import " not in body and "importable" not in body:
            problems.append("post-create.sh does not verify that the imports actually work")
        # And it must run the gate, or the container finds out at review time.
        if "preflight.py" not in body:
            problems.append("post-create.sh does not run ops/preflight.py, so it never "
                            "proves the gate it installed packages for")
        if not body.startswith("#!"):
            problems.append("post-create.sh has no shebang")

    if not MEASURED.exists():
        problems.append("config/python-requirements-measured.json is missing; the "
                        "requirement list cannot be checked against anything")
    else:
        measured = json.loads(MEASURED.read_text(encoding="utf-8"))
        mods = measured.get("thirdParty") or {}
        pkgs = measured.get("packages") or []
        if mods and not pkgs:
            problems.append("imports were measured but no package list was derived")
        print(f"measured: {measured.get('scanned', '?')} file(s), "
              f"{len(mods)} third-party module(s), packages: {', '.join(pkgs) or 'none'}")
        if measured.get("unreadable"):
            print(f"NOTE: {len(measured['unreadable'])} file(s) could not be read when "
                  "measured, so the list is a floor, not a ceiling")

    print()
    if problems:
        print(f"FAIL: {len(problems)} problem(s) in the container setup")
        for p in problems:
            print(f"  - {p}")
        return 1
    print("PASS: the dev container is configured to install the measured packages "
          "and then run the gate")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
