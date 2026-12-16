# Manus Catalog Intake — PM Cosmetics Hub

Single canonical intake document. The former lowercase duplicate
`docs/manus-catalog-intake.md` collided with this file on case-insensitive
filesystems (macOS/iOS) and has been reduced to a pointer; its content lives
here.

## Source

- Manus workspace/store: https://pmcosmetics-jn8vylmg.manus.space/
- User-reported catalog size: **more than 2,000 products**.
- Verification status: **candidate source / not machine-verified** — there is no
  Manus connector in this environment, so no count from Manus has ever been
  independently confirmed. Treat 2,000+ as an owner report, not a measurement.

## Import contract

A Manus catalog is accepted through `POST /api/manus/import` as a direct JSON
body, or through a configured HTTPS JSON feed. Exports as JSON, CSV or XLSX are
acceptable; the intake process preserves the original source values and creates
a stable source record per row.

Expected shapes:

```json
[ { "sku": "123", "name": "Product", "barcode": "..." } ]
```

or:

```json
{ "products": [ { "sku": "123", "name": "Product" } ] }
```

Required identity per record: `sku` and product `name`. The adapter reports
invalid records and duplicate SKUs and never marks a product publishable.

For a 2,000+ item catalog use the configured feed and a dry-run first. The
adapter is capped at 10,000 records per run by default.

To connect a live feed, set `MANUS_PRODUCTS_URL` and, when required,
`MANUS_API_TOKEN` in the deployment secret store. No Manus credential is
configured in this repository and none is guessed.

### Preferred identity fields

- Product Name
- Brand
- Size / Variant
- SKU
- GTIN / Barcode
- Category
- Country / Market
- Source URL or Manus record ID

### Evidence fields required before publication

- Product Image URL / asset
- PM Stock quantity or stock evidence
- Supplier / batch / expiry when applicable
- Cost EGP
- Retail Price EGP
- Verification Date
- Evidence Source

## Safety gates

1. Do not invent SKU, GTIN, stock, cost, image, or price.
2. Deduplicate by GTIN first; then SKU; then normalized Brand + Product Name + Size/Variant.
3. Conflicts remain Needs Review.
4. Manus import is **staging only**; it does not publish to Shopify, Noon, Amazon, or Jumia.
5. Only records that pass PM evidence validation can move to Publish-Ready.

## Target flow

Manus export → Intake/Staging → Normalize → Deduplicate → Identity QA →
Airtable Candidate/Needs Review → Evidence Gate → Pilot → Verify → Channel Sync.
