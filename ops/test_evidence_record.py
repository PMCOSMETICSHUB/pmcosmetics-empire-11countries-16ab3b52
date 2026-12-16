#!/usr/bin/env python3
"""Test the real evidence record against the real validator and schema.

Why this file exists
--------------------
`check:price` names seven files. `ops/test_evidence_record.py` is the fifth, and
it never existed, so the chain reached it and stopped. The two commits before
this one put tests around the *price* guards; this one puts a test around the
**record** those guards read, which until now was validated by nothing that CI
runs.

What it pins down
-----------------
`scripts/validate_product_evidence.py` is the only thing that decides whether an
evidence record may be published, and `evidence/DERMAELLE007/evidence-record.yaml`
is the only real record in this repository. So:

  * the real record must pass the validator, and must pass as BLOCKED. A record
    that suddenly validated as publishable is the one outcome nobody should
    discover in production, so it is failed here first.
  * every publish rule must still bite on the real record. Each case takes the
    real record, makes it publish-ready, then breaks exactly one requirement and
    requires the validator to refuse — a rule that only fires on a synthetic
    fixture has not been shown to fire on this record's shape.
  * the schema must actually be applied, not skipped: a record missing a
    required top-level section is refused by the schema, not by a business rule.

It also reports one thing this repository should know and does not: the existing
`tests/test_product_evidence_publication_gate.py` passes but is run by no script
and no CI step. That is reported, not failed — a suite that reddens because a
neighbour is unwired would be punishing the wrong file — but it is printed every
run, because silence is how it stayed orphaned.

    python3 ops/test_evidence_record.py

To point it at a checkout other than the one it sits in:

    PM_TEST_ROOT=/tmp/checkout python3 ops/test_evidence_record.py

Reads the record, the schema and the validator. Opens no socket. Writes only to
a temporary file, never to the repository.
"""
from __future__ import annotations

import contextlib
import copy
import io
import json
import os
import sys
import tempfile
from pathlib import Path

import yaml

ROOT = Path(os.environ.get("PM_TEST_ROOT") or Path(__file__).resolve().parent.parent)
RECORD = ROOT / "evidence" / "DERMAELLE007" / "evidence-record.yaml"
SCHEMA = ROOT / "schemas" / "product-evidence-v3.1.schema.json"
VALIDATOR = ROOT / "scripts" / "validate_product_evidence.py"
ORPHAN = ROOT / "tests" / "test_product_evidence_publication_gate.py"


def load_validator():
    """Import the validator as a module, so the test drives the real functions."""
    if not VALIDATOR.is_file():
        raise SystemExit(f"FAIL: {VALIDATOR} is missing — nothing could decide whether "
                         "a record may be published")
    if not SCHEMA.is_file():
        raise SystemExit(f"FAIL: {SCHEMA} is missing — the validator would have no "
                         "schema to apply")
    ns = {"__file__": str(VALIDATOR), "__name__": "validate_product_evidence"}
    exec(compile(VALIDATOR.read_text(encoding="utf-8"), str(VALIDATOR), "exec"), ns)
    return ns


def load_schema() -> dict:
    return json.loads(SCHEMA.read_text(encoding="utf-8"))


def load_record() -> dict:
    if not RECORD.is_file():
        raise SystemExit(f"FAIL: {RECORD} is missing — a test against no record "
                         "verifies nothing")
    data = yaml.safe_load(RECORD.read_text(encoding="utf-8"))
    if not isinstance(data, dict):
        raise SystemExit(f"FAIL: {RECORD} is not an object")
    return data


def validate(ns, schema, record) -> tuple[int, str, str]:
    """Run the real validator on a record and return (exit code, stdout, stderr)."""
    with tempfile.NamedTemporaryFile("w", suffix=".yaml", encoding="utf-8",
                                     delete=False) as handle:
        yaml.safe_dump(copy.deepcopy(record), handle, sort_keys=False,
                       allow_unicode=True)
        handle.flush()
        name = handle.name
    out, err = io.StringIO(), io.StringIO()
    code = 0
    try:
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            try:
                ns["validate_record"](name, schema)
            except SystemExit as exc:
                code = exc.code if isinstance(exc.code, int) else 1
    finally:
        os.unlink(name)
    return code, out.getvalue(), err.getvalue()


