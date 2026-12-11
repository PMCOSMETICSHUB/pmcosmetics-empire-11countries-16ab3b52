#!/usr/bin/env python3
"""Cross-file consistency gate for the Empire configuration.

Every config/*.json file in this repository describes the same Empire. This
checker loads them together and fails when two of them disagree about a fact
that has exactly one correct value.

It also writes config/canonical-state.json: one machine-readable snapshot
computed from the verified sources, so nothing downstream has to pick a file.

    python3 ops/check_config_consistency.py           # table + write snapshot
    python3 ops/check_config_consistency.py --json    # machine readable
    python3 ops/check_config_consistency.py --no-write

Exit 0 = every file agrees. Exit 1 = at least one contradiction.
Read-only apart from the generated snapshot. Opens no network connection.
"""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CONFIG = ROOT / "config"

BRAND = "PM COSMETICS HUB"
EMAIL = "shukrypeter79@gmail.com"


def _master_number() -> tuple[str, str]:
    """The master number, read from the file that owns it.

    This module hardcoded both forms of the master and then held
    platform-identity.json to that literal, so changing the owner's number meant
    editing the guard to agree with the change — the guard asserting its own copy
    of the rule instead of the rule. config/brand-identity.json is the owner's
    answer, so read it here and keep the number in exactly one place.
    """
    brand = json.loads((CONFIG / "brand-identity.json").read_text(encoding="utf-8"))
    master = brand["masterController"]
    return master["number"], master["international"]


LOCAL, INTL = _master_number()

def _git_remote_repo() -> str:
    """The repository name as the working copy's real git remote states it.

    The previous constant here was a hardcoded guess, so the guard compared the
    config against another copy of its own assumption and passed while every
    config pointed at a name GitHub answers 404 for. Read the remote instead;
    a guard that cannot see git falls back to the known-good name.
    """
    import subprocess

    try:
        url = subprocess.run(
            ["git", "remote", "get-url", "origin"],
            cwd=ROOT,
            capture_output=True,
            text=True,
            timeout=10,
            check=True,
        ).stdout.strip()
    except Exception:
        return "PMCOSMETICSHUB/pmcosmetics-empire-11countries-16ab3b52"
    url = url.removesuffix(".git")
    for sep in (":", "/"):
        if sep in url:
            tail = url.rsplit(sep, 1)[-1]
            if "/" in url:
                owner = url.rsplit("/", 2)[-2] if "/" in url.rsplit(sep, 1)[0] else ""
                # handle git@host:owner/repo
                parts = url.replace(":", "/").split("/")
                if len(parts) >= 2:
                    return f"{parts[-2]}/{parts[-1]}"
            return tail
    return url


REPO = _git_remote_repo()
GATE = "CLOSED"
MASTER_RECORDS = 73
BLOCKED_IDENTITY = 52
BLOCKED_IMAGE_STOCK = 20

BLOCKED_IDENTITY_LABEL = "Blocked — Identity"
BLOCKED_IMAGE_STOCK_LABEL = "Blocked — Image/Stock"
BLOCKED_COST_LABEL = "Blocked — Cost"
BLOCKED_LABELS = {BLOCKED_IDENTITY_LABEL, BLOCKED_IMAGE_STOCK_LABEL, BLOCKED_COST_LABEL}

problems: list[str] = []

EVIDENCE = ROOT / "evidence"


def _read_evidence_records() -> dict[str, dict]:
    """Every product evidence record, keyed by SKU.

    This used to be a constant (READY_COUNT = 1, READY_SKU = "DERMAELLE007") and
    that constant is exactly what hid a live contradiction: the record itself said
    publishable=false / BLOCKED_COST while every config still advertised one
    publish-ready product, and the guard compared the configs against its own
    assumption, so it passed. A product is publish-ready only if its own evidence
    record certifies it, so the count is derived here from those records and the
    configs are held to the derived value.
    """
    try:
        import yaml
    except Exception:  # pragma: no cover - PyYAML is a validator dependency
        problems.append(
            "PyYAML is not importable, so the publish-ready set cannot be derived "
            "from evidence/*/evidence-record.yaml"
        )
        return {}

    records: dict[str, dict] = {}
    paths = sorted(EVIDENCE.glob("*/evidence-record.yaml"))
    if not paths:
        problems.append("evidence/*/evidence-record.yaml: no product evidence record exists")
    for path in paths:
        try:
            record = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
        except Exception as error:
            problems.append(f"{path.relative_to(ROOT)}: unreadable evidence record ({error})")
            continue
        if not isinstance(record, dict):
            problems.append(f"{path.relative_to(ROOT)}: evidence record root is not an object")
            continue
        sku = (record.get("product") or {}).get("sku")
        if not isinstance(sku, str) or not sku.strip():
            problems.append(f"{path.relative_to(ROOT)}: evidence record has no product.sku")
            continue
        records[sku] = record
    return records


