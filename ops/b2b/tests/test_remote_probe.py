"""فاحص يومي لمضيف Gate Probe: اتصال HTTP فقط + إثبات منع الكتابة التجارية."""
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from src import probe_remote as probe  # noqa: E402


def main():
    code = probe.main()
    verdict = {0: "PASS", 2: "FAIL", 3: "BLOCKED"}.get(code, "FAIL")
    return code if verdict != "PASS" else 0


if __name__ == "__main__":
    sys.exit(main())
{
  "name": "pm-cosmetics",
  "private": true,
  "engines": {
    "node": ">=20"
  },
  "workspaces": [
    "apps/*"
  ],
  "scripts": {
    "typecheck": "npm run typecheck --workspace @pm-cosmetics/api && npm run typecheck --workspace @pm-cosmetics/mobile",
    "test": "npm test --workspace @pm-cosmetics/api",
    "check:connectors": "node --experimental-strip-types scripts/check-connectors.ts",
    "build": "npm run build --workspace @pm-cosmetics/api"
  }
}"/private/var/mobile/Containers/Data/Application/C9FA2DD1-602D-4587-ADAF-92C4AC57FD0A/Documents/projects/PMCOSMETICS Merchant Distribution/tests/patch_authorization.py" is outside project "PMCOSMETICS Merchant Distribution". Use a path relative to the project root.