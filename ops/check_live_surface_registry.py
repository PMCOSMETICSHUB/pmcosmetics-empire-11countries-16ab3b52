"""Assert the unified registry tells the truth about live surfaces.

`ops/check_master_controller.py` proves the repository is internally
consistent. That is necessary and not sufficient: on 2026-11-20 two live
storefronts served non-master numbers while every repository check passed.
This guard keeps the registry from claiming health it has not verified.

    python3 ops/check_live_surface_registry.py
"""
from __future__ import annotations

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
REGISTRY = ROOT / "config/empire-unified-registry.json"
EVIDENCE = ROOT / "evidence/live-surface-audit-2026-11-20.json"

REQUIRED_FIELDS = {"id", "url", "status", "customerReachable", "identityCompliant"}
KNOWN_STATUSES = {"live", "locked_by_password", "not_live", "unreachable", "unknown"}


def main() -> int:
    problems: list[str] = []

    if not REGISTRY.exists():
        print("FAIL: config/empire-unified-registry.json is missing")
        return 1
    registry = json.loads(REGISTRY.read_text(encoding="utf-8"))

    block = registry.get("liveSurfaces")
    if not block:
        print("FAIL: registry has no liveSurfaces block; live state is unrecorded")
        return 1

    evidence_path = ROOT / block.get("auditEvidence", "")
    if not evidence_path.exists():
        problems.append(f"auditEvidence points at a missing file: {block.get('auditEvidence')}")

    surfaces = block.get("surfaces") or []
    if not surfaces:
        problems.append("liveSurfaces.surfaces is empty")

    ids = [surface.get("id") for surface in surfaces]
    if len(ids) != len(set(ids)):
        problems.append("liveSurfaces.surfaces has duplicate ids")

    for surface in surfaces:
        missing = REQUIRED_FIELDS - surface.keys()
        if missing:
            problems.append(f"{surface.get('id')}: missing {sorted(missing)}")
            continue
        if surface["status"] not in KNOWN_STATUSES:
            problems.append(f"{surface['id']}: unknown status {surface['status']!r}")
        # A surface cannot be customer-reachable and not live at the same time.
        if surface["customerReachable"] and surface["status"] != "live":
            problems.append(f"{surface['id']}: customerReachable but status is {surface['status']}")
        if surface["status"] == "live" and not surface["customerReachable"]:
            problems.append(f"{surface['id']}: status live but customerReachable is false")
        # identityCompliant must be an explicit verdict, never left null for a live surface.
        if surface["status"] == "live" and surface["identityCompliant"] is None:
            problems.append(f"{surface['id']}: live surface has no identity verdict")

    totals = block.get("totals") or {}
    live = [s for s in surfaces if s.get("status") == "live"]
    compliant = [s for s in live if s.get("identityCompliant") is True]
    if totals.get("audited") != len(surfaces):
        problems.append(f"totals.audited={totals.get('audited')} but {len(surfaces)} surfaces listed")
    if totals.get("liveAndReachable") != len(live):
        problems.append(f"totals.liveAndReachable={totals.get('liveAndReachable')} but {len(live)} live")
    if totals.get("liveAndCompliant") != len(compliant):
        problems.append(f"totals.liveAndCompliant={totals.get('liveAndCompliant')} but {len(compliant)} compliant")

    # The central honesty rule: if a live surface is not compliant, the
    # synchronization block must not report conformance it does not have.
    conformance = (registry.get("synchronization") or {}).get("liveSurfaceConformance") or {}
    non_conformant = [s for s in live if s.get("identityCompliant") is not True]
    if non_conformant and conformance.get("nonConformantSurfaces") in (None, 0):
        problems.append(
            f"{len(non_conformant)} live surface(s) are non-conformant but "
            f"liveSurfaceConformance.nonConformantSurfaces reports {conformance.get('nonConformantSurfaces')!r}"
        )
    if conformance.get("nonConformantSurfaces") != len(non_conformant):
        problems.append(
            f"liveSurfaceConformance.nonConformantSurfaces={conformance.get('nonConformantSurfaces')} "
            f"but {len(non_conformant)} surface(s) are non-conformant"
        )

    # Every non-conformant live surface must be listed as an open blocker.
    blocker_ids = {b.get("id") for b in registry.get("openBlockers") or []}
    for surface in non_conformant:
        if not any(str(b).startswith(surface["id"].split("_")[0]) for b in blocker_ids):
            problems.append(f"{surface['id']} is non-conformant but has no open blocker")

    if problems:
        print(f"FAIL: {len(problems)} registry honesty problem(s)")
        for problem in problems:
            print(f"  - {problem}")
        return 1

    print(f"PASS: registry matches verified live state — {len(surfaces)} surfaces, {len(live)} live, ")
    print(f"      {len(compliant)} compliant, {len(non_conformant)} non-conformant")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
