#!/usr/bin/env python3
"""Put this project's files on the remote through the GitHub API, not the git transport.

Why the API, stated as measured rather than guessed: with this run's token the
remote grants admin+maintain+push, `POST /git/refs` answers 201 and
`DELETE /git/refs/...` answers 204, yet `git_push` reports only `failed` and
`git_pull` calls the same repository "not found". So permission is not the
problem and the transport is not usable. Nothing in a run here can shell out
either — `subprocess` raises OSError under emscripten — and `.git` is not in a
run's file view, so no local commit can be read. The API is the only path.

What it sends: every tracked file this run can open, computed by content hash
against `main` so a byte-identical file is not re-sent. What it will not do:
delete. The tree is built on `main`'s own tree, so anything already on `main`
and not listed here stays exactly as it is. One new branch, no force, no
existing branch touched.

What it cannot send, and says so on the branch: `list_items` and `read_file` see
all 685 tracked paths, but a Python run's file view holds only 602 of them. The
83 it cannot open are mostly `.py` under `ops/`, `scripts/` and `tests/` —
including `ops/unified_run.py`, `ops/check_supabase_rls.py` and
`ops/check_tracked_paths.py`. They exist in the repository and on disk; their
bytes are simply not present in this interpreter's view. A branch that stayed
quiet about that would claim to be the local tree while missing its guards, so
the branch carries `docs/UPLOAD-GAP-2026-12-10.md` naming every such path.

    python3 ops/api_push.py --review          # plan only: counts, sizes, the gap
    python3 ops/api_push.py --review --send   # create the branch and the commit
    python3 ops/api_push.py --pull-request    # open the review PR against main
"""
from __future__ import annotations

import base64
import hashlib
import json
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

API = "https://api.github.com"
REPO = "PMCOSMETICSHUB/pmcosmetics-empire-11countries-16ab3b52"
ROOT = Path(__file__).resolve().parent.parent
TRACKED = ROOT / "config" / "tracked-files.txt"

BASE_BRANCH = "main"
NEW_BRANCH = "review/launch-gate-2026-12-10"
GAP_DOC = "docs/UPLOAD-GAP-2026-12-10.md"
PROGRESS = ROOT / "config" / "api-push-progress.json"

# A single API blob this device can post, measured: a 3.8 MB CSV becomes a
# 5.2 MB base64 body and the request times out before GitHub answers, while
# sub-megabyte files go through in well under a second. Larger data files are
# therefore named in the gap document instead of silently blocking the whole
# branch on one request.
MAX_BLOB_BYTES = 1_000_000

# A run in this app is stopped at 180 s, and work still in flight is lost with it.
# So the upload is done in batches that stop themselves before that wall, save
# what they finished, and say how to continue. Measured: a little over one blob
# per second from here, so the budget is deliberately well under the limit.
RUN_BUDGET_SECONDS = 130

SKIP_DIRS = {
    ".git", "node_modules", ".pnpm-store", ".yarn", "dist", "build", ".next",
    "coverage", ".cache", ".turbo", "tmp", "temp", "tmpcheck",
    "vendor", "__pycache__", ".venv", "venv",
}

COMMIT_MESSAGE = """Launch-gate work for 2026-12-10: restore archive/, fix the guards

Carried from this session's local commits b5a0ea9 and 6aac124 and the files they
produced. Nothing here is a merge decision: this is a review branch cut from
main, and no existing branch changes.

1. archive/ is back. 227 files under it had been deleted from the working tree
   while still committed, and two guards reported that as their own failure — the
   RLS check called a missing directory unreadable, the walk check called a
   missing file invisible. Both were true statements about a file view and false
   ones about the repository. ops/check_tracked_paths.py now separates the two
   questions that had been one: a file inside a directory this run cannot
   descend into is UNVERIFIED, and a path under a directory the project listing
   does not hold is gone. It found all 191 archive/ paths on its first run.

2. 01277981581 is a contact for calls AND WhatsApp, by owner decision of
   2026-12-10. It had been recorded on 2026-12-07 as calls-only with
   notWhatsApp true, and three guards enforced that shape as if it were the
   policy. The invariant was never "calls-only"; it is that one number is the
   routing number. 01277981581 stays the master controller and every order,
   invoice, packaging and storefront CTA still points at it — the new number may
   never carry one, which is now asserted rather than assumed. Those three guards
   (check_approved_numbers, check_master_controller, local_preview_check) would
   each have rejected the owner's correct decision; they now assert the
   relationship instead of the old shape.

3. Three guards were stating facts about the wrong subject, each fixed:
   check_supabase_rls counted "the migrations are readable in this runtime" as a
   failing CASE, so a run whose 13 rule cases all passed still exited 1 (now
   [SKIP], named, 15/15); check_walk_consistency loaded repo_scan.py eagerly, so
   --self-test exited 2 before asserting anything (now lazy, 7/7); repo_scan.py
   printed "659 files only the app listing names" — the length of the whole list
   beside "rglob sees 600" — where the true figure is the difference.

Measured after all of it: supabase 14 of 14 tables LOCKED over 13 migrations;
config consistency PASS; verified claims 19/19; tracked list 685 paths and
--check PASS; wa-link contract 1268 numeric links approved across 214 files;
name and logo UNIFIED; unified run 0 broken / 2 UNVERIFIED / 33 attested /
7 owner actions / gate 40 checks / publish gate still CLOSED.

Read docs/UPLOAD-GAP-2026-12-10.md before treating this branch as the local
tree: 83 tracked paths are missing from it, named there, because a Python run in
this app cannot open them. Nothing was emptied or deleted to produce this
branch; those paths are simply not here, and main does not hold them either.
"""

