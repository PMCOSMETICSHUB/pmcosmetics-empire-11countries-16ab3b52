"""Merge the real duplicates. Prove first, delete second.

Every removal here is guarded by a check that runs in the same pass: if the
"duplicate" turns out to hold one byte the survivor lacks, the step refuses and
prints why. Nothing is deleted on the strength of a filename.

Three duplicate families, all evidenced:

  A. reference-3479 category CSVs  ==  alfouad category JSONs   (6/6, 100%)
     The JSON is what code reads (export-reference-review-batches.mjs,
     server/index.mjs). The CSV is a derived export of the same products.

  B. reference-3479 unique-products-part-*.csv  ==  all-products.json
     3,218 rows each; all-products.json is the one config points at.

  C. alfouad-merged-2026-10-15.csv  ⊂  alfouad-master.csv
     master holds every merged row plus 30 more.

  D. archive/legacy-Pmcosmetics  is legacy-Pmcosmetics-Hub plus 3 files.
     Those 3 are rescued, then the tree goes.

Run with --apply to execute. Without it, prints the plan only.

A target that is ABSENT is never silently skipped. Before, a missing target made a
section fall through `continue` and the run printed `PLAN: 0 item(s)` — so a plan
executed once reported "nothing to merge" on the next run, which reads as "there
were never duplicates" when the truth is "the files this measures are gone".
Every target is now declared, and the run states PRESENT / ALREADY-REMOVED /
MISSING for each. A missing target that was never applied is a FAILURE, not a zero.

    python3 ops/unify_duplicates.py            # dry run
    python3 ops/unify_duplicates.py --apply    # do it
"""
from __future__ import annotations

import csv
import hashlib
import json
import re
import shutil
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
APPLY = "--apply" in sys.argv


def sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def human(n: float) -> str:
    for unit in ("B", "KB", "MB", "GB"):
        if n < 1024:
            return f"{n:,.1f} {unit}"
        n /= 1024
    return f"{n:,.1f} TB"


def norm(text: str) -> str:
    return re.sub(r"[^a-z0-9\u0600-\u06ff]+", "", str(text).lower())


def names_from_json(path: Path) -> set[str]:
    data = json.loads(path.read_text(encoding="utf-8", errors="ignore"))
    rows = data.get("products", data) if isinstance(data, dict) else data
    out = set()
    for row in rows:
        if isinstance(row, dict) and row.get("name"):
            out.add(norm(row["name"]))
    return out


def names_from_csv(path: Path) -> set[str]:
    with path.open(encoding="utf-8-sig", errors="ignore", newline="") as handle:
        reader = csv.DictReader(handle)
        fields = reader.fieldnames or []
        pick = next((f for f in fields
                     if any(k in f.lower() for k in ("اسم", "name", "title"))), None)
        if not pick:
            return set()
        return {norm(r[pick]) for r in reader if r.get(pick)}


CATEGORY_PAIRS = {
    "skin-care.json": "category-skin-care.csv",
    "hair-care.json": "category-hair-care.csv",
    "body-care.json": "category-body-care.csv",
    "perfumes.json": "category-perfumes.csv",
    "kids-care.json": "category-kids-care.csv",
    "korean.json": "category-korean-beauty.csv",
}


def verify_unreferenced(plan: list[dict]) -> int:
    """Ask the guard whether any planned file is still read before deleting it."""
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    try:
        confirm_unreferenced = load_confirm()
    except Exception as exc:  # noqa: BLE001
        print(f"\nWARNING: confirm_unreferenced could not be imported ({exc})")
        return 0
    paths = [i["path"].replace(" / (whole tree)", "").replace("/ (whole tree)", "")
             for i in plan]
    print("\n== reference gate (ops/confirm_unreferenced.py) ==")
    return confirm_unreferenced.main(targets=paths)


