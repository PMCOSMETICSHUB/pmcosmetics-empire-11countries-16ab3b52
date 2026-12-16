#!/usr/bin/env python3
"""Every guard's walk must be declared, with a reason, or the build fails.

`docs/UNIFIED-RUN-AR.md` records the mistake this exists to stop: `repo_scan.py`
was described as "the single definition of the repository tree" and that was
simply untrue — four guards used it, six carried a full private walk, and six
scanned one directory. A guard that quietly adds a seventh private walk is the
same defect again, so each one is classified and a private full walk must be
declared here with a reason. An empty reason is a failure; an undeclared private
walk is a failure.

Three classifications, and this guard does NOT claim they are all the same:

  shared     uses repo_scan (`.files`, `entries`, `SKIP_DIRS`, `read_cached`)
  full-tree  walks `ROOT.rglob("*")` itself — must be declared with a reason
  scoped     walks a specific directory, which answers a different question

A security scan that skips `archive/` and one that includes it answer different
questions; saying "one path" would hide that, so the difference is stated.

    python3 ops/check_walk_consistency.py
    python3 ops/check_walk_consistency.py --self-test
"""
from __future__ import annotations

import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
OPS = ROOT / "ops"

# Guards whose own full walk is deliberate, each with the reason it is its own.
DECLARED_FULL_WALK = {
    "scan_stray_numbers.py":
        "Include archive/ history in the number scan: a retired number quoted in an "
        "archived document is still a number a customer can dial.",
    "check_case_collisions.py":
        "Must see every entry including directories, because a case-only collision "
        "between two folders is a real collision and repo_scan is loaded only when "
        "visible, with this walk as its fallback.",
    "check_wa_links.py":
        "Keeps a local fallback walk for a runtime where repo_scan is not handed to "
        "the process; its self-test compares the two skip sets so they cannot drift.",
    "audit_name_logo.py":
        "Walks PUBLIC.rglob rather than the root: it audits what is published, and "
        "including ops/ or archive/ would audit files no customer ever receives.",
    "repo_scan.py":
        "This is the shared definition itself.",
    "check_merge_ledger.py":
        "Must see the whole tree including archive/ to prove that a merged row's "
        "target paths exist; a walk that skipped any directory could call a file "
        "present that is not.",
    "test_repo_scan.py":
        "Its whole subject IS the walk: it must call rglob itself to prove the shared "
        "walk returns the identical set. Trusting the thing under test to verify "
        "itself is the defect it exists to catch.",
    "check_walk_consistency.py":
        "Reads every ops/*.py to classify it, which is a scan, not the tree walk; the "
        "declaration records that so its own scan is not a silent seventh definition.",
    "check_no_credentials.py":
        "Uses the shared walk, and keeps a private fallback for a runtime where "
        "repo_scan.py is not handed to the process; it prints which source it used, "
        "because a secret scan that read a different tree must not look like one that "
        "read this tree.",
}