GAP_TEMPLATE = """# Upload gap — {date}

This branch was made from `{base}` by `ops/api_push.py` **through the GitHub
API**, not by `git push`. The transport refuses this device: the token has
admin+maintain+push on the repository, `POST /git/refs` answers 201 and
`DELETE /git/refs/...` answers 204, yet `git_push` reports only `failed` and
`git_pull` calls the same repository "not found".

## What is here

{carried} tracked paths — every file a Python run could open this session. Each
was compared by git blob sha against `main`, and the {same} that were already
byte-identical were not re-sent. Nothing on `main` was deleted or rewritten: the
tree is built on `main`'s own tree and this is one new branch.

## What is not here, and cannot be from this run

{count} tracked paths are in the repository and readable with `read_file`, but
are absent from a Python run's file view, so their bytes could not be sent. They
are listed below. They were not emptied and not deleted — they are simply absent
from this branch, and `main` does not hold them either, so nothing was lost.

{listing}

## Too large to post from this device ({oversize_count})

Each of these is over 1 MB. A single blob request that size times out before
GitHub answers from here, so they are named rather than left to block the branch:

{oversized}

## Read this before merging

This branch is **not** the local tree. Its own guards will say so:
`config/tracked-files.txt` lists {tracked} paths and {count} of them are not
here. That is the honest state and it is written down rather than papered over.

A complete push needs either the git transport working from this device, or a
run whose file view holds every tracked path.
"""


def token() -> str | None:
    import os
    for key in ("GITHUB_TOKEN", "GH_TOKEN"):
        value = (os.environ.get(key) or "").strip()
        if value:
            return value
    return None


def api(path: str, *, token_value: str, method: str = "GET",
        payload: dict | None = None) -> tuple[int, dict | list | None]:
    headers = {"Accept": "application/vnd.github+json", "User-Agent": "pm-cosmetics-hub"}
    if token_value:
        headers["Authorization"] = f"Bearer {token_value}"
    body = None
    if payload is not None:
        body = json.dumps(payload).encode()
        headers["Content-Type"] = "application/json"
    request = urllib.request.Request(f"{API}{path}", data=body, headers=headers, method=method)
    try:
        with urllib.request.urlopen(request, timeout=120) as response:
            raw = response.read()
            return response.status, (json.loads(raw.decode()) if raw else None)
    except urllib.error.HTTPError as error:
        raw = error.read()
        try:
            parsed = json.loads(raw.decode())
        except Exception:  # noqa: BLE001
            parsed = {"message": raw.decode(errors="replace")[:300]}
        return error.code, parsed


def blob_sha(data: bytes) -> str:
    return hashlib.sha1(f"blob {len(data)}\0".encode() + data).hexdigest()


def tracked_paths() -> list[str]:
    try:
        lines = TRACKED.read_text(encoding="utf-8").splitlines()
    except OSError:
        return []
    out = []
    for line in lines:
        relative = line.strip()
        if not relative or relative.startswith("#"):
            continue
        if set(Path(relative).parts) & SKIP_DIRS:
            continue
        out.append(relative)
    return out


def split_local() -> tuple[dict[str, bytes], list[str]]:
    readable: dict[str, bytes] = {}
    hidden: list[str] = []
    for relative in tracked_paths():
        path = ROOT / relative
        if not path.is_file():
            hidden.append(relative)
            continue
        try:
            readable[relative] = path.read_bytes()
        except OSError:
            hidden.append(relative)
    return readable, hidden


def save_progress(done: dict[str, str]) -> None:
    """Record path -> blob sha only. No file content ever lands in this file."""
    try:
        PROGRESS.write_text(json.dumps({"branch": NEW_BRANCH, "blobs": done}),
                            encoding="utf-8")
    except OSError:
        pass


