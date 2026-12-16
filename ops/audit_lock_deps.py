#!/usr/bin/env python3
"""List installed versions and dependency paths for the npm advisories that
Dependabot reports against the ROOT package-lock.json, so we can tell which
ones actually sit under runtime (production) code versus dev-only tooling.

Read-only: parses package-lock.json, writes a plain-text report.
"""
import json
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
LOCK = os.path.join(ROOT, "package-lock.json")
OUT = os.path.join(ROOT, "ops", "out", "lock-dep-audit.txt")

TARGETS = ["handlebars", "cross-spawn", "follow-redirects", "nanoid",
           "source-map-js", "sharp", "next", "semver", "micromatch"]

lines = []


def w(s=""):
    lines.append(s)


def main():
    with open(LOCK, encoding="utf-8") as fh:
        lock = json.load(fh)
    pkgs = lock.get("packages", {})
    root = pkgs.get("", {})
    w("lockfileVersion: %s" % lock.get("lockfileVersion"))
    w("root prod deps: %d" % len(root.get("dependencies") or {}))
    w("root dev deps:  %d" % len(root.get("devDependencies") or {}))
    w()

    parents = {}
    present = {}
    for path, meta in pkgs.items():
        if not path:
            continue
        name = meta.get("name") or path.split("node_modules/")[-1]
        present.setdefault(name, []).append((path, meta))
        deps = {}
        for key in ("dependencies", "devDependencies", "optionalDependencies", "peerDependencies"):
            for d in (meta.get(key) or {}):
                deps[d] = key
        for d, key in deps.items():
            parents.setdefault(d, []).append((path, key))

    for target in TARGETS:
        entries = present.get(target)
        if not entries:
            w("== %s: not installed in root lock" % target)
            w()
            continue
        for path, meta in entries:
            w("== %s" % path)
            w("   version: %s" % meta.get("version"))
            w("   dev: %s" % meta.get("dev", False))
            w("   optional: %s" % meta.get("optional", False))
            w("   license: %s" % meta.get("license"))
        w("   required by:")
        seen = set()
        for parent, kind in parents.get(target, []):
            label = "%s (%s)" % (parent, kind)
            if label in seen:
                continue
            seen.add(label)
            pmeta = pkgs.get(parent, {})
            w("     - %s dev=%s" % (label, pmeta.get("dev", False)))
        w()

    prod_roots = set((root.get("dependencies") or {}).keys())
    reached = set()
    stack = list(prod_roots)
    while stack:
        name = stack.pop()
        if name in reached:
            continue
        reached.add(name)
        for path, meta in present.get(name, []):
            if meta.get("dev"):
                continue
            for d in (meta.get("dependencies") or {}):
                stack.append(d)
    w("production-reachable packages (by name): %d" % len(reached))
    for target in TARGETS:
        w("   %s in production path: %s" % (target, target in reached))
    w()
    w("root production dependency names:")
    for d in sorted(prod_roots):
        w("   - %s" % d)


if __name__ == "__main__":
    try:
        main()
    except Exception as exc:  # noqa: BLE001
        w("ERROR: %r" % (exc,))
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    with open(OUT, "w", encoding="utf-8") as fh:
        fh.write("\n".join(lines) + "\n")
    sys.exit(0)
