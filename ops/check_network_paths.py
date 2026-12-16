#!/usr/bin/env python3
"""Measure the network paths this estate depends on — over HTTPS only.

An earlier version of this check used DNS and TCP and was wrong, not merely
imprecise. In this runtime the socket layer answers on behalf of everything:
a name that cannot exist resolves to 172.29.2.0, and every closed port on
loopback "connects". A DNS or TCP verdict here is therefore meaningless, and a
guard built on it would have declared every host reachable forever.

What IS real is HTTPS: a host that cannot exist fails with a network error
while api.github.com returns 200. So the measurement is the HTTP status, and
nothing else is claimed. The status is read for what it means:

  200-399  reachable
  401/403  reachable — the host answered and refused, which still proves a path
  404/410  reachable but absent — the estate records that already
  5xx/429  reachable but unwell
  no status, network error  unreachable

The owner asked for Wi-Fi and Bluetooth inspection. This process has no radio
and sees no packets, so those are reported as NOT OBSERVABLE rather than
guessed at. A repository cannot know what a device's radio has associated with.

Run: python ops/check_network_paths.py
     python ops/check_network_paths.py --self-test
     python ops/check_network_paths.py --json
Exit: 0 when every required host answered, 1 when one did not, 2 when the HTTP
layer itself is unavailable.
"""
from __future__ import annotations

import json
import os
import ssl
import sys
import time
import urllib.error
import urllib.request

TIMEOUT = 15.0
CACHE = os.path.join("config", "network-paths.json")

# One attempt measures one instant, not one host. This guard failed on
# 2026-12-07T18:25:49Z because raw.githubusercontent.com timed out once at 10.6 s
# and answered on the very next run — the host had not gone anywhere, the single
# sample had. A guard that accuses a healthy platform on one unlucky packet is
# itself the defect. So a required host gets ATTEMPTS tries before it is called
# unreachable, and the attempt count is recorded so a flaky host stays visible
# instead of being retried into silence.
ATTEMPTS = 3
BACKOFF = 1.5

HOSTS = [
    ("https://api.github.com/", "required", "the canonical repository and every Actions run"),
    ("https://raw.githubusercontent.com/", "required", "mirror parity and evidence reads"),
    ("https://pmcosmetics-lgdc2mrf.myshopify.com/", "required",
     "the storefront customers reach"),
    ("https://pmcosmetics-empire-11countries.vercel.app/", "required",
     "the one live surface enforcing the gate"),
    ("https://take.app/pmcosmetics", "required", "the live ordering store"),
    ("https://rhozehqlpnmzmknlpmvf.supabase.co/auth/v1/settings", "required",
     "the primary database and auth"),
    ("https://otqhrpbxhxkrhrnjqbba.supabase.co/auth/v1/settings", "required",
     "the second live Supabase project, role unknown"),
    ("https://pmcosmetics-jn8vylmg.manus.space/", "required",
     "the Manus storefront"),
    ("https://pmcosmetics-empire-11countries-production.up.railway.app/",
     "informational", "recorded 404 — absence already known and expected"),
    ("https://sellercenter.jumia.com.eg/", "informational", "a marketplace channel"),
]


def fetch_once(url: str) -> dict:
    """One HTTP status and elapsed time. Never raises: a failure is a measurement."""
    ctx = ssl.create_default_context()
    req = urllib.request.Request(url, headers={"User-Agent": "pm-network-paths"})
    start = time.perf_counter()
    try:
        with urllib.request.urlopen(req, timeout=TIMEOUT, context=ctx) as r:
            return {"status": r.status, "finalUrl": r.geturl(),
                    "ms": round((time.perf_counter() - start) * 1000, 1)}
    except urllib.error.HTTPError as exc:
        return {"status": exc.code,
                "ms": round((time.perf_counter() - start) * 1000, 1)}
    except Exception as exc:  # noqa: BLE001 - unreachable is the result
        return {"status": None, "error": type(exc).__name__,
                "ms": round((time.perf_counter() - start) * 1000, 1)}


