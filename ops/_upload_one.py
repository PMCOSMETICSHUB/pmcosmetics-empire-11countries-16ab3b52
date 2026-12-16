"""Upload one file to a branch, byte for byte, with retries.

Sends base64 of the exact file bytes, verifies the returned blob SHA-1 against a
locally computed one, then commits the blob and moves the branch. One file per
invocation so a slow request never costs more than itself.

    python3 ops/_upload_one.py <branch> <path> [message]
"""
import base64
import hashlib
import json
import os
import sys
import time
import urllib.error
import urllib.request

REPO = "PMCOSMETICSHUB/pmcosmetics-empire-11countries-16ab3b52"
TOKEN = os.environ.get("GITHUB_TOKEN") or ""
TIMEOUT = 110


def api(path, method="GET", payload=None):
    headers = {
        "Authorization": "Bearer " + TOKEN,
        "Accept": "application/vnd.github+json",
        "X-GitHub-Api-Version": "2022-11-28",
        "User-Agent": "pm-cosmetics-uploader",
    }
    data = None
    if payload is not None:
        data = json.dumps(payload).encode()
        headers["Content-Type"] = "application/json"
    req = urllib.request.Request("https://api.github.com" + path, data=data,
                                 headers=headers, method=method)
    with urllib.request.urlopen(req, timeout=TIMEOUT) as r:
        body = r.read()
        return r.status, (json.loads(body) if body else None)


def blob_sha1(data):
    return hashlib.sha1(b"blob %d\0" % len(data) + data).hexdigest()


def retry(fn, tries=3, wait=3):
    last = None
    for attempt in range(1, tries + 1):
        try:
            return fn()
        except Exception as e:  # noqa: BLE001 - any transport error is worth one retry
            last = e
            print("  attempt %d failed: %s: %s" % (attempt, type(e).__name__, str(e)[:120]))
            if attempt < tries:
                time.sleep(wait)
    raise last


def main():
    if len(sys.argv) < 3:
        print(__doc__)
        return 2
    branch, path = sys.argv[1], sys.argv[2]
    message = sys.argv[3] if len(sys.argv) > 3 else "Restore %s" % path

    with open(path, "rb") as fh:
        data = fh.read()
    local = blob_sha1(data)
    print("file %s | %d bytes | blob %s" % (path, len(data), local))

    status, pr = retry(lambda: api("/repos/%s/branches/%s" % (REPO, branch.replace("/", "%2F"))))
    head = pr["commit"]["sha"]
    status, tree = retry(lambda: api("/repos/%s/git/trees/%s?recursive=1" % (REPO, head)))
    existing = {t["path"]: t["sha"] for t in tree["tree"] if t["type"] == "blob"}
    if existing.get(path) == local:
        print("already on %s at %s — nothing to do" % (branch, local))
        return 0

    payload = {"content": base64.b64encode(data).decode("ascii"), "encoding": "base64"}
    status, blob = retry(lambda: api("/repos/%s/git/blobs" % REPO, "POST", payload))
    if blob["sha"] != local:
        print("FAIL blob sha %s != local %s" % (blob["sha"], local))
        return 1
    print("blob uploaded and verified:", blob["sha"])

    status, new_tree = retry(lambda: api("/repos/%s/git/trees" % REPO, "POST", {
        "base_tree": head,
        "tree": [{"path": path, "mode": "100644", "type": "blob", "sha": local}],
    }))
    status, commit = retry(lambda: api("/repos/%s/git/commits" % REPO, "POST", {
        "message": message, "parents": [head], "tree": new_tree["sha"],
    }))
    status, ref = retry(lambda: api("/repos/%s/git/refs/heads/%s" % (REPO, branch), "PATCH",
                                    {"sha": commit["sha"], "force": True}))
    print("commit:", commit["sha"])

    status, after = retry(lambda: api("/repos/%s/git/ref/heads/%s" % (REPO, branch.replace("/", "%2F"))))
    got = after.get("object", {}).get("sha")
    print("branch now:", got)
    print("VERIFIED" if got == commit["sha"] else "REF LAGS (re-check before the next commit)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