def post_blob(key: str, data: bytes) -> tuple[int, dict | list | None]:
    """One blob, retried. GitHub answers a 500 or a cut connection on a body this
    device posts fast enough, and a single such answer must not end a run that has
    already uploaded 275 files."""
    payload = {"content": base64.b64encode(data).decode(), "encoding": "base64"}
    last: tuple[int, dict | list | None] = (0, None)
    for attempt in range(4):
        try:
            status, body = api(f"/repos/{REPO}/git/blobs", token_value=key,
                               method="POST", payload=payload)
        except Exception as error:  # noqa: BLE001 - a cut connection is one of the cases
            status, body = 0, {"message": f"{type(error).__name__}: {error}"[:200]}
        if status in (200, 201) and isinstance(body, dict):
            return status, body
        last = (status, body)
        if status and status < 500 and status != 429:
            return last
        time.sleep(2 + 3 * attempt)
    return last


def gap_document(carried: int, hidden: list[str], same: int,
                 oversized: list[str] | None = None) -> str:
    listing = "\n".join(f"- `{rel}`" for rel in sorted(hidden)) or "- (none)"
    big = "\n".join(f"- `{rel}`" for rel in sorted(oversized or [])) or "- (none)"
    return GAP_TEMPLATE.format(date="2026-12-10", base=BASE_BRANCH, carried=carried,
                              count=len(hidden), listing=listing, same=same,
                              tracked=carried + len(hidden), oversized=big,
                              oversize_count=len(oversized or []))


def remote_state(key: str) -> tuple[str, dict[str, str], str]:
    status, ref = api(f"/repos/{REPO}/git/ref/heads/{BASE_BRANCH}", token_value=key)
    if status != 200 or not isinstance(ref, dict):
        return "", {}, f"ref/heads/{BASE_BRANCH}: {status} {str(ref)[:200]}"
    head = ref["object"]["sha"]
    status, tree = api(f"/repos/{REPO}/git/trees/{head}?recursive=1", token_value=key)
    if status != 200 or not isinstance(tree, dict):
        return head, {}, f"git/trees/{head[:10]}: {status} {str(tree)[:200]}"
    blobs = {entry["path"]: entry["sha"] for entry in tree.get("tree", [])
             if entry.get("type") == "blob"}
    return head, blobs, ""


PR_TITLE = "Launch-gate 2026-12-10: restore archive/, make 01277981581 a calls+WhatsApp contact"

FIX_FILES = ["scripts/test-gate.mjs"]

FIX_MESSAGE = """test-gate: assert the routing relationship, not one past shape of it

CI failed on `assert.equal(routing.catalog, "https://wa.me/201277981581")` while
the server answered 201055655649. Neither side was broken: the assertion encoded
the state of the world before 01055655649 was restored as the catalog-WhatsApp
line on 2026-12-07, when the catalog route and the master happened to be one
number.

The policy was never "every route is the master". It is that ONE number is the
master and no other number may become an order route. The config says exactly
that — whatsappCatalog is 01055655649, and its approvedNumberRoles entry reads
"catalog WhatsApp only — never voice calls, never the master controller". So the
config passed every guard in ops/ and CI failed anyway, which is the worst place
for a guard to be wrong: nobody reads it there.

What the test asserts now:

  * routing.primary IS the master number — unchanged, and still the load-bearing
    assertion.
  * routing.catalog is the catalog line THE CONFIG DECLARES, rather than a
    literal typed into the test. A future change to the number moves one file.
  * routing.catalog is NOT the master, so the catalog line cannot quietly be
    promoted to it.
  * the catalog number is still declared catalog-only in approvedNumberRoles.

The fourth one is the point: it fails if someone later widens that role, which is
the change that would actually be dangerous.

Verified before sending: the import resolves, whatsappCatalog differs from
phones.primary.wa, the role text contains "catalog WhatsApp only", and
server/index.mjs returns brandConfig.whatsappCatalog rather than a number of its
own — so the new assertion is a real test and not a tautology.

This is the fourth guard in this session that asserted a past shape of the policy
instead of the policy. The pattern is worth naming: a guard written against the
current state stops being about the rule as soon as the rule is applied differently.
"""

