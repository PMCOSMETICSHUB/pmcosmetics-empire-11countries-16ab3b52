import { createHash } from "node:crypto";

import { canonicalGtin, gs1CheckDigit, isValidGtin, normalizeSku } from "../server/lib/sku.mjs";

const LENGTHS = new Set([8, 12, 13, 14]);

const SOURCES = new Set(["manufacturer", "supplier", "packaging", "gs1"]);
const HASH = /^[a-f0-9]{64}$/i;
const hasText = (v) => typeof v === "string" && v.trim().length > 0;
const isDigits = (v) => typeof v === "string" && /^\d+$/.test(v);

export function calculateGs1CheckDigit(gtin) {
  const digit = gs1CheckDigit(gtin ?? "");
  return digit === "" ? null : digit;
}

export function isValidGs1Gtin(gtin) {
  return isDigits(gtin) && isValidGtin(gtin);
}

export function verifyEvidenceSha256(fileBytes, expectedHash) {
  if (!Buffer.isBuffer(fileBytes) || !HASH.test(expectedHash ?? "")) return false;
  const actualHash = createHash("sha256").update(fileBytes).digest("hex");
  return actualHash.toLowerCase() === expectedHash.toLowerCase();
}

function readGtin(record) {
  const candidates = [
    record?.gtin_value,
    record?.gtin?.text,
    record?.gtin
  ];
  const value = candidates.find((candidate) => hasText(candidate));
  return typeof value === "string" ? value.trim() : "";
}

function canonicalizeGtin(value) {
  const normalized = typeof value === "string" ? value.trim() : "";
  // Any 8/12/13/14-digit code becomes the 14-digit trade item; anything else is
  // kept verbatim so invalid values never collide by "looking numeric".
  return isDigits(normalized) && LENGTHS.has(normalized.length)
    ? canonicalGtin(normalized)
    : normalized;
}

function sameProduct(a, b) {
  if (a === b) return true;
  const aid = a?.source_record_id;
  const bid = b?.source_record_id;
  // If either record has a stable ID, require both IDs and an exact match.
  // Falling back to SKU with partial identity can hide duplicate GTINs.
  if (hasText(aid) || hasText(bid)) {
    return hasText(aid) && hasText(bid) && aid === bid;
  }
  const asku = a?.sku ?? a?.product?.sku;
  const bsku = b?.sku ?? b?.product?.sku;
  return hasText(asku) && hasText(bsku) && normalizeSku(asku) === normalizeSku(bsku);
}

