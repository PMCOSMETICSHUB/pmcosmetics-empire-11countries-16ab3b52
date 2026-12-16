#!/usr/bin/env python3
"""Prove the two new config guards actually fail on bad input.

`ops/check_config_consistency.py` is the gate that keeps every config file
saying the same thing. A gate nobody has ever seen fail is a guess. This test
feeds it the exact contradictions that were live in the repository and asserts
it rejects them, then feeds it the corrected values and asserts it accepts them.

    python3 ops/test_config_guards.py

Read-only: it never writes a config file. Exit 0 = every assertion held.
"""
from __future__ import annotations

import copy
import importlib.util
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
MODULE_PATH = ROOT / "ops" / "check_config_consistency.py"


def load_module():
    spec = importlib.util.spec_from_file_location("consistency", MODULE_PATH)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def base_files() -> dict:
    """A minimal but real slice of the config files the guards read."""
    return {
        "auth-identity.json": {"allowedEmails": ["shukrypeter79@gmail.com", "shukrypeter102@gmail.com"]},
        "empire-unified-registry.json": {},
        "live-sync-snapshot.json": {},
        "unified-publication-manifest.json": {},
        "account-integration-matrix.json": {"currentEmpireAuthAllowlist": ["shukrypeter79@gmail.com", "shukrypeter102@gmail.com"]},
        "gmail-registration-hub-2026-10-03.json": {
            "registrationHub": {"primary": "shukrypeter79@gmail.com", "secondary": "shukrypeter102@gmail.com"},
            "roleAssignment": {"shukrypeter79@gmail.com": "primary", "shukrypeter102@gmail.com": "engineering"},
        },
        "marketplace-insertion-2026-10-03.json": {
            "primaryEmail": "shukrypeter79@gmail.com",
            "secondaryEmail": "shukrypeter102@gmail.com",
        },
    }