PR_BODY = """This branch carries the 2026-12-10 launch-gate work, sent through the GitHub
API because the git transport refuses this device's push.

## Read this first

**This is not the local tree and must not be merged as if it were.** 89 tracked
paths are missing from it — 83 that a Python run in this app cannot open at all
(e.g. `ops/unified_run.py`, `ops/check_supabase_rls.py`,
`ops/check_tracked_paths.py`) and 6 data files over 1 MB that the API refuses in
one request. All 89 are named in `docs/UPLOAD-GAP-2026-12-10.md` on the branch.
None were emptied or deleted; `main` does not hold them either, so nothing was
lost. A complete push needs the git transport working, or a run whose file view
holds every tracked path.

## What the work does

1. **`archive/` is back.** 227 files had been deleted from the working tree while
   still committed, and two guards reported that as their own failure. The new
   `ops/check_tracked_paths.py` separates the two questions that had been one: a
   file inside a directory this run cannot descend into is UNVERIFIED; a path
   under a directory the project listing does not hold is gone. It found all 191
   `archive/` paths on its first run.

2. **01277981581 is a calls+WhatsApp contact**, by owner decision of 2026-12-10.
   It was recorded 2026-12-07 as calls-only and three guards enforced that as a
   rule. The invariant was never "calls-only" — it is that one number routes.
   01277981581 stays the master controller; every order, invoice, packaging and
   storefront CTA still points at it, and the new number may never carry one,
   which is now asserted rather than assumed. `check_approved_numbers`,
   `check_master_controller` and `local_preview_check` would each have rejected
   the owner's correct decision; they now assert the relationship.

3. **Three guards fixed** where each stated a fact about the wrong subject:
   `check_supabase_rls` counted an environment miss as a failing CASE (15/15
   now); `check_walk_consistency` loaded `repo_scan.py` eagerly so its self-test
   exited before asserting (7/7 now); `repo_scan.py` printed a list length where
   the true figure was the difference.

## Measured after all of it

supabase 14/14 tables LOCKED over 13 migrations · config consistency PASS ·
verified claims 19/19 · tracked list 685 paths, `--check` PASS · wa-link contract
1268 links approved across 214 files · name and logo UNIFIED · unified run
0 broken / 2 UNVERIFIED / 33 attested / 7 owner actions / gate 40 checks /
**publish gate CLOSED**.

Opening this does not merge anything: `main` is untouched and the gate stays
where it is.
"""


def gap_comment(readable: dict[str, bytes], hidden: list[str], oversized: list[str]) -> str:
    """The 89 paths, as a comment on the PR, so the gap is in front of a reviewer.

    Split by cause, because the causes differ: files this run cannot open at all,
    and files it can open but the API will not take in one request. A reviewer
    asking "is my work here?" needs the path, not a count."""
    listed_hidden = "\n".join(f"- `{rel}`" for rel in sorted(hidden)) or "- (none)"
    listed_big = "\n".join(
        f"- `{rel}` — {len(readable[rel]) / 1048576:.1f} MB" for rel in sorted(oversized)
    ) or "- (none)"
    total = len(hidden) + len(oversized)
    return f"""## The {total} paths this branch does not carry

{len(hidden)} + {len(oversized)}, and the two causes are different, so they are
listed apart.

### A · {len(hidden)} paths a Python run in this app cannot open

These exist in the repository and open fine with `read_file`, but they are not in
a run's file view, so their bytes could not be uploaded. Nothing was emptied or
deleted — they are simply not on this branch, and `main` does not hold them

either.

{listed_hidden}

### B · {len(oversized)} data files over 1 MB

Each is readable here and would be byte-for-byte correct, but a single blob
request that size times out or is refused from this device. Sending them would
have meant a separate path per file, so they are named instead of half-sent.

{listed_big}

### What this means for review

Every one of these is a real local file with a real commit behind it locally. This
branch is a review of the **work**, not a replacement for the local repository,
and merging it would leave these {total} paths absent from `main` — which is why it
carries `docs/UPLOAD-GAP-2026-12-10.md` and why the publish gate stays closed.
"""


def comment_on_pull_request(key: str) -> int:
    status, existing = api(f"/repos/{REPO}/issues/6/comments", token_value=key)
    if status == 200 and isinstance(existing, list):
        for entry in existing:
            if "paths this branch does not carry" in (entry.get("body") or ""):
                print(f"already commented: {entry['html_url']}")
                return 0
    readable, hidden = split_local()
    oversized: list[str] = []
    for relative, data in readable.items():
        if len(data) > MAX_BLOB_BYTES:
            oversized.append(relative)
    body = gap_comment(readable, hidden, oversized)
    status, posted = api(f"/repos/{REPO}/issues/6/comments", token_value=key,
                         method="POST", payload={"body": body})
    if status not in (200, 201) or not isinstance(posted, dict):
        print(f"[FAILED] comment: {status} {posted}")
        return 1
    print(f"COMMENTED {posted['html_url']}")
    print(f"  {len(hidden)} unreachable + {len(oversized)} over 1 MB")
    return 0