def is_publish_ready(record: dict) -> bool:
    """Certified by the record itself: publishable, PUBLISH_READY, no blockers.

    Deliberately the same test scripts/validate_product_evidence.py applies, so a
    record cannot be called ready here and blocked there.
    """
    gate = record.get("gate_decision") or {}
    classification = record.get("classification") or {}
    return (
        gate.get("publishable") is True
        and gate.get("gate_status") == "PUBLISH_READY"
        and not classification.get("blockers")
    )


EVIDENCE_RECORDS = _read_evidence_records()
READY_SKUS = sorted(sku for sku, record in EVIDENCE_RECORDS.items() if is_publish_ready(record))
READY_COUNT = len(READY_SKUS)
BLOCKED = MASTER_RECORDS - READY_COUNT


def load(name: str) -> dict:
    path = CONFIG / name
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        problems.append(f"{name}: file is missing")
        return {}
    except json.JSONDecodeError as error:
        problems.append(f"{name}: invalid JSON ({error})")
        return {}


def note(where: str, message: str) -> None:
    problems.append(f"{where}: {message}")


def settle(where: str, actual, expected) -> None:
    if actual != expected:
        note(where, f"is {actual!r}, every other file says {expected!r}")


def check_allowlist(files: dict[str, dict]) -> list[str]:
    """config/auth-identity.json owns the login allowlist; others must match it."""
    auth = files["auth-identity.json"]
    canonical = auth.get("allowedEmails")
    if not isinstance(canonical, list) or not canonical:
        note("auth-identity.json", "allowedEmails is not a non-empty list")
        return []
    if EMAIL not in canonical:
        note("auth-identity.json", f"allowedEmails does not contain {EMAIL}")

    for name, node in (
        ("empire-unified-registry.json", files["empire-unified-registry.json"].get("identities", {})),
        ("live-sync-snapshot.json", files["live-sync-snapshot.json"].get("identity", {})),
        ("unified-publication-manifest.json", files["unified-publication-manifest.json"].get("identityHub", {})),
    ):
        listed = node.get("allowedEmails")
        if listed is None:
            continue
        if sorted(listed) != sorted(canonical):
            note(f"{name}.allowedEmails", f"is {listed}, auth-identity.json says {canonical}")
    matrix_allowlist = files["account-integration-matrix.json"].get("currentEmpireAuthAllowlist")
    if matrix_allowlist is not None and sorted(matrix_allowlist) != sorted(canonical):
        note("account-integration-matrix.json.currentEmpireAuthAllowlist",
             f"is {matrix_allowlist}, auth-identity.json says {canonical}")

    # The registration hub duplicated the primary email into `secondary` and
    # published a single role for both identities, so a reader could not tell
    # which verified service actually sits on which account. It must name the
    # two allowlisted identities and nothing else.
    hub = files["gmail-registration-hub-2026-10-03.json"].get("registrationHub", {})
    if hub:
        settle("gmail-registration-hub.registrationHub.primary", hub.get("primary"), EMAIL)
        secondary = hub.get("secondary")
        if secondary not in canonical or secondary == EMAIL:
            note("gmail-registration-hub.registrationHub.secondary",
                 f"is {secondary!r}; it must be the other allowlisted identity "
                 f"({', '.join(e for e in canonical if e != EMAIL)}), not a copy of the primary")
        roles = files["gmail-registration-hub-2026-10-03.json"].get("roleAssignment", {})
        for email in canonical:
            if email not in roles:
                note("gmail-registration-hub.roleAssignment", f"has no role for {email}")

    # Same duplication in the marketplace insertion sheet: `secondaryEmail`
    # repeated the primary, so the sheet showed one identity doing both jobs.
    insertion = files.get("marketplace-insertion-2026-10-03.json") or {}
    if insertion:
        settle("marketplace-insertion.primaryEmail", insertion.get("primaryEmail"), EMAIL)
        secondary_email = insertion.get("secondaryEmail")
        if secondary_email not in canonical or secondary_email == EMAIL:
            note("marketplace-insertion.secondaryEmail",
                 f"is {secondary_email!r}; it must be the other allowlisted identity, not a copy of the primary")
    return canonical