def main() -> int:
    module = load_module()
    real_hub = json.loads((ROOT / "config/gmail-registration-hub-2026-10-03.json").read_text(encoding="utf-8"))
    real_store = json.loads((ROOT / "config/store-platform-account-registry.json").read_text(encoding="utf-8"))
    results: list[tuple[str, bool, bool]] = []

    def case(label: str, expect_problems: bool, problems: list[str], only: str | None = None) -> None:
        # only= narrows the assertion to the guard under test, so the minimal
        # fixture's other deliberately-empty files do not add noise.
        relevant = [p for p in problems if only is None or only in p]
        results.append((label, expect_problems, bool(relevant)))

    # 1. The registration hub copied the primary into `secondary`.
    files = base_files()
    files["gmail-registration-hub-2026-10-03.json"]["registrationHub"]["secondary"] = "shukrypeter79@gmail.com"
    module.problems = []
    module.check_allowlist(files)
    case("hub secondary duplicated from primary -> FAIL", True, module.problems)

    # 2. The registration hub named only one identity's role.
    files = base_files()
    files["gmail-registration-hub-2026-10-03.json"]["roleAssignment"] = {"shukrypeter79@gmail.com": "both"}
    module.problems = []
    module.check_allowlist(files)
    case("hub roleAssignment missing an identity -> FAIL", True, module.problems)

    # 3. The corrected hub passes.
    files = base_files()
    module.problems = []
    module.check_allowlist(files)
    case("corrected hub -> PASS", False, module.problems)

    # 4. The store registry published 73 blocked next to 1 ready, which counted
    #    the ready product twice and contradicted the 73-record total.
    files = base_files()
    files["store-platform-account-registry.json"] = {"catalogSync": {
        "publishReadyProducts": module.READY_COUNT,
        "publishReadySkus": list(module.READY_SKUS),
        "blockedProducts": module.BLOCKED + 1,
    }}
    module.problems = []
    module.check_products(files)
    case("store registry blocked=74 -> FAIL", True, module.problems, only="store-platform-account-registry")

    # 5. The corrected store registry passes.
    files = base_files()
    files["store-platform-account-registry.json"] = {"catalogSync": {
        "publishReadyProducts": module.READY_COUNT,
        "publishReadySkus": list(module.READY_SKUS),
        "blockedProducts": module.BLOCKED,
    }}
    module.problems = []
    module.check_products(files)
    case("store registry blocked=73 -> PASS", False, module.problems, only="store-platform-account-registry")

    # 5b. A config that still advertises a publish-ready SKU while the record is
    #     blocked must fail. This is the exact shape of the bug that shipped.
    files = base_files()
    files["store-platform-account-registry.json"] = {"catalogSync": {
        "publishReadyProducts": 1,
        "publishReadySkus": ["DERMAELLE007"],
        "blockedProducts": module.BLOCKED,
    }}
    module.problems = []
    module.check_products(files)
    case("store registry claims 1 ready DERMAELLE007 -> FAIL", True, module.problems,
         only="store-platform-account-registry")

    # 6a. The marketplace sheet copied the primary into `secondaryEmail`.
    files = base_files()
    files["marketplace-insertion-2026-10-03.json"]["secondaryEmail"] = "shukrypeter79@gmail.com"
    module.problems = []
    module.check_allowlist(files)
    case("marketplace sheet secondary=primary -> FAIL", True, module.problems)

    # 6b. The corrected marketplace sheet passes.
    files = base_files()
    module.problems = []
    module.check_allowlist(files)
    case("corrected marketplace sheet -> PASS", False, module.problems)

    # 7. The two real files on disk are the corrected ones, not the broken ones.
    hub_secondary = real_hub["registrationHub"]["secondary"]
    store_blocked = real_store["catalogSync"]["blockedProducts"]
    real_insertion = json.loads((ROOT / "config/marketplace-insertion-2026-10-03.json").read_text(encoding="utf-8"))
    on_disk_ok = (
        hub_secondary == "shukrypeter102@gmail.com"
        and store_blocked == module.BLOCKED
        and real_insertion["secondaryEmail"] == "shukrypeter102@gmail.com"
    )
    results.append(("files on disk hold the corrected values", True, on_disk_ok))

    # 8. The publish-ready count is DERIVED from the evidence records, not hardcoded.
    #    This is the regression that mattered: a constant READY_COUNT = 1 let the
    #    configs advertise one ready product while the record said publishable=false.
    ready_record = {
        "product": {"sku": "TEST-READY-1"},
        "classification": {"blockers": [], "primary_status": "PUBLISH_READY"},
        "gate_decision": {"publishable": True, "gate_status": "PUBLISH_READY"},
    }
    blocked_record = {
        "product": {"sku": "TEST-BLOCKED-1"},
        "classification": {"blockers": ["CRITICAL: cost above market"], "primary_status": "BLOCKED_COST"},
        "gate_decision": {"publishable": False, "gate_status": "BLOCKED_PENDING_EVIDENCE"},
    }
    results.append(("a certified record is counted publish-ready", True, module.is_publish_ready(ready_record)))
    results.append(("a blocked record is not counted publish-ready", True, not module.is_publish_ready(blocked_record)))
    results.append(("no blocker-less-but-unpublishable record slips through", True,
                    not module.is_publish_ready({"product": {"sku": "X"}, "classification": {"blockers": []},
                                                 "gate_decision": {"publishable": False, "gate_status": "PUBLISH_READY"}})))

    # 9. The blockers on the real DERMAELLE007 record keep it out of the ready set.
    real_record = (ROOT / "evidence/DERMAELLE007/evidence-record.yaml")
    import yaml  # noqa: PLC0415 - only needed for this assertion
    real_ready = module.is_publish_ready(yaml.safe_load(real_record.read_text(encoding="utf-8")))
    results.append(("DERMAELLE007 record is not publish-ready on disk", True, not real_ready))
    results.append(("derived ready count is 0 on disk", True, module.READY_COUNT == 0))
    results.append(("derived ready SKU list is empty on disk", True, module.READY_SKUS == []))

    # 10. The account registry: the defect the 2026-12-11 email review found. The matrix
    #     listed four of the six addresses the owner's phone shows, auth-identity.json
    #     allowed two of them to log in, and no check compared the two sets.
    def account_files() -> dict:
        files = base_files()
        files["auth-identity.json"]["allowedEmails"] = [
            "shukrypeter79@gmail.com", "shukrypeter102@gmail.com"]
        files["account-integration-matrix.json"]["accounts"] = [
            {"email": "shukrypeter79@gmail.com", "role": "primary", "loginAllowed": True,
             "recommendedEmpireRole": "primary",
             "verifiedIntegrations": [{"service": "Shopify", "status": "connected_verified"}]},
            {"email": "shukrypeter102@gmail.com", "role": "engineering", "loginAllowed": True,
             "recommendedEmpireRole": "engineering",
             "verifiedIntegrations": [{"service": "GitHub", "status": "connected_verified"}]},
            {"email": "pmcosmeticshub@gmail.com", "role": "brand-and-data-owner",
             "loginAllowed": False, "recommendedEmpireRole": "ownership only",
             "verifiedIntegrations": []},
        ]
        files["account-integration-matrix.json"]["identityEvidence"] = {
            "measuredAt": "2026-12-11", "measuredBy": "a test",
            "organisation": {"adminMembers": ["a", "b"]},
            "githubCommitAuthorship": {"email": "shukrypeter102@gmail.com"},
        }
        files["empire-unified-registry.json"] = {
            "identities": {"allowedEmails": ["shukrypeter79@gmail.com", "shukrypeter102@gmail.com"]}}
        files["gmail-registration-hub-2026-10-03.json"]["channels"] = {
            "github": {"ownerIdentity": "shukrypeter102@gmail.com", "status": "registry-linked"}}
        # The file that NAMES the third address without attaching a service to it. Without
        # this the fixture proves nothing about the "named anywhere" half of the check: an
        # address nothing mentions is an address nobody has to account for.
        files["platform-identity.json"] = {"dataAssets": {"families": [
            {"id": "finance", "underAccount": "pmcosmeticshub@gmail.com"}]}}
        return files

    files = account_files()
    module.problems = []
    module.check_account_registry(files)
    case("account registry, coherent -> PASS", False, module.problems, only="account")

    files = account_files()
    files["account-integration-matrix.json"]["accounts"] = [
        a for a in files["account-integration-matrix.json"]["accounts"]
        if a["email"] != "pmcosmeticshub@gmail.com"]
    module.problems = []
    module.check_account_registry(files)
    case("an address an identity file names is missing from the registry -> FAIL", True,
         module.problems, only="does not list")

    files = account_files()
    for entry in files["account-integration-matrix.json"]["accounts"]:
        if entry["email"] == "pmcosmeticshub@gmail.com":
            entry["loginAllowed"] = True
    module.problems = []
    module.check_account_registry(files)
    case("loginAllowed true while auth refuses the address -> FAIL", True, module.problems,
         only="loginAllowed")

    files = account_files()
    files["gmail-registration-hub-2026-10-03.json"]["channels"]["github"]["ownerIdentity"] = \
        "shukrypeter79@gmail.com"
    module.problems = []
    module.check_account_registry(files)
    case("hub and matrix name different GitHub owners -> FAIL", True, module.problems, only="github")

    files = account_files()
    files["account-integration-matrix.json"].pop("identityEvidence")
    module.problems = []
    module.check_account_registry(files)
    case("an ownership claim with no recorded measurement -> FAIL", True, module.problems,
         only="identityEvidence")

    files = account_files()
    for entry in files["account-integration-matrix.json"]["accounts"]:
        entry.pop("loginAllowed", None)
    module.problems = []
    module.check_account_registry(files)
    case("an account that never says whether it may log in -> FAIL", True, module.problems,
         only="loginAllowed")

    # And the real files on disk pass it, which is the point of correcting them.
    real_files = {}
    for _name in ("account-integration-matrix.json", "auth-identity.json",
                  "empire-unified-registry.json", "gmail-registration-hub-2026-10-03.json",
                  "live-sync-snapshot.json", "marketplace-insertion-2026-10-03.json",
                  "platform-identity.json", "store-platform-account-registry.json",
                  "unified-publication-manifest.json"):
        real_files[_name] = json.loads((ROOT / "config" / _name).read_text(encoding="utf-8"))
    module.problems = []
    module.check_account_registry(real_files)
    case("the real config files pass the account registry check", False, module.problems, only="")

    failed = 0
    for label, expected, actual in results:
        ok = expected == actual
        failed += 0 if ok else 1
        verdict = "OK" if ok else "WRONG"
        print(f"  {label:<48} -> {'problems' if actual else 'clean':9} expected {'problems' if expected else 'clean':9} {verdict}")

    total = len(results)
    if failed:
        print(f"FAIL: {failed}/{total} guard assertion(s) wrong")
        return 1
    print(f"PASS: {total}/{total} config-guard assertions held")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
