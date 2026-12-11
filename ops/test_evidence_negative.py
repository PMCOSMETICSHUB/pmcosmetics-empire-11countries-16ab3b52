#!/usr/bin/env python3
"""Negative-space test for the evidence validator: what must never be accepted.

Why this file exists
--------------------
`check:price` names seven files and the branch held six after the last commit.
`ops/test_evidence_negative.py` is the sixth and never existed, so the chain
still stopped inside step 32 — one short of `test_wiring.py`, which was there all
along and passing.

`ops/test_evidence_record.py` asks "does the real record still validate, and do
the publish rules still bite on its shape". This file asks the opposite
question, and it is the one that catches a validator going quiet: **is there any
input that gets a PASS without deserving one** — an input that is not a record, a
record with nothing in it, a record that claims to be publishable while every
field it needs is null, or a run that dies with a traceback instead of a verdict.

A validator can pass a positive test while accepting rubbish. It cannot pass
this file while doing so.

What it pins down

  * a PASS line and a non-zero exit never happen together, and a non-zero exit
    always carries a verdict a human can act on — a rule code (BR0xx), a SCHEMA
    ERROR, or an explicit FAIL — never a bare traceback.
  * the validator refuses, without crashing: an empty file, YAML that is a list
    or a bare string, a record of the wrong schema version, and a record with no
    sections at all.
  * the one that matters commercially: a record that sets `publishable: true`
    while every operational input is null is refused. This is the shape a
    hurried edit produces, and it is exactly the shape a "green" validator would
    wave through.
  * the happy path still works, so the refusals above are attributable to what
    each case broke rather than to the validator refusing everything.

    python3 ops/test_evidence_negative.py

To point it at a checkout other than the one it sits in:

    PM_TEST_ROOT=/tmp/checkout python3 ops/test_evidence_negative.py

Reads the schema, the validator and the real record. Opens no socket. Writes
only to temporary files, never to the repository.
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
VALIDATOR = ROOT / "scripts" / "validate_product_evidence.py"
SCHEMA = ROOT / "schemas" / "product-evidence-v3.1.schema.json"
RECORD = ROOT / "evidence" / "DERMAELLE007" / "evidence-record.yaml"


def load_validator():
    for path, what in ((VALIDATOR, "the validator"), (SCHEMA, "the schema")):
        if not path.is_file():
            raise SystemExit(f"FAIL: {path} is missing — {what} cannot be exercised "
                             "by a file that is not there")
    ns = {"__file__": str(VALIDATOR), "__name__": "validate_product_evidence"}
    exec(compile(VALIDATOR.read_text(encoding="utf-8"), str(VALIDATOR), "exec"), ns)
    return ns


def load_schema() -> dict:
    return json.loads(SCHEMA.read_text(encoding="utf-8"))


def load_record() -> dict:
    if not RECORD.is_file():
        raise SystemExit(f"FAIL: {RECORD} is missing — the negative cases need a real "
                         "record to damage")
    data = yaml.safe_load(RECORD.read_text(encoding="utf-8"))
    if not isinstance(data, dict):
        raise SystemExit(f"FAIL: {RECORD} is not an object")
    return data


def run_on_text(ns, schema, text: str) -> tuple[int, str, str]:
    """Run the validator on raw file text, and report a crash as exit 4."""
    with tempfile.NamedTemporaryFile("w", suffix=".yaml", encoding="utf-8",
                                     delete=False) as handle:
        handle.write(text)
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
            except Exception as exc:  # noqa: BLE001
                code = 4
                err.write(f"CRASH {type(exc).__name__}: {exc}")
    finally:
        os.unlink(name)
    return code, out.getvalue(), err.getvalue()


def run_on_record(ns, schema, record) -> tuple[int, str, str]:
    return run_on_text(ns, schema,
                       yaml.safe_dump(record, sort_keys=False, allow_unicode=True))


def is_actionable(err: str, out: str) -> bool:
    """A verdict a human can act on: a rule code, a schema error, or a FAIL line."""
    text = out + err
    if "SCHEMA ERROR" in text:
        return True
    if "BR0" in text:
        return True
    return any(line.strip().startswith("FAIL") for line in text.splitlines())


def is_crash(err: str) -> bool:
    return err.strip().startswith("CRASH") or "Traceback (most recent call last)" in err


# --------------------------------------------------------------------------
# Inputs that are not records. None may be accepted.
# --------------------------------------------------------------------------
# (label, text, expects_a_root_complaint). The third element matters: coercing a
# list or a bare string to {} still ends in a non-zero exit, because the schema
# then refuses {}. So "it was refused" cannot tell the two paths apart — the case
# has to ask whether the refusal was about the file not being a record at all.
NON_RECORDS = [
    ("an empty file", "", True),
    ("a file of whitespace", "   \n\n\t\n", True),
    ("a YAML list", "- one\n- two\n", True),
    ("a bare string", "not a record at all\n", True),
    ("a number", "42\n", True),
    ("a mapping with no required section", "note: hello\n", False),
    ("a comment only", "# nothing here\n", False),
]

ROOT_COMPLAINTS = ("record root must be an object", "YAML parse error")


def main() -> int:
    ns = load_validator()
    schema = load_schema()
    record = load_record()
    failures = 0

    print("Evidence validator — nothing undeserving may be accepted")

    # --- 1. the validator still accepts the real record -------------------
    code, out, err = run_on_record(ns, schema, record)
    if code:
        print("FAIL: the real record no longer validates — the refusals below would "
              "then prove nothing:")
        print((err or out).strip()[:600])
        return 1
    print("  PASS  the real record is still accepted, so a refusal below is "
          "attributable to what the case broke")

    # --- 2. no PASS line may ever accompany a non-zero exit ---------------
    cases_run = 0
    for name, text, expects_root in NON_RECORDS:
        cases_run += 1
        code, out, err = run_on_text(ns, schema, text)
        if code == 0:
            print(f"  FAIL  {name} was accepted — a file that is not a record must "
                  "never validate")
            failures += 1
        elif is_crash(err):
            print(f"  FAIL  {name} crashed the validator instead of refusing it: "
                  f"{err.strip().splitlines()[0][:90]}")
            failures += 1
        elif not is_actionable(err, out):
            print(f"  FAIL  {name} was refused with nothing a reader can act on: "
                  f"{(out + err).strip()[:90]!r}")
            failures += 1
        elif expects_root and not any(c in err for c in ROOT_COMPLAINTS):
            print(f"  FAIL  {name} was refused, but not as 'this file is not a "
                  "record' — it was coerced into an empty record and refused for "
                  "something else, which is the same silence by a longer route")
            failures += 1
        elif expects_root:
            print(f"  PASS  {name} is refused as not a record, with a verdict, not a "
                  "crash")
        else:
            print(f"  PASS  {name} is refused by the schema with a verdict")

    # --- 3. a record that claims to be publishable with nothing in it -----
    # This is the shape a hurried edit produces: the gate flipped to open while
    # every operational input is still null. It must not slip through.
    hollow = {
        "schema_version": "3.1",
        "product": {"product_name": None, "sku": None, "gtin": None},
        "classification": {"primary_status": "PUBLISH_READY", "blockers": []},
        "gate_decision": {"publishable": True, "gate_status": "PUBLISH_READY"},
        "governance": {"principles": {
            "evidence_must_reflect_observed_state": True,
            "unknown_values_must_be_null": True,
            "inferred_values_prohibited": True,
            "synthetic_values_prohibited": True,
        }},
        "images": {"images_verified": True, "primary_image": {
            "verification": {"status": "FULLY_VERIFIED", "verified": True}}},
        "supplier": {"supplier_name": None, "supplier_verified": True,
                     "invoice": {"invoice_number": None, "invoice_date": None,
                                 "invoice_file": None,
                                 "verification": {"status": "FULLY_VERIFIED",
                                                  "verified": True}}},
        "inventory": {"stock_state": "IN_STOCK", "stock_verified": True,
                      "available_quantity": None,
                      "stock_report": {"file": None, "snapshot_date": None,
                                       "verification": {"status": "FULLY_VERIFIED",
                                                        "verified": True}}},
        "cost": {"unit_cost": None, "currency": None, "cost_verified": True,
                 "verification": {"status": "FULLY_VERIFIED", "verified": True}},
        "publishing": {"gate": "OPEN"},
        "gtin_policy": {"mandatory_by_default": False},
    }
    cases_run += 1
    code, out, err = run_on_record(ns, schema, hollow)
    if code == 0:
        print("  FAIL  a record with every operational input null was accepted as "
              "PUBLISH_READY — this is the exact shape that must never ship")
        failures += 1
    elif not is_actionable(err, out):
        print(f"  FAIL  the hollow publish-ready record was refused without a verdict: "
              f"{(out + err).strip()[:90]!r}")
        failures += 1
    else:
        first = next((line.strip() for line in (err + out).splitlines()
                      if "BR0" in line or "SCHEMA ERROR" in line or
                      line.strip().startswith("FAIL")), "")
        print(f"  PASS  a hollow PUBLISH_READY record is refused -> {first[:88]}")

    # --- 3b. a record the SCHEMA accepts and only a business rule refuses --
    # The case above is refused by the schema (None is not a string), which is
    # correct but insufficient: sabotaging require_publish_evidence left it
    # green. This record satisfies every shape the schema checks — a plausible
    # name, a SKU matching its pattern, an explicit null GTIN, a declared
    # blocker that is not CRITICAL — and declares itself PUBLISH_READY with no
    # images, no supplier, no inventory and no cost section at all. Only the
    # publish evidence rules can stop it, so this case is what proves they run.
    schema_shaped = {
        "schema_version": "3.1",
        "product": {"product_name": "Fixture Name", "sku": "FIXTURE-001",
                    "gtin": None},
        "classification": {"primary_status": "PUBLISH_READY", "blockers": []},
        "gate_decision": {"publishable": False,
                          "gate_status": "BLOCKED_PENDING_EVIDENCE"},
        "governance": {"principles": {
            "evidence_must_reflect_observed_state": True,
            "unknown_values_must_be_null": True,
            "inferred_values_prohibited": True,
            "synthetic_values_prohibited": True,
        }},
        "publishing": {"gate": "OPEN"},
        "gtin_policy": {"mandatory_by_default": False},
    }
    cases_run += 1
    code, out, err = run_on_record(ns, schema, schema_shaped)
    if code == 0:
        print("  FAIL  a PUBLISH_READY record with no images, supplier, stock or cost "
              "was accepted — the publish evidence rules are not running")
        failures += 1
    elif "SCHEMA ERROR" in err:
        print("  FAIL  the schema-shaped hollow record was refused by the schema, so "
              "this case no longer exercises the business rules")
        failures += 1
    elif "BR006" in err or "BR006" in out:
        print("  PASS  a schema-valid PUBLISH_READY record with no evidence is refused "
              "by BR006, so the publish evidence rules really run")
    else:
        print(f"  FAIL  it was refused, but not by the publish evidence rules: "
              f"{(out + err).strip()[:90]!r}")
        failures += 1

    # --- 4. the wrong schema version is refused --------------------------
    for bad_version in ("2.0", 3.1, None):
        cases_run += 1
        damaged = copy.deepcopy(record)
        damaged["schema_version"] = bad_version
        code, out, err = run_on_record(ns, schema, damaged)
        if code == 0:
            print(f"  FAIL  schema_version={bad_version!r} was accepted")
            failures += 1
        else:
            print(f"  PASS  schema_version={bad_version!r} is refused")

    # --- 5. a PASS line never accompanies a failure ----------------------
    # Cheap to state, expensive to be wrong about: a validator that printed PASS
    # and then exited 1 would train its reader to stop reading either one.
    printed_pass = False
    for name, text, _root in NON_RECORDS:
        code, out, err = run_on_text(ns, schema, text)
        if code and "satisfies JSON Schema" in out:
            print(f"  FAIL  {name} printed the success line and still exited {code}")
            failures += 1
            printed_pass = True
    if not printed_pass:
        print("  PASS  no refused input ever printed the success line")

    # --- 6. the success line still names what it checked -----------------
    code, out, _ = run_on_record(ns, schema, record)
    if "satisfies JSON Schema" not in out or "Gate:" not in out:
        print("  FAIL  the success line no longer names the schema and the gate, so a "
              "reader cannot tell what was actually checked")
        failures += 1
    else:
        print("  PASS  the success line names the schema and the resulting gate")

    print()
    if failures:
        print(f"FAIL: {failures} case(s) went unnoticed")
        return 1
    print(f"PASS: {cases_run} negative case(s) refused — the validator accepts nothing "
          "it has not been shown")
    print("NOTE: this proves the validator refuses bad input. It cannot prove it "
          "refuses every bad input; a rule nobody wrote is a rule nobody has.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
