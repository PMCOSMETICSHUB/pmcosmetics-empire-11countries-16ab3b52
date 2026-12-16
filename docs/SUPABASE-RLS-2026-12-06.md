# Supabase RLS — seven public write paths, and what is still only a proposal

## What was found

`config/empire-unified-registry.json` said **"RLS verified"**. That claim was
wrong. Replaying `archive/legacy-Pm/supabase/migrations` in order shows 7 tables
that end with a policy using `true` / `with check (true)` for the
`authenticated` role:

| Table | Policies that restrict nothing |
|---|---|
| `products` | select, insert, update |
| `skus` | select, insert, update |
| `media` | select |
| `inventory` | select |
| `pricing_rules` | select |
| `channel_mappings` | select |
| `audit_log` | select |

`orders`, `order_items`, `admin_users`, `categories`, `commerce_channels`,
`channel_events` and `channel_orders` are properly locked — migration `010` and
`008` narrowed them to an admin/staff check. The product-master tables were left
out, and migration `006`'s own README says so in words: *"RLS approval required
before production."* That approval was never recorded as done.

## Why it matters — the two facts multiply

Anonymous sign-ins are **enabled**. Any person holding the public `anon` key —
which ships in every browser bundle — can sign in anonymously and receive a
session whose role is `authenticated`. Those 7 policies then apply. The result
is not "RLS is on but weak": it is **the product master, SKUs, inventory, pricing
rules and the audit log are writable by anyone on the internet.**

## The trap in the existing "fix"

`20260905023800_epic07b_security_fix_final_locked_v2.sql` is called *final
locked v2* and revokes privileges from `anon` on ten tables. It reads like the
fix. It is not one, because:

> an anonymous **signed-in** user is `authenticated`, not `anon`.

A revoke from `anon` cannot close a policy granted to `authenticated`. The file
that looks most like a lockdown is the one that makes the remaining hole easy to
miss. `ops/check_supabase_rls.py` has a test case for exactly this sentence.

## What now exists

`ops/check_supabase_rls.py` replays the migrations to their final state and
reports one verdict per table. 15/15 self-test cases, including: a dropped policy
is not a finding, a `SELECT` policy has no `WITH CHECK` (treating its absence as
permissive produced a false alarm for a correctly narrow policy during
development), a dollar-quoted `DO` block does not invent statements, and a
`service_role`-only policy is not a public finding.

It reads `.sql` files. It does **not** connect to the database, so it reports
what the migrations say, never what the live project does.

## What is proposed, not applied

`archive/legacy-Pm/supabase/migrations/011_close_public_write_paths.sql` replaces
those 12 wide policies with 12 narrow ones, reusing the `admin_users` model
already applied to `orders`. After it, the replay reports **14/14 LOCKED**.

**It has not been applied.** No script in this repository runs migrations, and
the SQL editor has no live connection (`pgUrl` points at an event page, not a
database). Applying it is a write to production and needs a human decision, not
a commit.

Three decisions are written into the file as choices, not assumptions:

- **A. Read access.** Signed-in staff only, the conservative default, because no
  public storefront reads this database today. If a guest catalog is wanted, that
  is a different policy and a deliberate one.
- **B. Who may write the product master.** Admin/staff, per `admin_users.role`.
- **C. `audit_log`.** Readable by staff, writable by nobody through a policy. A
  writable audit log is not an audit log.

## Order that does not break the store

1. Read `011_close_public_write_paths.sql` and answer A, B, C.
2. Apply on **staging**.
3. Run the verification query at the bottom of the file — expect 0 rows.
4. Use the app: product list, product edit, inventory adjust. A reference to
   `is_admin_or_staff()` in a query is cheap; the failure mode to look for is a
   staff member who is not in `admin_users`.
5. Apply on production. Turn off anonymous sign-ins in the same sitting — with
   them off, these policies stop being reachable by the public even before the
   migration lands.

Steps 3–5 are the ones that prove it. The replay in this repository proves the
files, nothing more.
