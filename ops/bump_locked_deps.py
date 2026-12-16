#!/usr/bin/env python3
"""Bump the npm advisories that Dependabot flags against the ROOT lockfile to
their first patched releases, editing package-lock.json (and package.json for
the two direct deps) in place.

Every new version satisfies the range its parent already declares, so no parent
edge in the lock has to change. Integrity hashes come from registry.npmjs.org
metadata for the exact tarballs. Output goes to ops/out/bump-log.txt.

Usage: python3 ops/bump_locked_deps.py [--check]
"""
import json
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
LOCK = os.path.join(ROOT, "package-lock.json")
MANIFEST = os.path.join(ROOT, "package.json")
LOG = os.path.join(ROOT, "ops", "out", "bump-log.txt")

BUMPS = {
    "node_modules/follow-redirects": (
        "1.16.3",
        "https://registry.npmjs.org/follow-redirects/-/follow-redirects-1.16.3.tgz",
        "sha512-toOSoqN6d51Wjf1aOFJYcoVv1aND9rj/CwjLU0Vz40oDuSpWDayCeKe4JpL5NL0WdFvoOOCI3BRo69HahjbR1A==",
    ),
    "node_modules/qs": (
        "6.16.1",
        "https://registry.npmjs.org/qs/-/qs-6.16.1.tgz",
        "sha512-5Px6J7rfHBAGUhNQ3es4YzcOdBBw0SDcVtThJml4RdnKw4tKs2epA0kPZ+K8X+WiHktT93RHVcQ/3ym5aTCgtg==",
    ),
    "node_modules/body-parser": (
        "1.20.9",
        "https://registry.npmjs.org/body-parser/-/body-parser-1.20.9.tgz",
        "sha512-FISIQxV5u91Y9gvuFq3q/tA/qTqLJn3AhRcEvyozyhJTh5OBFFtv827AdHU7Rbyct4r+Ba1/99oFa1Y3yuFsdw==",
    ),
    "node_modules/multer": (
        "2.5.0",
        "https://registry.npmjs.org/multer/-/multer-2.5.0.tgz",
        "sha512-BsqOzYGVq49JcW2IzoSAxeKYRevb+dGGPPWleOR8Lrlk4igwxu1/9pwSXlByhCb7MVZDrNJFC0IBP5/O5nLYRw==",
    ),
    "node_modules/ip-address": (
        "10.7.4",
        "https://registry.npmjs.org/ip-address/-/ip-address-10.7.4.tgz",
        "sha512-DWBMKyeM25D70nrIiTkgQth59/G+naKOTep6huF9j+GmeK3DMD60Zvxg5d5qQnz+38AHgou6ean2LECX+lrKDg==",
    ),
    "node_modules/zod": (
        "4.6.6",
        "https://registry.npmjs.org/zod/-/zod-4.6.6.tgz",
        "sha512-4UmzQUF5fxvfcYHlbjBmejU+w+hbDnWFx4aS8kBx7nPBHcO2SqPbpAG8snbdg+Xse4pRefR98hgjFgIMCI/UhA==",
    ),
    "node_modules/handlebars": (
        "4.7.10",
        "https://registry.npmjs.org/handlebars/-/handlebars-4.7.10.tgz",
        "sha512-P5VJMVM7qgBn6vjXMw8WG9uVI+ncf2pi72j4de4yz5ZULLj2RGqLYaKOYGsgyrViQ0tePOVlN1tDCCXXtFqXKg==",
    ),
    "node_modules/cross-spawn": (
        "7.1.1",
        "https://registry.npmjs.org/cross-spawn/-/cross-spawn-7.1.1.tgz",
        "sha512-5C1f5EJPk6MZcJQRmWrfv8T5Vo+9H/OIZTOJdrTAZlmQDeMdmZxMQD6IHJMkvmF253SajbDvJ8UHJy3xjj9tyA==",
    ),
}

MANIFEST_RANGES = {
    "dependencies": {"multer": "^2.5.0", "zod": "^4.6.6"},
}

lines = []


def w(s=""):
    lines.append(s)


def main():
    check = "--check" in sys.argv
    with open(LOCK, encoding="utf-8") as fh:
        lock = json.load(fh)
    with open(MANIFEST, encoding="utf-8") as fh:
        manifest = json.load(fh)

    changed = []
    for path, (version, resolved, integrity) in BUMPS.items():
        entry = lock["packages"].get(path)
        if entry is None:
            w("MISSING in lock: %s" % path)
            continue
        if entry.get("version") == version:
            continue
        changed.append("%s %s -> %s" % (path.replace("node_modules/", ""), entry.get("version"), version))
        if not check:
            entry["version"] = version
            entry["resolved"] = resolved
            entry["integrity"] = integrity

    for section, ranges in MANIFEST_RANGES.items():
        for name, rng in ranges.items():
            old = manifest.get(section, {}).get(name)
            if old and old != rng:
                changed.append("package.json %s: %s -> %s" % (name, old, rng))
                if not check:
                    manifest[section][name] = rng
                    lock["packages"][""][section][name] = rng

    mirror = lock.get("dependencies")
    if isinstance(mirror, dict) and not check:
        for path, (version, resolved, integrity) in BUMPS.items():
            name = path.split("node_modules/")[-1]
            if name in mirror:
                mirror[name]["version"] = version
                mirror[name]["resolved"] = resolved
                mirror[name]["integrity"] = integrity

    w(("pending" if check else "applied") + " %d bumps" % len(changed))
    for line in changed:
        w("  " + line)

    if not check and changed:
        with open(LOCK, "w", encoding="utf-8") as fh:
            json.dump(lock, fh, indent=2, ensure_ascii=False)
            fh.write("\n")
        with open(MANIFEST, "w", encoding="utf-8") as fh:
            json.dump(manifest, fh, indent=2, ensure_ascii=False)
            fh.write("\n")


if __name__ == "__main__":
    try:
        main()
    except Exception as exc:  # noqa: BLE001
        w("ERROR: %r" % (exc,))
    os.makedirs(os.path.dirname(LOG), exist_ok=True)
    with open(LOG, "w", encoding="utf-8") as fh:
        fh.write("\n".join(lines) + "\n")