export function evaluateGtinVerification(
  input = {},
  catalog = [],
  { required = false, catalogComplete = false, catalogSnapshotId = "" } = {}
) {
  const value = typeof input.gtin_value === "string" ? input.gtin_value.trim() : "";
  const numeric = isDigits(value);
  const lengthValid = LENGTHS.has(value.length);
  const formatValid = Boolean(value && numeric && lengthValid);
  const calculated = formatValid ? calculateGs1CheckDigit(value) : null;
  const actual = formatValid ? value.at(-1) : null;
  const checksumValid = formatValid && calculated === actual;
  const reasons = [];
  const warnings = [];

  if (!value && required) reasons.push("MISSING_GTIN");
  if (value && !numeric) reasons.push("NON_NUMERIC_GTIN");
  if (value && numeric && !lengthValid) reasons.push("INVALID_GTIN_LENGTH");
  if (formatValid && !checksumValid) reasons.push("INVALID_GTIN_CHECKSUM");

  const barcode = input.barcode ?? {};
  const scanResult = typeof barcode.barcode_scan_result === "string"
    ? barcode.barcode_scan_result.trim() : "";
  const scanned = Boolean(value && barcode.barcode_scan_verified === true
    && hasText(barcode.scanner_tool) && hasText(barcode.scan_timestamp)
    && scanResult === value);
  if (value && !scanned) reasons.push("BARCODE_SCAN_FAILED");

  const rows = Array.isArray(catalog) ? catalog : [];
  const currentProductPresent = rows.some((row) => sameProduct(row, input));
  const canonicalValue = canonicalizeGtin(value);
  const duplicates = rows.filter((row) => canonicalizeGtin(readGtin(row)) === canonicalValue
    && canonicalValue && !sameProduct(row, input));
  const snapshotComplete = catalogComplete === true
    && hasText(catalogSnapshotId) && currentProductPresent;
  const unique = snapshotComplete && duplicates.length === 0;
  if (value && duplicates.length > 0) reasons.push("DUPLICATE_GTIN");
  if (value && !snapshotComplete) reasons.push("CATALOG_UNIQUENESS_NOT_VERIFIED");

  const evidence = input.evidence ?? {};
  const sourceType = String(evidence.source_type ?? "").trim().toLowerCase();
  const sourceVerified = evidence.source_verified === true
    && SOURCES.has(sourceType)
    && (hasText(evidence.source_document) || hasText(evidence.source_url))
    && HASH.test(evidence.evidence_sha256 ?? "")
    && evidence.sha256_verified === true
    && hasText(evidence.verified_by) && hasText(evidence.verified_at);
  if (value && !sourceVerified) reasons.push("UNVERIFIED_GTIN_SOURCE");

  const manufacturer = input.manufacturer_validation ?? {};
  const brandMatch = manufacturer.brand_match === true;
  const productMatch = manufacturer.product_match === true;
  const packageMatch = manufacturer.package_size_match === true;
  if (value && !brandMatch) reasons.push("BRAND_MISMATCH");
  if (value && !productMatch) reasons.push("PRODUCT_MISMATCH");
  if (value && !packageMatch) reasons.push("PACKAGE_SIZE_MISMATCH");
  const manufacturerMatch = brandMatch && productMatch && packageMatch;

  let level = "UNVERIFIED";
  if (formatValid) level = "FORMAT_ONLY";
  if (checksumValid) level = "CHECKSUM_VALID";
  if (checksumValid && scanned) level = "BARCODE_SCANNED";
  if (checksumValid && scanned && sourceVerified && manufacturerMatch) level = "SOURCE_VERIFIED";
  if (checksumValid && scanned && sourceVerified && manufacturerMatch && unique) level = "FULLY_VERIFIED";

  const verified = Boolean(value && level === "FULLY_VERIFIED");
  const optionalMissing = !value && !required;
  if (optionalMissing) warnings.push("GTIN_NOT_REQUIRED_AND_NOT_PROVIDED");

  return {
    passed: optionalMissing || verified,
    required,
    gtin_value: value,
    format: { detected_length: value.length, length_valid: Boolean(value && lengthValid), numeric_only: numeric },
    checksum: { algorithm: "GS1_MOD10", calculated_check_digit: calculated, actual_check_digit: actual, checksum_valid: Boolean(checksumValid) },
    barcode: { barcode_scan_verified: scanned },
    catalog_checks: {
      unique_across_catalog: unique,
      catalog_snapshot_id: catalogSnapshotId || null,
      catalog_complete: snapshotComplete,
      current_product_present: currentProductPresent,
      duplicate_products_found: duplicates.map((row) => ({
        sku: row?.sku ?? row?.product?.sku ?? null,
        source_record_id: row?.source_record_id ?? null
      })),
      duplicate_gtin_found: duplicates.length > 0
    },
    manufacturer_validation: {
      brand_match: brandMatch, product_match: productMatch,
      package_size_match: packageMatch, source_verified: sourceVerified
    },
    checks: {
      gtin_present: Boolean(value),
      gtin_length_valid: Boolean(value && lengthValid),
      gtin_numeric_only: Boolean(value && numeric),
      gtin_checksum_passed: Boolean(value && checksumValid),
      gtin_barcode_scanned: scanned,
      gtin_unique_across_catalog: unique,
      gtin_source_verified: sourceVerified,
      gtin_manufacturer_match: manufacturerMatch,
      gtin_fully_verified: verified
    },
    verification_level: level,
    verified,
    blocking_reasons: reasons,
    warnings
  };
}