def fetch(url: str, attempts: int = ATTEMPTS, sleeper=time.sleep) -> dict:
    """Fetch, retrying a silence. Reports how many tries it took.

    A host is called unreachable only after every attempt came back silent. If
    any later attempt answers, the result is the answer plus attempts > 1, which
    the caller surfaces as flaky — recorded, not hidden.
    """
    first_silence = None
    for attempt in range(1, max(1, attempts) + 1):
        result = fetch_once(url)
        if result.get("status") is not None:
            return {**result, "attempts": attempt}
        if first_silence is None:
            first_silence = result
        if attempt < attempts:
            sleeper(BACKOFF * attempt)
    return {**first_silence, "attempts": attempts}


def verdict_for(result: dict) -> str:
    status = result.get("status")
    if status is None:
        return "UNREACHABLE"
    if 200 <= status < 400:
        return "REACHABLE"
    if status in (401, 403):
        return "REACHABLE_AUTH_REQUIRED"
    if status in (404, 410):
        return "REACHABLE_ABSENT"
    if status == 429 or 500 <= status < 600:
        return "REACHABLE_UNWELL"
    return "REACHABLE_OTHER"


def answers(result: dict) -> bool:
    """Did the host answer at all? Every verdict except UNREACHABLE means yes."""
    return result.get("status") is not None


def http_layer_works() -> bool:
    """One real host must answer before any absence can be believed.

    Without this, a broken HTTP layer would report every host as UNREACHABLE
    and the guard would blame ten platforms for its own blindness.
    """
    return fetch("https://api.github.com/")["status"] is not None


def self_test() -> int:
    ok = fail = 0

    def check(name, cond, detail=""):
        nonlocal ok, fail
        if cond:
            ok += 1
            print(f"  PASS  {name}")
        else:
            fail += 1
            print(f"  FAIL  {name} {detail}")

    # Verdict table — every branch, without touching the network.
    cases = [
        ({"status": 200}, "REACHABLE"),
        ({"status": 301}, "REACHABLE"),
        ({"status": 401}, "REACHABLE_AUTH_REQUIRED"),
        ({"status": 403}, "REACHABLE_AUTH_REQUIRED"),
        ({"status": 404}, "REACHABLE_ABSENT"),
        ({"status": 410}, "REACHABLE_ABSENT"),
        ({"status": 429}, "REACHABLE_UNWELL"),
        ({"status": 503}, "REACHABLE_UNWELL"),
        ({"status": 418}, "REACHABLE_OTHER"),
        ({"status": None, "error": "XHRNetworkError"}, "UNREACHABLE"),
        ({"status": None}, "UNREACHABLE"),
    ]
    for result, expected in cases:
        got = verdict_for(result)
        check(f"{result.get('status')} is {expected}", got == expected, got)

    # "Answered" is the line that matters for a required host.
    check("a 401 counts as an answer", answers({"status": 401}))
    check("a 404 counts as an answer", answers({"status": 404}))
    check("a network error is not an answer", not answers({"status": None}))
    check("REACHABLE_AUTH_REQUIRED is not UNREACHABLE",
          verdict_for({"status": 401}) != "UNREACHABLE")

    # A host with no address cannot be called present.
    check("a nonexistent host does not answer",
          not answers(fetch("https://no-such-host-9931.invalid/")))

    check("every host states why it matters", all(w.strip() for _, _, w in HOSTS))
    check("every tier is known",
          all(t in {"required", "informational"} for _, t, _ in HOSTS))
    check("hosts are unique", len({u for u, _, _ in HOSTS}) == len(HOSTS))

    # The retry must be proven, not assumed. A fake fetcher stands in for the
    # network so every branch is exercised without touching a socket.
    def scripted(*answers):
        calls = {"n": 0}

        def fake_once(_url):
            value = answers[min(calls["n"], len(answers) - 1)]
            calls["n"] += 1
            return dict(value)

        return fake_once, calls

    fake, calls = scripted({"status": None, "error": "XHRError"}, {"status": 200})
    saved = globals()["fetch_once"]
    globals()["fetch_once"] = fake
    try:
        r = fetch("https://x.invalid/", sleeper=lambda _s: None)
    finally:
        globals()["fetch_once"] = saved
    check("a single silence is retried, not believed", r.get("status") == 200, r)
    check("the retry count is reported", r.get("attempts") == 2, r.get("attempts"))
    check("the flaky host really was asked twice", calls["n"] == 2, calls["n"])
    check("a retried host stays a valid answer", answers(r))

    fake, calls = scripted({"status": None, "error": "XHRError"})
    saved = globals()["fetch_once"]
    globals()["fetch_once"] = fake
    try:
        r = fetch("https://x.invalid/", sleeper=lambda _s: None)
    finally:
        globals()["fetch_once"] = saved
    check("a host silent on every attempt is still unreachable",
          not answers(r), r)
    check("every attempt was spent before giving up", calls["n"] == ATTEMPTS, calls["n"])

    # One attempt must never be enough to blame a platform.
    check("the attempt budget is more than one", ATTEMPTS > 1, ATTEMPTS)

    print(f"{ok}/{ok + fail} self-tests passed")
    return 0 if fail == 0 else 1


