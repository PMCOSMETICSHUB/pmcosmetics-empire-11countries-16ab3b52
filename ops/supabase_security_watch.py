#!/usr/bin/env python3
"""Measure the two Supabase auth settings that make this project a risk.

The estate records two warnings: anonymous sign-ins are enabled, and leaked
password protection is disabled. Both were read from the dashboard. This script
turns that into a command whose answer is measured, so "is it fixed yet" stops
being a matter of memory.

It needs an `anon` key, which is a public client key by design — but it is still
a credential, so it is read from the environment and never written anywhere:

    SUPABASE_ANON_KEY=... python3 ops/supabase_security_watch.py
    SUPABASE_ANON_KEY=... python3 ops/supabase_security_watch.py --json
    python3 ops/supabase_security_watch.py --self-test

Without the key it reports UNVERIFIED and exits 0: not knowing is not a failure,
but it is also not a pass. With the key it reads `/auth/v1/settings` and says
plainly whether each warning is still there.

It reads two settings and writes nothing. It never creates a user, never signs
in, never calls the management API, and holds no service_role key — a
service_role key in a script is the exact leak this repository forbids.

Exit codes: 0 settings safe or unknown, 1 a warning is still open.
"""
from __future__ import annotations

import json
import os
import sys
import urllib.error
import urllib.request

# Both project refs are live: each answers "Invalid API key" to a deliberately
# wrong key, while a non-existent ref does not answer at all. They are recorded
# here so a future reader does not re-litigate which one is real.
PROJECTS = {
    "rhozehqlpnmzmknlpmvf": "the ref in every config file: auth, storage, registry",
    "otqhrpbxhxkrhrnjqbba": "seen only in a dashboard CSP header; live, purpose unknown",
}

TIMEOUT = 15


def probe(ref: str, anon_key: str | None) -> dict:
    """Read /auth/v1/settings. Shapes the answer into the two settings we care about."""
    url = f"https://{ref}.supabase.co/auth/v1/settings"
    headers = {"apikey": anon_key} if anon_key else {}
    request = urllib.request.Request(url, headers=headers, method="GET")
    try:
        with urllib.request.urlopen(request, timeout=TIMEOUT) as response:
            body = json.loads(response.read().decode("utf-8"))
            return {"ref": ref, "status": response.status, "reachable": True,
                    "settings": body}
    except urllib.error.HTTPError as error:
        detail = error.read().decode("utf-8", errors="replace")[:200]
        return {"ref": ref, "status": error.code, "reachable": True,
                "settings": None, "detail": detail}
    except Exception as error:  # noqa: BLE001 - a timeout is an answer too
        return {"ref": ref, "status": None, "reachable": False,
                "settings": None, "detail": f"{type(error).__name__}: {error}"}


def interpret(settings: dict) -> dict:
    """Turn a settings body into the two facts, without guessing.

    Supabase reports `disable_signup`, `external`, and `mailer_autoconfirm`; the
    anonymous provider appears under `external_anonymous_users_enabled` on newer
    projects and inside `external` as `anonymous_users` on older ones. Both are
    checked, and a key that is absent is reported as absent rather than false —
    "the API did not say" is different from "it said no".
    """
    out: dict = {}
    if "external_anonymous_users_enabled" in settings:
        out["anonymousSignIns"] = bool(settings["external_anonymous_users_enabled"])
        out["anonymousSource"] = "external_anonymous_users_enabled"
    elif isinstance(settings.get("external"), dict) and "anonymous_users" in settings["external"]:
        out["anonymousSignIns"] = bool(settings["external"]["anonymous_users"])
        out["anonymousSource"] = "external.anonymous_users"
    else:
        out["anonymousSignIns"] = None
        out["anonymousSource"] = "not reported"

    # Leaked-password protection is not exposed by /auth/v1/settings. Say so
    # instead of inventing a value from a field that looks similar.
    out["leakedPasswordProtection"] = None
    out["leakedSource"] = "not exposed by /auth/v1/settings; dashboard only"

    if "disable_signup" in settings:
        out["signupDisabled"] = bool(settings["disable_signup"])
    return out