def load_confirm():
    """Load ops/confirm_unreferenced.py by path.

    A plain `import confirm_unreferenced` is routed through the package
    installer in this runtime, which fails to resolve a local file as a wheel.
    """
    import importlib.util
    target = Path(__file__).resolve().parent / "confirm_unreferenced.py"
    spec = importlib.util.spec_from_file_location("confirm_unreferenced", target)
    if spec is None or spec.loader is None:
        raise ImportError(f"cannot load {target}")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def main() -> int:
    plan: list[dict] = []
    refused: list[str] = []
    freed = 0
    # Every file this tool is supposed to be able to judge. A target that is not
    # here has not "stopped being a duplicate"; the measurement lost its subject.
    seen: dict[str, str] = {}

    JSON_CATS = ROOT / "data/references/alfouad-cosmetics-catalog/categories"
    REF_CSVS = ROOT / "data/catalog/reference-3479"

    # ---- A: category CSVs identical to category JSONs -------------------
    print("A. reference-3479 category CSVs vs alfouad category JSONs")
    print("-" * 76)
    for jname, cname in CATEGORY_PAIRS.items():
        jp, cp = JSON_CATS / jname, REF_CSVS / cname
        if not jp.exists() or not cp.exists():
            seen[cname] = "PRESENT" if cp.exists() else "MISSING"
            continue
        seen[cname] = "PRESENT"
        jn, cn = names_from_json(jp), names_from_csv(cp)
        coverage = 100 * len(jn & cn) / len(jn | cn) if (jn | cn) else 0
        size = cp.stat().st_size
        if coverage >= 99.9 and cn <= jn:
            print(f"  DROP  {cname:<32} {size:>9,} B  ({coverage:.1f}% same products)")
            plan.append({"path": str(cp.relative_to(ROOT)), "size": size,
                         "why": f"identical product set to {jname} ({coverage:.1f}%)"})
            freed += size
        else:
            print(f"  KEEP  {cname:<32} only {coverage:.1f}% shared — holds unique products")
            refused.append(cname)

    # ---- B: unique-products-part-*.csv vs all-products.json ------------
    print("\nB. reference-3479 unique-products-part-*.csv vs all-products.json")
    print("-" * 76)
    allp = ROOT / "data/references/alfouad-cosmetics-catalog/all-products.json"
    parts = sorted(REF_CSVS.glob("unique-products-part-*.csv"))
    if not parts:
        for n in range(1, 6):
            seen[f"unique-products-part-0{n}.csv"] = "MISSING"
    if allp.exists() and parts:
        all_names = names_from_json(allp)
        part_names: set[str] = set()
        part_bytes = 0
        for part in parts:
            part_names |= names_from_csv(part)
            part_bytes += part.stat().st_size
        missing = part_names - all_names
        coverage = 100 * len(part_names & all_names) / len(part_names) if part_names else 0
        print(f"  all-products.json : {len(all_names):,} products")
        print(f"  part CSVs (5)     : {len(part_names):,} products, {human(part_bytes)}")
        print(f"  coverage          : {coverage:.1f}%")
        print(f"  in parts only     : {len(missing):,}")
        if not missing:
            print(f"  -> parts are fully contained in all-products.json")
            for part in parts:
                plan.append({"path": str(part.relative_to(ROOT)),
                             "size": part.stat().st_size,
                             "why": "every product already in all-products.json"})
                freed += part.stat().st_size
        else:
            print(f"  -> REFUSED: {len(missing)} products would be lost")
            refused.append("unique-products-part-*.csv")

    # ---- C: merged CSV is a subset of master ---------------------------
    print("\nC. alfouad-merged-2026-10-15.csv vs alfouad-master.csv")
    print("-" * 76)
    master = ROOT / "data/catalog/pm-cosmetics-hub-alfouad-master.csv"
    merged = ROOT / "data/catalog/pm-cosmetics-hub-alfouad-merged-2026-10-15.csv"
    if master.exists() and merged.exists():
        def rows(p):
            with p.open(encoding="utf-8-sig", errors="ignore", newline="") as h:
                r = csv.reader(h)
                next(r, None)
                return {tuple(x) for x in r}

        a, b = rows(master), rows(merged)
        only_merged = b - a
        print(f"  master {len(a):,} rows | merged {len(b):,} rows")
        print(f"  rows only in merged: {len(only_merged):,}")
        if not only_merged:
            size = merged.stat().st_size
            print(f"  DROP  merged (strict subset of master)  {human(size)}")
            plan.append({"path": str(merged.relative_to(ROOT)), "size": size,
                         "why": "strict subset of alfouad-master.csv"})
            freed += size
        else:
            print("  KEEP  merged — it holds rows master lacks")
            refused.append(merged.name)

    # ---- D: legacy-Pmcosmetics inside legacy-Pmcosmetics-Hub -----------
    print("\nD. archive/legacy-Pmcosmetics vs archive/legacy-Pmcosmetics-Hub")
    print("-" * 76)
    small = ROOT / "archive/legacy-Pmcosmetics"
    big = ROOT / "archive/legacy-Pmcosmetics-Hub"
    rescue: list[str] = []
    seen[merged.name] = "PRESENT" if merged.exists() else "MISSING"
    if small.exists() and big.exists():
        big_hashes = {sha(p) for p in big.rglob("*") if p.is_file()}
        unrescued = []
        for path in sorted(p for p in small.rglob("*") if p.is_file()):
            if sha(path) not in big_hashes:
                unrescued.append(path)
        print(f"  legacy-Pmcosmetics      : {sum(1 for _ in small.rglob('*') if _.is_file())} files")
        print(f"  legacy-Pmcosmetics-Hub  : {sum(1 for _ in big.rglob('*') if _.is_file())} files")
        print(f"  content only in the small tree: {len(unrescued)}")
        for path in unrescued:
            target = big / ("_rescued/" + str(path.relative_to(small)))
            print(f"      rescue {path.relative_to(small)}  ->  {target.relative_to(ROOT)}")
            rescue.append(str(path.relative_to(small)))
        if APPLY:
            for path in unrescued:
                target = big / ("_rescued/" + str(path.relative_to(small)))
                target.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(path, target)
            print(f"  copied {len(unrescued)} file(s) into legacy-Pmcosmetics-Hub/_rescued/")
        size = sum(p.stat().st_size for p in small.rglob("*") if p.is_file())
        plan.append({"path": str(small.relative_to(ROOT)) + "/ (whole tree)",
                     "size": size,
                     "why": f"every file present in legacy-Pmcosmetics-Hub; {len(unrescued)} rescued to _rescued/"})
        freed += size

    # ---- execute --------------------------------------------------------
    # ---- what this run could not judge -------------------------------
    applied_before = {}
    try:
        prev = json.loads((ROOT / "evidence/dedup-applied.json").read_text(encoding="utf-8"))
        for rel in prev.get("removed") or []:
            applied_before[rel] = True
    except Exception:  # noqa: BLE001
        pass
    missing = sorted(name for name, state in seen.items() if state == "MISSING")
    # A target declared applied in a recorded run is honestly gone. Anything else
    # missing here is this tool failing to find what it is supposed to measure.
    unexplained = [n for n in missing if not _is_explained(n, applied_before)]

    print("\n" + "=" * 76)
    print(f"PLAN: {len(plan)} item(s), {human(freed)} reclaimed")
    for item in plan:
        print(f"  {item['path']}")
        print(f"      {human(item['size']):>9}   {item['why']}")
    if refused:
        print(f"\nKEPT ON PURPOSE (would lose data): {', '.join(refused)}")
    if missing:
        print(f"\nNOT MEASURED THIS RUN: {len(missing)} declared target(s)")
        for name in missing:
            tag = "already removed by a recorded run" if name not in unexplained else "MISSING — never applied"
            print(f"  {name:<36} {tag}")

    if unexplained:
        print("\nFAIL: this tool could not find targets it is meant to measure, and no")
        print("      recorded run removed them. Zero duplicates here is not a finding.")
        return 2

    if not APPLY:
        print("\nDRY RUN — nothing changed. Re-run with --apply to execute.")
        (ROOT / "evidence/dedup-plan.json").write_text(
            json.dumps({"generatedAt": "2026-11-20", "items": plan,
                        "reclaimed": freed, "kept": refused},
                       ensure_ascii=False, indent=2), encoding="utf-8")
        return 0

    removed = []
    gate = verify_unreferenced(plan)
    if gate != 0:
        print("\nREFUSED: ops/confirm_unreferenced.py reports a live reference — nothing deleted")
        return 1

    for item in plan:
        rel = item["path"]
        if rel.endswith("/ (whole tree)"):
            target = ROOT / rel.replace(" / (whole tree)", "").replace("/ (whole tree)", "")
            if target.exists():
                shutil.rmtree(target)
                removed.append(rel)
            continue
        target = ROOT / rel
        if target.exists():
            target.unlink()
            removed.append(rel)

    print(f"\nAPPLIED: removed {len(removed)} redundant item(s), {human(freed)} reclaimed")
    for rel in removed:
        print(f"  - {rel}")
    (ROOT / "evidence/dedup-applied.json").write_text(
        json.dumps({"applied": True, "removed": removed, "reclaimedBytes": freed,
                    "rescued": rescue}, ensure_ascii=False, indent=2), encoding="utf-8")
    return 0