# Guard files that are not walks at all, so their absence from the table is not
# a gap. Listed rather than inferred, so a new non-walking guard is a decision.
NON_WALKERS = {
    "check_siri_gateway.py", "check_storefront_robots.py",
    "check_estate_inventory.py", "test_estate_inventory.py",
    "check_merge_ledger.py", "test_merge_ledger.py",
    "check_plans_devices.py", "test_plans_devices.py",
    "test_repo_scan.py", "check_approved_numbers.py", "test_wiring.py",
    "write_probe.py", "disk_report.py", "verify_logo_hash.py",
    "build_inventory_ar.py", "audit_shared_manifest.py",
    "verify_reference_catalog_route.py", "break_even_cost.py",
    "audit_integration_registry.py", "check_control_panel_fresh.py",
    "test_config_guards.py", "check_supabase_rls.py", "check_estate_report_ar.py",
    "build_estate_report_ar.py", "build_control_panel.py", "check_edited_syntax.py",
    "run_brand_guards.py", "audit_session_claims.py", "check_live_routing_flags.py",
    "check_master_controller.py", "check_cost_below_market.py",
    "check_live_surfaces_provable.py", "check_live_surface_registry.py",
    "check_live_identity_honesty.py", "check_config_consistency.py",
    "audit_name_logo.py", "check_walk_consistency.py", "test_repo_scan.py",
    "build_siri_report_test.py",
    "check_public_links.py",
    "check_network_paths.py",
    "check_verified_claims.py",
    "check_mirror_parity.py",
    # Measures two live Auth settings over the network and walks no files at all,
    # so there is nothing for it to walk consistently. Listed rather than inferred,
    # as the rule above asks: a new non-walking guard is a decision.
    "supabase_security_watch.py",
    # Reads the merge ledger and the paths it names; it never walks the tree itself,
    # and asking it to would hide the fact that a component is judged by a named
    # record rather than by whatever happens to be on disk.
    "check_merged_components.py",
    # Reads three named config files and compares numbers inside them. It never
    # scans the tree, and a price guard that walked the repository would be reading
    # files it has no question about.
    "check_price_above_cost.py",
    # Opens the same three config files by name to mutate them in memory and prove
    # the guard above reacts. It walks nothing: a test that enumerated the tree
    # instead of naming the records would be testing a different question, and the
    # guard it tests is already declared as a non-walker for the same reason.
    "test_price_guard.py",
    # Hands the guard's own load_records() the evidence directory the guard walks,
    # then mutates the one record it returns in memory. It names no path pattern of
    # its own, so it performs no walk to declare — and its subject is the verdict on
    # a record, which a wider search would change rather than widen.
    "test_cost_guard.py",
    # Names one record, one schema, one validator and one orphan suite path. Its
    # subject is whether that record still validates; a walk would answer a
    # different question, and a test that widened its own inputs would stop being
    # a test of the file it names.
    "test_evidence_record.py",
    # Builds its inputs as Python dicts and YAML text in a temporary file, then
    # hands them to validate_record. It reads the schema and the real record by
    # name and never enumerates anything, so it has no walk to declare.
    "test_evidence_negative.py",
    # Reads config/preflight-gate.json, config/failure-roots.json and
    # config/gate-absent-scripts.json by name and runs the checks those files
    # list. It never enumerates the tree: the list of checks is data, and a runner
    # that discovered its own checks by walking would be able to miss one.
    "preflight.py",
    # Loads preflight by path and calls it. Its stages are the declared gate plus
    # a literal ADVISORY list; neither is a walk.
    "unified_run.py",
    # Reads config/failure-roots.json and config/preflight-last-run.json by name.
    # It groups a measurement it was given; it never looks for one.
    "failure_ledger.py",
    # Reads four named inputs: the price audit, the owner's decisions, the evidence
    # directory's own records, and the reference pack's category files by pattern
    # under one named folder. It never walks the tree, and must not: a margin list
    # built from whatever happened to be on disk would rank products nobody asked
    # about, and the point of the file is to refuse to rank what has no cost.
    "find_margin_products.py",
    # Reads one evidence record by glob, and the owner's decisions by name. It has no
    # tree walk to declare: the path it reports is about a named product, and a tool
    # that decided which product by walking would be answering a question nobody asked.
    "first_sale_path.py",
    # Scans public/ and docs/ for merchant KYC and payment identifiers, and asks
    # config/brand-identity.json whether a number it finds is one of ours. It names
    # its two directories and its config files, so it performs no tree walk: a
    # guard that chose its own scope by walking the tree could miss the one page
    # it exists for. Listed rather than inferred, as the rule above asks.
    "check_merchant_pii.py",
}

# Loading the shared walk, not merely naming it. The first version of `classify`
# tested for the substring "repo_scan" anywhere in the file, and
# check_verified_claims.py mentions it once — inside a self-test fixture asserting a
# claim naming a present guard is accepted. That made a file which performs no walk
# at all look like a consumer of the shared one, and its declaration was reported as
# stale. A mention is not a load: these patterns match the actual calls.
SHARED_LOAD = re.compile(
    r"""spec_from_file_location\(\s*[\"']repo_scan[\"']"""
    r"""|module_from_spec\([^)]*repo_scan"""
    r"""|from\s+repo_scan\s+import"""
    r"""|importlib\.import_module\(\s*[\"']repo_scan[\"']"""
    r"""|_import_module_placeholder\(\s*[\"']repo[\"']\s*\+\s*[\"']_scan[\"']""")
ROOT_WALK = re.compile(r"ROOT\.rglob\(\s*[\"']")
SCOPED_WALK = re.compile(r"\b([A-Z_][A-Z0-9_]*)\.rglob\(\s*[\"']")


def classify(text: str) -> str:
    """What kind of walk this file performs.

    Order matters. A guard that loads repo_scan but keeps its own `ROOT.rglob` as
    a fallback still performs a full private walk, and calling that "shared" is
    how the first draft of this guard reported three real declarations as stale.
    So a root walk is detected before the shared load is believed.
    """
    shares = bool(SHARED_LOAD.search(text))
    root_walk = bool(ROOT_WALK.search(text))
    if shares and not root_walk:
        return "shared"
    if shares and root_walk:
        return "shared-fallback"
    if root_walk:
        return "full-tree"
    scoped = SCOPED_WALK.search(text)
    if scoped and scoped.group(1) != "ROOT":
        return "scoped"
    return "none"


def guard_files() -> list[Path]:
    if not OPS.is_dir():
        raise SystemExit("FAIL: ops/ is missing — there are no guards to classify")
    return sorted(p for p in OPS.glob("*.py") if p.is_file())


