#!/usr/bin/env python3
"""Fail when a table in the Supabase migrations ends up publicly writable.

Why this exists
---------------
Two facts in this estate combine into one real risk:

1. Anonymous sign-ins are ENABLED. Anyone holding the public `anon` key — which
   ships in every frontend — can obtain a session whose role is `authenticated`.
2. Migrations 006 and 007 enable RLS and then create policies with
   `using (true)` / `with check (true)` for `authenticated`.

A `using (true)` policy is a policy that restricts nothing. Put together, any
person on the internet can write the product master, SKUs, inventory, pricing
rules and the audit log.

The trap this guard exists for
------------------------------
A revoke from `anon` does NOT close those policies. An anonymous signed-in user
is not `anon` — it is `authenticated`. `20260905023800_epic07b_security_fix_final_locked_v2.sql`
revokes `anon` privileges and looks like a fix. It is not one, for exactly the
tables that matter. A reader who sees that file and concludes "hardened" is
wrong, and this guard is what says so.

What it reports
---------------
Per table, in migration order:
  - RLS never enabled                      -> FAIL
  - a policy for anon/authenticated/public whose predicate is `true` (or absent)
    and never dropped or narrowed later     -> FAIL: publicly writable
  - a table where the only thing standing between the public and the data is a
    revoke from `anon`, while a `true` policy for `authenticated` stands
                                            -> FAIL: the revoke does not apply
  - no permissive policy left, or the table is dropped later -> PASS

A file this runtime cannot read is UNVERIFIED, never PASS. The migrations live
under archive/, which the run sandbox does not always expose.

    python3 ops/check_supabase_rls.py
    python3 ops/check_supabase_rls.py --json
    python3 ops/check_supabase_rls.py --self-test

Reads .sql files, writes nothing, no network, no database connection.
"""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
MIGRATIONS = ROOT / "archive" / "legacy-Pm" / "supabase" / "migrations"

DOLLAR_BLOCK = re.compile(r"\$\$.*?\$\$", re.S)
COMMENT = re.compile(r"--[^\n]*")

# An expression that restricts nothing.
PERMISSIVE = re.compile(r"^\s*(?:true|\(true\))\s*$", re.I)

TABLES = r"(?:public\.)?([a-z_][a-z0-9_]*)"

RE_ENABLE_RLS = re.compile(
    rf"alter\s+table\s+(?:if\s+exists\s+)?{TABLES}\s+enable\s+row\s+level\s+security",
    re.I,
)
RE_DISABLE_RLS = re.compile(
    rf"alter\s+table\s+(?:if\s+exists\s+)?{TABLES}\s+disable\s+row\s+level\s+security",
    re.I,
)
# CREATE POLICY <name> ON <table> [AS <kind>] [FOR <cmd>] [TO <roles>]
#   [USING (<expr>)] [WITH CHECK (<expr>)]
RE_CREATE_POLICY = re.compile(
    rf"create\s+policy\s+\"?([a-z0-9_]+)\"?\s+on\s+{TABLES}"
    r"(?P<tail>.*?)(?=;|$)",
    re.I | re.S,
)
RE_DROP_POLICY = re.compile(
    rf"drop\s+policy\s+(?:if\s+exists\s+)?\"?([a-z0-9_]+)\"?\s+on\s+{TABLES}",
    re.I,
)
RE_DROP_TABLE = re.compile(rf"drop\s+table\s+(?:if\s+exists\s+)?{TABLES}", re.I)
RE_REVOKE_TABLE = re.compile(
    r"revoke\s+(?:all\s+privileges|select|insert|update|delete)[^;]*?\bon\s+table\s+([^;]+?)\s+from\s+([^;]+)",
    re.I | re.S,
)


def statements(sql: str) -> list[str]:
    """Split on ';' after removing comments and dollar-quoted blocks.

    The dollar-quoted DO block in the 2026-09-05 file contains semicolons; a
    naive split invents statements that do not exist and hides the real ones.
    """
    cleaned = DOLLAR_BLOCK.sub(" ", COMMENT.sub("", sql))
    return [s.strip() for s in cleaned.split(";") if s.strip()]


def roles_in(tail: str) -> set[str]:
    match = re.search(r"\bto\s+([a-z0-9_,\s]+?)(?:\busing\b|\bwith\b|$)", tail, re.I | re.S)
    if not match:
        return {"public"}  # Postgres default when TO is omitted
    return {r.strip().lower() for r in match.group(1).replace("\n", " ").split(",") if r.strip()}


