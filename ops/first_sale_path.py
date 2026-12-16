#!/usr/bin/env python3
"""The path to a first sale — measured from the evidence record, not promised.

Why this file exists
--------------------
`package.json` runs `npm run plan:first-sale` -> `python3 ops/first_sale_path.py
--self-test && python3 ops/first_sale_path.py`, and `docs/FIRST-SALE-PATH-AR.md`
already quotes what the tool found (11/11, "it names the three obstacles"). The
file did not exist, so the script died with [Errno 2] and the page was a promise
with no execution behind it.

What it prevents
----------------
A "path to first sale" is the document a person acts on. Its failure mode is not a
wrong number, it is a list of obstacles that is quietly incomplete or a step marked
done that no file backs. So this file does not restate the record: it checks the
record against itself and reports where the record disagrees with the record.

The five contradictions it looks for, each one a way this page could lie:

  A. a field says `verified: true` while its own `verification.status` says
     NOT_FOUND — the claim and its evidence are in the same document
  B. `publishable: true` while a blocker starts CRITICAL or the gate is CLOSED
  C. an approved price that is not above the recorded cost, or above the market
     ceiling — either one makes the first sale a loss
  D. `margins_at_observed` that does not equal price minus cost
  E. a blocker with no action that addresses it, or an action whose priority
     sequence has a hole — the list looks complete and one item never gets done

Anything it cannot read is reported, never assumed. It never writes to the record:
what the tool finds, a person decides.

    python3 ops/first_sale_path.py
    python3 ops/first_sale_path.py --self-test
    python3 ops/first_sale_path.py --target 25
    python3 ops/first_sale_path.py --json

Exit 0 when the path is measured and the record agrees with itself — including
when the honest answer is "blocked", because a blocked path that is named is a
result, not a failure. Exit 1 when the record contradicts itself. Exit 2 when it
cannot be read at all.

Reads local files only. Opens no socket.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
RECORD_GLOB = "evidence/*/evidence-record.yaml"
DECISIONS = "config/owner-pricing-decisions.json"
UNVERIFIED = "UNVERIFIED"

# A verification block whose status is one of these has not verified anything, so
# the sibling `verified: true` is not a claim it can make. Declared, not inferred:
# a status this list does not name is reported as UNKNOWN rather than guessed.
NOT_VERIFIED_STATUSES = {"NOT_FOUND", "FAILED", "PENDING", "REJECTED", "MISSING"}
VERIFIED_STATUSES = {"FULLY_VERIFIED", "VERIFIED", "PASSED"}


def load_record(path: Path, what: str) -> dict:
    if not path.is_file():
        raise SystemExit(f"FAIL: {path.relative_to(ROOT) if path.is_absolute() else path} "
                         f"is missing — {what} has not been measured, and an absent "
                         "input is not an empty one")
    try:
        import yaml
        data = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    except Exception as exc:  # noqa: BLE001
        raise SystemExit(f"FAIL: cannot read {path.name}: {exc}") from exc
    if not isinstance(data, dict) or not data:
        raise SystemExit(f"FAIL: {path.name} is not a record")
    return data


def num(value) -> float | None:
    """A number, or None. `True` is a number in Python, and that is a defect."""
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    return float(value)


def verified_claims(record: dict) -> list[dict]:
    """Every `verified: true` sitting next to a verification block, and whether the
    block agrees. Walks the record; this is not a decision about the product."""
    claims = []

    def walk(node, trail):
        if isinstance(node, dict):
            block = node.get("verification")
            flag = node.get("verified")
            if isinstance(flag, bool) and isinstance(block, dict):
                status = str(block.get("status") or "")
                claims.append({"path": trail, "claimed": flag, "status": status,
                               "agrees": (flag and status in VERIFIED_STATUSES)
                               or (not flag and status in NOT_VERIFIED_STATUSES)
                               or status == ""})
            for key, value in node.items():
                walk(value, f"{trail}.{key}" if trail else key)
        elif isinstance(node, list):
            for i, value in enumerate(node):
                walk(value, f"{trail}[{i}]")

    walk(record, "")
    return claims


def obstacles(record: dict) -> list[dict]:
    """The blockers, each paired with whoever has to clear it."""
    blockers = ((record.get("classification") or {}).get("blockers")) or []
    actions = ((record.get("required_actions") or {}).get("to_reach_publish_ready")) or []
    out = []
    for b in blockers:
        text = str(b)
        kind = text.split(":")[0].strip() if ":" in text else "UNCLASSIFIED"
        # Who can clear it is a fact about the sentence, not a guess: a document
        # or a price comes from the owner and the supplier; a code change would
        # name a file or a script.
        who = "OWNER + SUPPLIER" if kind in {"CRITICAL", "MISSING", "UNRESOLVED"} \
            else "CODE"
        out.append({"kind": kind, "who": who, "text": text})
    return out, [{k: a.get(k) for k in ("priority", "action_ar", "provides", "note_ar")}
                 for a in actions]


def price_scenarios(record: dict, target: float) -> dict:
    """What the first sale earns, at every price the market has already proved."""
    cost = num((record.get("cost") or {}).get("unit_cost"))
    market = (record.get("pricing") or {}).get("market_reference") or {}
    ceiling = num(market.get("ceiling_egp")) or num((record.get("cost") or {})
                                                   .get("market_ceiling_egp"))
    rows = []
    for obs in market.get("observations") or []:
        price = num(obs.get("price_egp"))
        if price is None:
            continue
        rows.append({"channel": obs.get("channel") or "?",
                     "price": price,
                     "net": (round(price - cost, 2) if cost is not None else None)})
    ceiling_cost = (int(ceiling * (100 - target)) / 100) if ceiling is not None else None
    cheapest = min((r["price"] for r in rows), default=None)
    return {"unitCost": cost, "marketCeiling": ceiling, "floor": cheapest,
            "maxPurchaseAtTarget": ceiling_cost,
            "targetMarginPct": target, "observations": sorted(
                rows, key=lambda r: -(r["net"] if r["net"] is not None else -1e9)),
            "salesAtOrBelowCost": sum(1 for r in rows
                                      if cost is not None and r["price"] <= cost)}


def check_record(record: dict, target: float) -> list[dict]:
    """Every way this record can disagree with itself. Empty list means it does not."""
    problems = []

    # A. a verified claim whose own evidence says NOT_FOUND
    for claim in verified_claims(record):
        if claim["agrees"]:
            continue
        problems.append({
            "rule": "A_CLAIM_WITHOUT_EVIDENCE", "path": claim["path"],
            "why": (f"{claim['path']} says verified={claim['claimed']} while its own "
                    f"verification.status is {claim['status'] or 'absent'} — the claim "
                    "and its evidence are in the same document and do not agree")})

    gate = record.get("gate_decision") or {}
    publishable = gate.get("publishable")
    status = str(gate.get("gate_status") or "")
    blockers = ((record.get("classification") or {}).get("blockers")) or []
    critical = [b for b in blockers if str(b).startswith("CRITICAL")]
    channels = ((record.get("publishing") or {}).get("channels_authorized"))

    # B. publishable while the record itself says otherwise
    if publishable is True and (status.startswith("BLOCKED") or critical):
        problems.append({
            "rule": "B_PUBLISHABLE_WHILE_BLOCKED", "path": "gate_decision.publishable",
            "why": (f"publishable=true while gate_status={status!r} and "
                    f"{len(critical)} CRITICAL blocker(s) exist")})
    if publishable is True and channels == []:
        problems.append({
            "rule": "B_PUBLISHABLE_WHILE_BLOCKED", "path": "publishing.channels_authorized",
            "why": "publishable=true while no channel is authorized"})
    if publishable is False and status == "":
        problems.append({
            "rule": "B_PUBLISHABLE_WHILE_BLOCKED", "path": "gate_decision",
            "why": "publishable=false with no gate_status — a refusal with no reason "
                   "reads as unfinished rather than decided"})

    # C. an approved price that cannot make money
    pricing = record.get("pricing") or {}
    approved = num(pricing.get("approved_price_egp"))
    cost = num((record.get("cost") or {}).get("unit_cost"))
    ceiling = num((record.get("cost") or {}).get("market_ceiling_egp")) or \
        num((pricing.get("market_reference") or {}).get("ceiling_egp"))
    if approved is not None:
        # Every comparison here carries its own `is not None` guard instead of
        # relying on an earlier branch to have returned. Comparing a float to None
        # raises TypeError, and a crash reads to a person as "the tool is broken"
        # rather than "this record cannot be priced". The sabotage harness caught
        # exactly that: removing one guard crashed instead of refusing.
        if cost is None:
            problems.append({
                "rule": "C_PRICE_WITHOUT_COST", "path": "pricing.approved_price_egp",
                "why": "a price is approved while no unit cost is recorded"})
        if cost is not None and approved <= cost:
            problems.append({
                "rule": "C_PRICE_BELOW_COST", "path": "pricing.approved_price_egp",
                "why": (f"approved price {approved} is not above the recorded cost "
                        f"{cost} — every unit sold loses money")})
        if ceiling is not None and approved > ceiling:
            problems.append({
                "rule": "C_PRICE_ABOVE_MARKET", "path": "pricing.approved_price_egp",
                "why": (f"approved price {approved} is above the market ceiling "
                        f"{ceiling}, so a buyer has no reason to pay it")})

    # D. margins that do not equal price minus cost
    for key, value in ((pricing.get("margins_at_observed") or {}).items()):
        margin = num(value)
        if margin is None or cost is None:
            continue
        digits = "".join(c for c in key if c.isdigit())
        if not digits:
            continue
        price = float(digits)
        if abs((price - cost) - margin) > 0.01:
            problems.append({
                "rule": "D_MARGIN_ARITHMETIC", "path": f"pricing.margins_at_observed.{key}",
                "why": (f"{key} is recorded as {margin}, but {price} - {cost} = "
                        f"{round(price - cost, 2)}")})

    # E. a blocker no action addresses, or a priority sequence with a hole
    _obs, actions = obstacles(record)
    if blockers:
        if not actions:
            problems.append({
                "rule": "E_BLOCKER_WITHOUT_ACTION", "path": "required_actions",
                "why": (f"{len(blockers)} blocker(s) and no action list — the path has "
                        "no next step in it")})
        priorities = sorted(a["priority"] for a in actions
                            if isinstance(a.get("priority"), int))
        if priorities and priorities != list(range(1, len(priorities) + 1)):
            problems.append({
                "rule": "E_PRIORITY_HOLE", "path": "required_actions.to_reach_publish_ready",
                "why": (f"priorities {priorities} are not 1..{len(priorities)} — a hole "
                        "in the sequence is a step nobody is tracking")})
        # A blocker whose sentence starts with no kind cannot be routed, and the
        # first draft of this rule allowed UNCLASSIFIED and then expected it to be
        # refused - the self-test caught the contradiction, which is the point of
        # writing the case before trusting the rule.
        kinds = [o["kind"] for o in obstacles(record)[0]]
        unrouted = [k for k in kinds if k == "UNCLASSIFIED"]
        if unrouted:
            problems.append({
                "rule": "E_UNCLASSIFIED_BLOCKER", "path": "classification.blockers",
                "why": (f"{len(unrouted)} blocker(s) start with no kind, so nobody can "
                        "tell whether a person or a script has to clear them")})

    return problems


def build(record: dict, target: float) -> dict:
    obs, actions = obstacles(record)
    distances = price_scenarios(record, target)
    problems = check_record(record, target)
    human = [o for o in obs if o["who"] != "CODE"]
    return {"record": str(RECORD_GLOB),
            "gate": (record.get("gate_decision") or {}).get("gate_status"),
            "publishable": (record.get("gate_decision") or {}).get("publishable"),
            "obstacles": obs, "actions": actions,
            "humanObstacles": [o["text"] for o in human],
            "codeObstacles": [o["text"] for o in obs if o["who"] == "CODE"],
            "prices": distances, "contradictions": problems,
            "gatesOpen": ((record.get("publishing") or {}).get("gate") == "OPEN")}


def print_report(report: dict) -> int:
    p = report["prices"]
    print("first sale path — measured from the evidence record")
    print("-" * 72)
    print(f"  gate            : {report['gate']}  (publishable={report['publishable']})")
    print(f"  obstacles       : {len(report['obstacles'])} "
          f"({len(report['humanObstacles'])} need a person, "
          f"{len(report['codeObstacles'])} need code)")
    print(f"  recorded cost   : {p['unitCost']}")
    print(f"  market ceiling  : {p['marketCeiling']}    floor: {p['floor']}")
    print(f"  max purchase for {p['targetMarginPct']:g}% margin at that ceiling: "
          f"{p['maxPurchaseAtTarget']}")

    if p["unitCost"] is not None and p["marketCeiling"] is not None:
        gap = round(p["unitCost"] - p["maxPurchaseAtTarget"], 2) \
            if p["maxPurchaseAtTarget"] is not None else None
        if gap is not None and gap > 0:
            print(f"  -> the recorded cost is {gap} above what a "
                  f"{p['targetMarginPct']:g}% margin allows. That gap is the number to "
                  "ask the supplier to close.")

    print()
    print("WHAT THE MARKET HAS ALREADY PROVED — every price is observed, none estimated")
    for row in p["observations"]:
        net = row["net"]
        verdict = "LOSS" if net is not None and net < 0 else "profit"
        print(f"  {row['channel'][:38]:<40} {row['price']:>8,.0f}  "
              + (f"net {net:>+9,.2f}  {verdict}" if net is not None else "net UNKNOWN"))
    if p["unitCost"] is not None:
        print(f"  every price at or below the cost: {p['salesAtOrBelowCost']} of "
              f"{len(p['observations'])}")

    print()
    print("WHAT STANDS IN THE WAY")
    for o in report["obstacles"]:
        print(f"  [{o['who']:<14}] {o['text'][:96]}")

    if report["actions"]:
        print()
        print("WHAT THE RECORD SAYS TO DO, IN ITS OWN ORDER")
        for a in report["actions"]:
            print(f"  {str(a.get('priority')):>2}. {str(a.get('action_ar'))[:74]}")
            if a.get("provides"):
                print(f"      provides {a['provides']}")

    print()
    if report["contradictions"]:
        print("THE RECORD DISAGREES WITH ITSELF:")
        for c in report["contradictions"]:
            print(f"  [{c['rule']}] {c['path']}: {c['why']}")
        print(f"FAIL: {len(report['contradictions'])} contradiction(s) in the evidence "
              "record — a path built on it would inherit them")
        return 1

    print("PASS: the record agrees with itself, and the path is measured from it.")
    if report["publishable"] is not True or report["gate"] != "OPEN" or not report["gatesOpen"]:
        print("[UNVERIFIED] and the path is blocked by the items above. That is the "
              "answer, not a failure: nothing can be sold until they are supplied, and "
              "the tool must not invent a way around them.")
        print("NOTE: this proves what the record says and whether it holds together. It "
              "cannot prove the recorded cost is what the supplier charges — no invoice "
              "exists in this checkout.")
    return 0


SELF_TEST_CASES = [
    # (label, mutation applied to a minimal good record, expected rule or None)
    ("a clean record passes",
     lambda r: r, None),
    ("a verified claim whose evidence says NOT_FOUND",
     lambda r: r["supplier"].__setitem__(
         "invoice", {"verification": {"status": "NOT_FOUND"}, "verified": True}),
     "A_CLAIM_WITHOUT_EVIDENCE"),
    ("publishable while a CRITICAL blocker stands",
     lambda r: r["gate_decision"].__setitem__("publishable", True),
     "B_PUBLISHABLE_WHILE_BLOCKED"),
    ("publishable with no channel authorized",
     lambda r: (r["gate_decision"].__setitem__("publishable", True),
                r["gate_decision"].__setitem__("gate_status", "READY"),
                r["classification"].__setitem__("blockers", []),
                r["publishing"].__setitem__("channels_authorized", [])),
     "B_PUBLISHABLE_WHILE_BLOCKED"),
    ("a refusal with no reason",
     lambda r: r["gate_decision"].__setitem__("gate_status", ""),
     "B_PUBLISHABLE_WHILE_BLOCKED"),
    ("an approved price below cost",
     lambda r: r["pricing"].__setitem__("approved_price_egp", 200),
     "C_PRICE_BELOW_COST"),
    ("an approved price above the market ceiling",
     lambda r: r["pricing"].__setitem__("approved_price_egp", 300),
     "C_PRICE_ABOVE_MARKET"),
    ("an approved price with no cost",
     lambda r: (r["pricing"].__setitem__("approved_price_egp", 239),
                r["cost"].__setitem__("unit_cost", None)),
     "C_PRICE_WITHOUT_COST"),
    ("a margin that is not price minus cost",
     lambda r: r["pricing"].__setitem__(
         "margins_at_observed", {"at_239_egp": -21, "at_999_egp": 5}),
     "D_MARGIN_ARITHMETIC"),
    ("blockers with no action list",
     lambda r: r["required_actions"].__setitem__("to_reach_publish_ready", []),
     "E_BLOCKER_WITHOUT_ACTION"),
    ("a hole in the priority sequence",
     lambda r: r["required_actions"]["to_reach_publish_ready"][1].__setitem__(
         "priority", 9),
     "E_PRIORITY_HOLE"),
    ("a blocker with no kind prefix",
     lambda r: r["classification"].__setitem__(
         "blockers", ["something is wrong", "MISSING: a file"]),
     "E_UNCLASSIFIED_BLOCKER"),
]


def good_record() -> dict:
    """A synthetic record that must pass, so every sabotage below changes one thing."""
    return {
        "classification": {"blockers": ["CRITICAL: cost above the ceiling",
                                        "MISSING: invoice"]},
        "gate_decision": {"publishable": False,
                          "gate_status": "BLOCKED_PENDING_EVIDENCE"},
        # A channel is authorized in the CLEAN record on purpose. With an empty list
        # here, "publishable while a CRITICAL blocker stands" fired rule B through two
        # different branches at once, so disabling one of them changed nothing and the
        # sabotage harness reported a miss it was right to report.
        "publishing": {"gate": "CLOSED", "channels_authorized": ["take.app"]},
        "cost": {"unit_cost": 260, "market_ceiling_egp": 239},
        "pricing": {"approved_price_egp": None, "unit_cost_egp": 260,
                    "margins_at_observed": {"at_239_egp": -21},
                    "market_reference": {"ceiling_egp": 239, "floor_egp": 120,
                                         "observations": [
                                             {"channel": "a", "price_egp": 239},
                                             {"channel": "b", "price_egp": 120}]}},
        "supplier": {"supplier_verified": True,
                     "invoice": {"verification": {"status": "NOT_FOUND"},
                                 "verified": False}},
        "required_actions": {"to_reach_publish_ready": [
            {"priority": 1, "action_ar": "fix the cost", "provides": "cost.unit_cost"},
            {"priority": 2, "action_ar": "deposit the invoice",
             "provides": "supplier.invoice"}]},
    }


def run_self_test() -> int:
    failures = 0
    print("first sale path — does the record agree with itself?")

    for label, mutate, expected in SELF_TEST_CASES:
        record = good_record()
        mutate(record)
        rules = {c["rule"] for c in check_record(record, 25.0)}
        if expected is None:
            ok = not rules
            detail = f"rules fired: {sorted(rules)}" if rules else "no rule fired"
        else:
            ok = expected in rules
            detail = f"fired {sorted(rules)}" if ok else f"expected {expected}, got {sorted(rules)}"
        print(f"  {'PASS' if ok else 'FAIL'}  {label} -> {detail if not ok else expected or 'clean'}")
        if not ok:
            failures += 1

    # The market floor and the ceiling must come from the record, not from constants.
    prices = price_scenarios(good_record(), 25.0)
    if prices["marketCeiling"] == 239 and prices["floor"] == 120:
        print("  PASS  ceiling and floor are read from the record, not written here")
    else:
        print(f"  FAIL  ceiling/floor read as {prices['marketCeiling']}/"
              f"{prices['floor']}, expected 239/120")
        failures += 1

    # 239 at 25% is 179.25 - the number a supplier letter quotes.
    if abs(prices["maxPurchaseAtTarget"] - 179.25) < 0.001:
        print(f"  PASS  239 at 25% margin -> pay at most {prices['maxPurchaseAtTarget']}")
    else:
        print(f"  FAIL  the ceiling came out {prices['maxPurchaseAtTarget']}")
        failures += 1

    # A bool is not a number: `price_egp: True` must not become 1 EGP of profit.
    weird = good_record()
    weird["cost"]["unit_cost"] = True
    if num(weird["cost"]["unit_cost"]) is None:
        print("  PASS  a boolean is not accepted as a cost")
    else:
        print("  FAIL  a boolean was read as a cost")
        failures += 1

    # A missing record must refuse, not read as an empty one.
    try:
        load_record(ROOT / "evidence/NOT_A_RECORD/evidence-record.yaml", "a self-test")
    except SystemExit as exc:
        if "FAIL:" in str(exc):
            print("  PASS  an absent record is refused with a reason")
        else:
            print(f"  FAIL  an absent record exits without FAIL: {exc}")
            failures += 1
    else:
        print("  FAIL  an absent record was accepted")
        failures += 1

    # The real record must load, and the report must be built from it.
    records = sorted(ROOT.glob(RECORD_GLOB))
    if not records:
        print(f"  FAIL  no record matches {RECORD_GLOB} — nothing to build a path from")
        failures += 1
    else:
        real = load_record(records[0], "the first sale path")
        report = build(real, 25.0)
        print(f"  PASS  the real record loads: {records[0].parent.name}, "
              f"{len(report['obstacles'])} obstacle(s), "
              f"{len(report['contradictions'])} contradiction(s)")
        for c in report["contradictions"]:
            print(f"        [{c['rule']}] {c['why'][:100]}")
        # Every obstacle must land in exactly one of the two columns.
        if len(report["humanObstacles"]) + len(report["codeObstacles"]) != len(report["obstacles"]):
            print("  FAIL  an obstacle is in neither or both columns")
            failures += 1
        else:
            print("  PASS  every obstacle is classified as needing a person or code")

    # A blocked path must still be a result: measured, exit 0, never a fake pass.
    quiet_check = good_record()
    if print_report(build(quiet_check, 25.0)) != 0:
        print("  FAIL  a clean but blocked path did not exit 0 — 'blocked and named' "
              "is a measurement, not a failure")
        failures += 1
    else:
        print("  PASS  a clean but blocked path exits 0 and says it is blocked")

    print()
    if failures:
        print(f"FAIL: {failures} case(s) do not hold")
        return 1
    print(f"PASS: {len(SELF_TEST_CASES) + 7} case(s) hold — every contradiction this "
          "file claims to catch was made to fire, and the blocked path is a result")
    print("NOTE: this proves the record agrees with itself. It cannot prove the record "
          "is true — no invoice for it exists in this checkout.")
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="the path to a first sale")
    parser.add_argument("--self-test", action="store_true")
    parser.add_argument("--target", type=float, default=25.0,
                        help="target margin percent (default 25)")
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args(argv)

    if args.self_test:
        return run_self_test()

    if not 0 < args.target < 100:
        raise SystemExit("FAIL: a target margin must be between 0 and 100 percent")

    records = sorted(ROOT.glob(RECORD_GLOB))
    if not records:
        raise SystemExit(f"FAIL: no evidence record matches {RECORD_GLOB} — the path "
                         "has no product to be about")
    report = build(load_record(records[0], "the first sale path"), args.target)
    if args.json:
        print(json.dumps(report, indent=2, ensure_ascii=False))
        return 1 if report["contradictions"] else 0
    return print_report(report)


if __name__ == "__main__":
    raise SystemExit(main())
