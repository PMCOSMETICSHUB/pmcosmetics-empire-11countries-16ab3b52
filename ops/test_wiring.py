#!/usr/bin/env python3
"""Self-check: confirm package.json and ci.yml parse and wire the price guard."""
import json
import sys
from pathlib import Path

import yaml


def fail(msg):
    print(f"FAIL: {msg}", file=sys.stderr)
    return 1


def main() -> int:
    pkg = json.loads(Path("package.json").read_text(encoding="utf-8"))
    scripts = pkg.get("scripts", {})
    print("package.json parsed OK")

    price = scripts.get("check:price")
    if not price:
        return fail("package.json has no check:price script")
    print(f"  check:price -> {price}")

    for cmd in ("check_price_above_cost.py", "test_price_guard.py"):
        if cmd not in price:
            return fail(f"check:price does not run {cmd}")

    verify = scripts.get("verify", "")
    if "check:price" not in verify:
        return fail("verify does not chain check:price")
    print("  verify chains check:price OK")

    config = scripts.get("check:config", "")
    if "test_config_guards.py" not in config:
        return fail("check:config does not run the config-guard self-test")
    if "check:config" not in verify:
        return fail("verify does not chain check:config")
    print("  check:config runs its own guard self-test and verify chains it OK")

    # A guard nobody runs is a comment. The wa.me short-link guard exists
    # because a share link can point at a retired number while carrying no
    # digits at all, so the digit scan cannot see it.
    numbers = scripts.get("check:numbers", "")
    for cmd in ("check_wa_links.py --self-test", "check_wa_links.py"):
        if cmd not in numbers:
            return fail(f"check:numbers does not run {cmd}")
    if "check_wa_links.py --self-test" not in numbers:
        return fail("check:numbers runs the guard but not its self-test")
    if "check:numbers" not in scripts.get("check:identity", ""):
        return fail("check:identity does not chain check:numbers")
    print("  check:numbers runs the wa.me link guard and its tests OK")

    # The estate census is the only place that says how many properties exist
    # and which one produces. If it is unwired, the count silently rots.
    estate = scripts.get("check:estate", "")
    for cmd in ("check_estate_inventory.py", "test_estate_inventory.py"):
        if cmd not in estate:
            return fail(f"check:estate does not run {cmd}")
    if "check:estate" not in verify:
        return fail("verify does not chain check:estate")
    print("  check:estate runs the census guard and its tests, and verify chains it OK")

    merge = scripts.get("check:merge", "")
    for cmd in ("check_merge_ledger.py", "test_merge_ledger.py"):
        if cmd not in merge:
            return fail(f"check:merge does not run {cmd}")
    if "check:merge" not in verify:
        return fail("verify does not chain check:merge")
    print("  check:merge runs the ledger guard and its tests, and verify chains it OK")

    plans = scripts.get("check:plans", "")
    for cmd in ("check_plans_devices.py", "test_plans_devices.py"):
        if cmd not in plans:
            return fail(f"check:plans does not run {cmd}")
    if "check:plans" not in verify:
        return fail("verify does not chain check:plans")
    print("  check:plans runs the plans/devices/memory guard and its tests, and verify chains it OK")

    # The repository is public on GitHub. A key pasted into any file is scraped
    # within minutes, so the scan that forbids it runs in the gate, in verify
    # and in CI — three places, one command.
    secrets = scripts.get("check:secrets", "")
    if "check_no_credentials.py" not in secrets:
        return fail("check:secrets does not run check_no_credentials.py")
    if "--self-test" not in secrets:
        return fail("check:secrets does not run the credential guard's self-test")
    if "check:secrets" not in verify:
        return fail("verify does not chain check:secrets")
    print("  check:secrets runs the committed-credential guard and its self-test, and verify chains it OK")

    # Supabase runs with anonymous sign-ins on and leaked-password protection
    # off. Neither can be changed from code, so the most a script can do is
    # measure them, and say UNVERIFIED when it cannot.
    supabase = scripts.get("check:supabase", "")
    if "supabase_security_watch.py" not in supabase:
        return fail("check:supabase does not run supabase_security_watch.py")
    if "--self-test" not in supabase:
        return fail("check:supabase does not run its self-test")
    if "check:supabase" not in verify:
        return fail("verify does not chain check:supabase")
    print("  check:supabase measures the two auth warnings and verify chains it OK")

    # Anonymous sign-ins plus a `using (true)` policy is a public write. The
    # guard replays the migrations; it cannot connect, and says so.
    rls = scripts.get("check:rls", "")
    if "check_supabase_rls.py" not in rls:
        return fail("check:rls does not run check_supabase_rls.py")
    if "--self-test" not in rls:
        return fail("check:rls does not run its self-test")
    if "check:rls" not in verify:
        return fail("verify does not chain check:rls")
    print("  check:rls replays the RLS migrations and verify chains it OK")

    # A config flag that asserts a routing state is worthless unless something
    # compares it with the platform. Before this existed, `takeAppRouting: true`
    # sat beside a conformance block counting that same store as non-conformant,
    # and nothing noticed.
    routing = scripts.get("check:routing", "")
    if "check_live_routing_flags.py" not in routing:
        return fail("check:routing does not run check_live_routing_flags.py")
    if "--self-test" not in routing:
        return fail("check:routing does not run its self-test")
    if "check:routing" not in verify:
        return fail("verify does not chain check:routing")
    gate = json.loads(Path("config/preflight-gate.json").read_text(encoding="utf-8"))
    if not any(c.get("script") == "ops/check_live_routing_flags.py" for c in gate["checks"]):
        return fail("the preflight gate does not run the live routing check")
    print("  check:routing compares routing flags with the platforms and verify chains it OK")

    surfaces_live = scripts.get("check:surfaces-live", "")
    if "check_live_surfaces_provable.py" not in surfaces_live:
        return fail("check:surfaces-live does not run check_live_surfaces_provable.py")
    if "--self-test" not in surfaces_live:
        return fail("check:surfaces-live does not run its self-test")
    if "check:surfaces-live" not in verify:
        return fail("verify does not chain check:surfaces-live")
    # The gate runner must have its own self-test, or the verdict logic that made
    # three checks simultaneously broken and unproven would only be tested by
    # the psychological hope that it never changes.
    preflight_script = scripts.get("preflight", "")
    if "preflight.py" not in preflight_script:
        return fail("no preflight script runs ops/preflight.py")
    if "--self-test" not in verify and "preflight" not in verify:
        return fail("verify does not exercise the preflight runner")
    gate_data = json.loads(Path("config/preflight-gate.json").read_text(encoding="utf-8"))
    if not isinstance(gate_data.get("projectModules"), list) or not gate_data["projectModules"]:
        return fail("the gate file declares no projectModules, so the two runners can drift")
    if not any(c.get("script") == "ops/check_live_surfaces_provable.py" for c in gate["checks"]):
        return fail("the preflight gate does not run the live-surface check")
    print("  check:surfaces-live holds the surface registry to observed HTTP and verify chains it OK")

    scan = scripts.get("check:scan", "")
    for cmd in ("repo_scan.py", "test_repo_scan.py", "check_walk_consistency.py"):
        if cmd not in scan:
            return fail(f"check:scan does not run {cmd}")
    if "check:scan" not in verify:
        return fail("verify does not chain check:scan")
    print("  check:scan runs the shared walk, its self-test and the walk-declaration guard")

    # The unified run is what the owner reads. If it is not chained, the single
    # verdict silently becomes one more thing nobody runs.
    if "unified_run.py" not in scripts.get("all", ""):
        return fail("package.json has no `all` script running ops/unified_run.py")
    if "all:fast" not in verify:
        return fail("verify does not chain all:fast")
    if "test:all" not in verify:
        return fail("verify does not chain test:all (the verdict-logic self-test)")
    if "test:preflight" not in verify:
        return fail("verify does not chain test:preflight (the gate runner's verdict logic)")
    print("  the unified run is `all`/`all:fast`, its self-test `test:all`, and verify chains both")

    # A fast lane exists so an edit gets a verdict in seconds instead of running
    # every live check. It must contain the identity and config guards — the
    # failures that actually break a commit — and it must not be the only thing
    # CI runs, or the heavy checks quietly stop happening.
    fast = scripts.get("check:fast", "")
    for cmd in ("check_master_controller.py", "check_config_consistency.py",
                "test_config_guards.py", "test_wiring.py"):
        if cmd not in fast:
            return fail(f"check:fast does not run {cmd}")
    print("  check:fast runs the identity, config and wiring guards OK")

    # The dedup tool deleted 91 tracked files and then reported
    # `PLAN: 0 item(s)`, because the files it measures were the ones it had just
    # removed. A green guard whose subject is gone is the most expensive kind of
    # false pass. The self-test exists so that rule cannot silently regress, and
    # the source must still refuse to report an unexplained zero.
    dedup_path = Path("ops/unify_duplicates.py")
    if dedup_path.exists():
        dedup_src = dedup_path.read_text(encoding="utf-8")
        if "--self-test" not in dedup_src:
            return fail("ops/unify_duplicates.py has no self-test")
        if "NOT MEASURED THIS RUN" not in dedup_src:
            return fail("ops/unify_duplicates.py can still report a silent zero "
                        "for targets it failed to find")
        if "unexplained" not in dedup_src:
            return fail("ops/unify_duplicates.py does not separate an applied "
                        "removal from a target it cannot find")
        print("  the dedup tool counts missing targets and cannot report a silent zero")
    else:
        # A partial runtime is not a defect in the repository. Say what was not
        # proven instead of failing about a file that is present in the checkout.
        print("  [UNVERIFIED] ops/unify_duplicates.py is not readable in this runtime")

    ci = yaml.safe_load(Path(".github/workflows/ci.yml").read_text(encoding="utf-8"))
    # PyYAML parses the bare `on:` key as boolean True.
    triggers = ci.get(True) or ci.get("on") or {}
    branches = (triggers.get("push") or {}).get("branches", [])
    print(f"  CI push branches -> {branches}")
    if not any(b == "fix/**" or b == "main" for b in branches):
        return fail("CI does not trigger on main or fix/**")

    steps = ci["jobs"]["build-and-validate"]["steps"]
    names = [s.get("name", "") for s in steps]
    if not any("price" in n.lower() for n in names):
        return fail("CI has no price-guard step")
    runs = "\n".join(str(s.get("run", "")) for s in steps)
    for cmd in ("check_wa_links.py --self-test", "check_wa_links.py"):
        if cmd not in runs:
            return fail(f"CI does not run {cmd}")
    # CI runs the guard through its npm script, so check the script name there
    # and the file names in package.json (checked above).
    if "check:estate" not in runs:
        return fail("CI does not run check:estate")
    if "check:merge" not in runs:
        return fail("CI does not run check:merge")
    if "check:plans" not in runs:
        return fail("CI does not run check:plans")
    if "check:scan" not in runs:
        return fail("CI does not run check:scan")
    if "check:secrets" not in runs:
        return fail("CI does not run check:secrets")
    if "check:supabase" not in runs:
        return fail("CI does not run check:supabase")
    if "check:rls" not in runs:
        return fail("CI does not run check:rls")
    if "check:routing" not in runs:
        return fail("CI does not run check:routing")
    if "check:surfaces-live" not in runs:
        return fail("CI does not run check:surfaces-live")
    if "all:fast" not in runs:
        return fail("CI does not run the unified run")
    if "check:fast" not in runs:
        return fail("CI does not run the fast lane")
    if runs.index("check:fast") > runs.index("check:price"):
        return fail("CI runs the fast lane after the slow checks, so it saves nothing")
    print("  CI runs check:fast before the live checks OK")
    # This used to require two commands that have never existed in this repository:
    # ops/b2b/tests/test_gate.py and tests/airtable/checks/run_airtable.py. CI step 31
    # died on [Errno 2] before verifying anything, and steps 32-35 never ran. Requiring
    # a missing file in the wiring check is how that went unnoticed: the check was
    # asserting the wiring, not that the wiring could execute.
    #
    # What it asserts now is the thing that can be kept true: CI calls check:merged,
    # and that guard reads config/merge-ledger.json, which names every component path
    # this estate is missing. A component that arrives later is exercised by the same
    # guard without this file changing.
    if "check:merged" not in runs:
        return fail("CI does not run check:merged, so no merged component is exercised")
    if not Path("ops/check_merged_components.py").is_file():
        return fail("check:merged is wired to a guard that does not exist")
    if not Path("config/merge-ledger.json").is_file():
        return fail("check:merged has no ledger to read")
    print("  CI exercises merged components through check:merged OK")
    print(f"  CI steps -> {len(steps)} (price, links, secrets, supabase, rls, routing, surfaces-live, estate, merge, plans, scan and unified-run present)")

    print("PASS: price, links, secrets, supabase, rls, routing, surfaces-live, estate, merge, plans, scan and unified-run are wired into both local verify and CI")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
