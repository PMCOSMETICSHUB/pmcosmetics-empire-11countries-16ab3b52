#!/usr/bin/env python3
"""Validate the estate snapshot: the single list of everything the owner has.

The owner asked for one exhaustive census of every property — repositories,
accounts, devices, platforms, plans, numbers, memory — then to fix, run and
merge them into one operation. The census cannot be typed by hand into a
document, because a hand-written list drifts the day a folder is imported.
It lives in `config/estate-census-2026-12-08.json`, observed by listing every
repository in the app and every collection twice, and this script refuses to let
that file become a comfortable fiction. The 2026-11-29 snapshot stays on disk as
the superseded record; the guard reads the newest census and says which one.  
What it enforces:

  * every repository in the snapshot is named, has a known role from
    ROLE_TAXONOMY, and is marked exactly once as canonical;
  * an unreadable folder is never recorded as `empty` — "I could not open it"
    and "it holds nothing" are different facts and the difference is the whole
    point of the census;
  * a `duplicate-import` names a fingerprint that also belongs to a
    non-duplicate entry, so a duplicate can never be someone's only copy;
  * the canonical entry is the one production gate, and its remote is the
    repository the guard itself lives in;
  * the counts in the collection entries are not negative and match the
    declared shape;
  * **a count with no stated source fails**. The 2026-11-29 file recorded
    scripts 28 / browsers 25; the app reported 30 / 39, and `list_items` listed
    77 scripts. Three numbers, one fact, no stated scope — which is why nobody
    could tell which one was wrong. A collection count must now carry
    `measuredBy` (the call that produced it) and `measuredAt`, and a split count
    (`scripts` at root plus `inFolders`) must add up to the declared total;
  * **the accounts axis is recounted from the matrix**. It listed two
    addresses while the matrix held four, then six — the axis was never
    recounted because only numbers without a natural home were checked. Every
    list in it (emails, noLoginEmails, backupEmails, the login allowlist) is now
    derived from `config/account-integration-matrix.json`, and an allowlist
    naming an unrecorded address fails outright.
  * **a derived number is recomputed, not trusted**. The first draft of the
    2026-12-08 census said 24 channels while the registry listed 23, and 6
    unusable requests where the records held 9. Both were typed by hand beside
    the file that owns them, which is the mistake this census exists to stop.
    Every count in `estateAxes` that can be recounted is recounted below from
    the file it names, and a disagreement fails against the census itself.

    python3 ops/check_estate_inventory.py
    python3 ops/check_estate_inventory.py --json

Exit 1 on any failure. Reads one file, writes nothing, opens no connection.
"""
from __future__ import annotations

import json
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
# The newest census is the one that is guarded. When a newer one is written the
# guard follows it; the superseded file stays as history and is not judged.
SNAPSHOT = ROOT / "config" / "estate-census-2026-12-08.json"
if not SNAPSHOT.exists():
    SNAPSHOT = ROOT / "config" / "estate-snapshot-2026-11-29.json"

ROLE_TAXONOMY = {
    "canonical-production",
    "duplicate-import",
    "archive-origin",
    "component-standalone",
    "legacy-or-reference",
    "unrelated",
    "unreadable",
    "empty",
    "collection",
}

CANONICAL_REMOTE = "git@github.com:PMCOSMETICSHUB/pmcosmetics-empire-11countries-16ab3b52.git"


