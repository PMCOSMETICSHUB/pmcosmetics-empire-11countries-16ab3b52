# Credential exposure — the five files in the Downloads folder

**Status:** real, owner-side, not actionable by code.
**Found:** the estate census of 2026-11-29.
**Re-checked:** 2026-12-06.

## What is there

All in the imported folder `Y3iHqiLhHOOKv2XyNrryR` (the Mac's Downloads), not in
any repository.

| File | Shape | Length | Action |
|---|---|---:|---|
| `openai-api-key.txt` | `sk-proj-` project key | 164 | **rotate** |
| `openai-api-key 2.txt` | `sk-proj-` project key | 164 | **rotate** |
| `openai-api-key 3.txt` | `sk-proj-` project key | 164 | **rotate** |
| `openai-api-key 4.txt` | `sk-proj-` project key | 164 | already rejected with 401 on 2026-11-12 — **revoke anyway, then delete** |
| `vercel-recovery-codes-shukrypeter79@gmail.com.txt` | 7 recovery codes + a header line | 8 lines | **regenerate the codes, then delete** |

Findings on 2026-12-06:

- 4 keys, each a different value (four distinct SHA-256 digests, no duplicates).
- All four are well-formed 164-character `sk-proj-` keys: no newline, no quote,
  no truncation. None is a placeholder.
- The recovery file holds 7 usable codes. Vercel issues 10 per set, so either 3
  were used or the copy is partial — which is itself a reason to regenerate.

## What was checked, and what it means

**Nothing is committed.** `ops/check_no_credentials.py` scanned 615 files of the
canonical repository — every text file, including 33 MB of catalog CSV and
reference JSON — for the shape of an OpenAI, Supabase, Shopify, AWS, Google,
GitHub, Slack, Stripe or private-key credential. Zero hits. The repository is
public on GitHub, so this is the check that matters most: a key in a committed
file is already scraped. A key in Downloads is only exposed if the machine or the
folder leaks.

**A file name is not a value.** The census maps `openai-api-key.txt` to
`rotate, then remove`. That sentence is what the census is for. The guard reports
only a value, and masks it when it does.

## Why code cannot finish this

Rotating an OpenAI key needs the account owner's session. Regenerating Vercel
recovery codes needs the Vercel account. Generating a new key and deleting the
old one are two different acts, and the second must come after the first —
otherwise something breaks silently.

## The order that does not break anything

1. Go to `platform.openai.com/api-keys`. Create a replacement key.
2. Put the new key wherever the real workload reads it (never in a file called
   `openai-api-key.txt`; use an environment variable or a secret manager).
3. Confirm the workload works with the new key.
4. Revoke all four old keys. Revoking `4` is not urgent — it already returns
   401 — but a rejected key and a deleted key are not the same credit.
5. Vercel → Account Settings → Security → Recovery Codes → regenerate.
6. Delete the five files. Empty the Trash; a deleted file in the Trash is still
   a readable file.
7. If any of the four keys was ever in a screenshot, a chat, an email or an
   uploaded archive, treat it as used and rotate again.

## What now prevents a repeat

`ops/check_no_credentials.py` runs in the gate (`preflight`), in `npm run verify`
and in CI on every push. It self-tests 19 cases, including a key buried in
catalog-like prose, placeholders that must not fire, and a file name that
mentions a key.

It cannot stop a key being pasted into a file — it stops that file being
committed and pushed. A key that only ever lives in a terminal, a browser or
Downloads is outside every guard here, which is why the cleanup above is manual.

## Not done, on purpose

The key values were read only to measure their length, shape and digest. No key
was sent to any server, no account was touched, and no key text appears in this
file, in the census, or in any commit.
