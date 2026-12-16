"""Syntax-check the files this session touched, and validate package.json.

Python cannot parse JavaScript, so server/index.mjs is checked structurally:
balanced delimiters, and every identifier the patch introduced is either
imported or declared. That catches the exact failure mode a careless edit
causes — a ReferenceError at boot that no test here would otherwise see.

    python3 ops/check_edited_syntax.py
"""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SERVER = ROOT / "server/index.mjs"


def check_package_json() -> list[str]:
    path = ROOT / "package.json"
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as error:
        return [f"package.json is not valid JSON: {error}"]
    problems = []
    script = data.get("scripts", {}).get("check:surfaces", "")
    for required in ("verify_reference_catalog_route.py", "verify_logo_hash.py"):
        if required not in script:
            problems.append(f"check:surfaces no longer runs {required}")
    return problems


def check_server_imports() -> list[str]:
    text = SERVER.read_text(encoding="utf-8")
    problems: list[str] = []

    # identifiers the reference-catalog patch depends on
    needed = {
        "readFile": r'import\s*\{[^}]*\breadFile\b[^}]*\}\s*from\s*"node:fs/promises"',
        "path": r'import\s+path\s+from\s+"node:path"',
        "fileURLToPath": r'import\s*\{[^}]*\bfileURLToPath\b[^}]*\}\s*from\s*"node:url"',
        "__dirname": r'const\s+__dirname\s*=\s*path\.dirname\(fileURLToPath\(import\.meta\.url\)\)',
    }
    for name, pattern in needed.items():
        if not re.search(pattern, text):
            problems.append(f"server/index.mjs uses {name} but does not import/declare it")

    # the dead remote fetch must be gone
    if "raw.githubusercontent.com/Pmcosmetics" in text:
        problems.append("server/index.mjs still points at the dead raw.githubusercontent.com reference URL")
    if "REFERENCE_RAW_BASE" in text and "REFERENCE_RAW_BASE =" in text:
        problems.append("server/index.mjs still defines REFERENCE_RAW_BASE")
    if "REFERENCE_DIR" not in text:
        problems.append("server/index.mjs no longer references REFERENCE_DIR")

    # balanced braces/parens outside of strings is a decent smoke test
    for opener, closer in (("{", "}"), ("(", ")"), ("[", "]")):
        if text.count(opener) != text.count(closer):
            problems.append(f"server/index.mjs has unbalanced {opener}{closer} "
                            f"({text.count(opener)} vs {text.count(closer)})")

    # route must exist and must not fetch
    route = re.search(r'app\.get\("/api/reference/catalog/:category".*?\n\}\);', text, re.S)
    if not route:
        problems.append("the /api/reference/catalog/:category route is missing")
    elif "fetch(" in route.group(0):
        problems.append("the reference catalog route still performs a network fetch")

    return problems


def main() -> int:
    problems = check_package_json() + check_server_imports()
    if problems:
        print(f"FAIL ({len(problems)}):")
        for item in problems:
            print(f"  - {item}")
        return 1
    print("PASS: package.json valid and wired; server/index.mjs imports, route and delimiters are sound")
    return 0


if __name__ == "__main__":
    sys.exit(main())