# The files that attach an address to something. `config/estate-census-*.json` and its
# snapshot are deliberately NOT here: they are listings of files, and one of the files is
# literally named `vercel-recovery-codes-<address>.txt`, which a raw scan reads as a seventh
# address that does not exist. A check that invents an address is a check somebody turns off.
IDENTITY_BEARING = (
    "auth-identity.json",
    "empire-unified-registry.json",
    "gmail-registration-hub-2026-10-03.json",
    "live-sync-snapshot.json",
    "marketplace-insertion-2026-10-03.json",
    "platform-identity.json",
    "store-platform-account-registry.json",
    "unified-publication-manifest.json",
)
EMAIL_ADDRESS = re.compile(r"[A-Za-z0-9][A-Za-z0-9._%+-]*@[A-Za-z0-9.-]+\.[A-Za-z]{2,}")
LOGIN_FLAG_REQUIRED = ("email", "role", "loginAllowed", "recommendedEmpireRole")

# Written 2026-12-11, after the email review found the defect this function exists to
# catch: `config/account-integration-matrix.json` listed FOUR of the six Gmail addresses
# the owner's own phone shows, `config/auth-identity.json` allowed TWO to log in, and the
# registration hub attributed GitHub to a third. Nothing compared the set of ACCOUNTS to
# the login policy - `check_allowlist` below compares the matrix's `currentEmpireAuthAllowlist`
# field with auth-identity.json, which are two copies of one list, so a whole account could
# be missing from the registry while every file agreed with itself. An address could own the
# customer ledger, hold nothing, and be refused a login, and no check said so.
def check_account_registry(files: dict[str, dict]) -> None:
    """The matrix must account for every address, and say which of them may log in."""
    matrix = files["account-integration-matrix.json"]
    canonical = files["auth-identity.json"].get("allowedEmails")
    accounts = matrix.get("accounts")
    if not isinstance(accounts, list) or not accounts:
        note("account-integration-matrix.json.accounts", "is empty - no identity is accounted for")
        return
    if not isinstance(canonical, list) or not canonical:
        note("auth-identity.json.allowedEmails", "is not a non-empty list")
        return

    seen: set[str] = set()
    for entry in accounts:
        if not isinstance(entry, dict):
            note("account-integration-matrix.json.accounts", "has an entry that is not an object")
            continue
        email = entry.get("email")
        if not email:
            note("account-integration-matrix.json.accounts", "has an entry with no email")
            continue
        if email in seen:
            note(f"account-integration-matrix.accounts.{email}", "appears twice")
        seen.add(email)
        for key in LOGIN_FLAG_REQUIRED:
            if key not in entry:
                note(f"account-integration-matrix.accounts.{email}", f"has no {key} - an account "
                     "that does not say whether it may log in is one a reader has to guess about")
        if "loginAllowed" in entry:
            allowed = entry.get("loginAllowed")
            if allowed not in (True, False):
                note(f"account-integration-matrix.accounts.{email}.loginAllowed",
                     f"is {allowed!r}, not true or false")
            elif bool(allowed) != (email in canonical):
                note(f"account-integration-matrix.accounts.{email}.loginAllowed",
                     f"is {allowed}, but auth-identity.json {'allows' if email in canonical else 'refuses'} "
                     "this address - the registry and the login policy disagree")

    for email in canonical:
        if email not in seen:
            note("auth-identity.json.allowedEmails", f"allows {email}, which "
                 "config/account-integration-matrix.json does not list at all")

    # Every address any identity file attaches to something must be an account the registry
    # knows. This half would have caught the live defect on its own: pmcosmeticshub@gmail.com
    # is named as the owner of the customer ledger, the pricing sheet and the merchant records,
    # appears in no login list, and could therefore be deleted from the matrix with every other
    # check still green. An address that is named anywhere is named on purpose.
    named_elsewhere: dict[str, str] = {}
    for name in IDENTITY_BEARING:
        blob = json.dumps(files.get(name) or {}, ensure_ascii=False)
        for address in EMAIL_ADDRESS.findall(blob):
            named_elsewhere.setdefault(address.lower(), name)
    for address, source in sorted(named_elsewhere.items()):
        if address not in seen:
            note("account-integration-matrix.json.accounts",
                 f"does not list {address}, which {source} names - an address attached to something "
                 "is an identity, and the registry is where identities are accounted for")

    # A service may be attributed to one identity by the matrix and another by the
    # registration hub. GitHub was: commit authorship names one address, the hub named a
    # different one, and both files read as authoritative.
    hub = files.get("gmail-registration-hub-2026-10-03.json") or {}
    for channel, node in (hub.get("channels") or {}).items():
        owner = (node or {}).get("ownerIdentity")
        if not owner:
            continue
        holders = [
            entry.get("email") for entry in accounts
            if isinstance(entry, dict) and any(
                (i or {}).get("service", "").lower() == channel.lower()
                and (i or {}).get("status") == "connected_verified"
                for i in entry.get("verifiedIntegrations") or []
            )
        ]
        if holders and owner not in holders:
            note(f"gmail-registration-hub.channels.{channel}.ownerIdentity",
                 f"is {owner}, while config/account-integration-matrix.json records {channel} as "
                 f"connected_verified on {holders} - two files cannot both be the record")

    # The measurement behind an ownership claim sits next to the claim, or the next session
    # re-litigates ownership from screenshots and one of them wins by being newer.
    evidence = matrix.get("identityEvidence")
    if not isinstance(evidence, dict):
        note("account-integration-matrix.json.identityEvidence",
             "is missing - an ownership claim with no recorded measurement is a memory")
    else:
        for key in ("measuredAt", "measuredBy", "organisation", "githubCommitAuthorship"):
            if not evidence.get(key):
                note(f"account-integration-matrix.json.identityEvidence.{key}", "is empty")


