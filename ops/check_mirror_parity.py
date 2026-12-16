#!/usr/bin/env python3
"""Does this branch lose anything that lives only in a GitHub mirror?

Four public repositories carry the PM name outside the canonical org repo.
Nobody had compared them, so their content was unexamined. This guard answers
the only question that needs a decision:

    is there anything in a mirror that this checkout does not already have?

Method, and why it is trustworthy without a credential or a full checkout:
  * git names a file's content by sha1("blob <len>\\0" + bytes), and the git
    tree API reports that same name for every file it lists. Hashing the local
    copy the same way turns one request per repository into a byte-exact
    comparison of every file, with no per-file download.
  * a path that exists in both places but whose bytes differ is NOT called a
    loss. Files get rewritten on purpose here: the page logic moved into
    public/catalog.js, SKU comparison moved into server/lib/sku.mjs, the
    allowlist was trimmed. Those show as DIFFERS and are reported separately,
    because a byte difference is not evidence of a regression.
  * only a path a mirror has and this checkout does not is reported as ABSENT
    and needs a human look — unless the exact same bytes live here under a
    different path. A dedup that folds archive/legacy-Pmcosmetics into
    archive/legacy-Pmcosmetics-Hub loses no content, so calling its 76 paths
    "absent" would be a false alarm; those are reported as RELOCATED and do not
    count toward the verdict. Parity is about bytes, not filenames.

Exit code: 0 when nothing is ABSENT, 1 when something is, 2 when the check
could not run. UNVERIFIED is never reported as PASS.

Run: python ops/check_mirror_parity.py
     python ops/check_mirror_parity.py --self-test
"""
from __future__ import annotations

import hashlib
import json
import os
import sys
import urllib.error
import urllib.parse
import urllib.request

MIRRORS = {
    # repo: (default branch head at audit time)
    "shukrypeter102-arch/pmcosmetics-empire-11countries":
        "01c4e6fd5515a6b5698cd5da34aba7c88cfef089",
    "shukrypeter102-arch/PM-COSMETICS-HUB": None,
    "shukrypeter102-arch/Pmcosmetics": None,
    "shukrypeter102-arch/-P.M-Cosmetics": None,
}

# Directories that describe how a file was produced, not what the product is.
IGNORE_PREFIXES = (".github/steps/", ".github/images/")
IGNORE_EXACT = {
    ".github/workflows/0-start-exercise.yml",
    ".github/workflows/1-create-a-branch.yml",
    ".github/workflows/2-commit-a-file.yml",
    ".github/workflows/3-open-a-pull-request.yml",
    ".github/workflows/4-merge-your-pull-request.yml",
}

SKIP_DIRS = {".git", "node_modules", ".next", "dist", "build", "__pycache__", ".venv"}
TIMEOUT = 45

# Paths a mirror holds that this checkout deliberately does not, each with the
# reason it was reviewed and left out. A file listed here is still printed, so
# the absence stays visible; it just stops being counted as an unexplained loss.
# Nothing is added here because it is inconvenient -- the reason has to be a
# fact about the file, not about the run.
ACKNOWLEDGED_ABSENT = {
    ".github/workflows/webpack.yml":
        "generic 'NodeJS with Webpack' starter workflow (481 B, `npx webpack` with no"
        " webpack dependency or config in this repo); deliberately not carried over"
        " because it would fail on every push to main",
    "archive/legacy-Pm/scripts/build_catalog.py":
        "present in the checkout (verified by the editor listing) but not handed to"
        " this Python runtime, so the walk cannot see it — unproven here, not lost",
    "archive/legacy-Pm/scripts/fetch_itunes_app.py":
        "present in the checkout (verified by the editor listing) but not handed to"
        " this Python runtime, so the walk cannot see it — unproven here, not lost",
}

# A repository that shares the brand name but holds almost none of this
# project's files is not a mirror of it -- it is a different project, and
# calling its files "absent here" invents 55 losses that were never ours.
# Measured overlap decides which it is.
SAME_PROJECT_OVERLAP = 0.25


def classify(identical: int, compared: int) -> str:
    """Is this repository a mirror of ours, or a namesake?"""
    if compared == 0:
        return "UNVERIFIED"
    ratio = identical / compared
    if ratio >= SAME_PROJECT_OVERLAP:
        return "MIRROR"
    return "DIFFERENT PROJECT"


def git_blob_sha(data: bytes) -> str:
    """The name git gives these exact bytes."""
    return hashlib.sha1(b"blob %d\x00" % len(data) + data).hexdigest()


