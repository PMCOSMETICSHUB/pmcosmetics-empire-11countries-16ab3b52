#!/usr/bin/env python3
"""Validate PM Cosmetics Product Evidence records against schema and publication policy."""
import argparse
import json
import math
import sys
from datetime import date, datetime
from pathlib import Path

import yaml
from jsonschema import Draft202012Validator, FormatChecker


def fail(message):
    print(f"FAIL: {message}", file=sys.stderr)
    raise SystemExit(1)


def is_verified(evidence):
    return (
        isinstance(evidence, dict)
        and evidence.get("status") == "FULLY_VERIFIED"
        and evidence.get("verified") is True
    )


def is_finite_nonnegative_number(value):
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return False
    try:
        return value >= 0 and math.isfinite(value)
    except OverflowError:
        return False


def is_valid_snapshot_date(value):
    """Accept a YAML date or a canonical YYYY-MM-DD string, never a timestamp."""
    if isinstance(value, datetime):
        return False
    if isinstance(value, date):
        return True
    if not isinstance(value, str):
        return False
    try:
        return date.fromisoformat(value).isoformat() == value
    except ValueError:
        return False


def calculate_gs1_mod10_check_digit(gtin):
    """Calculate the GS1 Mod-10 check digit for an 8/12/13/14-digit GTIN."""
    if not isinstance(gtin, str) or len(gtin) not in (8, 12, 13, 14) or not gtin.isdigit():
        return None
    payload = gtin[:-1]
    weighted_sum = sum(
        int(digit) * (3 if (len(payload) - index) % 2 == 1 else 1)
        for index, digit in enumerate(payload)
    )
    return str((-weighted_sum) % 10)


def require_gtin_evidence(record, record_path):
    product_gtin = (record.get("product") or {}).get("gtin")
    gtin_evidence = record.get("gtin_verification") or {}
    verified_gtin = gtin_evidence.get("gtin_value")
    final = gtin_evidence.get("final_verification") or {}
    checksum = gtin_evidence.get("checksum") or {}
    fmt = gtin_evidence.get("format") or {}
    calculated_digit = calculate_gs1_mod10_check_digit(verified_gtin)

    if (
        not isinstance(product_gtin, str)
        or not product_gtin
        or product_gtin != verified_gtin
        or calculated_digit is None
        or gtin_evidence.get("verification_level") != "FULLY_VERIFIED"
        or final.get("status") != "FULLY_VERIFIED"
        or final.get("verified") is not True
        or checksum.get("algorithm") != "GS1_MOD10"
        or checksum.get("checksum_valid") is not True
        or checksum.get("calculated_check_digit") != calculated_digit
        or checksum.get("actual_check_digit") != verified_gtin[-1]
        or calculated_digit != verified_gtin[-1]
        or fmt.get("numeric_only") is not True
        or fmt.get("length_valid") is not True
        or fmt.get("detected_length") != len(verified_gtin)
    ):
        fail(
            f"{record_path}: BR001 GTIN_REQUIRED_FOR_PUBLISH: matching product/evidence GTIN "
            "must pass a recomputed GS1 Mod-10 checksum and FULLY_VERIFIED evidence."
        )


def require_publish_evidence(record, record_path):
    """A publish-ready record must prove each critical operational input."""
    images = record.get("images") or {}
    primary = images.get("primary_image") or {}
    primary_verification = primary.get("verification") or {}
    gallery = images.get("gallery") or []

    if images.get("images_verified") is not True or not is_verified(primary_verification):
        fail(f"{record_path}: BR006 IMAGE_EVIDENCE_REQUIRED: primary image must be FULLY_VERIFIED.")
    for index, image in enumerate(gallery):
        if not isinstance(image, dict) or not is_verified(image.get("verification")):
            fail(
                f"{record_path}: BR006 IMAGE_EVIDENCE_REQUIRED: "
                f"gallery image {index} must be FULLY_VERIFIED."
            )

    supplier = record.get("supplier") or {}
    invoice = supplier.get("invoice") or {}
    if (
        not isinstance(supplier.get("supplier_name"), str)
        or not supplier.get("supplier_name").strip()
        or supplier.get("supplier_verified") is not True
        or not isinstance(invoice.get("invoice_number"), str)
        or not invoice.get("invoice_number").strip()
        or not is_valid_snapshot_date(invoice.get("invoice_date"))
        or not isinstance(invoice.get("invoice_file"), str)
        or not invoice.get("invoice_file").strip()
        or not is_verified(invoice.get("verification"))
    ):
        fail(f"{record_path}: BR007 SUPPLIER_EVIDENCE_REQUIRED: verified supplier and invoice evidence are required.")

    inventory = record.get("inventory") or {}
    stock_report = inventory.get("stock_report") or {}
    if (
        inventory.get("stock_state") in (None, "UNKNOWN")
        or inventory.get("stock_verified") is not True
        or isinstance(inventory.get("available_quantity"), bool)
        or not isinstance(inventory.get("available_quantity"), int)
        or inventory.get("available_quantity") < 0
        or not isinstance(stock_report.get("file"), str)
        or not stock_report.get("file").strip()
        or not is_valid_snapshot_date(stock_report.get("snapshot_date"))
        or not is_verified(stock_report.get("verification"))
    ):
        fail(
            f"{record_path}: BR008 STOCK_EVIDENCE_REQUIRED: verified stock evidence "
            "with a valid snapshot_date (YYYY-MM-DD) is required."
        )

    cost = record.get("cost") or {}
    unit_cost = cost.get("unit_cost")
    if (
        cost.get("cost_verified") is not True
        or not is_finite_nonnegative_number(unit_cost)
        or not isinstance(cost.get("currency"), str)
        or not cost.get("currency").strip()
        or not is_verified(cost.get("verification"))
    ):
        fail(f"{record_path}: BR009 COST_EVIDENCE_REQUIRED: finite verified unit cost and currency are required.")