def check_gate(files: dict[str, dict]) -> None:
    def walk(node, path: str, name: str) -> None:
        if isinstance(node, dict):
            for key, value in node.items():
                walk(value, f"{path}.{key}", name)
        elif isinstance(node, list):
            for index, value in enumerate(node):
                walk(value, f"{path}[{index}]", name)
        elif isinstance(node, str) and path.lower().endswith("gate") and node in {"CLOSED", "OPEN"}:
            settle(f"{name}{path}", node, GATE)

    for name, document in files.items():
        walk(document, "", name)


def check_products(files: dict[str, dict]) -> None:
    """Hold every config to the publish-ready set the evidence records certify."""
    registry = files["empire-unified-registry.json"]
    commercial = registry.get("catalog", {}).get("commercial", {})
    settle("empire-unified-registry.catalog.commercial.currentPublishReadyProducts",
           commercial.get("currentPublishReadyProducts"), READY_COUNT)
    settle("empire-unified-registry.catalog.commercial.publishReadySkus",
           commercial.get("publishReadySkus"), READY_SKUS)
    settle("empire-unified-registry.catalog.commercial.commercialGate",
           commercial.get("commercialGate"), GATE)

    manifest = files["unified-publication-manifest.json"].get("currentEvidence", {})
    settle("unified-publication-manifest.currentEvidence.publishReadyProducts",
           manifest.get("publishReadyProducts"), READY_COUNT)
    settle("unified-publication-manifest.currentEvidence.publishReadySkus",
           manifest.get("publishReadySkus"), READY_SKUS)
    pilot = files["unified-publication-manifest.json"].get("pilot", {})
    settle("unified-publication-manifest.pilot.currentPublishReadyProducts",
           pilot.get("currentPublishReadyProducts"), READY_COUNT)

    snapshot = files["live-sync-snapshot.json"].get("dataGate", {})
    settle("live-sync-snapshot.dataGate.publishReadyProducts",
           snapshot.get("publishReadyProducts"), READY_COUNT)
    settle("live-sync-snapshot.dataGate.publishReadySkus",
           snapshot.get("publishReadySkus"), READY_SKUS)
    settle("live-sync-snapshot.dataGate.blockedProducts", snapshot.get("blockedProducts"), BLOCKED)

    # blockedByGate must account for every blocked record, and may only use the
    # three declared buckets. The cost bucket exists because DERMAELLE007 is held
    # for cost, not for identity or imagery, and folding it into another bucket
    # would hide that.
    by_gate = snapshot.get("blockedByGate")
    if not isinstance(by_gate, dict):
        note("live-sync-snapshot.dataGate.blockedByGate", "is missing or not an object")
    else:
        unknown = sorted(set(by_gate) - BLOCKED_LABELS)
        if unknown:
            note("live-sync-snapshot.dataGate.blockedByGate",
                 f"uses undeclared bucket(s) {unknown}; allowed are {sorted(BLOCKED_LABELS)}")
        if sum(v for v in by_gate.values() if isinstance(v, int)) != BLOCKED:
            note("live-sync-snapshot.dataGate.blockedByGate",
                 f"sums to {sum(v for v in by_gate.values() if isinstance(v, int))}, "
                 f"but {BLOCKED} records are blocked")

    store = files["store-platform-account-registry.json"].get("catalogSync", {})
    settle("store-platform-account-registry.catalogSync.publishReadyProducts",
           store.get("publishReadyProducts"), READY_COUNT)
    settle("store-platform-account-registry.catalogSync.publishReadySkus",
           store.get("publishReadySkus"), READY_SKUS)
    settle("store-platform-account-registry.catalogSync.blockedProducts",
           store.get("blockedProducts"), BLOCKED)

    last = registry.get("lastEvidenceGateCheck", {})
    settle("empire-unified-registry.lastEvidenceGateCheck.publishReadyProducts",
           last.get("publishReadyProducts"), READY_COUNT)
    settle("empire-unified-registry.lastEvidenceGateCheck.blockedProducts",
           last.get("blockedProducts"), BLOCKED)
    total = last.get("publishReadyProducts", 0) + last.get("blockedProducts", 0)
    settle("empire-unified-registry.lastEvidenceGateCheck (ready + blocked)", total, MASTER_RECORDS)

    # The identity / image-stock split genuinely disagrees between the 2026-10-03
    # read (59 / 13) and the published execution source (52 / 20). Both sum to 72
    # because they were taken while one SKU was still presumed ready; that SKU is
    # now held for cost, so the third bucket carries the difference. The split is
    # not silently "fixed" to one value: it must stay explicitly declared as
    # unresolved until Supabase is re-read.
    split_total = (
        last.get("identityBlocked", 0)
        + last.get("imageStockBlocked", 0)
        + last.get("costBlocked", 0)
    )
    settle("empire-unified-registry.lastEvidenceGateCheck (identity + image/stock + cost)",
           split_total, BLOCKED)
    if "UNRESOLVED" not in str(last.get("splitStatus", "")):
        note("empire-unified-registry.lastEvidenceGateCheck.splitStatus",
             "must state that the identity/image-stock split is UNRESOLVED")


