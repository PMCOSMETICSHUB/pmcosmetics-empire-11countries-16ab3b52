#!/usr/bin/env python3
"""Static contract check for the read-only Siri gateway.

Asserts, without network and without Node:
  1. server/siri/*.mjs is wired into server/index.mjs at /api/siri
  2. no Shopify mutation string exists anywhere in the gateway
  3. the router declares only GET handlers; write verbs are refused
  4. the gateway fails closed when SIRI_GATEWAY_TOKEN is unset
  5. the audit log is append-only and redacts credentials/PII keys
  6. .env.example documents every variable the gateway reads
  7. docs/SIRI-GATEWAY-AR.md exists and pins the same env names

Exit 0 = PASS, 1 = FAIL.
"""
from __future__ import annotations

import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
GATEWAY_DIR = ROOT / "server" / "siri"
SERVER = ROOT / "server" / "index.mjs"
ENV_EXAMPLE = ROOT / ".env.example"
DOC = ROOT / "docs" / "SIRI-GATEWAY-AR.md"

failed: list[str] = []


def fail(message: str) -> None:
    failed.append(message)


def read(path: Path) -> str:
    return path.read_text(encoding="utf-8")


def main() -> int:
    for name in ("index.mjs", "shopify-readonly.mjs", "report.mjs", "audit.mjs"):
        if not (GATEWAY_DIR / name).exists():
            fail(f"server/siri/{name} is missing")

    if failed:
        for line in failed:
            print(f"  - {line}")
        return 1

    server = read(SERVER)
    if 'app.use("/api/siri", siriGateway)' not in server:
        fail("server/index.mjs does not mount the Siri gateway at /api/siri")
    if 'import siriGateway from "./siri/index.mjs"' not in server:
        fail("server/index.mjs does not import the Siri gateway")

    gateway_text = "\n".join(read(path) for path in sorted(GATEWAY_DIR.glob("*.mjs")))

    # 2. read-only by construction: reject real GraphQL mutations, not the
    # word appearing inside a comment that documents its absence.
    for match in re.finditer(r"\bmutation\b\s*(?:\w+\s*)?[\{(]", gateway_text):
        fail(f"gateway declares a GraphQL mutation near: {match.group(0)!r}")
    for forbidden in ("productUpdate", "inventoryAdjustQuantities",
                      "orderUpdate", "productCreate", "productDelete"):
        if forbidden in gateway_text:
            fail(f"gateway contains a write operation: {forbidden}")

    # 3. only GET/HEAD handlers on the router
    router_verbs = set(re.findall(r"router\.(get|post|put|patch|delete)\(", gateway_text))
    offending = router_verbs - {"get", "head"}
    if offending:
        fail(f"router declares non-read verbs: {sorted(offending)}")
    if 'reason: "APPROVAL_REQUIRED"' not in gateway_text:
        fail("gateway does not refuse write attempts with APPROVAL_REQUIRED")

    # 4. fail closed
    if "SIRI_GATEWAY_NOT_CONFIGURED" not in gateway_text:
        fail("gateway does not fail closed when SIRI_GATEWAY_TOKEN is unset")
    if "timingSafeEqual" not in gateway_text:
        fail("gateway does not compare tokens in constant time")

    # 5. audit
    audit = read(GATEWAY_DIR / "audit.mjs")
    if "appendFile" not in audit:
        fail("audit log is not append-only")
    if '"authorization"' not in audit:
        fail("audit log does not redact the authorization header")
    if "recordAudit" not in gateway_text:
        fail("gateway never records an audit entry")

    # 6. env parity
    env_text = read(ENV_EXAMPLE)
    required_env = set(re.findall(r'process\.env\.([A-Z0-9_]+)', gateway_text))
    for key in sorted(required_env):
        if f"{key}=" not in env_text:
            fail(f".env.example does not document {key}")

    # 7. documentation
    if not DOC.exists():
        fail("docs/SIRI-GATEWAY-AR.md is missing")
    else:
        doc = read(DOC)
        for key in ("SIRI_GATEWAY_TOKEN", "SHOPIFY_STORE_DOMAIN", "SHOPIFY_ADMIN_ACCESS_TOKEN"):
            if key not in doc:
                fail(f"docs/SIRI-GATEWAY-AR.md does not mention {key}")

    if failed:
        print(f"FAIL: {len(failed)} issue(s)")
        for line in failed:
            print(f"  - {line}")
        return 1

    print("PASS: Siri gateway is read-only, authenticated, audited and documented")
    return 0


if __name__ == "__main__":
    sys.exit(main())
