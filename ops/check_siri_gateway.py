#!/usr/bin/env python3
"""Verify the Siri gateway contract, statically, with no network and no token.

The gateway is a read-only HTTP surface Apple Shortcuts can call. Its promise is
that nothing an accidental shortcut does can change stock, price, orders or
publication. That promise lives entirely in `server/siri/*.mjs`, so the contract
is checked there, against the source, not against a running server:

  1. Every route is a GET. No `router.post/put/patch/delete` exists, and the
     method gate answers 403 APPROVAL_REQUIRED before any route can run.
  2. No GraphQL operation in the gateway is a mutation, and no write-verb
     document name appears anywhere in the surface.
  3. A missing SIRI_GATEWAY_TOKEN fails closed with 503 before any read.
  4. The token is compared with timingSafeEqual over SHA-256 digests, never
     with `===` on the raw string.
  5. Every request writes an audit line, and the redactor lists the secrets and
     customer identifiers it must never persist.
  6. The served route set equals the route set docs/SIRI-GATEWAY-AR.md
     publishes, so the documentation cannot invent an endpoint.

A check that cannot read its input fails: an unreadable file has verified
nothing. `--self-test` mutates a private copy to prove each assertion actually
bites, so a guard that silently stopped checking would fail here instead.

    python3 ops/check_siri_gateway.py
    python3 ops/check_siri_gateway.py --self-test
"""
from __future__ import annotations

import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
GATEWAY = ROOT / "server" / "siri"
DOC = ROOT / "docs" / "SIRI-GATEWAY-AR.md"
SERVER = ROOT / "server" / "index.mjs"

ROUTE_SOURCES = ("index.mjs", "report.mjs", "audit.mjs", "shopify-readonly.mjs")

# The published surface. Keeping this literal — instead of parsing the doc and
# comparing it to itself — is what makes a doc/code disagreement visible.
PUBLISHED_ROUTES = ["/status", "/daily-report", "/products", "/orders", "/inventory"]

FORBIDDEN_OPERATIONS = [
    "mutation",
    "productUpdate",
    "productCreate",
    "productDelete",
    "inventoryAdjustQuantities",
    "inventorySetQuantities",
    "orderUpdate",
    "orderCancel",
    "publishablePublish",
    "metafieldDelete",
]

REQUIRED_REDACTIONS = ["authorization", "token", "email", "phone", "address"]


def read(path: Path) -> str:
    if not path.is_file():
        raise SystemExit(f"FAIL: {path.relative_to(ROOT)} does not exist — "
                         "the guard cannot verify a file that is not there")
    return path.read_text(encoding="utf-8")


def strip_comments(source: str) -> str:
    """Drop // and /* */ comments so prose about writes is not read as code."""
    source = re.sub(r"/\*.*?\*/", "", source, flags=re.S)
    return re.sub(r"(?m)^\s*//.*$|(?<=[\s;,)])//[^\n]*$", "", source)


def sources() -> dict:
    """Every input the checks read, loaded once so --self-test can mutate a copy."""
    out = {}
    for name in ROUTE_SOURCES:
        path = GATEWAY / name
        if path.is_file():
            out[name] = path.read_text(encoding="utf-8")
    if "index.mjs" not in out:
        raise SystemExit("FAIL: server/siri/index.mjs is missing — the gateway has "
                         "been moved or deleted, so there is nothing to verify")
    out["__server__"] = read(SERVER) if SERVER.is_file() else ""
    out["__doc__"] = read(DOC) if DOC.is_file() else ""
    return out


def check_routes_only_get(files: dict, problems: list) -> None:
    code = strip_comments(files["index.mjs"])
    for verb in ("post", "put", "patch", "delete"):
        if re.search(r"\brouter\." + verb + r"\s*\(", code):
            problems.append("server/siri/index.mjs declares a router." + verb + "() route — "
                            "the gateway is read-only by construction")
    routes = re.findall(r"\brouter\.get\(\s*[\"']([^\"']+)[\"']", code)
    if sorted(set(routes)) != sorted(PUBLISHED_ROUTES):
        problems.append("server/siri/index.mjs serves " + str(sorted(set(routes))) +
                        " but the contract publishes " + str(sorted(PUBLISHED_ROUTES)))


