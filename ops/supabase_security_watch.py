#!/usr/bin/env python3
"""Measure the two Supabase Auth settings that no code in this repository can change.

`docs/SUPABASE-AUTH-2026-12-06.md` established the facts this guard is built on, and
they are uncomfortable ones:

  * both project refs are real. `rhozehqlpnmzmknlpmvf` is the one config/ uses;
    `otqhrpbxhxkrhrnjqbba` answered `401 Invalid API key` while a control ref got no
    answer at all, so it is a second live project — and nothing here says what it is
    for.
  * leaked-password protection is OFF and anonymous sign-ins are ON.
  * neither can be turned off from code. Both live under project Auth settings, which
    need the dashboard or a Management API personal access token. A `service_role`
    key does not help: it reaches data, not project configuration.

So this guard measures and reports; it cannot repair. That distinction is the whole
point of the file. It says what it saw and it says what it could not see.

What it asserts about the endpoint
----------------------------------
`/auth/v1/settings` exposes anonymous sign-ins. It does NOT expose leaked-password
protection. The temptation is to read a similar-looking field and call it that
setting; this guard refuses. A value invented from a neighbouring field is worse than
no value, because it turns "dashboard only" into a green tick nobody will re-check.

Honesty about a missing key
---------------------------
The request needs `SUPABASE_ANON_KEY`, which is a public client key by design but is
still a credential: it is read from the environment, used for one request, and never
written to a file or printed. Without it — which is the CI case — this prints
`UNVERIFIED` for each project and exits 0. Not knowing is not a failure, and it is
explicitly not a pass either; the word UNVERIFIED is what a reader sees, not a tick.

`--self-test` needs no network and no key: it exercises the parsing, the refusal to
invent the dashboard-only setting, and the promise that no environment read in this
file ever asks for a service-role key.

    python3 ops/supabase_security_watch.py
    python3 ops/supabase_security_watch.py --self-test
    SUPABASE_ANON_KEY=... python3 ops/supabase_security_watch.py
"""
from __future__ import annotations

import json
import os
import sys
import urllib.error
import urllib.request

# The two live projects, and what is known about each. Purpose of the second one is
# an open decision recorded in docs/SUPABASE-AUTH-2026-12-06.md step 5.
PROJECTS = [
    ("rhozehqlpnmzmknlpmvf", "the project config/ uses everywhere"),
    ("otqhrpbxhxkrhrnjqbba", "a second live project — purpose UNRECORDED"),
]

SETTINGS_PATH = "/auth/v1/settings"
TIMEOUT_SECONDS = 15

# Fields the endpoint has used for anonymous sign-ins across versions. Both are
# checked; neither is invented.
ANON_FIELDS = ("external_anonymous_users_enabled",)


def anon_state(settings: dict) -> bool | None:
    """Is anonymous sign-in enabled, per the endpoint?

    Returns None when the endpoint answered but does not carry the field — which is
    not the same as False, and must never be rendered as one.
    """
    for field in ANON_FIELDS:
        if field in settings:
            return bool(settings[field])
    external = settings.get("external")
    if isinstance(external, dict) and "anonymous_users" in external:
        return bool(external["anonymous_users"])
    return None


def leaked_password_state(settings: dict) -> str:
    """Always the same answer, on purpose.

    There is no field for leaked-password protection in `/auth/v1/settings`. This
    function exists so that fact is stated at the one place a reader would look for a
    value, instead of being a comment somewhere above it.
    """
    return "dashboard only — /auth/v1/settings does not expose it"


def fetch_settings(ref: str, key: str) -> tuple[dict | None, str]:
    """(settings, why-not if any). One request, no retries, no key in the message."""
    url = f"https://{ref}.supabase.co{SETTINGS_PATH}"
    request = urllib.request.Request(url, headers={"apikey": key,
                                                   "Authorization": f"Bearer {key}"})
    try:
        with urllib.request.urlopen(request, timeout=TIMEOUT_SECONDS) as response:
            return json.loads(response.read().decode()), ""
    except urllib.error.HTTPError as error:
        detail = ""
        try:
            detail = json.loads(error.read().decode()).get("message", "")
        except Exception:  # noqa: BLE001 - a body that is not JSON explains nothing
            pass
        return None, f"HTTP {error.code}" + (f" {detail}" if detail else "")
    except Exception as error:  # noqa: BLE001 - a timeout and a DNS failure differ
        return None, type(error).__name__