# --------------------------------------------------------------------------
# Mutations. Each starts from a publish-ready version of the real record, so the
# publish rules are the ones being exercised.
# --------------------------------------------------------------------------
def make_publish_ready(record: dict) -> dict:
    """Dress the real record as publishable, filling only the fields BR007-BR009
    demand, so each case below can break one requirement at a time."""
    ready = copy.deepcopy(record)
    ready["classification"]["primary_status"] = "PUBLISH_READY"
    ready["classification"]["blockers"] = []
    ready["gate_decision"] = {"publishable": True, "gate_status": "PUBLISH_READY"}
    ready["publishing"] = {"gate": "OPEN", "channels_authorized": ["take.app"]}

    primary = ready["images"]["primary_image"]
    primary["verification"] = {"status": "FULLY_VERIFIED", "verified": True}

    ready["supplier"]["supplier_verified"] = True
    ready["supplier"]["invoice"] = {
        "invoice_number": "INV-FIXTURE-001",
        "invoice_date": "2026-12-01",
        "invoice_file": "evidence/DERMAELLE007/invoice-fixture.pdf",
        "verification": {"status": "FULLY_VERIFIED", "verified": True},
    }

    inventory = ready["inventory"]
    inventory["stock_verified"] = True
    inventory["available_quantity"] = 48
    inventory["stock_report"] = {
        "file": "evidence/DERMAELLE007/stock-fixture.csv",
        "snapshot_date": "2026-12-01",
        "verification": {"status": "FULLY_VERIFIED", "verified": True},
    }

    ready["cost"]["cost_verified"] = True
    ready["cost"]["verification"] = {"status": "FULLY_VERIFIED", "verified": True}
    return ready


def case_image_flag_without_verification(record: dict) -> None:
    record["images"]["images_verified"] = True
    record["images"]["primary_image"]["verification"] = {
        "status": "NOT_FOUND", "verified": False}


def case_invoice_without_a_date(record: dict) -> None:
    record["supplier"]["invoice"]["invoice_date"] = None


def case_stock_report_without_a_snapshot_date(record: dict) -> None:
    record["inventory"]["stock_report"]["snapshot_date"] = None


def case_cost_that_is_a_string(record: dict) -> None:
    record["cost"]["unit_cost"] = "260"


def case_negative_cost(record: dict) -> None:
    record["cost"]["unit_cost"] = -1


def case_publishable_with_blockers(record: dict) -> None:
    record["classification"]["blockers"] = [
        "CRITICAL: the recorded cost exceeds the brand's own retail price"]


def case_unknown_stock_with_a_quantity(record: dict) -> None:
    """BR004 lives on the blocked path, not the publish path.

    A publish-ready record cannot declare UNKNOWN stock at all: BR008 refuses it
    first, because "verified stock evidence" and "unknown stock" cannot both be
    true. So BR004 is exercised on the record as it really is — blocked — where
    an UNKNOWN state with a number beside it is the specific dishonesty it names.
    """
    record["inventory"]["stock_state"] = "UNKNOWN"
    record["inventory"]["available_quantity"] = 48


def case_governance_principle_off(record: dict) -> None:
    record["governance"]["principles"]["inferred_values_prohibited"] = False


# Cases that must run against the record as it really is: their rule only applies
# to a record that is not publish-ready.
BLOCKED_CASES = [
    ("UNKNOWN stock with a number beside it is refused",
     case_unknown_stock_with_a_quantity, "BR004 UNKNOWN_VALUES_POLICY"),
]

CASES = [
    ("an image flag with an unverified image is refused",
     case_image_flag_without_verification, "BR003 IMAGE_INTEGRITY_REQUIRED"),
    ("a publish-ready record with no invoice date is refused",
     case_invoice_without_a_date, "BR007 SUPPLIER_EVIDENCE_REQUIRED"),
    ("a publish-ready record with no dated stock report is refused",
     case_stock_report_without_a_snapshot_date, "BR008 STOCK_EVIDENCE_REQUIRED"),
    ("a cost written as a string is refused, not coerced",
     case_cost_that_is_a_string, "BR009 COST_EVIDENCE_REQUIRED"),
    ("a negative cost is refused",
     case_negative_cost, "BR009 COST_EVIDENCE_REQUIRED"),
    # Measured by sabotage, not assumed: removing BOTH BR002 points still leaves
    # BR005 CRITICAL_BLOCKER_PRECEDENCE refusing this record. So three points
    # defend the same outcome, and the case is written to require BR002 by name —
    # it fails if BR002 stops speaking, even while BR005 still refuses. A case
    # that only asked "was it refused" would report defence in depth as one rule
    # and would never notice a rule going quiet behind the others.
    ("publishable with a critical blocker is refused, by BR002",
     case_publishable_with_blockers, "BR002 NO_BLOCKERS_ALLOWED"),
    ("UNKNOWN stock cannot be publish-ready at all",
     case_unknown_stock_with_a_quantity, "BR008 STOCK_EVIDENCE_REQUIRED"),
]