def check_method_gate(files: dict, problems: list) -> None:
    code = strip_comments(files["index.mjs"])
    gate = re.search(r"req\.method\s*!==\s*[\"']GET[\"'][\s\S]{0,1200}?status\(403\)", code)
    if not gate:
        problems.append("server/siri/index.mjs has no 403 gate for non-GET methods — "
                        "a POST could reach a route handler")
    elif "APPROVAL_REQUIRED" not in code[gate.start():gate.start() + 1600]:
        problems.append("the non-GET gate does not answer APPROVAL_REQUIRED — callers "
                        "cannot tell a refusal from a crash")
    first_gate = code.find('req.method !== "GET"')
    first_route = code.find("router.get(")
    if first_gate == -1 or (first_route != -1 and first_gate > first_route):
        problems.append("the method gate is registered after the first route — a "
                        "non-GET request would run a handler before being refused")


def check_no_mutation(files: dict, problems: list) -> None:
    # Only the surface's own sources. The doc legitimately discusses mutations
    # in prose, and server/index.mjs is the mount, not the gateway.
    for name in sorted(n for n in files if not n.startswith("__")):
        code = strip_comments(files[name])
        for needle in FORBIDDEN_OPERATIONS:
            if re.search(r"\b" + needle + r"\b", code):
                problems.append("server/siri/" + name + " names `" + needle +
                                "` — the gateway must contain no write operation at all")


def check_fails_closed(files: dict, problems: list) -> None:
    code = strip_comments(files["index.mjs"])
    if "SIRI_GATEWAY_NOT_CONFIGURED" not in code:
        problems.append("server/siri/index.mjs never reports "
                        "SIRI_GATEWAY_NOT_CONFIGURED — an unset token would not fail closed")
    closed = re.search(r"if\s*\(\s*!\s*GATEWAY_TOKEN\s*\)[\s\S]{0,600}?status\(503\)", code)
    if not closed:
        problems.append("server/siri/index.mjs does not answer 503 when "
                        "SIRI_GATEWAY_TOKEN is unset")
    first_token = code.find("if (!GATEWAY_TOKEN)")
    # Call sites, not the import list at the top of the file.
    reads = [code.find("fetch" + n + "(") for n in
             ("Products", "RecentOrders", "VariantInventory")
             if code.find("fetch" + n + "(") != -1]
    first_read = min(reads) if reads else -1
    if first_token == -1 or (first_read != -1 and first_token > first_read):
        problems.append("the missing-token check runs after a Shopify read — "
                        "an unconfigured gateway would still call the store")


def check_constant_time(files: dict, problems: list) -> None:
    code = strip_comments(files["index.mjs"])
    if "timingSafeEqual" not in code:
        problems.append("server/siri/index.mjs does not use timingSafeEqual — token "
                        "comparison would leak length and prefix timing")
    if not re.search(r"createHash\(\s*[\"']sha256[\"']\s*\)", code):
        problems.append("the token is not compared over sha256 digests — "
                        "timingSafeEqual throws on differing lengths, so a raw "
                        "compare would fail open or crash")
    if re.search(r"presented\s*===\s*GATEWAY_TOKEN|GATEWAY_TOKEN\s*===\s*presented", code):
        problems.append("server/siri/index.mjs compares the token with === — "
                        "that is neither constant-time nor length-safe")


def check_audit(files: dict, problems: list) -> None:
    audit = strip_comments(files.get("audit.mjs", ""))
    if not audit:
        problems.append("server/siri/audit.mjs is missing — no request would be recorded")
        return
    if "REDACTED_KEYS" not in audit:
        problems.append("server/siri/audit.mjs has no redaction list")
        return
    block = re.search(r"REDACTED_KEYS\s*=\s*new Set\(\[([\s\S]*?)\]\)", audit)
    listed = set(re.findall(r"[\"']([a-z_]+)[\"']", block.group(1))) if block else set()
    for key in REQUIRED_REDACTIONS:
        if key not in listed:
            problems.append("server/siri/audit.mjs does not redact `" + key +
                            "` — a secret or a customer identifier could reach the log")
    index = strip_comments(files["index.mjs"])
    if "recordAudit" not in index:
        problems.append("server/siri/index.mjs never calls recordAudit — the audit "
                        "log would stay empty while the gateway served reads")
    if not re.search(r"createRateLimit|rateLimit\(", index):
        problems.append("server/siri/index.mjs has no rate limit — a looping "
                        "shortcut could exhaust the Shopify read budget")


