"""List every top-level import the ops/ and scripts/ guards need, and say which
are third-party.

Why this exists: .devcontainer/devcontainer.json had no postCreateCommand, so a
Codespace started with none of the packages the guards import and every check
failed for a reason that had nothing to do with the repository. Guessing the list
would repeat the same mistake in the other direction (installing packages nobody
imports), so it is measured.

The runtime here does not hand every file to the process, so the count is printed
and any file that could not be read is named: a short list must not look complete.
"""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SCAN_DIRS = ("ops", "scripts")
IMPORT = re.compile(r"^\s*(?:from\s+([A-Za-z_][\w.]*)\s+import|import\s+([A-Za-z_][\w.]*))", re.M)

# Names that exist in this repository or are stdlib; anything else must be installed.
LOCAL = {"repo_scan", "preflight", "confirm_unreferenced", "unified_run"}
STDLIB = set(sys.stdlib_module_names) if hasattr(sys, "stdlib_module_names") else set()

# Where a third-party import name differs from the package that provides it.
PACKAGE = {
    "yaml": "PyYAML",
    "PIL": "Pillow",
    "dotenv": "python-dotenv",
}


def main() -> int:
    seen: dict[str, set[str]] = {}
    unread: list[str] = []
    scanned = 0
    for folder in SCAN_DIRS:
        for path in sorted((ROOT / folder).rglob("*.py")):
            try:
                text = path.read_text(encoding="utf-8", errors="ignore")
            except OSError:
                unread.append(str(path.relative_to(ROOT)))
                continue
            scanned += 1
            for match in IMPORT.finditer(text):
                name = (match.group(1) or match.group(2)).split(".")[0]
                seen.setdefault(name, set()).add(str(path.relative_to(ROOT)))

    third_party = {n: sorted(f) for n, f in seen.items()
                   if n not in STDLIB and n not in LOCAL and not n.startswith("_")}
    packages = sorted({PACKAGE.get(n, n) for n in third_party})

    print(f"files scanned        : {scanned}")
    if unread:
        print(f"files not readable   : {len(unread)} (unproven, not absent)")
    print(f"top-level imports    : {len(seen)}")
    print(f"third-party modules  : {len(third_party)}")
    for name in sorted(third_party):
        print(f"  {name:<18} used by {len(third_party[name])} file(s)")
    print(f"\nrequire.txt line     : {' '.join(packages) if packages else '(none)'}")

    (ROOT / "config/python-requirements-measured.json").write_text(
        json.dumps({"scanned": scanned, "unreadable": unread,
                    "thirdParty": third_party, "packages": packages},
                   ensure_ascii=False, indent=2), encoding="utf-8")
    if unread:
        print("\nNOTE: some files were not readable here, so this list may be short.")
        print("      It is a floor, not a ceiling — and it says so.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
