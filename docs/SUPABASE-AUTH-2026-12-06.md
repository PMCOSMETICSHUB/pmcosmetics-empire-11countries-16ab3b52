# Supabase — two live projects, two open settings, and what a script can do

**Status:** both warnings are real and still open. Neither can be changed from
code. What changed now is that they can be *measured*.

## The two project refs are both real

`config/` uses `rhozehqlpnmzmknlpmvf` everywhere. A dashboard CSP header also
exposes `otqhrpbxhxkrhrnjqbba`, and the earlier census recorded the mismatch as
unresolved.

On 2026-12-06 the question was settled by probing both, with a deliberately
wrong key:

| Ref | `/auth/v1/settings` with a bad key | Meaning |
|---|---|---|
| `rhozehqlpnmzmknlpmvf` | `401 {"message":"Invalid API key"}` | exists |
| `otqhrpbxhxkrhrnjqbba` | `401 {"message":"Invalid API key"}` | exists |
| `zzzznotarealref00000` (control) | no response, 15 s timeout | does not exist |

A non-existent project never answers. Both refs answer, so **the second ref is
not a typo — it is a second live project**, and nothing in the repository says
what it is for. That is the open question now, and it is narrower than before.

## The two warnings

| Setting | State | Can code change it? |
|---|---|---|
| Leaked-password protection | **off** | No |
| Anonymous sign-ins | **on** | No |

Leaked-password protection is checked by Supabase Auth against Have I Been
Pwned. With it off, a user can set a password that is already in a public breach
corpus and nothing stops them.

Anonymous sign-ins issue a real `authenticated`-adjacent session with no
identity. With RLS written per-user, that is usually harmless; with any table
whose policy is `true`, it is an open door.

**Why code cannot fix either.** Both live under the project's Auth settings.
Changing them needs either the dashboard or the Management API
(`api.supabase.com/v1/projects/{ref}/config/auth`), which requires a personal
access token. That endpoint returned `401` without one, and this repository
never stores such a token. A `service_role` key would not help either — it has
no access to project configuration, only to data. Nothing here is a gap in the
project; it is an account-level permission.

## What now exists

`ops/supabase_security_watch.py` reads `/auth/v1/settings` for both refs and
reports, per project:

- whether it is reachable
- whether anonymous sign-ins are enabled, read from
  `external_anonymous_users_enabled` or `external.anonymous_users`
- that leaked-password protection is **not exposed by that endpoint** — it says
  "dashboard only" rather than inventing a value from a field that looks similar

It needs `SUPABASE_ANON_KEY`, which is a public client key by design but is
still a credential: it is read from the environment, used for one request, and
never written to a file. Without it the script prints
`UNVERIFIED — set SUPABASE_ANON_KEY to measure the settings` and exits 0,
because not knowing is not a failure — and is not a pass either.

9 self-test cases, one of which asserts that no environment read in the file
ever asks for a service-role key.

## The change, in the order that does not break the app

1. Supabase dashboard → the project → **Authentication → Providers** →
   turn **Anonymous sign-ins** off.
2. **Authentication → Policies** (or Settings) → turn **Leaked password
   protection** on.
3. Run `SUPABASE_ANON_KEY=<anon key> npm run check:supabase`. It will now report
   no anonymous-sign-in warning on both refs.
4. Sign in once as a normal user to confirm nothing depended on anonymous
   sessions. If something did, it will fail here rather than in production.
5. Decide what `otqhrpbxhxkrhrnjqbba` is, and either record its purpose in
   `config/plans-devices-memory.json` or delete the project.

Step 5 is a real decision, not cleanup: a live project nobody can account for is
a live attack surface nobody is watching.