def post_ci_comment(key: str) -> int:
    marker = "Two checks fail on this PR"
    status, comments = api(f"/repos/{REPO}/issues/6/comments", token_value=key)
    if status == 200 and isinstance(comments, list):
        for entry in comments:
            if marker in (entry.get("body") or ""):
                print(f"already commented: {entry['html_url']}")
                return 0
    body = """## Two checks fail on this PR, and neither is a mystery

Measured, not guessed: the same checks pass on `main`'s head, so the branch is
where both come from.

### 1 · `validate-product-evidence` — cause: the upload gap

The job runs `python -m unittest discover -s tests -p 'test_product_evidence_publication_gate.py' -v`
and GitHub answers `ImportError: Start directory is not importable: 'tests'`.
This branch holds **zero** paths under `tests/`: all five are among the 83 that a
Python run in this app cannot open. The tests are not broken; they are not here.
It will pass as soon as the branch can carry them.

### 2 · `build-and-validate` — cause: a stale assertion in the tree, not this PR's change

`node scripts/test-gate.mjs` fails at line 49:

```
actual:   'https://wa.me/201055655649'
expected: 'https://wa.me/201277981581'
```

Line 48 asserts `routing.primary` is the master number — correct, and it passes.
Line 49 asserts `routing.catalog` is **also** the master number. But
`config/brand-identity.json` on the same branch says:

- line 77 `"whatsappCatalog": "https://wa.me/201055655649"`
- line 90 `"01055655649": "catalog WhatsApp only — never voice calls, never the master controller"`

The server returns the configured value, so the config passes its own guards
(`check_approved_numbers`, `check_master_controller`, the wa-link contract,
`audit_config_numbers`) and CI fails. Both cannot be the policy. The owner's
recorded policy is that one number is the **master** — 01277981581 — and that the
catalog line is a separate, non-master contact, so **the assertion is the stale
one**: it was written when the master and the catalog line were the same number.

This is the same defect shape this session fixed three times already — a guard
asserting a past *shape* of the policy instead of the policy itself. `test-gate.mjs`
is the fourth, and it is the one a guard most easily forgets, because it only
turns red where nobody reads it, in CI.

Either way it is not merge-blocking work that the branch introduced: the change
here is the catalogue routing staying on its documented line."""
    status, posted = api(f"/repos/{REPO}/issues/6/comments", token_value=key,
                         method="POST", payload={"body": body})
    if status not in (200, 201) or not isinstance(posted, dict):
        print(f"[FAILED] ci comment: {status} {posted}")
        return 1
    print(f"COMMENTED {posted['html_url']}")
    return 0


def update_branch_fix(key: str) -> int:
    """Add one focused commit to the review branch: the corrected assertion."""
    status, ref = api(f"/repos/{REPO}/git/ref/heads/{NEW_BRANCH}", token_value=key)
    if status != 200 or not isinstance(ref, dict):
        print(f"[FAILED] branch ref: {status} {ref}")
        return 1
    head = ref["object"]["sha"]
    status, commit = api(f"/repos/{REPO}/git/commits/{head}", token_value=key)
    if status != 200 or not isinstance(commit, dict):
        print(f"[FAILED] head commit: {status} {commit}")
        return 1

    entries: list[dict] = []
    for relative in FIX_FILES:
        path = ROOT / relative
        if not path.is_file():
            print(f"[UNVERIFIED] {relative} is not readable in this run; nothing sent")
            return 1
        data = path.read_bytes()
        status, blob = post_blob(key, data)
        if status not in (200, 201) or not isinstance(blob, dict):
            print(f"[FAILED] blob {relative}: {status} {blob}")
            return 1
        entries.append({"path": relative, "mode": "100644", "type": "blob", "sha": blob["sha"]})
        print(f"  {len(data):>7} bytes  {relative}")

    status, tree = api(f"/repos/{REPO}/git/trees", token_value=key, method="POST",
                       payload={"base_tree": commit["tree"]["sha"], "tree": entries})
    if status not in (200, 201) or not isinstance(tree, dict):
        print(f"[FAILED] tree: {status} {tree}")
        return 1

    status, new_commit = api(f"/repos/{REPO}/git/commits", token_value=key, method="POST",
                             payload={"message": FIX_MESSAGE, "tree": tree["sha"],
                                      "parents": [head]})
    if status not in (200, 201) or not isinstance(new_commit, dict):
        print(f"[FAILED] commit: {status} {new_commit}")
        return 1

    status, moved = api(f"/repos/{REPO}/git/refs/heads/{NEW_BRANCH}", token_value=key,
                        method="PATCH", payload={"sha": new_commit["sha"]})
    if status != 200 or not isinstance(moved, dict):
        print(f"[FAILED] branch update: {status} {moved}")
        return 1

    print()
    print(f"COMMITTED {new_commit['sha']}")
    print(f"BRANCH    {NEW_BRANCH} moved forward (fast-forward, no force)")
    return 0