def check_repository(files: dict[str, dict]) -> None:
    for name, node in (
        ("empire-unified-registry.json", files["empire-unified-registry.json"].get("empire", {})),
        ("live-sync-snapshot.json", files["live-sync-snapshot.json"].get("infrastructure", {}).get("github", {})),
        ("store-platform-account-registry.json", files["store-platform-account-registry.json"].get("empire", {}).get("github", {})),
    ):
        repository = node.get("repository")
        if repository and repository != REPO:
            note(f"{name}.github.repository", f"is {repository!r}, the real git remote is {REPO!r}")


def check_brand(files: dict[str, dict]) -> None:
    # Which numbers are retired is owned by config/brand-identity.json. Copying the
    # list here meant a number restored by the owner stayed blacklisted in the
    # guard, so a correct config failed a check that had gone stale.
    retired = [str(n) for n in
               ((files.get("brand-identity.json") or {}).get("policy", {})
                .get("retiredNumbers") or [])]
    for name, document in files.items():
        text = json.dumps(document, ensure_ascii=False)
        if "PM Cosmetics Hub" in text and "PM COSMETICS HUB" not in text:
            note(name, "uses a different brand spelling than PM COSMETICS HUB")
        for wrong in retired:
            if name == "brand-identity.json":
                continue  # documents the retirement on purpose
            if wrong in text:
                note(name, f"still routes the retired number {wrong}")


