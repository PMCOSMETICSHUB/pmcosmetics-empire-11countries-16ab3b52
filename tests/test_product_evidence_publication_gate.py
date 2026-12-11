import contextlib
import io
import json
import tempfile
import unittest
from pathlib import Path

import yaml

from scripts.validate_product_evidence import (
    calculate_gs1_mod10_check_digit,
    is_finite_nonnegative_number,
    is_valid_snapshot_date,
    require_gtin_evidence,
    validate_record,
)


ROOT = Path(__file__).resolve().parents[1]
SCHEMA = json.loads((ROOT / "schemas/product-evidence-v3.1.schema.json").read_text())


def verified():
    return {"status": "FULLY_VERIFIED", "verified": True}


def ready_record():
    return {
        "schema_version": "3.1",
        "product": {"product_name": "Evidence Test Serum", "sku": "TEST-001", "gtin": None},
        "classification": {"primary_status": "PUBLISH_READY", "blockers": []},
        "gate_decision": {"publishable": False, "gate_status": "PUBLISH_READY"},
        "governance": {
            "principles": {
                "evidence_must_reflect_observed_state": True,
                "unknown_values_must_be_null": True,
                "inferred_values_prohibited": True,
                "synthetic_values_prohibited": True,
            }
        },
        "images": {
            "images_verified": True,
            "primary_image": {"verification": verified()},
            "gallery": [],
        },
        "supplier": {
            "supplier_name": "Verified Supplier",
            "supplier_verified": True,
            "invoice": {
                "invoice_number": "INV-TEST-001",
                "invoice_date": "2026-11-05",
                "invoice_file": "evidence/invoice.pdf",
                "verification": verified(),
            },
        },
        "inventory": {
            "stock_state": "IN_STOCK",
            "available_quantity": 10,
            "stock_verified": True,
            "stock_report": {
                "file": "evidence/stock.csv",
                "snapshot_date": "2026-11-05",
                "verification": verified(),
            },
        },
        "cost": {
            "unit_cost": 100.0,
            "currency": "EGP",
            "cost_verified": True,
            "verification": verified(),
        },
        "publishing": {"gate": "CLOSED"},
        "gtin_policy": {"mandatory_by_default": False},
    }


class PublicationEvidenceGateTests(unittest.TestCase):
    def validate_fixture(self, record):
        with tempfile.NamedTemporaryFile("w", suffix=".yaml", encoding="utf-8") as handle:
            yaml.safe_dump(record, handle, sort_keys=False)
            handle.flush()
            validate_record(handle.name, SCHEMA)

    def test_gs1_mod10_known_valid_values(self):
        self.assertEqual(calculate_gs1_mod10_check_digit("4006381333931"), "1")
        self.assertEqual(calculate_gs1_mod10_check_digit("036000291452"), "2")
        self.assertEqual(calculate_gs1_mod10_check_digit("96385074"), "4")

    def test_gs1_mod10_rejects_invalid_format(self):
        self.assertIsNone(calculate_gs1_mod10_check_digit("12345678X"))
        self.assertIsNone(calculate_gs1_mod10_check_digit("123456789"))

    def test_gtin_claimed_valid_flag_cannot_override_bad_checksum(self):
        record = ready_record()
        record["product"]["gtin"] = "12345678"
        record["gtin_verification"] = {
            "gtin_value": "12345678",
            "verification_level": "FULLY_VERIFIED",
            "format": {"numeric_only": True, "length_valid": True, "detected_length": 8},
            "checksum": {
                "algorithm": "GS1_MOD10",
                "checksum_valid": True,
                "calculated_check_digit": "8",
                "actual_check_digit": "8",
            },
            "final_verification": verified(),
        }
        with self.assertRaises(SystemExit):
            require_gtin_evidence(record, "fixture.yaml")

    def test_cost_must_be_finite_and_nonnegative(self):
        for value in (float("nan"), float("inf"), float("-inf"), -0.01, True, "100"):
            with self.subTest(value=value):
                self.assertFalse(is_finite_nonnegative_number(value))
        self.assertTrue(is_finite_nonnegative_number(0))
        self.assertTrue(is_finite_nonnegative_number(100.25))

    def test_snapshot_date_must_be_a_real_iso_date(self):
        self.assertTrue(is_valid_snapshot_date("2026-11-05"))
        self.assertFalse(is_valid_snapshot_date("2026-02-30"))
        self.assertFalse(is_valid_snapshot_date("05/11/2026"))
        self.assertFalse(is_valid_snapshot_date(None))

    def test_publish_ready_is_checked_even_when_publishable_is_false(self):
        record = ready_record()
        record["images"]["images_verified"] = False
        with contextlib.redirect_stderr(io.StringIO()):
            with self.assertRaises(SystemExit):
                self.validate_fixture(record)

    def test_publish_ready_requires_dated_stock_evidence(self):
        record = ready_record()
        del record["inventory"]["stock_report"]["snapshot_date"]
        with contextlib.redirect_stderr(io.StringIO()):
            with self.assertRaises(SystemExit):
                self.validate_fixture(record)

    def test_publish_ready_requires_supplier_invoice_number_and_date(self):
        for field in ("invoice_number", "invoice_date"):
            record = ready_record()
            del record["supplier"]["invoice"][field]
            with self.subTest(field=field):
                with contextlib.redirect_stderr(io.StringIO()):
                    with self.assertRaises(SystemExit):
                        self.validate_fixture(record)

    def test_publish_ready_requires_verified_available_quantity(self):
        record = ready_record()
        del record["inventory"]["available_quantity"]
        with contextlib.redirect_stderr(io.StringIO()):
            with self.assertRaises(SystemExit):
                self.validate_fixture(record)

    def test_valid_publish_ready_evidence_passes_while_global_gate_is_closed(self):
        # Product evidence may be ready while the separate global publishing gate remains closed.
        self.validate_fixture(ready_record())


if __name__ == "__main__":
    unittest.main()
