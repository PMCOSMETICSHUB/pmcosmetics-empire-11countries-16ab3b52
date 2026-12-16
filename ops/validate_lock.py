#!/usr/bin/env python3
"""Mini semver range check over the whole lockfile: for every package's
declared dependency range, confirm the version actually resolved in the lock
satisfies it. Catches a hand-edited lock that `npm ci` would reject.

Writes ops/out/lock-validate.txt and exits 2 when something is unsatisfied.
"""
import json
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
LOCK = os.path.join(ROOT, "package-lock.json")
OUT = os.path.join(ROOT, "ops", "out", "lock-validate.txt")


def parse(v):
    v = v.lstrip("v=")
    main, _, pre = v.partition("-")
    main = main.split("+")[0]
    parts = [int(x) if x.isdigit() else 0 for x in main.split(".")]
    while len(parts) < 3:
        parts.append(0)
    return tuple(parts[:3]), pre


def cmp_ver(a, b):
    pa, _ = parse(a)
    pb, _ = parse(b)
    return (pa > pb) - (pa < pb)


def satisfy(version, rng):
    """Handle ^, ~, exact, and || / space-separated simple ranges."""
    if rng in ("*", "", "latest"):
        return True
    if version.startswith("file:") or rng.startswith(("file:", "git", "http", "npm:", "link:", "workspace:")):
        return True
    # "< 2" / ">= 1.43.0" have a space after the operator, not between clauses
    rng = re.sub(r"(>=|<=|>|<|=|\^|~)\s+", r"\1", rng)
    for alt in rng.split("||"):
        alt = alt.strip()
        if not alt:
            continue
        ok = True
        for clause in alt.split():
            clause = clause.strip()
            m = re.match(r"^(\^|~|>=|<=|>|<|=)?(.+)$", clause)
            if not m:
                ok = False
                break
            op, target = m.group(1) or "=", m.group(2).strip()
            if not re.match(r"\d", target):
                continue  # tags: do not judge
            if "-" in target and re.match(r"^[0-9.]+-", target):
                target = target.split("-")[0]  # 7.0.0-0 is just a lower bound
            nums = [p for p in re.split(r"[.xX*]", target) if p.isdigit()]
            is_x = len(nums) < 3
            if is_x and op in ("=", "^", "~"):
                pv, _ = parse(version)
                ok = ok and pv[:len(nums)] == tuple(int(n) for n in nums)
                continue
            c = cmp_ver(version, target)
            if op == "=":
                ok = ok and c == 0
            elif op == "^":
                tv, _ = parse(target)
                if tv[0] > 0:
                    upper = "%d.0.0" % (tv[0] + 1)
                elif tv[1] > 0:
                    upper = "0.%d.0" % (tv[1] + 1)
                else:
                    upper = "0.0.%d" % (tv[2] + 1)
                ok = ok and c >= 0 and cmp_ver(version, upper) < 0
            elif op == "~":
                tv, _ = parse(target)
                upper = "%d.%d.0" % (tv[0], tv[1] + 1)
                ok = ok and c >= 0 and cmp_ver(version, upper) < 0
            elif op == ">=":
                ok = ok and c >= 0
            elif op == ">":
                ok = ok and c > 0
            elif op == "<=":
                ok = ok and c <= 0
            elif op == "<":
                ok = ok and c < 0
        if ok:
            return True
    return False


def resolve(pkgs, from_path, name):
    """Node-style resolution: nearest node_modules/<name> walking up."""
    base = from_path
    while True:
        candidate = (base + "/node_modules/" + name) if base else ("node_modules/" + name)
        if candidate in pkgs:
            return candidate
        if not base:
            return None
        idx = base.rfind("/node_modules/")
        base = base[:idx] if idx >= 0 else ""


lines = []
bad = 0
with open(LOCK, encoding="utf-8") as fh:
    lock = json.load(fh)
pkgs = lock["packages"]

for path, meta in pkgs.items():
    for key in ("dependencies", "optionalDependencies", "peerDependencies", "devDependencies"):
        for name, rng in (meta.get(key) or {}).items():
            got = resolve(pkgs, path, name)
            if got is None:
                if key in ("dependencies", "devDependencies"):
                    lines.append("MISSING %s -> %s@%s" % (path or "<root>", name, rng))
                    bad += 1
                continue
            version = pkgs[got].get("version")
            if version and not satisfy(version, rng):
                lines.append("UNSATISFIED %s -> %s@%s (resolved %s)" % (path or "<root>", name, rng, version))
                bad += 1

lines.insert(0, "checked %d package entries; %d problem(s)" % (len(pkgs), bad))
os.makedirs(os.path.dirname(OUT), exist_ok=True)
with open(OUT, "w", encoding="utf-8") as fh:
    fh.write("\n".join(lines) + "\n")
sys.exit(2 if bad else 0)