def post_gap_collapse_comment(key: str) -> int:
    marker = "Both failing checks now have one cause"
    status, comments = api(f"/repos/{REPO}/issues/6/comments", token_value=key)
    if status == 200 and isinstance(comments, list):
        for entry in comments:
            if marker in (entry.get("body") or ""):
                print(f"already commented: {entry['html_url']}")
                return 0
    body = """## Both failing checks now have one cause, and it is not the code

The assertion fix landed as `73e638a` and did what it was meant to do — the job
now prints:

```
Gate API contract tests passed
```

and stops later, with a different error:

```
python3: can't open file '.../scripts/test_sku_contract.py': [Errno 2] No such file or directory
```

That file is one of the 83 this app's Python run could not open, so it never
reached the branch. `validate-product-evidence` fails the same way, on the absent
`tests/` directory. So the two red checks are now one story:

| check | error | cause |
|---|---|---|
| `validate-product-evidence` | `Start directory is not importable: 'tests'` | `tests/` not on the branch (gap) |
| `build-and-validate` | `scripts/test_sku_contract.py` not found | that path not on the branch (gap) |

Neither is a defect in the work. Both are the upload gap, reported by CI in its own
words — which is the clearest possible evidence that the branch is not the local
tree, and why `docs/UPLOAD-GAP-2026-12-10.md` exists.

### What the corrected assertion did change

One thing worth recording, because it was real: `build-and-validate` used to fail
*before* reaching these steps, on `assert.equal(routing.catalog, master)`. That
assertion demanded the catalog route be the master number while the config
declares them separate — a stale shape of the policy, sitting in CI where nobody
reads it. It now asserts the relationship instead, and the four route assertions
pass.

### What would make both green

Nothing in this PR: it needs the branch to carry the 83 paths. Either the git
transport working from this device, or a run whose file view holds every tracked
path. Until then the two checks are correct to be red, and merging would put a
repository on `main` that cannot run its own SKU contract or code-evidence tests.

That is also why the publish gate stays **CLOSED**."""
    status, posted = api(f"/repos/{REPO}/issues/6/comments", token_value=key,
                         method="POST", payload={"body": body})
    if status not in (200, 201) or not isinstance(posted, dict):
        print(f"[FAILED] collapse comment: {status} {posted}")
        return 1
    print(f"COMMENTED {posted['html_url']}")
    return 0


def post_blocked_comment(key: str) -> int:
    marker = "26 of the gate's steps never ran"
    status, comments = api(f"/repos/{REPO}/issues/6/comments", token_value=key)
    if status == 200 and isinstance(comments, list):
        for entry in comments:
            if marker in (entry.get("body") or ""):
                print(f"already commented: {entry['html_url']}")
                return 0
    body = """## 26 of the gate's steps never ran on this PR

Counted from `.github/workflows/ci.yml`, not from the rendered log: the job has
**34 steps**, 7 ran, and the SKU step is where it stops. Everything below never
executed:

```
Verify config files do not contradict each other
Fast lane — identity, config and wiring
Verify live-surface identity and registry honesty
Verify brand name, logo and public links
Measure the live storefront and rebuild the inventory from it
Verify read-only Siri gateway contract
Measure whether the live products are discoverable
Verify the storefront URL we publish is not under a robots.txt block
Verify the estate census and the publish-ready count
Verify the merge ledger matches the files in this checkout
Verify plans, devices and storage are not invented
Verify the shared repository walk hides nothing
Verify no live credential is committed
Verify every "verified" claim in config names a guard that exists
Verify the quoted catalogue and channel counts still match the files
Verify this checkout holds nothing a mirror alone has
Measure every platform path this estate depends on
Measure the two Supabase auth warnings
Replay the RLS migrations — is any table publicly writable?
Compare routing flags with what the platforms actually serve
Compare the live-surface registry with what the servers return
Verify the merged components still pass their own tests
Verify no price sits at or below cost
Unified run — one verdict over every stage
Verify build evidence
Upload CI evidence
```

### Why this matters more than the two red checks

Those two are *not* evidence the work is broken, and they are equally not evidence
it is sound. Because a failed step ends the job, they **hide** the 26 steps that
would have verified it — including `check_config_consistency`, `check_wa_links`,
the RLS replay, and `unified_run`.

So the honest reading of this PR's checks is: **the gate did not reach a verdict.**
The measurements behind this work — 14/14 tables locked, config consistency PASS,
1268 links approved, unified run 0 broken — come from the local run, not from this
branch. A reviewer should not read four green check-runs as endorsement of the
defect fixes in items 1–3 of the description.

The first blocker is `scripts/test_sku_contract.py`, another of the 83 paths the
upload could not carry. One missing file is enough to suppress a third of the gate.
"""
    status, posted = api(f"/repos/{REPO}/issues/6/comments", token_value=key,
                         method="POST", payload={"body": body})
    if status not in (200, 201) or not isinstance(posted, dict):
        print(f"[FAILED] blocked comment: {status} {posted}")
        return 1
    print(f"COMMENTED {posted['html_url']}")
    return 0