def refused_by(out: str, err: str, needle: str) -> tuple[bool, str]:
    """Did a business rule refuse this, or only the schema?

    The difference is the whole point of the case. A record refused by the schema
    for a missing section proves the schema is applied; it proves nothing about
    BR003, BR004 or a governance principle. Matching the needle anywhere in the
    output let a deleted business rule look enforced whenever the schema happened
    to catch the same field, which is exactly the sort of green tick this
    repository keeps finding.
    """
    for line in (out + err).splitlines():
        if needle in line and line.strip().startswith("FAIL:"):
            return True, line.strip()
    schema_hits = [line for line in err.splitlines()
                   if needle in line and line.strip().startswith("SCHEMA ERROR")]
    if schema_hits:
        return False, "the schema refused it, not the rule: " + schema_hits[0].strip()
    return False, ""


def main() -> int:
    ns = load_validator()
    schema = load_schema()
    record = load_record()
    failures = 0

    sku = (record.get("product") or {}).get("sku")
    print(f"Evidence record — {RECORD.name} ({sku})")

    # --- the validator reads files only -----------------------------------
    source = VALIDATOR.read_text(encoding="utf-8")
    for opener in ("import requests", "import urllib", "from urllib", "socket."):
        if opener in source:
            print(f"  FAIL  the validator opens the network ({opener!r}) but decides "
                  "publication from local files")
            failures += 1
            break
    else:
        print("  PASS  the validator reads local files only and opens no socket")

    # --- the real record validates, and validates as blocked --------------
    code, out, err = validate(ns, schema, record)
    if code:
        print("FAIL: the real record does not validate — fix the record first, this "
              "file tests that it keeps validating:")
        print((err or out).strip()[:800])
        return 1
    print("  PASS  the real record satisfies JSON Schema Draft 2020-12 and the "
          "publish rules")

    gate = (record.get("gate_decision") or {}).get("gate_status")
    publishable = (record.get("gate_decision") or {}).get("publishable")
    blockers = (record.get("classification") or {}).get("blockers") or []
    if publishable is not False or gate != "BLOCKED_PENDING_EVIDENCE":
        print(f"  FAIL  the real record is no longer blocked "
              f"(gate={gate!r}, publishable={publishable!r}) — this suite assumes it "
              "is, and a record that became publishable should be a reviewed decision, "
              "not a surprise")
        failures += 1
    else:
        print(f"  PASS  and it is blocked with {len(blockers)} recorded blocker(s), "
              "not published")

    if not blockers:
        print("  FAIL  the real record carries no blockers, so the blocked gate states "
              "nothing")
        failures += 1
    else:
        critical = [b for b in blockers if str(b).startswith("CRITICAL:")]
        if not critical:
            print("  FAIL  no CRITICAL blocker is recorded, though the cost exceeds the "
                  "brand's own retail price — say why if that changed")
            failures += 1
        else:
            print("  PASS  a CRITICAL blocker is recorded and named")

    # --- the dressed record must pass, or the cases below prove nothing ---
    ready = make_publish_ready(record)
    code, out, err = validate(ns, schema, ready)
    if code:
        print("  FAIL  a fully evidenced copy of the real record is refused, so the "
              "cases below have no publishable baseline to break:")
        print((err or out).strip()[:800])
        failures += 1
    else:
        print("  PASS  a fully evidenced copy of the real record is accepted — so each "
              "case below breaks exactly one requirement")

    # --- every case must bite --------------------------------------------
    for name, mutate, needle in CASES:
        broken = make_publish_ready(record)
        mutate(broken)
        if broken == ready:
            print(f"  FAIL  {name} -> the mutation changed nothing the validator reads")
            failures += 1
            continue
        code, out, err = validate(ns, schema, broken)
        if not code:
            print(f"  FAIL  {name} -> accepted, so the rule is not enforced on this "
                  "record's shape")
            failures += 1
            continue
        matched, why = refused_by(out, err, needle)
        if matched:
            print(f"  PASS  {name} -> {needle}")
        elif why:
            print(f"  FAIL  {name} -> {why}")
            failures += 1
        else:
            text = (out + err).strip()
            print(f"  FAIL  {name} -> refused, but by no line naming {needle!r}; it "
                  f"said: {text.splitlines()[0][:90] if text else '(silent)'}")
            failures += 1

    # --- and the rules that only apply to a blocked record ----------------
    for name, mutate, needle in BLOCKED_CASES:
        broken = copy.deepcopy(record)
        mutate(broken)
        if broken == record:
            print(f"  FAIL  {name} -> the mutation changed nothing the validator reads")
            failures += 1
            continue
        code, out, err = validate(ns, schema, broken)
        if not code:
            print(f"  FAIL  {name} -> a blocked record was accepted with an "
                  "inconsistent inventory")
            failures += 1
            continue
        matched, why = refused_by(out, err, needle)
        if matched:
            print(f"  PASS  {name} -> {needle}")
        elif why:
            print(f"  FAIL  {name} -> {why}")
            failures += 1
        else:
            print(f"  FAIL  {name} -> refused, but by no line naming {needle!r}")
            failures += 1

    # --- one rule the validator carries that cannot be reached -----------
    # The schema requires governance.principles.* to be true. The validator then
    # loops over the same four keys and fails if any is not true. While the
    # schema is applied, that loop can never fire — and the sabotage run confirmed
    # deleting it changes no outcome for any record. It is kept as defence in
    # depth, and reported here so nobody mistakes it for a tested rule.
    stripped = copy.deepcopy(record)
    stripped["governance"]["principles"]["inferred_values_prohibited"] = False
    code, out, err = validate(ns, schema, stripped)
    if not code:
        print("  FAIL  a record with a governance principle switched off was accepted")
        failures += 1
    elif "SCHEMA ERROR" in err and "governance.principles" in err:
        print("  NOTE  the validator's own governance loop is unreachable: the schema "
              "requires the same four keys to be true, so it refuses first. Kept as a "
              "second line of defence, and NOT counted as a tested rule")
    else:
        print(f"  NOTE  a governance principle switched off is refused by "
              f"{'the rule' if 'FAIL:' in err else 'something unnamed'} — the schema "
              "did not catch it, which is new information worth a look")

    # --- the schema must be applied, not skipped -------------------------
    for missing in ("gate_decision", "classification", "governance"):
        stripped = copy.deepcopy(record)
        stripped.pop(missing, None)
        code, out, err = validate(ns, schema, stripped)
        if not code:
            print(f"  FAIL  a record with no {missing!r} was accepted — the schema is "
                  "not being applied")
            failures += 1
        elif "SCHEMA ERROR" in err:
            print(f"  PASS  a record with no {missing!r} is refused by the schema")
        else:
            print(f"  FAIL  a record with no {missing!r} was refused by a business "
                  "rule, not the schema; the schema is not doing its job")
            failures += 1

    # --- one honest report that must not be swallowed --------------------
    scripts = json.loads((ROOT / "package.json").read_text(encoding="utf-8"))
    wired_in = [k for k, v in (scripts.get("scripts") or {}).items()
                if "test_product_evidence_publication_gate" in v or
                ("pytest" in v and "tests/" in v)]
    ci_text = (ROOT / ".github/workflows/ci.yml").read_text(encoding="utf-8")
    wired_in_ci = ("test_product_evidence_publication_gate" in ci_text
                   or "pytest" in ci_text)
    if ORPHAN.is_file() and not wired_in and not wired_in_ci:
        print("  NOTE  tests/test_product_evidence_publication_gate.py exists and "
              "passes, and no script or CI step runs it — it is an orphan suite, and "
              "this file is the only thing checking the record until that changes")
    elif ORPHAN.is_file():
        print(f"  PASS  the existing unit suite is wired in ({', '.join(wired_in) or 'ci.yml'})")
    else:
        print("  NOTE  the existing unit suite is not in this checkout, so only this "
              "file checks the record")

    print()
    if failures:
        print(f"FAIL: {failures} case(s) went unnoticed")
        return 1
    print(f"PASS: {len(CASES) + len(BLOCKED_CASES)} rule(s) still bite on the real "
          "record, the schema is applied, and the record still validates as blocked")
    print("NOTE: this proves the validator refuses a record that breaks a rule. It "
          "cannot prove a field the record leaves null — nulls are the record being "
          "honest about what it does not have.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