def main(argv: list[str]) -> int:
    as_json = "--json" in argv
    anon_key = os.environ.get("SUPABASE_ANON_KEY", "").strip() or None

    results = []
    for ref, note in PROJECTS.items():
        row = probe(ref, anon_key)
        row["note"] = note
        if row.get("settings"):
            row.update(interpret(row["settings"]))
            row["settings"] = None  # the body may carry keys; the facts are enough
        results.append(row)

    open_warnings = [
        r for r in results
        if r.get("anonymousSignIns") is True
    ]

    report = {
        "anonKeyPresent": bool(anon_key),
        "projects": results,
        "warningsStillOpen": [
            {"ref": r["ref"], "warning": "anonymous sign-ins enabled"} for r in open_warnings
        ],
        "verdict": (
            "UNVERIFIED — set SUPABASE_ANON_KEY to measure the settings"
            if not anon_key
            else ("WARNING — anonymous sign-ins are still enabled" if open_warnings
                  else "no anonymous-sign-in warning on either project")
        ),
    }

    if as_json:
        print(json.dumps(report, ensure_ascii=False, indent=2))
    else:
        print("Supabase auth security watch")
        print("-" * 52)
        print(f"anon key supplied: {'yes' if anon_key else 'no'}")
        for row in results:
            state = "reachable" if row["reachable"] else "NO ANSWER"
            print(f"\n{row['ref']}  [{state}, HTTP {row['status']}]")
            print(f"  {row['note']}")
            if row.get("anonymousSignIns") is not None:
                print(f"  anonymous sign-ins        : {'ENABLED' if row['anonymousSignIns'] else 'disabled'}"
                      f"  (via {row['anonymousSource']})")
            elif anon_key:
                print("  anonymous sign-ins        : not reported by this endpoint")
            print("  leaked-password protection: not exposed by the API — dashboard only")
        print(f"\n{report['verdict']}")

    return 1 if open_warnings else 0


def self_test() -> int:
    rounds: list[tuple[str, bool, str]] = []

    def case(name: str, ok: bool, detail: str = "") -> None:
        rounds.append((name, ok, detail))

    case("newer field: anonymous on is reported as on",
         interpret({"external_anonymous_users_enabled": True})["anonymousSignIns"] is True)
    case("newer field: anonymous off is reported as off",
         interpret({"external_anonymous_users_enabled": False})["anonymousSignIns"] is False)
    case("older field: external.anonymous_users is read",
         interpret({"external": {"anonymous_users": True}})["anonymousSignIns"] is True)
    case("a missing field is None, never False",
         interpret({})["anonymousSignIns"] is None,
         "absent is not the same as disabled")
    case("leaked-password protection is never invented",
         interpret({"external_anonymous_users_enabled": True})["leakedPasswordProtection"] is None,
         "not exposed by the endpoint")
    case("disable_signup is surfaced when present",
         interpret({"disable_signup": True}).get("signupDisabled") is True)
    case("an empty settings body does not crash", isinstance(interpret({}), dict))
    case("both project refs are declared", len(PROJECTS) == 2, f"{len(PROJECTS)} refs")
    # The guard must never READ a service-role key: one in a script is the leak
    # this repository forbids. The test looks for a read, not for the word —
    # mentioning it in a comment is what explains why it is absent.
    source = open(__file__, encoding="utf-8").read()
    reads = [line for line in source.splitlines()
             if "os.environ" in line or "getenv" in line]
    case("no service-role key is read anywhere",
         all("SERVICE_ROLE" not in line.upper() for line in reads),
         f"{len(reads)} environment read(s), none for a service key")

    failed = [r for r in rounds if not r[1]]
    for name, ok, detail in rounds:
        print(f"[{'PASS' if ok else 'FAIL'}] {name}" + (f"  ({detail})" if detail else ""))
    print()
    print(f"{len(rounds) - len(failed)}/{len(rounds)} cases behaved as expected")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(self_test() if "--self-test" in sys.argv[1:] else main(sys.argv[1:]))