def main(argv: list[str]) -> int:
    if "--self-test" in argv:
        return self_test()

    if not http_layer_works():
        print("UNVERIFIED: the HTTP layer cannot reach even api.github.com.")
        print("Nothing about any host can be concluded, and no host is blamed.")
        return 2

    results = []
    for url, tier, why in HOSTS:
        r = fetch(url)
        results.append({"url": url, "tier": tier, "why": why,
                        **r, "verdict": verdict_for(r)})

    print(f"{'verdict':22s} {'status':>6} {'ms':>8}  host")
    print("-" * 100)
    for r in results:
        host = r["url"].split("//", 1)[-1].split("/", 1)[0]
        st = r.get("status")
        print(f"{r['verdict']:22s} {(st if st else '-'):>6} {r['ms']:>7.0f}  {host}")

    required = [r for r in results if r["tier"] == "required"]
    silent = [r for r in required if not answers(r)]

    print(f"\nrequired hosts that answered : {len(required) - len(silent)}/{len(required)}")
    flaky = [r for r in required if answers(r) and r.get("attempts", 1) > 1]
    if flaky:
        print("required hosts that answered only after a retry (recorded, not hidden):")
        for r in flaky:
            print(f"  {r['url']} — answered on attempt {r['attempts']} of {ATTEMPTS} "
                  f"({r.get('ms', 0):.0f} ms)")
    if silent:
        print("required hosts that did NOT answer:")
        for r in silent:
            print(f"  {r['url']} — {r.get('error', 'no status')} ({r['why']})")

    print("\nNOT OBSERVABLE from this runtime, and therefore not guessed at:")
    print("  Wi-Fi association, SSID, signal strength, channel — this process has no radio")
    print("  Bluetooth pairing history and nearby devices      — same")
    print("  Traffic history of any host                       — a process sees no packets")
    print("  DNS and raw TCP verdicts                          — the socket layer here")
    print("    resolves every name and connects to every port, so it is not measured")

    try:
        with open(CACHE, "w", encoding="utf-8") as fh:
            json.dump({
                "observedAt": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
                "requiredAnswered": len(required) - len(silent),
                "requiredTotal": len(required),
                "requiredFlaky": [r["url"] for r in flaky],
                "attemptsPerHost": ATTEMPTS,
                "results": results,
            }, fh, indent=2, ensure_ascii=False)
            fh.write("\n")
        print(f"\nwrote {CACHE}")
    except OSError as exc:
        print(f"\ncould not write {CACHE}: {exc}")

    if "--json" in argv:
        print(json.dumps({"answered": len(required) - len(silent),
                          "total": len(required)}, indent=2))

    return 0 if not silent else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