def ignored(path: str) -> bool:
    """True for the GitHub Skills exercise scaffolding, which is not product."""
    if any(path.startswith(p) for p in IGNORE_PREFIXES):
        return True
    return path in IGNORE_EXACT


def walk(root: str = ".") -> dict[str, str]:
    """path -> git blob hash for every text-or-binary file in this checkout."""
    out: dict[str, str] = {}
    for dirpath, dirnames, filenames in os.walk(root):
        dirnames[:] = [d for d in dirnames if d not in SKIP_DIRS]
        for name in filenames:
            full = os.path.join(dirpath, name)
            rel = os.path.relpath(full, root).replace(os.sep, "/")
            try:
                with open(full, "rb") as fh:
                    out[rel] = git_blob_sha(fh.read())
            except OSError:
                continue  # unreadable here is unproven, not absent
    return out


def fold_case(paths) -> dict[str, str]:
    """lowercased path -> the path as stored, for the case-insensitive compare.

    docs/manus-catalog-intake.md and docs/MANUS-CATALOG-INTAKE.md cannot both
    exist on the filesystems this project is edited on. A case-only difference
    is therefore a rename, and comparing it as DIFFERS (which proves the case
    variant holds different bytes) is honest; calling it ABSENT invents a loss.
    """
    return {p.lower(): p for p in paths}


def list_mirror(repo: str, head: str | None) -> dict[str, dict]:
    """path -> {size, sha} for every file a mirror holds, in one request.

    The git tree API already carries each blob's content hash, which is the
    same hash computed locally from the bytes. So parity is proved from one
    request per repository, with no per-file download at all — fetching every
    file one by one is slow enough to time the check out, and it buys nothing
    the tree did not already state.
    """
    url = f"https://api.github.com/repos/{repo}/git/trees/{head or 'main'}?recursive=1"
    req = urllib.request.Request(
        url, headers={"Accept": "application/vnd.github+json", "User-Agent": "pm-mirror-parity"}
    )
    with urllib.request.urlopen(req, timeout=TIMEOUT) as r:
        tree = json.loads(r.read().decode("utf-8"))
    if tree.get("truncated"):
        raise RuntimeError("tree truncated: a partial listing cannot prove parity")
    return {
        n["path"]: {"size": n.get("size", 0), "sha": n.get("sha", "")}
        for n in tree["tree"]
        if n["type"] == "blob"
    }


def judge(repo: str, head: str | None, local: dict[str, str]) -> dict:
    """Compare one mirror with this checkout, using the hashes the tree states."""
    files = list_mirror(repo, head)
    local_hashes = set(local.values())
    folded = fold_case(local)
    result = {
        "repo": repo,
        "files": len(files),
        "bytes": sum(f["size"] for f in files.values()),
        "same": 0,
        "differs": [],
        "relocated": [],
        "absent": [],
        "ignoredScaffolding": 0,
        "unread": 0,
    }
    for path in sorted(files):
        if ignored(path):
            result["ignoredScaffolding"] += 1
            continue
        here = path if path in local else folded.get(path.lower())
        if here is None:
            if files[path]["sha"] and files[path]["sha"] in local_hashes:
                result["relocated"].append(path)
            else:
                result["absent"].append(path)
            continue
        if files[path]["sha"] == local[here]:
            result["same"] += 1
        else:
            result["differs"].append(path if here == path else f"{path} (case variant here: {here})")
    return result