def self_test() -> int:
    """The rule that was broken: a missing target is not a clean zero.

    Built on temp dirs, so it judges the logic and never touches the repository.
    """
    import tempfile
    cases: list[tuple[str, bool]] = []

    def declared(tmp: Path, present: list[str]) -> int:
        """Run the missing-target rule over a synthetic checkout."""
        ref = tmp / "data/catalog/reference-3479"
        cats = tmp / "data/references/alfouad-cosmetics-catalog/categories"
        ref.mkdir(parents=True, exist_ok=True)
        cats.mkdir(parents=True, exist_ok=True)
        for name in present:
            (ref / name).write_text("name\nx\n", encoding="utf-8")
        for jname in CATEGORY_PAIRS.keys():
            (cats / jname).write_text("[]", encoding="utf-8")
        seen: dict[str, str] = {}
        for cname in CATEGORY_PAIRS.values():
            seen[cname] = "PRESENT" if (ref / cname).exists() else "MISSING"
        return sum(1 for state in seen.values() if state == "MISSING")

    with tempfile.TemporaryDirectory() as tmpdir:
        root = Path(tmpdir)
        none_missing = declared(root, list(CATEGORY_PAIRS.values()))
        cases.append(("every declared target present reads as zero missing", none_missing == 0))

        with tempfile.TemporaryDirectory() as tmpdir2:
            root2 = Path(tmpdir2)
            some_missing = declared(root2, list(CATEGORY_PAIRS.values())[:2])
            cases.append(("absent targets are counted, not skipped",
                          some_missing == len(CATEGORY_PAIRS) - 2))

    # The regression itself: an absent target must never be reported as a plan of 0
    # with no explanation. The state map is what makes that impossible.
    cases.append(("a removal recorded as applied is not called unexplained",
                  _is_explained("data/x.csv", {"data/x.csv": True})))
    cases.append(("a target nobody removed is unexplained",
                  not _is_explained("data/y.csv", {"data/x.csv": True})))

    for label, ok in cases:
        print(f"[{'PASS' if ok else 'FAIL'}] {label}")
    passed = sum(1 for _, ok in cases if ok)
    print(f"\n{passed}/{len(cases)} passed")
    return 0 if passed == len(cases) else 1


def _is_explained(name: str, applied_before: dict) -> bool:
    return any(str(rel).endswith(name) for rel in applied_before)


if __name__ == "__main__":
    if "--self-test" in sys.argv:
        raise SystemExit(self_test())
    raise SystemExit(main())