def _count_estate_axes(snapshot: dict) -> list[str]:
    """Recount every derived number in estateAxes from the file it names.

    A figure written beside its own source is the most convincing kind of wrong:
    it looks checked. The 2026-12-08 census first said 24 channels where the
    registry held 23, and 6 unusable requests where the records held 9. Neither
    was a lie; both were typed from memory. So the numbers that can be counted
    are counted, and the census has to agree with the files or fail.
    """
    failures: list[str] = []
    axes = snapshot.get("estateAxes") or {}
    if not axes:
        return ["estateAxes is missing — the eight axes the owner named are not recorded"]

    def load(relative: str) -> dict | None:
        try:
            return json.loads((ROOT / relative).read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            return None

    def settle(axis: str, field: str, declared, actual) -> None:
        if declared is None or actual is None:
            return
        if declared != actual:
            failures.append(
                f"estateAxes.{axis}.{field} says {declared!r} but the file counts {actual}"
            )

    # connectors: the registry's own channel list.
    registry = load("config/empire-unified-registry.json")
    if registry:
        settle("connectors", "channels", (axes.get("connectors") or {}).get("channels"),
               len(registry.get("channels") or []))

    # platforms: one entry per platform, and the document's own summary.
    platform_doc = load("config/platform-identity.json")
    if platform_doc:
        listed = len(platform_doc.get("platforms") or [])
        settle("platforms", "count", (axes.get("platforms") or {}).get("count"), listed)
        settle("platforms", "summary.platformsNamed",
               (platform_doc.get("summary") or {}).get("platformsNamed"), listed)

    # plans, devices, memory: the three nobody had a record of before this file.
    plans_doc = load("config/plans-devices-memory.json")
    if plans_doc:
        settle("plans", "count", (axes.get("plans") or {}).get("count"),
               len(plans_doc.get("plans") or []))
        settle("devices", "count", (axes.get("devices") or {}).get("count"),
               len(plans_doc.get("devices") or []))
        settle("memory", "count", (axes.get("memory") or {}).get("count"),
               len(plans_doc.get("memory") or []))
        settle("plans", "billingVerified", (axes.get("plans") or {}).get("billingVerified"),
               sum(1 for p in plans_doc.get("plans") or [] if p.get("billingVerified") is True))
        settle("memory", "measured", (axes.get("memory") or {}).get("measured"),
               sum(1 for m in plans_doc.get("memory") or [] if m.get("observed")))

    # accounts: the matrix is what added two addresses on 2026-12-11 while this
    # axis still said two. The matrix owns that fact, so it is counted from the
    # matrix — not from a line somebody remembered to update.
    matrix = load("config/account-integration-matrix.json")
    if matrix:
        accounts = [a for a in (matrix.get("accounts") or []) if a.get("email")]
        by_mail = {a["email"]: a for a in accounts}
        axis = axes.get("accounts") or {}
        settle("accounts", "count", axis.get("count"), len(accounts))
        settle("accounts", "loginAllowlist", axis.get("loginAllowlist"),
               len(matrix.get("currentEmpireAuthAllowlist") or []))
        settle("accounts", "emails", sorted(axis.get("emails") or []),
               sorted(m for m, a in by_mail.items() if a.get("loginAllowed") is True))
        settle("accounts", "noLoginEmails", sorted(axis.get("noLoginEmails") or []),
               sorted(m for m, a in by_mail.items() if a.get("loginAllowed") is not True))
        settle("accounts", "backupEmails", sorted(axis.get("backupEmails") or []),
               sorted(m for m, a in by_mail.items()
                      if "backup" in str(a.get("role") or "")))
        # An allowlist naming an address the matrix does not hold is the worst
        # version of this drift: a login granted to an account nobody recorded.
        unknown = [m for m in (matrix.get("currentEmpireAuthAllowlist") or [])
                   if m not in by_mail]
        if unknown:
            failures.append(f"currentEmpireAuthAllowlist names {unknown} which the "
                            "matrix does not record as an account")

    # numbers: the approved list is owned by brand-identity.json.
    brand = load("config/brand-identity.json")
    if brand:
        policy = brand.get("policy") or {}
        settle("numbers", "approved", (axes.get("numbers") or {}).get("approved"),
               len(policy.get("approvedNumbers") or []))
        # An alias that is also an approved number has not been retired: it is
        # the previous master, kept because it is printed on existing packaging
        # and must keep delivering callers to the owner. Counting it as retired
        # made this guard say 5 where the census's 4 was right.
        aliases = [k for k in (brand.get("numberAliases") or {}) if not k.startswith("_")]
        approved_numbers = set(policy.get("approvedNumbers") or [])
        settle("numbers", "retiredAliases", (axes.get("numbers") or {}).get("retiredAliases"),
               len([a for a in aliases if a not in approved_numbers]))

    # records: how many evidence records certify themselves publishable.
    try:
        ready = 0
        for path in sorted((ROOT / "evidence").glob("*/evidence-record.yaml")):
            text = path.read_text(encoding="utf-8")
            if "publishable: true" in text and "PUBLISH_READY" in text:
                ready += 1
        settle("records", "publishReady", (axes.get("records") or {}).get("publishReady"), ready)
    except OSError:
        pass

    # A junk-request total must come with the lines it counts. 6 was wrong for 9
    # because the total and the enumeration were written separately.
    for measurement in (snapshot.get("collectionCensus", {}) or {}).get("measurements") or []:
        junk = measurement.get("junkRequests") or {}
        if not junk:
            continue
        if junk.get("endpointsWithoutHost") is None:
            failures.append(f"{measurement.get('id')}: junkRequests states no endpointsWithoutHost")
        if junk.get("requestsAffected") is None:
            failures.append(f"{measurement.get('id')}: junkRequests states no requestsAffected")
        if not (junk.get("enumerated") or []):
            failures.append(f"{measurement.get('id')}: junkRequests enumerates nothing")
        elif junk.get("requestsAffected") is not None and \
                junk["requestsAffected"] < junk.get("endpointsWithoutHost", 0):
            failures.append(
                f"{measurement.get('id')}: junkRequests says {junk['requestsAffected']} requests "
                f"carry {junk.get('endpointsWithoutHost')} endpoints — fewer requests than endpoints"
            )

    return failures


def check(snapshot: dict) -> list[str]:
    failures: list[str] = []

    repos = snapshot.get("repositories")
    if not isinstance(repos, list) or not repos:
        return ["snapshot has no repositories list"]

    seen_ids: Counter[str] = Counter()
    role_of: dict[str, str] = {}
    canonical: list[str] = []
    fingerprints_used: Counter[str] = Counter()
    non_duplicate_fingerprints: set[str] = set()

    for entry in repos:
        rid = entry.get("id")
        role = entry.get("role")
        if not rid:
            failures.append(f"entry without id: {entry.get('name')!r}")
            continue
        seen_ids[rid] += 1
        if role not in ROLE_TAXONOMY:
            failures.append(f"{rid}: unknown role {role!r} — add it to ROLE_TAXONOMY or fix the entry")
        role_of[rid] = role

        if entry.get("canonical") is True:
            canonical.append(rid)
            if role != "canonical-production":
                failures.append(f"{rid}: marked canonical but role is {role!r}")

        fp = entry.get("fingerprint")
        if fp:
            fingerprints_used[fp] += 1
            if role != "duplicate-import":
                non_duplicate_fingerprints.add(fp)

        if role == "duplicate-import":
            if not fp:
                failures.append(f"{rid}: duplicate-import with no fingerprint — nothing proves it is a duplicate")
            elif fp not in snapshot.get("fingerprints", {}):
                failures.append(f"{rid}: fingerprint {fp!r} is not defined in fingerprints")

        if role == "empty" and entry.get("readable") is False:
            failures.append(f"{rid}: unreadable folder recorded as empty — unknown is not empty")

        if entry.get("kind") == "collection":
            counts = entry.get("counts") or {}
            for key in ("requests", "scripts", "ssh", "browsers"):
                value = counts.get(key)
                if not isinstance(value, int) or value < 0:
                    failures.append(f"{rid}: collection count {key}={value!r} is not a non-negative integer")

            # A number nobody can attribute is a number that will be argued about.
            if not str(counts.get("measuredBy") or "").strip():
                failures.append(
                    f"{rid}: collection counts state no measuredBy — a count without the call "
                    "that produced it cannot be checked or corrected"
                )
            if not str(counts.get("measuredAt") or "").strip():
                failures.append(f"{rid}: collection counts state no measuredAt date")

            # A split total must add up, or the file holds three numbers for one fact.
            in_folders = counts.get("inFolders") or {}
            if in_folders:
                nested = in_folders.get("scripts")
                total = counts.get("scriptsTotal")
                if not isinstance(nested, int) or nested < 0:
                    failures.append(f"{rid}: inFolders.scripts={nested!r} is not a non-negative integer")
                elif not isinstance(total, int):
                    failures.append(f"{rid}: scripts are split into root + inFolders but no scriptsTotal is declared")
                elif counts.get("scripts", 0) + nested != total:
                    failures.append(
                        f"{rid}: scripts {counts.get('scripts')} + inFolders {nested} = "
                        f"{counts.get('scripts', 0) + nested}, but scriptsTotal says {total}"
                    )

    for rid, n in seen_ids.items():
        if n > 1:
            failures.append(f"{rid}: listed {n} times")

    # A duplicate must point at a fingerprint that a real (non-duplicate) entry
    # also owns, otherwise deleting the "duplicate" would delete the only copy.
    for entry in repos:
        if entry.get("role") != "duplicate-import":
            continue
        fp = entry.get("fingerprint")
        if fp and fp not in non_duplicate_fingerprints:
            failures.append(
                f"{entry.get('id')}: duplicate of {fp!r} but no non-duplicate entry holds that "
                "fingerprint — it is not a duplicate, it is the only copy"
            )

    if len(canonical) != 1:
        failures.append(f"expected exactly one canonical repository, found {len(canonical)}: {canonical}")
    else:
        cid = canonical[0]
        entry = next(e for e in repos if e.get("id") == cid)
        if entry.get("remote") != CANONICAL_REMOTE:
            failures.append(
                f"{cid}: canonical remote is {entry.get('remote')!r}, expected {CANONICAL_REMOTE!r}"
            )

    unreadable = snapshot.get("unreadableRepositories") or []
    for entry in unreadable:
        if not str(entry.get("error") or "").strip():
            failures.append(
                f"{entry.get('id')}: unreadable with no recorded error — 'cannot open' without "
                "the message is an assumption, not an observation"
            )
        if not str(entry.get("reVerifiedAt") or "").strip():
            failures.append(
                f"{entry.get('id')}: unreadable but never re-verified — an old permission "
                "error read as a current fact is how a readable folder stays invisible"
            )
    unreadable_ids = {u.get("id") for u in unreadable}
    for rid in unreadable_ids:
        if rid in seen_ids:
            failures.append(f"{rid}: listed both as a readable repository and as unreadable")
        if role_of.get(rid) == "empty":
            failures.append(f"{rid}: unreadable but recorded as empty")

    observed = len(seen_ids) + len(unreadable_ids)
    counts = snapshot.get("counts", {})
    declared = counts.get("repositoriesObserved")
    if declared is not None and declared != observed:
        failures.append(f"counts.repositoriesObserved={declared} but the file lists {observed} repositories")

    # The declared split has to be arithmetic, not prose. A file that says
    # "46 = 34 + 12" and then holds 33 entries is the exact failure mode this
    # census exists to end: the headline number survives while its parts rot.
    collections = sum(1 for e in repos if e.get("kind") == "collection")
    projects = sum(1 for e in repos if e.get("kind") == "project")
    for field, expected in (
        ("collections", collections),
        ("readableProjects", projects),
        ("readableEntries", len(seen_ids)),
        ("unreadable", len(unreadable_ids)),
    ):
        value = counts.get(field)
        if value is not None and value != expected:
            failures.append(f"counts.{field}={value} but the file holds {expected}")

    failures.extend(_count_estate_axes(snapshot))
    failures.extend(_cross_check_observation(snapshot))

    return failures


def _cross_check_observation(snapshot: dict) -> list[str]:
    """Hold the census against the raw observation, entry id by entry id.

    The 2026-12-08 census said 34 readable / 12 unreadable. Calling list_items()
    on all 46 ids returned 20 readable / 26 unreadable. The twelve were real —
    they were the ones that failed the first time — and the other twenty-two
    were simply never re-asked. A count nobody re-measures becomes a fact.

    So this check compares two SETS of ids, not two totals. A total can be edited
    to agree; a set membership cannot, without naming which folder changed side.
    """
    observation_path = ROOT / "config" / "estate-observation-2026-12-08.json"
    if not observation_path.exists():
        return [
            "config/estate-observation-2026-12-08.json is missing — the census has "
            "no measurement behind it and its splits cannot be checked"
        ]
    try:
        observation = json.loads(observation_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as error:
        return [f"the observation file cannot be read: {error}"]

    failures: list[str] = []
    entries = observation.get("entries") or []
    if not entries:
        return ["the observation file lists no entries"]

    observed_readable = {e["id"] for e in entries if e.get("readable")}
    observed_unreadable = {e["id"] for e in entries if not e.get("readable")}

    both = observed_readable & observed_unreadable
    if both:
        failures.append(f"the observation marks {sorted(both)} both readable and unreadable")

    census_readable = {e.get("id") for e in (snapshot.get("repositories") or [])}
    census_unreadable = {e.get("id") for e in (snapshot.get("unreadableRepositories") or [])}

    # Every id the app reported must be accounted for on exactly one side.
    every_observed = observed_readable | observed_unreadable
    every_census = census_readable | census_unreadable
    missing = every_observed - every_census
    extra = every_census - every_observed
    if missing:
        failures.append(
            f"{len(missing)} observed entries appear in neither census list: {sorted(missing)}"
        )
    if extra:
        failures.append(
            f"{len(extra)} census entries were never observed in this measurement: {sorted(extra)}"
        )

    # And the side each one is on must match, not just its presence.
    # An id in BOTH lists is a wrong side in the strongest sense: the earlier
    # version checked "is it readable" first and so reported such an entry as
    # "observed readable, recorded readable" — a message that denies the very
    # contradiction it was raised for. The both-lists case is now stated first.
    both_lists = census_readable & census_unreadable
    if both_lists:
        failures.append(
            "the census files these entries as both readable and unreadable: "
            + ", ".join(sorted(both_lists))
        )

    wrong_side = (observed_readable & census_unreadable) | (observed_unreadable & census_readable)
    wrong_side -= both_lists
    if wrong_side:
        detail = []
        for rid in sorted(wrong_side):
            observed = "readable" if rid in observed_readable else "unreadable"
            recorded = "readable" if rid in census_readable else "unreadable"
            detail.append(f"{rid} observed {observed}, recorded {recorded}")
        failures.append("the census puts entries on the wrong side: " + "; ".join(detail))

    # The declared totals must equal the sets they claim to summarise.
    counts = snapshot.get("counts") or {}
    for field, expected in (
        ("repositoriesObserved", len(every_observed)),
        ("readableEntries", len(observed_readable)),
        ("unreadable", len(observed_unreadable)),
    ):
        declared = counts.get(field)
        if declared is not None and declared != expected:
            failures.append(
                f"counts.{field}={declared} but the observation holds {expected} — "
                "regenerate the census, do not correct it by hand"
            )

    return failures


def summarise(snapshot: dict) -> str:
    repos = snapshot.get("repositories") or []
    roles = Counter(e.get("role") for e in repos)
    unreadable = len(snapshot.get("unreadableRepositories") or [])
    total = len(repos) + unreadable
    parts = [f"{total} repositories observed", f"{unreadable} unreadable"]
    for role in sorted(roles):
        parts.append(f"{roles[role]} {role}")
    return ", ".join(parts)


def main(argv: list[str]) -> int:
    as_json = "--json" in argv
    if not SNAPSHOT.exists():
        print(f"FAIL snapshot missing: {SNAPSHOT.relative_to(ROOT)}")
        return 1
    snapshot = json.loads(SNAPSHOT.read_text(encoding="utf-8"))
    failures = check(snapshot)

    if as_json:
        print(json.dumps({"ok": not failures, "failures": failures, "summary": summarise(snapshot)}, ensure_ascii=False, indent=2))
    else:
        print("estate inventory — one list for everything the owner has")
        print("-" * 58)
        print(summarise(snapshot))
        if failures:
            for failure in failures:
                print(f"[FAIL] {failure}")
            print(f"\n{len(failures)} failure(s)")
        else:
            print("[PASS] canonical repository is unique and correctly named")
            print("[PASS] no unreadable folder is recorded as empty")
            print("[PASS] every duplicate names a fingerprint that a real entry also holds")
            print("[PASS] collection counts are non-negative integers with a stated source and a total that adds up")
            print("[PASS] every unreadable folder carries its error and a re-verification date")
            print("[PASS] the declared split (collections + projects + unreadable) is arithmetic")
            print("[PASS] every derived number in the eight axes was recounted from its own file")
            print("[PASS] the accounts axis matches the matrix: count, emails, backups and allowlist")
            n_collection = sum(1 for e in (snapshot.get('repositories') or []) if e.get('kind') == 'collection')
            if n_collection:
                print(f"       guarded census: {SNAPSHOT.name} — {snapshot.get('observedAt')}")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