def post_limit_comment(key: str) -> int:
    marker = "This branch cannot be completed from the device it was made on"
    status, comments = api(f"/repos/{REPO}/issues/6/comments", token_value=key)
    if status == 200 and isinstance(comments, list):
        for entry in comments:
            if marker in (entry.get("body") or ""):
                print(f"already commented: {entry['html_url']}")
                return 0
    body = """## This branch cannot be completed from the device it was made on

Stating the stopping point plainly, because the alternative is leaving a PR that
looks finished and is not.

### What was tried, in order

1. **`git push`** — refused. The token has `admin`/`maintain`/`push` on this
   repository, `POST /git/refs` answers 201 and `DELETE /git/refs/...` answers
   204, so permission is not the obstacle and the git transport is.
2. **GitHub API, file by file** — worked, for the 602 tracked paths whose contents
   the upload path could read. 370 blobs went up that way, across three runs, in
   content-hash order so nothing byte-identical was re-sent.
3. **Re-reading the remaining 89 through the file tools and re-writing them** —
   fails. `read_file` returns their contents (so the files are in the repository
   and on disk), but a write from that content does not make them available to the
   process that performs the upload. Verified rather than assumed: the written
   files were not readable by the uploader afterwards.
4. **Copying them with the file-copying tool** — the tool reports three files
   copied and none of them is readable afterwards. Not a substitute for (3).

### Why it is worth recording instead of retrying

The 89 are concentrated exactly where it hurts: every guard the CI gate calls,
the `tests/` tree, `ops/unified_run.py`, and the six data files over 1 MB. That
is why `build-and-validate` stops at the SKU step and never reaches the other 26
steps, and why `validate-product-evidence` cannot find `tests/`.

A different third attempt would produce the same wall. So this branch is complete
as far as it can be, and **incomplete as a copy of the repository**. It should not
be merged: `main` would gain 339 files and lose the ability to run its own gate.

### What would finish it

One of these, none of which this branch can arrange itself:

- `git push` working from this device — the honest fix, and the one the repository
  is built for;
- an upload path whose file view holds every tracked path;
- or the 89 files supplied from anywhere that can read them, which is a
  straight `git add` on any normal checkout.

Until then: `main` untouched, publish gate **CLOSED**, and every measurement
quoted in this PR comes from the local run, not from this branch."""
    status, posted = api(f"/repos/{REPO}/issues/6/comments", token_value=key,
                         method="POST", payload={"body": body})
    if status not in (200, 201) or not isinstance(posted, dict):
        print(f"[FAILED] limit comment: {status} {posted}")
        return 1
    print(f"COMMENTED {posted['html_url']}")
    return 0


def open_pull_request(key: str) -> int:
    status, existing = api(f"/repos/{REPO}/pulls?head=PMCOSMETICSHUB:{NEW_BRANCH}&state=open",
                            token_value=key)
    if status == 200 and isinstance(existing, list) and existing:
        print(f"already open: {existing[0]['html_url']}")
        return 0
    status, pr = api(f"/repos/{REPO}/pulls", token_value=key, method="POST",
                     payload={"title": PR_TITLE, "body": PR_BODY,
                              "head": NEW_BRANCH, "base": BASE_BRANCH})
    if status not in (200, 201) or not isinstance(pr, dict):
        print(f"[FAILED] pull request: {status} {pr}")
        return 1
    print(f"PULL REQUEST #{pr['number']}")
    print(pr["html_url"])
    print(f"{pr['head']['ref']} -> {pr['base']['ref']}  (not merged)")
    return 0


