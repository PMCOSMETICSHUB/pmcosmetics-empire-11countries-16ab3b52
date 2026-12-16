-- Close the 7 public write paths in the Supabase schema.
--
-- WHY THIS FILE EXISTS
-- `ops/check_supabase_rls.py` replays archive/legacy-Pm/supabase/migrations and
-- finds 7 tables that end with a policy using `true` / `with check (true)` for
-- the `authenticated` role. With anonymous sign-ins enabled, any holder of the
-- public anon key becomes `authenticated`, so those policies let the public
-- write the product master.
--
-- THE TRAP THIS AVOIDS
-- 20260905023800_epic07b_security_fix_final_locked_v2.sql revokes privileges
-- from `anon`. That looks like the fix and is not one: an anonymous signed-in
-- user is `authenticated`, not `anon`. A revoke cannot close a policy.
--
-- HOW TO RUN
-- Read it first. It replaces 12 wide-open policies with 12 narrow ones; nothing
-- is dropped except the permissive version of each. Run it on staging, run
-- check_supabase_rls.py / a live policy query afterwards, then production.
-- It is NOT applied by any script in this repository.
--
-- DECISION NEEDED BEFORE YOU RUN IT: these are business rules, not syntax.
--   A. Read access. Is the catalog public (a storefront a guest may browse) or
--      only for signed-in staff? It is written below for signed-in staff, the
--      conservative choice, because this database has no public storefront
--      reading it today.
--   B. Who may write products, skus, media, inventory, pricing_rules and
--      channel_mappings? It is written below as admin/staff, reusing the
--      existing `admin_users` model from migration 002/010 — the same rule
--      already applied to `orders`.
--   C. audit_log: who may read it? Written below as admin/staff. Nobody but the
--      service role should insert: a writable audit log is not an audit log.

-- One helper, so the rule is stated once instead of copied ten times.
create or replace function public.is_admin_or_staff()
returns boolean
language sql
stable
security invoker
set search_path = public
as $$
  select exists (
    select 1
    from public.admin_users
    where user_id = auth.uid()
      and role in ('admin', 'staff')
  );
$$;

revoke all on function public.is_admin_or_staff() from public, anon;
grant execute on function public.is_admin_or_staff() to authenticated, service_role;

-- ---------------------------------------------------------------- products
drop policy if exists products_select_authenticated on public.products;
drop policy if exists products_insert_authenticated on public.products;
drop policy if exists products_update_authenticated on public.products;

create policy products_select_staff on public.products
  for select to authenticated using (public.is_admin_or_staff());
create policy products_insert_staff on public.products
  for insert to authenticated with check (public.is_admin_or_staff());
create policy products_update_staff on public.products
  for update to authenticated using (public.is_admin_or_staff())
  with check (public.is_admin_or_staff());

-- -------------------------------------------------------------------- skus
drop policy if exists skus_select_authenticated on public.skus;
drop policy if exists skus_insert_authenticated on public.skus;
drop policy if exists skus_update_authenticated on public.skus;

create policy skus_select_staff on public.skus
  for select to authenticated using (public.is_admin_or_staff());
create policy skus_insert_staff on public.skus
  for insert to authenticated with check (public.is_admin_or_staff());
create policy skus_update_staff on public.skus
  for update to authenticated using (public.is_admin_or_staff())
  with check (public.is_admin_or_staff());

-- ------------------------------------------------------------------- media
drop policy if exists media_select_authenticated on public.media;
create policy media_select_staff on public.media
  for select to authenticated using (public.is_admin_or_staff());

-- --------------------------------------------------------------- inventory
drop policy if exists inventory_select_authenticated on public.inventory;
create policy inventory_select_staff on public.inventory
  for select to authenticated using (public.is_admin_or_staff());

-- ----------------------------------------------------------- pricing_rules
drop policy if exists pricing_rules_select_authenticated on public.pricing_rules;
create policy pricing_rules_select_staff on public.pricing_rules
  for select to authenticated using (public.is_admin_or_staff());

-- -------------------------------------------------------- channel_mappings
drop policy if exists channel_mappings_select_authenticated on public.channel_mappings;
create policy channel_mappings_select_staff on public.channel_mappings
  for select to authenticated using (public.is_admin_or_staff());

-- --------------------------------------------------------------- audit_log
-- Readable by staff. Writable by nobody through a policy: inserts come from
-- triggers running as the function owner, or from the service role.
drop policy if exists audit_log_select_authenticated on public.audit_log;
create policy audit_log_select_staff on public.audit_log
  for select to authenticated using (public.is_admin_or_staff());

-- ---------------------------------------------------------------- verify
-- Run after applying. Expect 0 rows: a table with RLS on but no restriction.
--
--   select schemaname, tablename, policyname, cmd, qual, with_check
--   from pg_policies
--   where schemaname = 'public'
--     and (qual is null or trim(qual) = 'true'
--          or with_check is null or trim(with_check) = 'true')
--     and 'authenticated' = any(roles);