def check_shopify(files: dict[str, dict]) -> None:
    """Shopify product counts disagree across dates. Never collapse them to one number.

    2026-10-04 read   :   215 total / 140 draft /  75 archived / 1 active
    2026-10-09 read   : 1,877 total / 1,847 draft / 30 archived / 0 active
    2026-11-01 read   : 2,612 total / 2,572 draft / 40 archived / 0 active

    The 2026-11-01 figure is the newest measurement and therefore the one to
    quote, but the store has never had a certified SKU-level reconciliation, and
    the counts move because drafts keep being created. The only safe assertion is
    that no file silently presents an older count as current.
    """
    snapshot = files["live-sync-snapshot.json"].get("shopify", {})
    frozen = snapshot.get("totalProductsObserved")
    if frozen == 1877:
        note("live-sync-snapshot.shopify.totalProductsObserved",
             "still 1,877 (2026-10-09). A newer Admin API read on 2026-11-01 counted "
             "2,612 (2,572 draft / 40 archived / 0 active). Update the snapshot and keep "
             "the older counts in shopifyCountHistory with their dates.")
    if not isinstance(snapshot.get("shopifyCountHistory"), list):
        note("live-sync-snapshot.shopify.shopifyCountHistory",
             "is missing; every observed Shopify count needs a dated entry so an old "
             "number cannot be quoted as current")

    # An older file may keep its own obsolete numbers, but only if it says so.
    older = files["operational-run-status-2026-10-03.json"]
    if older.get("status") != "HISTORICAL" or not older.get("supersededBy"):
        note("operational-run-status-2026-10-03.json",
             "records superseded Shopify counts and must be marked status=HISTORICAL with supersededBy")


def check_runtime(files: dict[str, dict]) -> None:
    """A dead host must be recorded as dead, not as merely 'unverified'."""
    railway = files["live-sync-snapshot.json"].get("infrastructure", {}).get("railway", {})
    if railway.get("runtime") not in {"UNVERIFIED", "NOT_REACHABLE", "VERIFIED"}:
        note("live-sync-snapshot.infrastructure.railway.runtime",
             f"is {railway.get('runtime')!r}, expected UNVERIFIED, NOT_REACHABLE or VERIFIED")
    conclusion = str(railway.get("lastProbe", {}).get("conclusion", ""))
    if railway.get("status") == "DOWN_APPLICATION_NOT_FOUND" and "no reachable production runtime" not in conclusion:
        note("live-sync-snapshot.infrastructure.railway.lastProbe.conclusion",
             "must state plainly that there is no reachable production runtime")

    support = {entry.get("id"): entry for entry in files["empire-unified-registry.json"].get("supportingIntegrations", [])}
    if support.get("railway", {}).get("status", "").startswith("connected"):
        note("empire-unified-registry.supportingIntegrations.railway",
             "claims a connected runtime while the host answers 404 Application not found")


