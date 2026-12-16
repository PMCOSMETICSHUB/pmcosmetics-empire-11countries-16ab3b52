"""Assert the generated control panel matches the registry it claims to show.

A generated dashboard is only trustworthy if it is actually regenerated. This
compares the values embedded in public/ops/master-control.html against
config/empire-unified-registry.json, so a stale panel fails the build instead
of quietly telling the owner something untrue.

    python3 ops/check_control_panel_fresh.py
"""
from __future__ import annotations

import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PANEL = ROOT / "public/ops/master-control.html"
REGISTRY = ROOT / "config/empire-unified-registry.json"

DATA_RE = re.compile(r"const DATA = (\{.*?\});\s*\n", re.DOTALL)


def main() -> int:
    if not PANEL.exists():
        print("FAIL: public/ops/master-control.html is missing; run ops/build_control_panel.py")
        return 1

    match = DATA_RE.search(PANEL.read_text(encoding="utf-8"))
    if not match:
        print("FAIL: the control panel has no embedded DATA block")
        return 1

    try:
        embedded = json.loads(match.group(1))
    except json.JSONDecodeError as error:
        print(f"FAIL: embedded DATA is not valid JSON: {error}")
        return 1

    registry = json.loads(REGISTRY.read_text(encoding="utf-8"))
    live = registry.get("liveSurfaces") or {}
    channels = registry.get("channels") or []
    blockers = registry.get("openBlockers") or []
    catalog = (registry.get("catalog") or {}).get("commercial") or {}

    problems: list[str] = []

    if embedded.get("gate") != catalog.get("commercialGate"):
        problems.append(f"gate {embedded.get('gate')!r} != registry {catalog.get('commercialGate')!r}")
    if len(embedded.get("surfaces") or []) != len(live.get("surfaces") or []):
        problems.append(f"panel has {len(embedded.get('surfaces') or [])} surfaces, "
                        f"registry has {len(live.get('surfaces') or [])}")
    if len(embedded.get("channels") or []) != len(channels):
        problems.append(f"panel has {len(embedded.get('channels') or [])} channels, "
                        f"registry has {len(channels)}")
    if len(embedded.get("blockers") or []) != len(blockers):
        problems.append(f"panel has {len(embedded.get('blockers') or [])} blockers, "
                        f"registry has {len(blockers)}")

    panel_ids = {s.get("id") for s in embedded.get("surfaces") or []}
    registry_ids = {s.get("id") for s in live.get("surfaces") or []}
    if panel_ids != registry_ids:
        problems.append(f"surface ids differ: only in panel {sorted(panel_ids - registry_ids)}, "
                        f"only in registry {sorted(registry_ids - panel_ids)}")

    if embedded.get("generatedAt") != live.get("verifiedAt"):
        problems.append(f"panel verifiedAt {embedded.get('generatedAt')!r} "
                        f"!= registry {live.get('verifiedAt')!r}")

    if problems:
        print(f"FAIL: control panel is stale — {len(problems)} mismatch(es)")
        for problem in problems:
            print(f"  - {problem}")
        print("  fix: python3 ops/build_control_panel.py")
        return 1

    print(f"PASS: control panel matches the registry — {len(panel_ids)} surfaces, "
          f"{len(embedded.get('channels') or [])} channels, {len(blockers)} blockers, "
          f"gate {embedded.get('gate')}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