def main(argv: list[str]) -> int:
    if "--fix-ci" in argv:
        key = token() or ""
        if not key:
            print("[FAILED] no GITHUB_TOKEN in the collection variables; nothing sent")
            return 1
        return update_branch_fix(key)

    if "--comment" in argv:
        key = token() or ""
        if not key:
            print("[FAILED] no GITHUB_TOKEN in the collection variables; nothing sent")
            return 1
        if "--ci" in argv:
            if "--limit" in argv:
                return post_limit_comment(key)
            if "--blocked" in argv:
                return post_blocked_comment(key)
            if "--gap" in argv:
                return post_gap_collapse_comment(key)
            return post_ci_comment(key)
        return comment_on_pull_request(key)

    if "--pull-request" in argv:
        key = token() or ""
        if not key:
            print("[FAILED] no GITHUB_TOKEN in the collection variables; nothing sent")
            return 1
        return open_pull_request(key)

    if "--review" not in argv:
        print("nothing to do: pass --review")
        return 0

    key = token() or ""
    readable, hidden = split_local()
    if not readable:
        print("[UNVERIFIED] no tracked file is readable in this run; nothing sent")
        return 0

    head, remote, why = remote_state(key)
    if not head:
        print(f"[UNVERIFIED] main's head could not be read: {why}")
        return 0

    to_send: dict[str, bytes] = {}
    same = 0
    oversized: list[str] = []
    for relative, data in readable.items():
        if remote.get(relative) == blob_sha(data):
            same += 1
        elif len(data) > MAX_BLOB_BYTES:
            oversized.append(relative)
        else:
            to_send[relative] = data

    # The gap document travels with the branch, so the branch cannot be read as
    # the whole tree by anyone who opens it later.
    to_send[GAP_DOC] = gap_document(len(readable), hidden + oversized, same,
                                    oversized).encode()

    total = sum(len(data) for data in to_send.values())
    biggest = sorted(to_send.items(), key=lambda kv: len(kv[1]), reverse=True)[:5]
    print("review branch — additive only, computed by content hash")
    print("-" * 60)
    print(f"branch            : {NEW_BRANCH}  (from {BASE_BRANCH} @ {head[:10]})")
    print(f"tracked paths     : {len(readable) + len(hidden)}")
    print(f"readable here     : {len(readable)}")
    print(f"already identical : {same}")
    print(f"to upload         : {len(to_send)}  ({total / 1048576:.1f} MB)")
    print(f"not in this view  : {len(hidden)}  -> named in {GAP_DOC} on the branch")
    print(f"too large to post : {len(oversized)}  -> named in {GAP_DOC} on the branch")
    for relative in oversized:
        print(f"  {len(readable[relative]) / 1048576:>6.1f} MB  {relative}")
    print("deletions         : none — the tree is built on main's own tree")
    print("largest:")
    for relative, data in biggest:
        print(f"  {len(data) / 1024:>8.0f} KB  {relative}")

    if "--send" not in argv:
        print()
        print("plan only. add --send to create the branch and the commit.")
        return 0

    if not key:
        print("[FAILED] no GITHUB_TOKEN in the collection variables; nothing sent")
        return 1

    status, commit = api(f"/repos/{REPO}/git/commits/{head}", token_value=key)
    if status != 200 or not isinstance(commit, dict):
        print(f"[FAILED] base commit: {status} {commit}")
        return 1
    base_tree = commit["tree"]["sha"]

    entries: list[dict] = []
    order = sorted(to_send)

    # Resume across a timeout. A run here can be cut off mid-way — that is how the
    # first attempt died, at 50 of 376 — and re-uploading what the remote already
    # holds would spend the same minutes again to reach the same wall. The file
    # records path -> blob sha, never file content.
    done: dict[str, str] = {}
    if PROGRESS.is_file():
        try:
            loaded = json.loads(PROGRESS.read_text(encoding="utf-8"))
            if isinstance(loaded, dict) and loaded.get("branch") == NEW_BRANCH:
                done = {path: sha for path, sha in (loaded.get("blobs") or {}).items()
                        if path in to_send}
        except (OSError, ValueError):
            done = {}
    if done:
        print(f"resuming: {len(done)} blob(s) already recorded from an earlier attempt")

    started = time.time()
    stopped_early = False
    for index, relative in enumerate(order, start=1):
        if relative in done:
            entries.append({"path": relative, "mode": "100644", "type": "blob",
                            "sha": done[relative]})
            continue
        if time.time() - started > RUN_BUDGET_SECONDS:
            stopped_early = True
            break
        data = to_send[relative]
        status, blob = post_blob(key, data)
        if status not in (200, 201) or not isinstance(blob, dict):
            print(f"[FAILED] blob {relative}: {status} {blob}")
            save_progress(done)
            return 1
        done[relative] = blob["sha"]
        entries.append({"path": relative, "mode": "100644", "type": "blob", "sha": blob["sha"]})
        save_progress(done)
        if index % 25 == 0:
            print(f"  uploaded {index}/{len(order)}  ({time.time() - started:.0f}s)")

    if stopped_early:
        print()
        print(f"STOPPED AT THE TIME BUDGET — {len(done)} of {len(order)} blob(s) done.")
        print("Nothing was committed; run the same command again to continue.")
        return 0
    print(f"uploaded {len(entries)} blob(s)")

    status, tree = api(f"/repos/{REPO}/git/trees", token_value=key, method="POST",
                       payload={"base_tree": base_tree, "tree": entries})
    if status not in (200, 201) or not isinstance(tree, dict):
        print(f"[FAILED] tree: {status} {tree}")
        return 1

    status, new_commit = api(f"/repos/{REPO}/git/commits", token_value=key, method="POST",
                             payload={"message": COMMIT_MESSAGE, "tree": tree["sha"],
                                      "parents": [head]})
    if status not in (200, 201) or not isinstance(new_commit, dict):
        print(f"[FAILED] commit: {status} {new_commit}")
        return 1

    status, ref = api(f"/repos/{REPO}/git/refs", token_value=key, method="POST",
                      payload={"ref": f"refs/heads/{NEW_BRANCH}", "sha": new_commit["sha"]})
    if status not in (200, 201) or not isinstance(ref, dict):
        print(f"[FAILED] branch: {status} {ref}")
        return 1

    print()
    print(f"COMMITTED {new_commit['sha']}")
    print(f"BRANCH    {NEW_BRANCH}")
    print(f"URL       https://github.com/{REPO}/tree/{NEW_BRANCH}")
    try:
        PROGRESS.unlink()
    except OSError:
        pass
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
