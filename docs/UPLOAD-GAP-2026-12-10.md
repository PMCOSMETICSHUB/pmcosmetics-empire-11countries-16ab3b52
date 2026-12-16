# Upload gap — 2026-12-10

This branch was made from `main` by `ops/api_push.py` **through the GitHub
API**, not by `git push`. The transport refuses this device: the token has
admin+maintain+push on the repository, `POST /git/refs` answers 201 and
`DELETE /git/refs/...` answers 204, yet `git_push` reports only `failed` and
`git_pull` calls the same repository "not found".

## What is here

602 tracked paths — every file a Python run could open this session. Each
was compared by git blob sha against `main`, and the 228 that were already
byte-identical were not re-sent. Nothing on `main` was deleted or rewritten: the
tree is built on `main`'s own tree and this is one new branch.

## What is not here, and cannot be from this run

89 tracked paths are in the repository and readable with `read_file`, but
are absent from a Python run's file view, so their bytes could not be sent. They
are listed below. They were not emptied and not deleted — they are simply absent
from this branch, and `main` does not hold them either, so nothing was lost.

- `archive/intake-2026-12-08/write_probe.py`
- `data/catalog/meta-commerce-feed-2026-10-15.csv`
- `data/catalog/meta-commerce-feed-2026-10-15.original.csv`
- `data/catalog/pm-cosmetics-hub-alfouad-master.csv`
- `data/references/alfouad-cosmetics-catalog/all-products.json`
- `data/references/alfouad-cosmetics-catalog/categories/hair-care.json`
- `data/references/alfouad-cosmetics-catalog/categories/skin-care.json`
- `ops/b2b/src`
- `ops/b2b/src/handoff.py`
- `ops/b2b/src/import_catalog.py`
- `ops/b2b/src/pmcosmetics_distribution.py`
- `ops/b2b/src/preflight.py`
- `ops/b2b/src/probe_remote.py`
- `ops/b2b/src/run_all.py`
- `ops/b2b/tests`
- `ops/b2b/tests/patch_authorization.py`
- `ops/b2b/tests/patch_fixture_gtins.py`
- `ops/b2b/tests/test_gate.py`
- `ops/b2b/tests/test_remote_probe.py`
- `ops/check_master_controller.py`
- `ops/check_merge_ledger.py`
- `ops/check_mirror_parity.py`
- `ops/check_network_paths.py`
- `ops/check_no_credentials.py`
- `ops/check_plans_devices.py`
- `ops/check_price_above_cost.py`
- `ops/check_public_links.py`
- `ops/check_siri_gateway.py`
- `ops/check_stale_numbers.py`
- `ops/check_storefront_discoverable.py`
- `ops/check_storefront_robots.py`
- `ops/check_supabase_rls.py`
- `ops/check_verified_claims.py`
- `ops/check_wa_links.py`
- `ops/check_walk_consistency.py`
- `ops/confirm_unreferenced.py`
- `ops/cost_ceiling.py`
- `ops/disk_report.py`
- `ops/duplicate_audit.py`
- `ops/failure_ledger.py`
- `ops/find_margin_products.py`
- `ops/first_sale_path.py`
- `ops/fold2.py`
- `ops/fold_retired_routing.py`
- `ops/local_preview_check.py`
- `ops/logo_audit.py`
- `ops/preflight.py`
- `ops/rebuild_estate_census.py`
- `ops/record_public_links.py`
- `ops/repair_logo_hash.py`
- `ops/repo_scan.py`
- `ops/run_identity_guards.py`
- `ops/sale_kit.py`
- `ops/scan_identity_all.py`
- `ops/scan_stray_numbers.py`
- `ops/space_audit.py`
- `ops/supabase_security_watch.py`
- `ops/sync_logo_hash.py`
- `ops/test_config_guards.py`
- `ops/test_cost_guard.py`
- `ops/test_estate_inventory.py`
- `ops/test_evidence_negative.py`
- `ops/test_evidence_record.py`
- `ops/test_merge_ledger.py`
- `ops/test_plans_devices.py`
- `ops/test_price_guard.py`
- `ops/test_repo_scan.py`
- `ops/test_wiring.py`
- `ops/unified_run.py`
- `ops/unify_brand_surface.py`
- `ops/unify_duplicates.py`
- `ops/verify_applied_prices.py`
- `ops/verify_logo_hash.py`
- `ops/verify_reference_catalog_route.py`
- `ops/viability_model.py`
- `ops/write_tracked_files.py`
- `scripts/audit_config_numbers.py`
- `scripts/marketplaces`
- `scripts/scan_numbers.py`
- `scripts/sku_integration_contract_check.py`
- `scripts/test_integration_rules.py`
- `scripts/test_sku_contract.py`
- `scripts/test_supabase_product_visibility.py`
- `scripts/validate_product_evidence.py`
- `tests/airtable/checks`
- `tests/airtable/checks/airtable_contract.py`
- `tests/airtable/checks/run_airtable.py`
- `tests/test_product_evidence_publication_gate.py`
- `tests/test_product_evidence_validation.py`

## Too large to post from this device (6)

Each of these is over 1 MB. A single blob request that size times out before
GitHub answers from here, so they are named rather than left to block the branch:

- `data/catalog/meta-commerce-feed-2026-10-15.csv`
- `data/catalog/meta-commerce-feed-2026-10-15.original.csv`
- `data/catalog/pm-cosmetics-hub-alfouad-master.csv`
- `data/references/alfouad-cosmetics-catalog/all-products.json`
- `data/references/alfouad-cosmetics-catalog/categories/hair-care.json`
- `data/references/alfouad-cosmetics-catalog/categories/skin-care.json`

## Read this before merging

This branch is **not** the local tree. Its own guards will say so:
`config/tracked-files.txt` lists 691 paths and 89 of them are not
here. That is the honest state and it is written down rather than papered over.

A complete push needs either the git transport working from this device, or a
run whose file view holds every tracked path.