def check_platforms(files: dict[str, dict]) -> None:
    """Every platform entry must carry the one standard, and must not overclaim."""
    document = files["platform-identity.json"]
    standard = document.get("identityStandard", {})
    for key, expected in (
        ("numberLocal", LOCAL),
        ("numberInternational", INTL),
        ("email", EMAIL),
        ("logoAsset", "public/pmcosmetics-logo.svg"),
    ):
        settle(f"platform-identity.identityStandard.{key}", standard.get(key), expected)
    settle("platform-identity.canonicalBrand", document.get("canonicalBrand"), BRAND)

    # The field that names a retired master must agree with the record of
    # which master was retired, and must never name the CURRENT one. This
    # exact defect was live: the owner moved the master to 01277981581 on
    # 2026-12-11, every file followed, and this one still read
    # "previousMasterRetainedAsAlias": "01277981581" - the active number
    # demoted to a footnote in the document that declares the single-number
    # standard. Its neighbours agreed with each other, which is why nobody
    # looked, and nothing compared this key to anything at all.
    previous = (files.get("brand-identity.json") or {}).get("masterController", {}).get("previousMaster")
    retained = standard.get("previousMasterRetainedAsAlias")
    if "previousMasterRetainedAsAlias" in standard and previous:
        settle("platform-identity.identityStandard.previousMasterRetainedAsAlias",
               retained, previous)
        if retained == LOCAL:
            note("platform-identity.identityStandard.previousMasterRetainedAsAlias",
                 f"names the CURRENT master {LOCAL} as the previous one - "
                 "a reader is told the active number is superseded")
    if previous:
        # A superseded master may survive only as an alias and a contact. If a
        # platform entry still publishes it as its number, two masters are
        # published, which is the contradiction this whole file exists to catch.
        for platform in document.get("platforms") or []:
            text = json.dumps(platform, ensure_ascii=False)
            if previous in text or previous[1:] in text:
                note(f"platform-identity.platforms.{platform.get('id')}",
                     f"still publishes the previous master {previous}")
    if standard.get("openGateForPublishing") is not False:
        note("platform-identity.identityStandard.openGateForPublishing",
             "must be false — no platform registry may open the publish gate")

    allowed = {
        "unified_verified", "unified_pending", "declared_only",
        "no_write_surface", "not_an_asset",
    }
    platforms = document.get("platforms") or []
    if not platforms:
        note("platform-identity.platforms", "is empty")
    seen: set[str] = set()
    for entry in platforms:
        pid = entry.get("id")
        if not pid:
            note("platform-identity.platforms", "has an entry with no id")
            continue
        if pid in seen:
            note(f"platform-identity.platforms.{pid}", "appears twice")
        seen.add(pid)
        status = entry.get("connectionStatus")
        if status not in allowed:
            note(f"platform-identity.platforms.{pid}.connectionStatus",
                 f"is {status!r}, not one of {sorted(allowed)}")
        # A platform cannot be called unified without saying how it was checked.
        if status == "unified_verified" and not entry.get("note"):
            note(f"platform-identity.platforms.{pid}",
                 "claims unified_verified with no evidence note")
        if entry.get("canApplyAutomatically") and status in {"no_write_surface", "declared_only"}:
            note(f"platform-identity.platforms.{pid}",
                 "claims it can be applied automatically while having no write surface")

    declared = document.get("summary", {}).get("platformsNamed")
    if declared is not None and declared != len(platforms):
        note("platform-identity.summary.platformsNamed",
             f"is {declared}, but {len(platforms)} platforms are listed")


# The data families the owner's own Drive listings showed, recorded as existing and
# nothing more. A new block nobody checks rots into a claim, and a claim about the
# inside of a file is exactly what this block must not make: it says a file exists,
# never how many rows it holds, who is in it, or what they paid.
DATA_ASSET_READ_STATUS = {"names_observed_content_not_read", "content_read"}
DATA_ASSET_REQUIRED = ("id", "label", "whatItImplies", "notEstablished", "obligation")


def check_data_assets(document: dict) -> None:
    """Every observed data family says what it does NOT establish."""
    block = document.get("dataAssets")
    if block is None:
        return
    if not isinstance(block, dict):
        note("platform-identity.dataAssets", "is not an object")
        return
    status = block.get("readStatus")
    if status not in DATA_ASSET_READ_STATUS:
        note("platform-identity.dataAssets.readStatus",
             f"is {status!r}, not one of {sorted(DATA_ASSET_READ_STATUS)} - a record that "
             "does not say whether the contents were read invites the reader to assume they were")
    families = block.get("families")
    if not isinstance(families, list) or not families:
        note("platform-identity.dataAssets.families", "is empty")
        return
    seen: set[str] = set()
    for entry in families:
        fid = entry.get("id") if isinstance(entry, dict) else None
        if not fid:
            note("platform-identity.dataAssets.families", "has an entry with no id")
            continue
        if fid in seen:
            note(f"platform-identity.dataAssets.{fid}", "appears twice")
        seen.add(fid)
        for key in DATA_ASSET_REQUIRED:
            if not str(entry.get(key) or "").strip():
                note(f"platform-identity.dataAssets.{fid}", f"has no {key}")
        # Naming a file is one thing; quoting what is inside it is another, and the
        # second is what this block may never do. A phone number, a national ID or a
        # per-row amount inside the record would be the same defect the PII guard
        # refuses on a published page, committed by the file that documents the risk.
        text = json.dumps(entry, ensure_ascii=False)
        for pattern, what in (
            (r"(?<!\d)(?:\+?20)?0?1[0125]\d{8}(?!\d)", "a mobile number"),
            (r"(?<!\d)\d{14}(?!\d)", "a 14-digit national ID"),
        ):
            if re.search(pattern, text):
                note(f"platform-identity.dataAssets.{fid}",
                     f"contains {what} - the record names a family, it never quotes a value "
                     "from inside one")
    if len({e.get("id") for e in families if isinstance(e, dict)}) != len(families):
        note("platform-identity.dataAssets.families", "has ids that are not distinct")


