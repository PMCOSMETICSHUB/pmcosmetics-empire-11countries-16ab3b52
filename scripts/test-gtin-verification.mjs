import assert from "node:assert/strict";
import {
  calculateGs1CheckDigit,
  evaluateGtinVerification,
  isValidGs1Gtin,
  verifyEvidenceSha256
} from "./gtin-verification.mjs";

assert.equal(calculateGs1CheckDigit("4006381333931"), "1");
assert.equal(isValidGs1Gtin("4006381333931"), true);
assert.equal(isValidGs1Gtin("4006381333932"), false);
assert.equal(isValidGs1Gtin("123"), false);
assert.equal(isValidGs1Gtin("1234567A"), false);
assert.equal(verifyEvidenceSha256(Buffer.from("evidence"), "evidence"), false);

const evidenceBytes = Buffer.from("manufacturer-confirmation");
import { createHash } from "node:crypto";
const evidenceHash = createHash("sha256").update(evidenceBytes).digest("hex");
assert.equal(verifyEvidenceSha256(evidenceBytes, evidenceHash), true);
assert.equal(verifyEvidenceSha256(evidenceBytes, "0".repeat(64)), false);

const complete = {
  sku: "TEST001",
  source_record_id: "record-1",
  gtin_value: "4006381333931",
  barcode: {
    barcode_scan_result: "4006381333931",
    barcode_scan_verified: true,
    scanner_tool: "fixture-scanner",
    scan_timestamp: "2026-11-05T12:00:00Z"
  },
  evidence: {
    source_type: "manufacturer",
    source_document: "manufacturer-confirmation.pdf",
    evidence_sha256: evidenceHash,
    sha256_verified: true,
    source_verified: true,
    verified_by: "qa-test",
    verified_at: "2026-11-05T12:00:00Z"
  },
  manufacturer_validation: {
    brand_match: true,
    product_match: true,
    package_size_match: true
  }
};

const passed = evaluateGtinVerification(
  complete, [complete], { required: true, catalogComplete: true, catalogSnapshotId: "catalog-test-001" }
);
assert.equal(passed.passed, true);
assert.equal(passed.verified, true);
assert.equal(passed.verification_level, "FULLY_VERIFIED");
assert.deepEqual(passed.blocking_reasons, []);

const missingRequired = evaluateGtinVerification({ sku: "TEST002", gtin_value: "" }, [], { required: true });
assert.equal(missingRequired.passed, false);
assert.ok(missingRequired.blocking_reasons.includes("MISSING_GTIN"));

const missingOptional = evaluateGtinVerification({ sku: "TEST003", gtin_value: "" }, [], { required: false });
assert.equal(missingOptional.passed, true);
assert.equal(missingOptional.verified, false);
assert.ok(missingOptional.warnings.includes("GTIN_NOT_REQUIRED_AND_NOT_PROVIDED"));

const incompleteCatalog = evaluateGtinVerification(complete, [complete], { required: true });
assert.equal(incompleteCatalog.passed, false);
assert.ok(incompleteCatalog.blocking_reasons.includes("CATALOG_UNIQUENESS_NOT_VERIFIED"));

const duplicate = evaluateGtinVerification(complete, [
  complete,
  { sku: "OTHER001", source_record_id: "record-2", gtin: "4006381333931" }
], { required: true, catalogComplete: true, catalogSnapshotId: "catalog-test-002" });
assert.equal(duplicate.passed, false);
assert.ok(duplicate.blocking_reasons.includes("DUPLICATE_GTIN"));

// Same SKU does not mean same product when stable source IDs disagree.
const duplicateSameSku = evaluateGtinVerification(complete, [
  complete,
  { sku: "TEST001", source_record_id: "record-2", gtin: "4006381333931" }
], { required: true, catalogComplete: true, catalogSnapshotId: "catalog-test-same-sku-duplicate" });
assert.equal(duplicateSameSku.passed, false);
assert.ok(duplicateSameSku.blocking_reasons.includes("DUPLICATE_GTIN"));

// Partial identity must not fall back to SKU equality and hide a duplicate.
const duplicateMissingSourceId = evaluateGtinVerification(complete, [
  complete,
  { sku: "TEST001", gtin: "4006381333931" }
], { required: true, catalogComplete: true, catalogSnapshotId: "catalog-test-missing-source-id" });
assert.equal(duplicateMissingSourceId.passed, false);
assert.ok(duplicateMissingSourceId.blocking_reasons.includes("DUPLICATE_GTIN"));

// GTINs with different legal lengths must compare as the same 14-digit trade item.
const duplicateZeroPadded14 = evaluateGtinVerification(complete, [
  complete,
  { sku: "GTIN14-DUP", source_record_id: "record-14", gtin: "04006381333931" }
], { required: true, catalogComplete: true, catalogSnapshotId: "catalog-test-zero-padded-14" });
assert.equal(duplicateZeroPadded14.passed, false);
assert.ok(duplicateZeroPadded14.blocking_reasons.includes("DUPLICATE_GTIN"));

const duplicateShortForm = evaluateGtinVerification({
  ...complete,
  gtin_value: "04006381333931",
  barcode: {
    ...complete.barcode,
    barcode_scan_result: "04006381333931"
  }
}, [
  {
    ...complete,
    gtin_value: "04006381333931",
    barcode: { ...complete.barcode, barcode_scan_result: "04006381333931" }
  },
  { sku: "GTIN13-DUP", source_record_id: "record-13", gtin: "4006381333931" }
], { required: true, catalogComplete: true, catalogSnapshotId: "catalog-test-short-form" });
assert.equal(duplicateShortForm.passed, false);
assert.ok(duplicateShortForm.blocking_reasons.includes("DUPLICATE_GTIN"));

// Empty canonical aliases must not mask a populated legacy GTIN field.
const duplicateLegacyText = evaluateGtinVerification(complete, [
  complete,
  { sku: "LEGACY001", gtin_value: "", gtin: { text: "4006381333931" } }
], { required: true, catalogComplete: true, catalogSnapshotId: "catalog-test-legacy-text" });
assert.equal(duplicateLegacyText.passed, false);
assert.ok(duplicateLegacyText.blocking_reasons.includes("DUPLICATE_GTIN"));

const duplicateLegacyString = evaluateGtinVerification(complete, [
  complete,
  { sku: "LEGACY002", gtin_value: "", gtin: "4006381333931" }
], { required: true, catalogComplete: true, catalogSnapshotId: "catalog-test-legacy-string" });
assert.equal(duplicateLegacyString.passed, false);
assert.ok(duplicateLegacyString.blocking_reasons.includes("DUPLICATE_GTIN"));

const mismatch = evaluateGtinVerification({
  ...complete,
  barcode: { ...complete.barcode, barcode_scan_result: "4006381333932" }
}, [complete], { required: true, catalogComplete: true, catalogSnapshotId: "catalog-test-003" });
assert.equal(mismatch.passed, false);
assert.ok(mismatch.blocking_reasons.includes("BARCODE_SCAN_FAILED"));

const unverifiedHash = evaluateGtinVerification({
  ...complete,
  evidence: { ...complete.evidence, sha256_verified: false }
}, [complete], { required: true, catalogComplete: true, catalogSnapshotId: "catalog-test-004" });
assert.equal(unverifiedHash.passed, false);
assert.ok(unverifiedHash.blocking_reasons.includes("UNVERIFIED_GTIN_SOURCE"));

console.log("GTIN verification tests passed: GS1 Mod-10, format, scan match, computed SHA-256, catalog completeness/uniqueness, incomplete identity, legacy aliases, and required/optional policy.");