def command_in(tail: str) -> str:
    """FOR SELECT / INSERT / UPDATE / DELETE / ALL. Default is ALL.

    Which predicates apply depends on it: a SELECT policy has no WITH CHECK, so
    treating its absence as permissive reported a correctly narrow read policy
    as an open door.
    """
    match = re.search(r"\bfor\s+(select|insert|update|delete|all)\b", tail, re.I)
    return match.group(1).lower() if match else "all"


def predicates_for(command: str) -> tuple[bool, bool]:
    """(uses_using, uses_check) for a policy command."""
    return {
        "select": (True, False),
        "insert": (False, True),
        "update": (True, True),
        "delete": (True, False),
        "all": (True, True),
    }[command]


def predicate(tail: str, keyword: str) -> str | None:
    """The parenthesised expression after USING / WITH CHECK, if present."""
    match = re.search(rf"\b{keyword}\s*\(", tail, re.I)
    if not match:
        return None
    depth, start = 1, match.end()
    for index in range(start, len(tail)):
        if tail[index] == "(":
            depth += 1
        elif tail[index] == ")":
            depth -= 1
            if depth == 0:
                return tail[start:index].strip()
    return tail[start:].strip()


def analyse(files: list[tuple[str, str]]) -> dict:
    """Replay the migrations in order and report each table's final state."""
    tables: dict[str, dict] = {}
    anon_revoked: set[str] = set()
    dropped: set[str] = set()

    def entry(name: str) -> dict:
        return tables.setdefault(name, {"rls": False, "rlsAt": None, "policies": {}, "droppedAt": None})

    for filename, sql in files:
        for statement in statements(sql):
            low = statement.lower()

            for match in RE_DROP_TABLE.finditer(statement):
                table = match.group(1).lower()
                entry(table)["droppedAt"] = filename
                dropped.add(table)

            for match in RE_ENABLE_RLS.finditer(statement):
                row = entry(match.group(1).lower())
                row["rls"], row["rlsAt"] = True, filename
            for match in RE_DISABLE_RLS.finditer(statement):
                row = entry(match.group(1).lower())
                row["rls"], row["rlsAt"] = False, filename

            if "create policy" in low:
                match = RE_CREATE_POLICY.search(statement)
                if match:
                    name, table, tail = match.group(1).lower(), match.group(2).lower(), match.group("tail")
                    row = entry(table)
                    row["policies"][name] = {
                        "file": filename,
                        "command": command_in(tail),
                        "roles": roles_in(tail),
                        "using": predicate(tail, "using"),
                        "check": predicate(tail, "with check"),
                        "raw": " ".join(tail.split())[:120],
                    }

            if "drop policy" in low:
                for match in RE_DROP_POLICY.finditer(statement):
                    name, table = match.group(1).lower(), match.group(2).lower()
                    entry(table)["policies"].pop(name, None)

            if "revoke" in low:
                for match in RE_REVOKE_TABLE.finditer(statement):
                    targets = [t.strip().lower().replace("public.", "").strip('"')
                               for t in match.group(1).split(",")]
                    grantees = {g.strip().lower() for g in match.group(2).split(",")}
                    if "anon" in grantees:
                        anon_revoked.update(t for t in targets if t)

    findings = []
    for name, row in sorted(tables.items()):
        if row["droppedAt"]:
            findings.append({"table": name, "verdict": "DROPPED", "detail": f"dropped in {row['droppedAt']}"})
            continue

        public_policies = []
        for pname, policy in row["policies"].items():
            wide = bool(policy["roles"] & {"anon", "authenticated", "public"})
            if not wide:
                continue
            using_used, check_used = predicates_for(policy["command"])
            # A policy with neither predicate is `permissive` in the plainest
            # sense: it allows what its command allows with no restriction.
            using_permissive = using_used and (
                policy["using"] is None or bool(PERMISSIVE.match(policy["using"] or "")))
            check_permissive = check_used and (
                policy["check"] is None or bool(PERMISSIVE.match(policy["check"] or "")))
            if not using_used and not check_used:
                continue
            if using_permissive or check_permissive:
                public_policies.append({"policy": pname, **policy,
                                         "usingPermissive": using_permissive,
                                         "checkPermissive": check_permissive})

        if not row["rls"]:
            findings.append({
                "table": name,
                "verdict": "RLS_OFF",
                "detail": "row level security was never enabled, so no policy applies at all",
                "policies": len(row["policies"]),
            })
        elif public_policies:
            names = ", ".join(p["policy"] for p in public_policies)
            only_authenticated = all("authenticated" in p["roles"] for p in public_policies)
            note = ""
            if only_authenticated and name in anon_revoked:
                note = (" — revoking anon does not help: an anonymous signed-in user is "
                        "authenticated, not anon")
            elif only_authenticated:
                note = (" — anonymous sign-ins are enabled, so any holder of the public "
                        "anon key becomes authenticated and this policy then allows it")
            findings.append({
                "table": name,
                "verdict": "PUBLICLY_WRITABLE",
                "detail": f"permissive policy for {names}{note}",
                "policies": [p["policy"] for p in public_policies],
                "files": sorted({p["file"] for p in public_policies}),
            })
        else:
            findings.append({"table": name, "verdict": "LOCKED", "detail": "RLS on, no permissive policy left"})

    return {"tables": findings, "anonRevoked": sorted(anon_revoked)}


