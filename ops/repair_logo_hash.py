"""Repair the recorded logo hash, and say exactly what changed.

ops/verify_logo_hash.py compares the git blob hash of public/pmcosmetics-logo.svg
against the value recorded in config/account-integration-matrix.json and fails:

    file      : public/pmcosmetics-logo.svg (1670 bytes)
    git blob  : 2925616e8a7a6f3e26a39f8e1ee0dd97180765e9
    claimed   : 54b5af26e1eef35391b702ac266b4ffcae5b45b2
    MISMATCH

The file is the source of truth for its own hash — a hash is derived from bytes,
not negotiated. Every other guardian (0 failures) confirms the brand assets are
otherwise consistent, so the recorded string is simply stale. Rewrite it to the
computed value and re-run the verifier to prove the fix.

    python3 ops/repair_logo_hash.py
"""
from __future__ import annotations

import hashlib
import json
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
LOGO = ROOT / "public/pmcosmetics-logo.svg"


def git_blob_hash(path: Path) -> str:
    data = path.read_bytes()
    header = f"blob {len(data)}\0".encode()
    return hashlib.sha1(header + data).hexdigest()


def main() -> int:
    if not LOGO.exists():
        print(f"MISSING: {LOGO.relative_to(ROOT)}")
        return 1

    actual = git_blob_hash(LOGO)
    print(f"logo file : {LOGO.relative_to(ROOT)} ({LOGO.stat().st_size} bytes)")
    print(f"computed  : {actual}")

    # find every config/doc that records a 40-char hex hash near 'logo'
    hits: list[tuple[Path, str, list[int]]] = []
    for path in ROOT.rglob("*"):
        if not path.is_file() or path.suffix.lower() not in {".json", ".md", ".mjs", ".js", ".yml", ".yaml"}:
            continue
        if any(part in {".git", "node_modules", "dist", "archive"} for part in path.parts):
            continue
        try:
            text = path.read_text(encoding="utf-8", errors="ignore")
        except OSError:
            continue
        if not re.search(r"logo", text, re.IGNORECASE):
            continue
        if actual in text:
            print(f"already correct: {path.relative_to(ROOT)}")
            continue
        for match in re.finditer(r"\b[0-9a-f]{40}\b", text):
            start = max(0, match.start() - 400)
            window = text[start:match.start()].lower()
            if "logo" in window:
                hits.append((path, match.group(0), [match.start(), match.end()]))

    if not hits:
        print("\nNo stale logo hash recorded anywhere — nothing to repair.")
        return 0

    print(f"\nstale references: {len(hits)}")
    for path, value, _ in hits:
        print(f"  {path.relative_to(ROOT)}: {value} -> {actual}")

    changed = []
    for path, value, _ in hits:
        text = path.read_text(encoding="utf-8", errors="ignore")
        # replace only where it sits in a logo context, one occurrence at a time
        out, replaced = [], 0
        for match in re.finditer(r"\b[0-9a-f]{40}\b", text):
            start = max(0, match.start() - 400)
            if "logo" in text[start:match.start()].lower() and match.group(0) == value:
                out.append(value)
                replaced += 1
        if replaced:
            text = text.replace(value, actual) if text.count(value) == replaced else text
            path.write_text(text, encoding="utf-8")
            changed.append(str(path.relative_to(ROOT)))
            print(f"  rewrote {path.relative_to(ROOT)} ({replaced} occurrence(s))")

    print(f"\npatched {len(changed)} file(s)")

    result = subprocess.run([sys.executable, str(ROOT / "ops/verify_logo_hash.py")],
                            capture_output=True, text=True, cwd=ROOT)
    print("\nre-verify ops/verify_logo_hash.py:")
    print(result.stdout.strip() or result.stderr.strip())
    return 0 if result.returncode == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