def validate_record(record_path, schema):
    raw = Path(record_path).read_text(encoding="utf-8")
    try:
        record = yaml.safe_load(raw)
    except yaml.YAMLError as exc:
        fail(f"{record_path}: YAML parse error: {exc}")
    if not isinstance(record, dict):
        fail(f"{record_path}: record root must be an object.")

    validator = Draft202012Validator(schema, format_checker=FormatChecker())
    errors = sorted(validator.iter_errors(record), key=lambda e: list(map(str, e.absolute_path)))
    if errors:
        for error in errors:
            path = ".".join(map(str, error.absolute_path)) or "$"
            print(f"SCHEMA ERROR {record_path} {path}: {error.message}", file=sys.stderr)
        raise SystemExit(1)

    blockers = record.get("classification", {}).get("blockers", [])
    classification = record.get("classification", {})
    gate = record.get("gate_decision", {})
    images = record.get("images", {})
    primary = images.get("primary_image", {}).get("verification", {})
    gtin_final = record.get("gtin_verification", {}).get("final_verification", {})
    policy = record.get("gtin_policy", {})
    gtin_required = policy.get("required_for_target_platform")
    if gtin_required is None:
        gtin_required = policy.get("mandatory_by_default", False)

    publish_ready = (
        gate.get("gate_status") == "PUBLISH_READY"
        or gate.get("publishable") is True
        or classification.get("primary_status") == "PUBLISH_READY"
    )

    if gate.get("publishable") and blockers:
        fail(f"{record_path}: BR002 NO_BLOCKERS_ALLOWED: publishable=true while blockers are present.")
    if gate.get("publishable") and gate.get("gate_status") != "PUBLISH_READY":
        fail(f"{record_path}: publishable=true requires gate_status=PUBLISH_READY.")
    if gate.get("publishable") and record.get("publishing", {}).get("gate") == "CLOSED":
        fail(f"{record_path}: global publishing gate is CLOSED; record cannot be publishable.")

    if images.get("images_verified") is True:
        if not is_verified(primary):
            fail(f"{record_path}: BR003 IMAGE_INTEGRITY_REQUIRED: primary image flag/status mismatch.")
        for index, image in enumerate(images.get("gallery") or []):
            if not isinstance(image, dict) or not is_verified(image.get("verification")):
                fail(f"{record_path}: BR003 IMAGE_INTEGRITY_REQUIRED: gallery image {index} is not FULLY_VERIFIED.")
    if primary.get("verified") is True and primary.get("status") != "FULLY_VERIFIED":
        fail(f"{record_path}: primary image verified flag conflicts with verification status.")

    if gtin_final.get("verified") is True and gtin_final.get("status") != "FULLY_VERIFIED":
        fail(f"{record_path}: GTIN verified flag conflicts with verification status.")
    if gtin_required and publish_ready:
        require_gtin_evidence(record, record_path)

    if publish_ready:
        if blockers:
            fail(f"{record_path}: BR002 NO_BLOCKERS_ALLOWED: PUBLISH_READY cannot coexist with blockers.")
        if any(str(item).startswith("CRITICAL:") for item in blockers):
            fail(f"{record_path}: BR005 CRITICAL_BLOCKER_PRECEDENCE: critical blocker prevents publishing.")
        require_publish_evidence(record, record_path)

    inventory = record.get("inventory", {})
    if inventory.get("stock_state") == "UNKNOWN":
        for field in ("available_quantity", "reserved_quantity", "damaged_quantity"):
            if inventory.get(field) is not None:
                fail(f"{record_path}: BR004 UNKNOWN_VALUES_POLICY: inventory.{field} must be null when stock_state=UNKNOWN.")

    principles = record.get("governance", {}).get("principles", {})
    for key in (
        "evidence_must_reflect_observed_state",
        "unknown_values_must_be_null",
        "inferred_values_prohibited",
        "synthetic_values_prohibited",
    ):
        if principles.get(key) is not True:
            fail(f"{record_path}: governance.principles.{key} must be true.")

    print(
        f"PASS: {record_path} satisfies JSON Schema Draft 2020-12 and Product Evidence business rules. "
        f"Gate: {gate.get('gate_status')} | publishable={gate.get('publishable')} | blockers={len(blockers)}"
    )


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("records", nargs="+", help="One or more YAML/JSON evidence records")
    parser.add_argument("--schema", default="schemas/product-evidence-v3.1.schema.json")
    args = parser.parse_args()
    schema = json.loads(Path(args.schema).read_text(encoding="utf-8"))
    for record_path in args.records:
        validate_record(record_path, schema)


if __name__ == "__main__":
    main()