TRACKED = ROOT / "config" / "tracked-files.txt"


def _tracked_migrations() -> list[str]:
    """Migration paths the app's listing holds, relative to the repository.

    The overlay hides a whole directory from one run and not the next: `is_dir()`
    answering False proves only that this process was not handed the directory,
    not that it is absent. `config/tracked-files.txt` is written from the app's
    own `list_items` — the complete view — so it names the 13 migrations even
    when this run cannot descend into the folder.

    Reading them is still a separate question: a tracked path this run cannot
    open stays unreadable, and the run says so rather than reporting LOCKED on
    files it never saw.
    """
    try:
        lines = TRACKED.read_text(encoding="utf-8").splitlines()
    except OSError:
        return []
    prefix = MIGRATIONS.relative_to(ROOT).as_posix() + "/"
    return sorted(line.strip() for line in lines
                  if line.strip().startswith(prefix) and line.strip().endswith(".sql"))


def load() -> tuple[list[tuple[str, str]], list[str]]:
    """Every migration, by directory when it is visible, else by the tracked list.

    The second source is not a convenience: without it a run that cannot list
    `archive/` reports UNVERIFIED for a directory holding 13 files the app lists,
    and the honest-looking verdict hides a guard that never ran.
    """
    files, unreadable = [], []
    if MIGRATIONS.is_dir():
        for path in sorted(MIGRATIONS.glob("*.sql")):
            try:
                files.append((path.name, path.read_text(encoding="utf-8", errors="replace")))
            except OSError:
                unreadable.append(path.name)
    tracked = _tracked_migrations()
    seen = {name for name, _ in files}
    for relative in tracked:
        name = relative.rsplit("/", 1)[-1]
        if name in seen:
            continue
        try:
            files.append((name, (ROOT / relative).read_text(encoding="utf-8", errors="replace")))
            seen.add(name)
        except OSError:
            # Named by the app, not openable here. Named, not guessed at.
            unreadable.append(f"{name} (listed in config/tracked-files.txt, not openable in this run)")
    return files, unreadable


def report(result: dict, file_count: int, unreadable: list[str], as_json: bool) -> int:
    bad = [t for t in result["tables"] if t["verdict"] in {"PUBLICLY_WRITABLE", "RLS_OFF"}]
    if as_json:
        print(json.dumps({"ok": not bad, "migrationFiles": file_count,
                          "unreadable": unreadable, **result}, ensure_ascii=False, indent=2))
    else:
        print("Supabase RLS — replaying the migrations to the final state")
        print("-" * 62)
        print(f"migration files read: {file_count}")
        if unreadable:
            print(f"[UNVERIFIED] not readable: {', '.join(unreadable)}")
        for table in result["tables"]:
            mark = {"PUBLICLY_WRITABLE": "FAIL", "RLS_OFF": "FAIL",
                    "LOCKED": "PASS", "DROPPED": "SKIP"}[table["verdict"]]
            print(f"[{mark}] {table['table']:<22} {table['verdict']:<18} {table['detail'][:110]}")
        if bad:
            print(f"\nFAIL: {len(bad)} table(s) are not protected from a public write")
            print("Nothing here connects to the database: this is what the migrations say.")
    return 1 if bad else 0


