"""Verify the recorded canonical logo blob SHA-1 against the real file.

The hash is read from config, never hardcoded. A previous revision pinned
54b5af26… inside this script and reported MISMATCH for eleven days after
the config had already been corrected to 2925616e… — a verifier that carries
its own copy of the truth can only disagree with the truth.
"""
import hashlib
import json
from pathlib import Path

RECORDED_IN = (
    ("config/account-integration-matrix.json", ("canonicalLogoSha",)),
    ("config/platform-identity.json", ("logoGitBlobSha",)),
)
target = Path("public/pmcosmetics-logo.svg")

data = target.read_bytes()
blob = hashlib.sha1(b"blob %d\0" % len(data) + data).hexdigest()

claims = {}
for relative, keys in RECORDED_IN:
    path = Path(relative)
    if not path.exists():
        continue
    config = json.loads(path.read_text(encoding="utf-8"))
    for key in keys:
        found = None
        stack = [config]
        while stack and found is None:
            node = stack.pop()
            if isinstance(node, dict):
                if isinstance(node.get(key), str):
                    found = node[key]
                    break
                stack.extend(v for v in node.values() if isinstance(v, (dict, list)))
            elif isinstance(node, list):
                stack.extend(v for v in node if isinstance(v, (dict, list)))
        if found:
            claims[relative] = found

print("file      :", target, f"({len(data)} bytes)")
print("git blob  :", blob)
for relative, value in claims.items():
    print(f"recorded  : {value}  ({relative})")

if not claims:
    raise SystemExit("FAIL — no recorded logo hash found in config; cannot verify")

bad = {k: v for k, v in claims.items() if v != blob}
if bad:
    for relative, value in bad.items():
        print(f"MISMATCH — {relative} records {value}, file hashes to {blob}")
    raise SystemExit(1)

print(f"MATCH — every recorded hash equals the file's blob sha1 ({len(claims)} source(s))")