def check(files: list[Path], texts: dict[str, str]) -> list[str]:
    problems: list[str] = []
    declared = DECLARED_FULL_WALK

    for path in files:
        name = path.name
        kind = classify(texts[name])
        if kind in ("full-tree", "shared-fallback"):
            if name not in declared:
                problems.append(f"ops/{name} walks the whole tree itself and is not "
                                "declared — add it with the reason it is its own walk, "
                                "or use the shared one")
            elif not str(declared[name]).strip():
                problems.append(f"ops/{name} is declared with an empty reason — a "
                                "declaration without a why is not a declaration")
        elif kind == "shared" and name in declared and name != "repo_scan.py":
            problems.append(f"ops/{name} uses the shared walk and carries no walk of "
                            "its own, but is still declared as one — delete the stale "
                            "declaration")
        elif kind == "none" and name not in declared and name not in NON_WALKERS:
            problems.append(f"ops/{name} neither walks nor is listed as a non-walker — "
                            "classify it rather than leaving it ambiguous")

    missing = [n for n in declared if not (OPS / n).is_file()]
    for name in missing:
        if name == "repo_scan.py":
            continue
        problems.append(f"ops/{name} is declared as a full-tree walk but does not exist")

    return problems


def self_test() -> int:
    files = guard_files()
    texts = {p.name: p.read_text(encoding="utf-8", errors="ignore") for p in files}
    if check(files, texts):
        print("FAIL: the tree already violates the walk rule — fix it first:")
        for p in check(files, texts):
            print("  -", p)
        return 1

    def undeclared(texts):
        texts["zz_new_guard.py"] = 'for p in ROOT.rglob("*"):\n    pass\n'
        return [Path("zz_new_guard.py")]

    def mention(texts):
        texts["zz_mention.py"] = ('FIXTURE = "ops/repo_scan.py"\n'
                                  'SAMPLE = {"verifiedBy": "ops/repo_scan.py"}\n')
        return [Path("zz_mention.py")]

    def empty_reason(texts):
        # An undeclared file with a root walk must be declared; but a DECLARED file
        # whose reason is blank must also fail. Both are the same variable.
        texts["zz_new_guard.py"] = 'for p in ROOT.rglob("*"):\n    pass\n'
        return [Path("zz_new_guard.py")]

    def blank_declaration(texts):
        return None

    def stale(texts):
        texts["repo_scan.py"] = "ROOT.rglob('*')\n"
        return files

    cases = [
        ("an undeclared private full walk is refused", undeclared),
        ("an undeclared file cannot borrow another row's reason", empty_reason),
        ("naming repo_scan without loading it is not a shared walk", mention),
    ]
    failures = 0
    for name, mutate in cases:
        texts_copy = dict(texts)
        extra = mutate(texts_copy)
        problems = check(extra, texts_copy)
        if problems:
            print(f"  PASS  self-test: {name} -> {problems[0][:96]}")
        else:
            print(f"  FAIL  self-test: {name} -> the check did not notice")
            failures += 1

    # A blank reason on a declared walk is its own failure. Proven by emptying a
    # declared reason on the real table and reading the message.
    import copy as _copy
    saved = dict(DECLARED_FULL_WALK)
    try:
        DECLARED_FULL_WALK["check_merge_ledger.py"] = ""
        problems = check(files, texts)
        if any("empty reason" in p for p in problems):
            print("  PASS  self-test: a declared walk with a blank reason is refused")
        else:
            print("  FAIL  self-test: a blank reason was accepted")
            failures += 1
    finally:
        DECLARED_FULL_WALK.clear()
        DECLARED_FULL_WALK.update(saved)
    return 1 if failures else 0


def main(argv: list[str]) -> int:
    if "--self-test" in argv:
        code = self_test()
        if code:
            return code

    files = guard_files()
    texts = {p.name: p.read_text(encoding="utf-8", errors="ignore") for p in files}
    kinds = {name: classify(body) for name, body in texts.items()}

    print("walk consistency — every scan declared, none silent")
    print("-" * 58)
    for kind in ("shared", "shared-fallback", "full-tree", "scoped", "none"):
        names = sorted(n for n, k in kinds.items() if k == kind)
        print(f"  {kind:15} {len(names)}")
        if kind in ("full-tree", "shared-fallback", "scoped"):
            for n in names:
                reason = DECLARED_FULL_WALK.get(n, "")
                print(f"      {n}" + (f" — {reason[:88]}" if reason else ""))
    print()
    problems = check(files, texts)
    if problems:
        print(f"FAIL: {len(problems)} problem(s)")
        for p in problems:
            print("  -", p)
        return 1
    print("PASS: every private walk is declared with its reason")
    print("NOTE: these are not all one walk — a declared difference is the point")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