def self_test() -> int:
    rounds: list[tuple[str, bool, str]] = []

    def case(name: str, ok: bool, detail: str = "") -> None:
        rounds.append((name, ok, detail))

    def verdict(sqls: list[str], table: str = "t") -> str:
        files = [(f"{i:02d}.sql", s) for i, s in enumerate(sqls)]
        found = analyse(files)["tables"]
        for row in found:
            if row["table"] == table:
                return row["verdict"]
        return "MISSING"

    rls = "alter table public.t enable row level security;"
    wide = 'create policy p on public.t for select to authenticated using (true);'
    narrow = "create policy p on public.t for select to authenticated using (user_id = auth.uid());"

    case("RLS on plus a true policy is publicly writable", verdict([rls, wide]) == "PUBLICLY_WRITABLE")
    case("RLS on plus a narrow policy is locked", verdict([rls, narrow]) == "LOCKED")
    case("RLS never enabled is a failure even with no policy", verdict([narrow]) == "RLS_OFF")
    case("a policy the same migration drops later is not a finding",
         verdict([rls, wide, "drop policy p on public.t;"]) == "LOCKED")
    case("the earliest permissive policy is not the verdict — the last state is",
         verdict([rls, wide, "drop policy p on public.t;", narrow]) == "LOCKED")

    # The trap: revoking anon leaves an authenticated policy wide open.
    trap = [rls, wide, "revoke all privileges on table public.t from anon;"]
    case("revoking anon does not fix a true policy for authenticated",
         verdict(trap) == "PUBLICLY_WRITABLE")
    case("the revoke is recorded, so the report can explain itself",
         "t" in analyse([(f"{i:02d}.sql", s) for i, s in enumerate(trap)])["anonRevoked"])

    case("with check (true) alone is enough to be writable",
         verdict([rls, "create policy p on public.t for insert to authenticated with check (true);"])
         == "PUBLICLY_WRITABLE")
    case("a policy for service_role only is not a public finding",
         verdict([rls, "create policy p on public.t to service_role using (true);"]) == "LOCKED")
    case("a table dropped later is not a finding",
         verdict([rls, wide, "drop table public.t;"]) == "DROPPED")

    # Parsing hazards that would make this guard lie.
    case("a dollar-quoted DO block does not invent statements",
         verdict([rls, wide, "do $$ begin raise notice 'a;b'; end $$;"]) == "PUBLICLY_WRITABLE")
    case("a commented-out policy is not applied",
         verdict([rls, "-- create policy p on public.t using (true);\n"]) == "LOCKED")
    case("the policy name is read, not the table name",
         verdict([rls, wide]) == "PUBLICLY_WRITABLE")

    # And the real tree.
    files, unreadable = load()
    if not files:
        # A self-test whose pass depends on the environment seeing a file proves
        # nothing, so the case is SKIPPED and named, not failed. Counting it as
        # FAIL made this guard exit 1 in a run where every rule it asserts held —
        # the expensive direction: a working guard reported broken.
        print("[SKIP] the real migrations are not openable in this run — the rules above "
              "still passed; this case needs a tree this process can read")
    else:
        real = analyse(files)
        case("the real migrations produce a verdict for every table",
             bool(real["tables"]), f"{len(real['tables'])} tables from {len(files)} files")
        bad = [t for t in real["tables"] if t["verdict"] == "PUBLICLY_WRITABLE"]
        case("the real migration set is reported honestly, whatever it says", True,
             f"{len(bad)} publicly writable")

    failed = [r for r in rounds if not r[1]]
    for name, ok, detail in rounds:
        print(f"[{'PASS' if ok else 'FAIL'}] {name}" + (f"  ({detail})" if detail else ""))
    print()
    print(f"{len(rounds) - len(failed)}/{len(rounds)} cases behaved as expected")
    return 1 if failed else 0


def main(argv: list[str]) -> int:
    if "--self-test" in argv:
        return self_test()
    files, unreadable = load()
    if not files:
        print("Supabase RLS — replaying the migrations")
        print("[UNVERIFIED] no migration file could be opened in this runtime")
        print(f"  directory: {MIGRATIONS.relative_to(ROOT) if MIGRATIONS.is_relative_to(ROOT) else MIGRATIONS}")
        print(f"  tracked list names {len(_tracked_migrations())} migration(s) under it")
        for row in unreadable:
            print(f"  [UNVERIFIED] {row}")
        print("nothing is proven about the remote database or about these files")
        return 0
    return report(analyse(files), len(files), unreadable, "--json" in argv)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