def check_documented_surface(files: dict, problems: list) -> None:
    doc = files.get("__doc__", "")
    if not doc:
        problems.append("docs/SIRI-GATEWAY-AR.md is missing — the published "
                        "surface cannot be compared to the served one")
        return
    documented = sorted(set(re.findall(r"`GET\s+(/api/siri/[a-z-]+)`", doc)))
    expected = sorted({"/api/siri" + r for r in PUBLISHED_ROUTES})
    if documented != expected:
        problems.append("docs/SIRI-GATEWAY-AR.md documents " + str(documented) +
                        " but the gateway serves " + str(expected))


def check_mounted(files: dict, problems: list) -> None:
    body = files.get("__server__", "")
    if not body:
        problems.append("server/index.mjs is missing — the gateway is not mounted")
        return
    if "/api/siri" not in body:
        problems.append("server/index.mjs does not mount the gateway at /api/siri — "
                        "the shortcuts in the doc would 404")


CHECKS = [
    ("routes are GET only", check_routes_only_get),
    ("non-GET is refused with 403", check_method_gate),
    ("no GraphQL mutation anywhere", check_no_mutation),
    ("an unset token fails closed", check_fails_closed),
    ("token compared in constant time", check_constant_time),
    ("every request is audited", check_audit),
    ("the documented surface is the served surface", check_documented_surface),
    ("the gateway is mounted", check_mounted),
]


def run(files: dict) -> list:
    problems = []
    for _, fn in CHECKS:
        fn(files, problems)
    return problems


def self_test() -> int:
    """Mutate a copy and prove each check notices. A guard that stopped checking
    would pass the real tree and fail here."""
    base = sources()
    if run(base):
        print("FAIL: the real tree already violates the contract — "
              "self-test needs a passing baseline")
        return 1

    mutations = [
        ("routes are GET only",
         lambda f: f.__setitem__("index.mjs", f["index.mjs"] + '\nrouter.post("/inventory", h)\n')),
        ("non-GET is refused with 403",
         lambda f: f.__setitem__("index.mjs", f["index.mjs"].replace("status(403)", "status(400)"))),
        ("no GraphQL mutation anywhere",
         lambda f: f.__setitem__("shopify-readonly.mjs",
                                 f["shopify-readonly.mjs"] + "\nconst X = `mutation { productUpdate { id } }`;\n")),
        ("an unset token fails closed",
         lambda f: f.__setitem__("index.mjs", f["index.mjs"].replace("status(503)", "status(200)"))),
        ("token compared in constant time",
         lambda f: f.__setitem__("index.mjs",
                                 f["index.mjs"].replace("timingSafeEqual(a, b)", "a === b")
                                              .replace("timingSafeEqual", "shallowEqual"))),
        ("every request is audited",
         lambda f: f.__setitem__("audit.mjs",
                                 f["audit.mjs"].replace('"email",', "").replace('"phone",', ""))),
        ("the documented surface is the served surface",
         lambda f: f.__setitem__("__doc__", f["__doc__"].replace("/api/siri/orders",
                                                                 "/api/siri/orders-v2"))),
        ("the gateway is mounted",
         lambda f: f.__setitem__("__server__", f["__server__"].replace("/api/siri",
                                                                       "/api/voice"))),
    ]

    failures = 0
    for name, change in mutations:
        files = dict(base)
        change(files)
        caught = run(files)
        if caught:
            print("  PASS  self-test: " + name + " -> " + str(len(caught)) + " problem(s) reported")
        else:
            print("  FAIL  self-test: " + name + " -> the check did not notice")
            failures += 1
    return 1 if failures else 0


def main(argv) -> int:
    if "--self-test" in argv:
        code = self_test()
        if code:
            return code
    files = sources()
    problems = run(files)
    print("Siri gateway contract — read-only by construction")
    print("  routes:  " + ", ".join("/api/siri" + r for r in PUBLISHED_ROUTES))
    print("  sources: " + ", ".join(sorted(files)))
    if problems:
        print("\nFAIL: " + str(len(problems)) + " contract violation(s)")
        for p in problems:
            print("  - " + p)
        return 1
    print("  PASS  every route is GET; non-GET refused 403 APPROVAL_REQUIRED")
    print("  PASS  no mutation, no product/inventory/order write name")
    print("  PASS  missing token fails closed 503 before any read")
    print("  PASS  sha256 + timingSafeEqual token compare")
    print("  PASS  audit line per request, secrets and customer ids redacted")
    print("  PASS  documented surface equals served surface")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