def main() -> int:
    names = [
        "brand-identity.json",
        "auth-identity.json",
        "empire-unified-registry.json",
        "unified-publication-manifest.json",
        "live-sync-snapshot.json",
        "store-platform-account-registry.json",
        "account-integration-matrix.json",
        "operational-run-status-2026-10-03.json",
        "platform-identity.json",
        "gmail-registration-hub-2026-10-03.json",
        "marketplace-insertion-2026-10-03.json",
    ]
    files = {name: load(name) for name in names}

    allowlist = check_allowlist(files)
    check_account_registry(files)
    check_gate(files)
    check_products(files)
    check_repository(files)
    check_brand(files)
    check_shopify(files)
    check_runtime(files)
    check_platforms(files)
    check_data_assets(files["platform-identity.json"])

    state = {
        "generatedBy": "ops/check_config_consistency.py",
        "schemaVersion": 1,
        "brand": BRAND,
        "masterNumber": {"local": LOCAL, "international": INTL, "whatsapp": f"https://wa.me/{INTL}"},
        "primaryEmail": EMAIL,
        "loginAllowlist": allowlist,
        "repository": REPO,
        "commercialPublishGate": GATE,
        "productMaster": {
            "records": MASTER_RECORDS,
            "publishReady": READY_COUNT,
            "publishReadySkus": READY_SKUS,
            "derivedFrom": "evidence/*/evidence-record.yaml (gate_decision.publishable + PUBLISH_READY + no blockers)",
            "blocked": BLOCKED,
            "blockedIdentity": None,
            "blockedImageStock": None,
            "splitStatus": "UNRESOLVED",
            "splitCandidates": [
                {"identityBlocked": BLOCKED_IDENTITY, "imageStockBlocked": BLOCKED_IMAGE_STOCK,
                 "source": "docs/LIVE-SYNC-STATUS-2026-10-05.md"},
                {"identityBlocked": 59, "imageStockBlocked": 13,
                 "source": "2026-10-07 Supabase read in config/empire-unified-registry.json"},
            ],
        },
        "runtime": {
            "empireUrl": "https://pmcosmetics-empire-11countries-production.up.railway.app",
            "reachable": False,
            "httpStatus": 404,
            "edgeMessage": "Application not found",
            "verifiedAt": "2026-11-19",
            "verifiedBy": "ops/check_network_paths.py",
            "meaning": "The Empire has no reachable production runtime. Nothing can launch until this host serves the app again.",
        },
        "consistent": not problems,
        "problems": problems,
    }

    if "--no-write" not in sys.argv:
        (CONFIG / "canonical-state.json").write_text(
            json.dumps(state, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
        )

    if "--json" in sys.argv:
        print(json.dumps(state, indent=2, ensure_ascii=False))
    elif problems:
        print(f"FAIL: {len(problems)} contradiction(s) between config files")
        for line in problems:
            print(f"  - {line}")
    else:
        print(f"PASS: every config file agrees — {BRAND}, {LOCAL}, {MASTER_RECORDS} records "
              f"({READY_COUNT} ready / {BLOCKED} blocked), gate {GATE}")
    return 0 if not problems else 1


if __name__ == "__main__":
    raise SystemExit(main())