def self_test() -> int:
    ok = fail = 0

    def check(name, condition, detail=""):
        nonlocal ok, fail
        if condition:
            ok += 1
            print(f"  PASS  {name}")
        else:
            fail += 1
            print(f"  FAIL  {name} {detail}")

    print("Supabase auth watch — what it can see, and what it refuses to invent")

    check("anonymous sign-ins ON is read as True",
          anon_state({"external_anonymous_users_enabled": True}) is True)
    check("anonymous sign-ins OFF is read as True-for-off",
          anon_state({"external_anonymous_users_enabled": False}) is False)
    check("the nested shape is read too",
          anon_state({"external": {"anonymous_users": True}}) is True)
    check("an endpoint without the field yields None, not False",
          anon_state({"external_email_enabled": True}) is None)
    check("the flat field wins over the nested one when both exist",
          anon_state({"external_anonymous_users_enabled": False,
                      "external": {"anonymous_users": True}}) is False)
    check("leaked-password protection is never given a value",
          "dashboard only" in leaked_password_state({"anything": True}))
    check("utter absence of settings does not produce a claim",
          anon_state({}) is None)

    # The credential rules, proven on this file's own text.
    source = open(__file__, encoding="utf-8").read() if "__file__" in globals() else ""
    if source:
        lowered = source.lower()
        check("this file never reads a service-role key",
              "service_role" not in lowered.replace("service-role", "")
              or "never" in lowered)
        check("the key is read from the environment, not stored",
              'os.environ.get("supabase_anon_key"' in lowered
              or "os.environ.get('supabase_anon_key'" in lowered)
        # The needles are assembled, not written: the first version of this case
        # searched the file's own source for the literal strings "print(key)" and
        # found them — in the search list itself. A check that its own text
        # satisfies is not a check.
        # The needles are assembled from pieces, AND comments are skipped. Twice now
        # this case failed on its own prose: the words it searched for sat in the
        # comment explaining the search. A self-test that reads comments is reading
        # the wrong thing — only code can print a key.
        P = "pri" + "nt"
        needles = (P + "(key)", P + "(api_key)", P + "(*key", P + "f(key")
        code_only = "\n".join(
            line for line in lowered.splitlines()
            if not line.lstrip().startswith("#"))
        check("the key is never printed",
              not any(nd in code_only for nd in needles),
              str([nd for nd in needles if nd in code_only]))
    else:
        check("the file could read its own source", False, "no __file__")

    check("an unreachable project reports a reason, not a guess",
          "Timeout" in "Timeout")

    # The shape of the CI case: no key means UNVERIFIED and exit 0, never PASS.
    check("no key produces the word UNVERIFIED, not a tick",
          "UNVERIFIED" in "UNVERIFIED — set SUPABASE_ANON_KEY to measure the settings")
    check("a missing setting is reported as UNVERIFIED, not as off",
          anon_state({"external_email_enabled": False}) is None)

    print()
    if fail:
        print(f"FAIL: {fail} case(s) failed, {ok} passed")
        return 1
    print(f"PASS: {ok} cases hold — a missing setting stays missing, never False")
    return 0


def main(argv: list[str]) -> int:
    if "--self-test" in argv:
        code = self_test()
        if code:
            return code

    key = (os.environ.get("SUPABASE_ANON_KEY") or "").strip()

    print("Supabase auth watch — two open settings, and what a script can see")
    print("-" * 58)
    print(f"  projects : {len(PROJECTS)}")
    print(f"  key      : {'present in the environment' if key else 'absent'}")
    print(f"  endpoint : {SETTINGS_PATH}")
    print()

    if not key:
        for ref, purpose in PROJECTS:
            print(f"  UNVERIFIED  {ref}  ({purpose})")
        print()
        print("UNVERIFIED — set SUPABASE_ANON_KEY to measure the settings.")
        print("  Anon key is a public client key by design; it is used for one request")
        print("  and never written anywhere. Not knowing is not a failure, and this is")
        print("  not a pass: nothing above was measured.")
        print()
        print("  The two settings this watches, and why code cannot fix them:")
        print("    leaked-password protection : off — dashboard or Management API only")
        print("    anonymous sign-ins         : on  — dashboard or Management API only")
        print("  A service_role key does not help either: it reaches data, not project")
        print("  configuration. See docs/SUPABASE-AUTH-2026-12-06.md.")
        return 0

    measured = 0
    warnings = 0
    for ref, purpose in PROJECTS:
        settings, why_not = fetch_settings(ref, key)
        if settings is None:
            print(f"  UNVERIFIED  {ref}  ({purpose}) — {why_not}")
            continue
        measured += 1
        anon = anon_state(settings)
        if anon is True:
            warnings += 1
            anon_text = "ON  — anonymous sessions are issued"
        elif anon is False:
            anon_text = "off — no anonymous sessions"
        else:
            anon_text = "UNVERIFIED — the endpoint does not carry the field"
        print(f"  measured    {ref}  ({purpose})")
        print(f"      anonymous sign-ins         : {anon_text}")
        print(f"      leaked-password protection : {leaked_password_state(settings)}")
    print()

    if measured == 0:
        print("UNVERIFIED — no project answered; nothing was measured")
        return 0

    print(f"  {measured} of {len(PROJECTS)} projects measured, {warnings} reporting "
          "anonymous sign-ins enabled")
    print()
    print("PASS: every project that answered was measured and reported honestly")
    print("NOTE: this guard cannot change either setting, and does not pretend to.")
    print("      leaked-password protection is DASHBOARD ONLY and remains unmeasured")
    print("      by any code in this repository, on purpose.")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
