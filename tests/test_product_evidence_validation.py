import unittest

from scripts.validate_product_evidence import business_rule_errors


def verified():
    return {"status": "FULLY_VERIFIED", "verified": True}


def publishable_record():
    return {
        "product": {"product_name": "Test Serum", "sku": "TEST001", "gtin": "4006381333931"},
        "classification": {"primary_status": "PUBLISH_READY", "blockers": []},
        "gate_decision": {"publishable": True, "gate_status": "PUBLISH_READY"},
        "publishing": {"gate": "OPEN"},
        "images": {
            "images_verified": True,
            "primary_image": {"verification": verified()},
            "gallery": [{"verification": verified()}],
        },
        "supplier": {
            "supplier_name": "Verified Supplier",
            "supplier_verified": True,
            "invoice": {
                "invoice_number": "INV-001",
                "invoice_date": "2026-11-01",
                "invoice_file": "evidence/invoice.pdf",
                "verification": verified(),
            },
        },
        "inventory": {
            "stock_state": "IN_STOCK",
            "available_quantity": 10,
            "stock_verified": True,
            "stock_report": {"file": "evidence/stock.csv", "verification": verified()},
        },
        "cost": {
            "unit_cost": 100.0,
            "currency": "EGP",
            "cost_verified": True,
            "verification": verified(),
        },
        "gtin_policy": {"required_for_target_platform": True},
        "gtin_verification": {
            "gtin_value": "4006381333931",
            "verification_level": "FULLY_VERIFIED",
            "final_verification": verified(),
        },
        "governance": {"principles": {
            "evidence_must_reflect_observed_state": True,
            "unknown_values_must_be_null": True,
            "inferred_values_prohibited": True,
            "synthetic_values_prohibited": True,
        }},
    }


class ProductEvidencePolicyTests(unittest.TestCase):
    def test_complete_publishable_record_passes(self):
        self.assertEqual(business_rule_errors(publishable_record()), [])

    def test_empty_blockers_do_not_replace_missing_evidence(self):
        record = publishable_record()
        record["supplier"] = {}
        errors = business_rule_errors(record)
        self.assertTrue(any("BR007 SUPPLIER_EVIDENCE_REQUIRED" in e for e in errors))

    def test_required_gtin_must_exist_and_match(self):
        record = publishable_record()
        record["product"]["gtin"] = None
        errors = business_rule_errors(record)
        self.assertTrue(any("BR001 GTIN_REQUIRED_FOR_PUBLISH" in e for e in errors))

    def test_gallery_reference_only_image_blocks_verified_set(self):
        record = publishable_record()
        record["images"]["gallery"][0]["verification"] = {
            "status": "REFERENCE_FOUND", "verified": False
        }
        errors = business_rule_errors(record)
        self.assertTrue(any("gallery[0]" in e for e in errors))

    def test_unverified_primary_image_blocks_publish_ready(self):
        record = publishable_record()
        record["images"]["primary_image"]["verification"] = {
            "status": "REFERENCE_FOUND", "verified": False
        }
        errors = business_rule_errors(record)
        self.assertTrue(any("BR006 IMAGE_EVIDENCE_REQUIRED" in e for e in errors))

    def test_missing_stock_evidence_blocks_publish_ready(self):
        record = publishable_record()
        record["inventory"]["stock_verified"] = False
        errors = business_rule_errors(record)
        self.assertTrue(any("BR008 STOCK_EVIDENCE_REQUIRED" in e for e in errors))

    def test_missing_cost_evidence_blocks_publish_ready(self):
        record = publishable_record()
        record["cost"]["unit_cost"] = None
        errors = business_rule_errors(record)
        self.assertTrue(any("BR009 COST_EVIDENCE_REQUIRED" in e for e in errors))


if __name__ == "__main__":
    unittest.main()