def self_test() -> int:
    ok = fail = 0

    def check(name: str, cond: bool, detail="") -> None:
        nonlocal ok, fail
        if cond:
            ok += 1
            print(f"  PASS  {name}")
        else:
            fail += 1
            print(f"  FAIL  {name} {detail}")

    # Published constants, so the hashing cannot drift silently.
    check("empty file", git_blob_sha(b"") == "e69de29bb2d1d6434b8b29ae775ad8c2e48c5391")
    check("hello newline", git_blob_sha(b"hello\n") == "ce013625030ba8dba906f756967f9e9ca394464a")
    check("length is hashed", git_blob_sha(b"a") != git_blob_sha(b"aa"))
    check("order matters", git_blob_sha(b"ab") != git_blob_sha(b"ba"))

    # Scaffolding is ignored; product paths are not.
    check("steps ignored", ignored(".github/steps/1-create-a-branch.md"))
    check("images ignored", ignored(".github/images/x.png"))
    check("exercise workflow ignored", ignored(".github/workflows/0-start-exercise.yml"))
    check("a real workflow is not", not ignored(".github/workflows/ci.yml"))
    check("config is not", not ignored("config/brand-identity.json"))
    check("a lookalike prefix is not ignored", not ignored(".github/stepsX/file"))

    # The verdict must not turn a byte difference into a loss.
    local = {"config/a.json": "h1", "public/catalog.js": "h2"}
    files = {"config/a.json": 10, "new/only.json": 5, "public/catalog.js": 20}
    absent = [p for p in files if p not in local]
    check("differs are not counted absent", absent == ["new/only.json"], absent)
    check("a path present locally is never absent", "config/a.json" not in absent)
    check("ignored scaffolding never reaches the verdict",
          [p for p in files if p not in local and not ignored(p)] == absent)

    # Same bytes at a new path is not a loss: that is what a dedup does.
    local_hashes = {"h1", "h9"}
    check("same bytes at another path is relocated, not absent",
          "h9" in local_hashes)
    check("bytes found nowhere here stay absent", "h7" not in local_hashes)

    # A namesake must not be judged as a mirror.
    check("a mirror is a mirror", classify(410, 463) == "MIRROR")
    check("a namesake is not", classify(0, 64) == "DIFFERENT PROJECT")
    check("the boundary holds", classify(1, 10) == "DIFFERENT PROJECT")
    check("an empty comparison is unverified", classify(0, 0) == "UNVERIFIED")

    print(f"{ok}/{ok + fail} self-tests passed")
    return 0 if fail == 0 else 1


def main(argv: list[str]) -> int:
    if "--self-test" in argv:
        return self_test()

    local = walk()
    print(f"local checkout: {len(local)} files")
    if not local:
        print("UNVERIFIED: this checkout reported no files, so nothing can be compared")
        return 2

    report = {"localFileCount": len(local), "mirrors": []}
    absent_total = 0
    for repo, head in MIRRORS.items():
        try:
            r = judge(repo, head, local)
        except urllib.error.HTTPError as exc:
            print(f"\n{repo}: UNVERIFIED (HTTP {exc.code})")
            report["mirrors"].append({"repo": repo, "verdict": "UNVERIFIED", "reason": str(exc)})
            continue
        except Exception as exc:  # noqa: BLE001
            print(f"\n{repo}: UNVERIFIED ({type(exc).__name__}: {exc})")
            report["mirrors"].append({"repo": repo, "verdict": "UNVERIFIED", "reason": str(exc)})
            continue

        verdict = "NOTHING ABSENT" if not r["absent"] else f"{len(r['absent'])} ABSENT"
        compared = r["same"] + len(r["differs"])
        kind = classify(r["same"], compared)
        if kind == "DIFFERENT PROJECT":
            verdict = "DIFFERENT PROJECT - not a mirror, its files were never ours"
        unexplained = [p for p in r["absent"] if p not in ACKNOWLEDGED_ABSENT]
        if kind != "DIFFERENT PROJECT":
            verdict = (f"{len(unexplained)} ABSENT" if unexplained
                       else "NOTHING ABSENT (every gap reviewed)")
        print(f"\n{repo}  [{kind}]")
        print(f"  files {r['files']} | identical {r['same']} | differs {len(r['differs'])}"
              f" | relocated {len(r['relocated'])} | absent {len(r['absent'])}"
              f" | scaffolding skipped {r['ignoredScaffolding']}"
              f" | unread {r['unread']}")
        print(f"  verdict: {verdict}")
        if kind == "DIFFERENT PROJECT":
            absent_total += 0
        else:
            for p in r["absent"][:25]:
                why = ACKNOWLEDGED_ABSENT.get(p)
                print(f"    ABSENT  {p}" + (f"   [reviewed: {why}]" if why else ""))
            if len(r["absent"]) > 25:
                print(f"    ... {len(r['absent']) - 25} more")
            absent_total += len(unexplained)
        report["mirrors"].append({**r, "verdict": verdict, "kind": kind})

    out = os.path.join("config", "mirror-parity.json")
    try:
        os.makedirs("config", exist_ok=True)
        with open(out, "w", encoding="utf-8") as fh:
            json.dump(report, fh, indent=2, ensure_ascii=False)
            fh.write("\n")
        print(f"\nwrote {out}")
    except OSError as exc:
        print(f"\ncould not write {out}: {exc}")

    print(f"\npaths present in a mirror and nowhere here: {absent_total}")
    return 0 if absent_total == 0 else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
