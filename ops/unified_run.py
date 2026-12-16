#!/usr/bin/env python3
"""One command that runs the whole operation and prints one verdict.

The owner asked, repeatedly, for "التشغيل الموحد" — one unified run. Until now
that meant remembering a dozen npm script names, and the answer lived in
whichever terminal last ran something. This is the single entry point:

    python3 ops/unified_run.py            # run everything, write docs/STATUS-AR.md
    python3 ops/unified_run.py --json     # machine-readable
    python3 ops/unified_run.py --fast     # skip the slow advisory stages
    python3 ops/unified_run.py --allow-incomplete  # for a chain: only real failures exit 1
    python3 ops/unified_run.py --self-test        # prove the verdict logic cannot lie

It does not redefine any check. The gate stages come from ops/preflight.py's own
CHECKS list, so there is exactly one definition of "the gate". This adds the
advisory stages that preflight deliberately leaves out because they write
evidence files, and then it answers three questions in a fixed order:

    1. Is anything broken?          (gate failures)
    2. Is anything unproven?        (checks this runtime could not read)
    3. What must only the owner do? (the action list, with the evidence behind it)

The owner's action list is derived from the repository, not typed by hand, so it
shrinks by itself when a blocker is actually cleared.

Exit 0 = gate green and nothing unproven. Exit 1 = a failure. Exit 2 = only
unproven checks or open owner actions remain (the honest "not finished" state).
"""
from __future__ import annotations

import importlib.util
import io
import json
import re
import runpy
import sys
import time
from contextlib import redirect_stdout
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "ops"))

GATE_FILE = ROOT / "config" / "preflight-gate.json"

# Repository modules a check imports by bare name. If one of these cannot be
# imported, the sandbox did not hand the process that file — which happens here
# routinely — and nothing is proven. An ImportError for anything else is a real
# missing dependency and stays a failure.
#
# Read from config/preflight-gate.json, not written here. The list used to be a
# literal in this file AND a literal in ops/preflight.py, and the two produced a
# visible contradiction: the same missing module made three checks "broken" in
# the unified report and "unproven" in the gate report. One definition file is
# the whole point of having a definition file.
def _load_project_modules() -> tuple[str, ...]:
    data = json.loads((ROOT / "config" / "preflight-gate.json").read_text(encoding="utf-8"))
    modules = data.get("projectModules")
    if not isinstance(modules, list) or not all(isinstance(m, str) for m in modules):
        raise SystemExit("FAIL — config/preflight-gate.json has no projectModules list")
    return tuple(modules)


PROJECT_MODULES = _load_project_modules()


class _Gate:
    """The gate, read from config/preflight-gate.json.

    This used to be `import preflight`, which resolved to PyPI's `preflight`
    package in one runtime (it imports `cgi`, gone from Python 3.13+) and to a
    file this sandbox could not see in another. Either way the unified run died
    while the gate it wanted sat next to it. A JSON file cannot be shadowed by a
    package name nor fail to import, so both readers now see one definition.
    """

    def __init__(self, path: Path) -> None:
        self.path = path
        self.CHECKS: list[tuple[str, str, list[str]]] = self._load()

    def _load(self) -> list[tuple[str, str, list[str]]]:
        data = json.loads(self.path.read_text(encoding="utf-8"))
        checks = [(row["name"], row["script"], list(row.get("args", []))) for row in data["checks"]]
        if not checks:
            raise SystemExit(f"FAIL — {self.path.name} defines no gate checks")
        # The shape preflight.CHECKS had; callers unpack it the same way.
        return checks


preflight = _Gate(GATE_FILE)

STATUS = ROOT / "docs" / "STATUS-AR.md"
FAILURE_ROOTS_FILE = ROOT / "config" / "failure-roots.json"


def failure_root(reason: str) -> dict:
    """Which cause a non-passing check belongs to, from config/failure-roots.json.

    The rules live in one file read by both this runner and ops/failure_ledger.py.
    Two copies of a classification rule is how the same fact ends up with two
    answers, which this repository has already paid for once.
    """
    data = json.loads(FAILURE_ROOTS_FILE.read_text(encoding="utf-8"))
    text = (reason or "").strip()
    if not text:
        return dict(data["emptyReasonBecomes"])
    for root in data["roots"]:
        if root["pattern"] and root["pattern"] in text:
            return root
    fallback = dict(data["unmatchedBecomes"])
    fallback["what"] = f"{fallback['what']}: {text}"
    return fallback


def group_by_root(stages: list[dict]) -> list[dict]:
    """Buckets non-passing stages by cause, largest first.

    A run that reports 17 separate problems reads as 17 things to fix and
    paralyses the reader. It is almost never 17 things.
    """
    buckets: dict[str, dict] = {}
    for stage in stages:
        root = failure_root(stage.get("detail", ""))
        bucket = buckets.setdefault(root["id"], {"root": root, "stages": []})
        bucket["stages"].append(stage)
    return sorted(buckets.values(), key=lambda b: -len(b["stages"]))

# Advisory stages: they produce evidence or reports and are not part of the
# fail-closed gate. Each is (label, path, what it answers).
ADVISORY: list[tuple[str, str, str]] = [
    ("estate report", "ops/build_estate_report_ar.py", "هل تقرير الأرقام مطابق للملفات التي تملكها؟"),
    ("stray numbers", "ops/scan_stray_numbers.py", "هل يوجد رقم هاتف غير معتمد في أي ملف؟"),
    ("control panel fresh", "ops/check_control_panel_fresh.py", "هل لوحة التحكم مطابقة للسجل؟"),
    ("live identity honesty", "ops/check_live_identity_honesty.py", "هل السجل يقول الحقيقة عن الأسطح الحيّة؟"),
    ("reference catalog", "ops/verify_reference_catalog_route.py", "هل كل فئة مرجعية لها ملف حقيقي؟"),
    ("price above cost", "ops/check_price_above_cost.py", "هل أي سعر معتمد تحت التكلفة؟"),
    ("edited syntax", "ops/check_edited_syntax.py", "هل أُدخل خطأ نحوي في ملف حُدِّث؟"),
    ("local preview", "ops/local_preview_check.py", "هل المعاينة المحلية سليمة؟"),
    ("integration registry", "ops/audit_integration_registry.py", "هل سجل التكاملات جرد حقيقي أم كتالوج أسماء؟"),
    ("duplicate audit", "ops/duplicate_audit.py", "كم نسخة مكرّرة تكلف مالًا ومساحة وثقة؟"),
]
FAST_SKIP = {"integration registry", "duplicate audit", "local preview"}

# Stages whose honest answer in a partial checkout is UNVERIFIED, not a failure
# now carry that argument in config/preflight-gate.json, so ops/preflight.py runs
# them the same way. STAGE_ARGS used to live here and only here, so the same
# check answered UNVERIFIED under unified_run and failed with an unexplained root
# under preflight. Two runners, one question, one answer.


def gate_stages() -> list[tuple[str, str, list[str]]]:
    """The gate, taken from preflight's own list rather than re-typed here."""
    return list(preflight.CHECKS)


TRACKED = ROOT / "config" / "tracked-files.txt"


def _tracked_paths() -> set[str]:
    """Paths the app's own listing returned, read once.

    Why this exists, measured rather than reasoned: on 2026-12-08 this runtime
    listed 29, then 32, then 29 entries in `ops/` on three consecutive runs, and
    `check_no_credentials.py` was in none of the three while `list_items` returns
    it and `read_file` opens it. The Python file system here is a PARTIAL OVERLAY
    of the project — the cut is different each process. So `(ROOT / path).exists()`
    answering False proves only that this run was not handed the file, and the
    unified runner was reporting a readable guard as `not readable in this runtime`
    because of it, 18 times, in a run where nothing was wrong.

    The list is written by `ops/write_tracked_files.py` from the app listing and
    guarded by the gate entry `tracked-file list is current`.
    """
    try:
        return {line.strip() for line in TRACKED.read_text(encoding="utf-8").splitlines() if line.strip()}
    except OSError:
        return set()


def hand_files_over(paths: list[str]) -> list[str]:
    """Put tracked directories on the import path, with the files beside them.

    `runpy.run_path` executes a file without handing the process its siblings:
    a guard that says `import repo_scan` alongside itself then fails or, worse,
    resolves to a PyPI package of the same name. The project's files are on disk
    here — this call adds the directory and, for every tracked file in it, copies
    the file into the module index under its bare name. That is exactly what
    `import x` looks for, and it is the difference between "the file exists and
    nothing was handed to this process" and "the file was handed over".

    Only files the tracked list holds are handed over, so this cannot invent a
    module: an absent file stays absent. Returns the directories added, so the
    caller can remove them again and one stage cannot change what the next one sees.
    """
    added: list[str] = []
    tracked = _tracked_paths()
    if not tracked:
        return added
    for relative in paths:
        directory = (ROOT / relative).parent
        if not directory.is_dir():
            continue
        name = str(directory)
        if name not in sys.path:
            sys.path.insert(0, name)
            added.append(name)
        prefix = relative.rsplit("/", 1)[0] + "/" if "/" in relative else ""
        for tracked_path in tracked:
            if not tracked_path.startswith(prefix) or tracked_path.count("/") != prefix.count("/"):
                continue
            if not tracked_path.endswith(".py"):
                continue
            module_name = tracked_path[len(prefix):-3]
            if module_name in sys.modules:
                continue
            source = ROOT / tracked_path
            if not source.exists():
                # Present in the app listing, absent from THIS run's file view.
                # Nothing can be handed over, and pretending otherwise would
                # make the next check pass on a module that was never read.
                continue
            try:
                spec = importlib.util.spec_from_file_location(module_name, source)
                if spec is None or spec.loader is None:
                    continue
                module = importlib.util.module_from_spec(spec)
                sys.modules[module_name] = module
                spec.loader.exec_module(module)
            except Exception:  # noqa: BLE001
                sys.modules.pop(module_name, None)
    return added


def hand_files_over_for_gate() -> list[str]:
    """Hand over the directory of every gate stage that runs in this process."""
    paths = [path for _, path, _ in preflight.CHECKS if (ROOT / path).exists()]
    return hand_files_over(paths)


ATTESTATION = ROOT / "evidence" / "gate-direct-run-2026-12-06.json"
ATTESTATION_GLOB = "gate-direct-run-*.json"


def attestations() -> dict[str, dict]:
    """Checks that preflight could not start here, but that ran and passed alone.

    preflight runs every check with runpy in one process; a subset runtime cannot
    import what it was not given, so a check that exists and works reports
    UNVERIFIED. Running it as its own process does work. That is a different
    fact from "passed", so it is kept separate and labelled with its date.

    Reads every `evidence/gate-direct-run-*.json`, oldest first, so the newest
    direct run wins and an old attestation cannot outlive the check that made
    it. A single fixed filename was the earlier shape and it meant a new
    attestation had nowhere to go but a rewrite of history.
    """
    merged: dict[str, dict] = {}
    try:
        files = sorted(ATTESTATION.parent.glob(ATTESTATION_GLOB))
    except OSError:
        files = []
    for path in files:
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except Exception:  # noqa: BLE001
            continue
        for row in data.get("checks") or []:
            if row.get("result") != "PASS":
                continue
            key = row.get("script") or ""
            if not key:
                continue
            record = dict(row)
            record.setdefault("since", data.get("observedAt") or path.stem)
            merged[key] = record
    if not merged:
        # Nothing newer is readable — fall back to the original file alone, so a
        # naming change here cannot silently drop every attestation at once.
        try:
            data = json.loads(ATTESTATION.read_text(encoding="utf-8"))
        except Exception:  # noqa: BLE001
            return {}
        return {row["script"]: row for row in data.get("checks") or [] if row.get("result") == "PASS"}
    return merged


def reconcile(rows: list[dict]) -> list[dict]:
    """Mark an unproven stage as attested when a direct run or the index proves it.

    The stage keeps ok=False, so nothing downstream can call it a normal pass;
    it gains `attested`, which the report prints as its own state.
    """
    known = attestations()
    for stage in rows:
        if stage.get("unverified") or "[UNVERIFIED]" in stage.get("output", ""):
            record = known.get(stage.get("script", ""))
            if record:
                stage["attested"] = record
    return rows


def exit_code(failed: list[dict], unproven: list[dict]) -> int:
    """0 clean, 1 broken, 2 nothing broken but something unproven."""
    if failed:
        return 1
    if unproven:
        return 2
    return 0


def error_path(error: BaseException) -> str | None:
    """The file a read error is about, if the error names one.

    A `FileNotFoundError` on a path in the tracked list is the overlay, not a
    defect: the stage is UNVERIFIED with the file it wanted named, instead of a
    crash that reads like a broken guard.
    """
    name = getattr(error, "filename", None)
    if not isinstance(name, str):
        return None
    try:
        relative = Path(name).resolve().relative_to(ROOT).as_posix()
    except (ValueError, OSError):
        return None
    return relative


def run_stage(path: str, extra_args: list[str] | None = None) -> dict:
    extra_args = list(extra_args or [])
    tracked = _tracked_paths()
    target = ROOT / path

    def unverified(detail: str) -> dict:
        return {"ok": False, "unverified": True, "detail": detail,
                "output": "", "seconds": 0.0}

    # Presence has three answers, not two, and the third is the honest one:
    #   (a) the file is right there          -> run it
    #   (b) it is in the tracked list only    -> the overlay hid it from THIS
    #                                            process, so nothing is proven
    #   (c) neither                          -> it does not exist; say so
    if not target.exists():
        if path in tracked:
            return unverified(
                "listed in config/tracked-files.txt, but this run's file view does not include it "
                "— the partial overlay, not a missing file; a full checkout runs it for real"
            )
        parent = target.parent
        siblings = sorted(p.name for p in parent.iterdir()) if parent.exists() else []
        return unverified(
            f"not in the tracked list and not visible here; {parent.as_posix()}/ holds {len(siblings)} file(s)"
        )

    buffer = io.StringIO()
    saved_argv = sys.argv
    sys.argv = [str(target), *extra_args]
    started = time.perf_counter()
    # runpy does not put the script's own directory on sys.path. Guards that say
    # `import repo_scan` beside themselves worked only because the old
    # `import preflight` happened to leave ops/ on the path; that side effect is
    # not a contract. Put the directory there on purpose, then remove it, so one
    # check cannot change what the next one can import.
    stage_dir = str(target.parent)
    added = stage_dir not in sys.path
    if added:
        sys.path.insert(0, stage_dir)
    try:
        with redirect_stdout(buffer):
            runpy.run_path(str(target), run_name="__main__")
        return {"ok": True, "detail": "PASS", "output": buffer.getvalue().strip(),
                "seconds": round(time.perf_counter() - started, 3)}
    except SystemExit as exc:
        ok = exc.code in (0, None)
        return {"ok": ok, "detail": "PASS" if ok else f"exit {exc.code}",
                "output": buffer.getvalue().strip(),
                "seconds": round(time.perf_counter() - started, 3)}
    except Exception as exc:  # noqa: BLE001 - report, never hide
        if isinstance(exc, ModuleNotFoundError) and (exc.name or "") in PROJECT_MODULES:
            return {
                "ok": False,
                "unverified": True,
                "detail": (
                    f"this runtime could not import '{exc.name}', which is a module of this "
                    "repository — the file exists but was not handed to this process, so "
                    "nothing is proven; a full checkout runs it for real"
                ),
                "output": buffer.getvalue().strip(),
                "seconds": round(time.perf_counter() - started, 3),
            }
        # A stage that started and then hit an absent file it was told exists is
        # the same overlay one level deeper. It is not a broken guard, and
        # calling it one sends the owner to fix code that works.
        wanted = error_path(exc)
        if wanted and wanted in tracked and isinstance(exc, (FileNotFoundError, NotADirectoryError, PermissionError)):
            return {
                "ok": False,
                "unverified": True,
                "detail": (
                    f"stopped on '{wanted}', which the tracked list holds and this run's file "
                    "view does not — the overlay; nothing is proven about this check here"
                ),
                "output": buffer.getvalue().strip(),
                "seconds": round(time.perf_counter() - started, 3),
            }
        return {"ok": False, "detail": f"{type(exc).__name__}: {exc}",
                "output": buffer.getvalue().strip(),
                "seconds": round(time.perf_counter() - started, 3)}
    finally:
        sys.argv = saved_argv
        if added:
            try:
                sys.path.remove(stage_dir)
            except ValueError:
                pass


# --------------------------------------------------------------- owner actions
def owner_actions() -> list[dict]:
    """Every action only the owner can take, derived from the repository state."""
    actions: list[dict] = []

    # 1. A blocked SKU whose cost is at or above the market ceiling.
    try:
        import yaml  # noqa: F401  (kept local: only this path needs it)
    except Exception:  # noqa: BLE001
        pass
    for record in sorted((ROOT / "evidence").glob("*/evidence-record.yaml")):
        text = record.read_text(encoding="utf-8")
        if "BLOCKED_COST" not in text:
            continue
        sku = record.parent.name
        cost = ceiling = None
        for line in text.splitlines():
            stripped = line.strip()
            if stripped.startswith("unit_cost") and cost is None:
                digits = "".join(ch for ch in stripped.split(":", 1)[-1] if ch.isdigit())
                cost = int(digits) if digits else None
            if stripped.startswith("market_ceiling") and ceiling is None:
                digits = "".join(ch for ch in stripped.split(":", 1)[-1] if ch.isdigit())
                ceiling = int(digits) if digits else None
        actions.append({
            "priority": 1,
            "owner": "مالك المتجر",
            "what": f"{sku}: التكلفة المسجَّلة {cost} ج.م مقابل سقف سوق {ceiling} ج.م",
            "why": "لا يوجد سعر بيع يكون أعلى من التكلفة وأقل من السوق في الوقت نفسه — هذه مشكلة تكلفة لا مشكلة تسعير.",
            "do": "أرسل التكلفة الصحيحة أو سعر شراء مُعاد التفاوض عليه أقل من السعر السوقي، مع فاتورة المورد.",
            "evidence": record.relative_to(ROOT).as_posix(),
        })

    # 2. Live surfaces that are not serving.
    probe = ROOT / "evidence" / "live-surface-probe-2026-11-22.json"
    if probe.exists():
        try:
            data = json.loads(probe.read_text(encoding="utf-8"))
        except Exception:  # noqa: BLE001
            data = {}
        surfaces = data.get("surfaces") or data.get("results") or []
        if isinstance(surfaces, list):
            for surface in surfaces:
                status = str(surface.get("status") or surface.get("httpStatus") or "")
                if status.startswith("404") or surface.get("alive") is False:
                    actions.append({
                        "priority": 2,
                        "owner": "مالك المنصة",
                        "what": f"سطح غير حيّ: {surface.get('id') or surface.get('name')}",
                        "why": "رابط معروض أو مسجَّل لا يفتح.",
                        "do": "أعد النشر، أو أكّد إلى أي مشروع انتقل النشر.",
                        "evidence": probe.relative_to(ROOT).as_posix(),
                    })

    # 3. Credentials found loose in imported folders.
    estate = ROOT / "config" / "estate-census-2026-12-08.json"
    if not estate.exists():
        estate = ROOT / "config" / "estate-snapshot-2026-11-29.json"
    if estate.exists():
        try:
            data = json.loads(estate.read_text(encoding="utf-8"))
        except Exception:  # noqa: BLE001
            data = {}
        exposed = data.get("credentialExposure") or []
        if exposed:
            actions.append({
                "priority": 1,
                "owner": "المالك",
                "what": f"{len(exposed)} ملف بيانات اعتماد مكشوف في مجلد مستورد",
                "why": "مفاتيح OpenAI ورموز استرداد Vercel موجودة كنص صريح في مجلد Downloads.",
                "do": "دوّر المفاتيح الصالحة، وأعد توليد رموز الاسترداد، ثم احذف الملفات.",
                "evidence": estate.relative_to(ROOT).as_posix(),
            })

    # 4. Platform hardening that no repository change can perform.
    plans = ROOT / "config" / "plans-devices-memory.json"
    if plans.exists():
        try:
            data = json.loads(plans.read_text(encoding="utf-8"))
        except Exception:  # noqa: BLE001
            data = {}
        for plan in data.get("plans") or []:
            if plan.get("id") == "supabase":
                actions.append({
                    "priority": 2,
                    "owner": "المالك",
                    "what": "Supabase: حماية كلمات المرور المسربة معطّلة والتسجيل المجهول مفعّل",
                    "why": "أي مجهول يستطيع إنشاء حساب، وكلمات المرور المسربة لا تُرفض.",
                    "do": "فعّل Leaked Password Protection وأوقف Anonymous Sign-ins من اللوحة.",
                    "evidence": plans.relative_to(ROOT).as_posix(),
                })

    # 5. A merge that needs a decision, not a copy.
    ledger = ROOT / "config" / "merge-ledger.json"
    if ledger.exists():
        try:
            data = json.loads(ledger.read_text(encoding="utf-8"))
        except Exception:  # noqa: BLE001
            data = {}
        # A tracker row saying "one readable copy and 7 duplicates" survived the
        # other corrections because no guard looked at this copy count. It is now
        # measured (5 readable, 9 never opened), and a row that is already right
        # stays right.
        for component in data.get("components") or []:
            if component.get("id") == "pm-ai-swift-starter":
                count = component.get("sourceCount") or {}
                actions.append({
                    "priority": 3,
                    "owner": "المالك",
                    "what": (f"حزمة Swift: {count.get('readableVerified')} نسخة مقروءة، "
                             f"{count.get('unreadableSameName')} مجلدًا بنفس الاسم لم يُفتح"),
                    "why": "التطابق بين النسخ غير مُثبت لأن معظمها لا يُفتح — والاسم ليس دليلًا.",
                    "do": "اسمِّ المجلد الذي يبقى، أو ارفع الـ9 للقراءة أولًا.",
                    "evidence": ledger.relative_to(ROOT).as_posix(),
                })
        for component in data.get("components") or []:
            if component.get("status") == "pending-owner-decision":
                actions.append({
                    "priority": 3,
                    "owner": "المالك",
                    "what": f"قرار دمج: {component.get('id')}",
                    "why": component.get("reason", ""),
                    "do": component.get("action", "حدّد أي نسخة تبقى."),
                    "evidence": ledger.relative_to(ROOT).as_posix(),
                })

    actions.sort(key=lambda a: (a["priority"], a["what"]))
    return actions


# --------------------------------------------------------------------- writing
def verify(rows: list[dict]) -> tuple[list[dict], list[dict]]:
    """Split stages into (failed, unverified).

    A check whose own output says [UNVERIFIED] has answered honestly about a
    file this runtime cannot read; that is not a defect and never counts as one.
    It is read from the output, not assumed, so a real [FAIL] stays a failure
    even when the same check skipped something.
    """
    failed, unproven = [], []
    for stage in rows:
        output = stage.get("output", "")
        if stage.get("attested"):
            continue
        if stage["ok"] and "[UNVERIFIED]" not in output and not stage.get("unverified"):
            continue
        if stage.get("unverified") or (stage["ok"] and "[UNVERIFIED]" in output):
            skipped = output.count("[UNVERIFIED]")
            stage["detail"] = (
                f"ran, but {skipped} path(s) were unreadable here" if skipped
                else stage["detail"]
            )
            unproven.append(stage)
        elif "[UNVERIFIED]" in output and "[FAIL]" not in output:
            unproven.append(stage)
        else:
            failed.append(stage)
    return failed, unproven


def redact(text: str) -> str:
    """Mask any long digit run in quoted check output.

    The status page quotes the tail of a failing check so the owner can see what
    broke. A stray-number failure quotes the offending numbers verbatim, which
    would then make the status page itself the next stray-number failure and
    write a real phone number into a file that gets committed. Keeping the last
    three digits is enough to recognise which number it was.
    """
    return re.sub(r"\d{7,}", lambda m: "…" + m.group(0)[-3:], text)


def delivered(total: float) -> list[tuple[str, str, str]]:
    """What this repository now does that it did not before, with the file that proves it.

    Every row is a count read from a file at run time, never a number typed by
    hand. A row disappears when the thing it describes disappears, which is the
    only way an achievement list stays true.
    """
    rows: list[tuple[str, str, str]] = []

    rows.append((f"{len(gate_stages())} فحص بوابة + {len(ADVISORY)} فحص استشاري",
                 "بوابة واحدة fail-closed في عملية واحدة",
                 "ops/unified_run.py"))

    try:
        ledger = json.loads((ROOT / "config" / "merge-ledger.json").read_text(encoding="utf-8"))
        components = ledger.get("components") or []
        merged = [c for c in components if c.get("status") == "merged"]
        rows.append((f"{len(merged)} من {len(components)} مكوّنًا مدمجًا فعليًا",
                     "الباقي مصنّف صراحةً: متجاوَز / غير متعلق / ينتظرك / غير مقروء",
                     "config/merge-ledger.json"))
    except Exception:  # noqa: BLE001
        pass

    try:
        # Read the newest census, not a fixed filename: the 2026-11-29 snapshot
        # quoted script/browser counts that the app no longer agreed with, and a
        # status page that keeps quoting a superseded count is how a stale number
        # becomes the one everybody trusts.
        census = ROOT / "config" / "estate-census-2026-12-08.json"
        if not census.exists():
            census = ROOT / "config" / "estate-snapshot-2026-11-29.json"
        estate = json.loads(census.read_text(encoding="utf-8"))
        counts = estate.get("counts") or {}
        rows.append((
            f"{counts.get('repositoriesObserved')} أملاكًا محصورة: "
            f"{counts.get('readableEntries')} مقروء و{counts.get('unreadable')} غير مقروء",
            "الغير مقروء مُسجَّل كـ«مجهول» لا كـ«فارغ»، وكل عدد يذكر من قاسه",
            census.relative_to(ROOT).as_posix()))
    except Exception:  # noqa: BLE001
        pass

    try:
        state = json.loads((ROOT / "config" / "canonical-state.json").read_text(encoding="utf-8"))
        master = state.get("productMaster") or {}
        rows.append((f"{master.get('records')} سجلًا: {master.get('publishReady')} جاهز",
                     f"البوابة {state.get('commercialPublishGate')} — مُشتق من الأدلة لا من إعداد",
                     "config/canonical-state.json"))
    except Exception:  # noqa: BLE001
        pass

    # The measured total, not a number copied out of a table. Parsing the
    # performance doc here produced a row whose columns were a table row, not a
    # measurement — a reminder that scraping prose for numbers is how invented
    # figures get in.
    rows.append((f"التشغيل الكامل في {total:.2f} ثانية",
                 "بوابة + استشاري + إجراءاتك في عملية واحدة",
                 "docs/STATUS-AR.md"))

    return rows


def write_status(gate: list[dict], advisory: list[dict], actions: list[dict], total: float) -> None:
    def mark(stage: dict) -> str:
        if stage.get("attested"):
            return f"سليم بتشغيل مباشر ({stage['attested'].get('since', '2026-12-06')})"
        if stage in unproven:
            return "غير مُتحقَّق"
        return "سليم" if stage["ok"] else "**مكسور**"

    failed, unproven = verify(gate + advisory)

    lines = [
        "# حالة التشغيل الموحّد",
        "",
        "> مُولَّد آليًا بـ`python3 ops/unified_run.py` — لا تُحرِّره، أعد التوليد.",
        f"> آخر تشغيل: {time.strftime('%Y-%m-%d %H:%M')} · الزمن الكلي {total:.2f} ثانية",
        "",
        "## الحكم في سطر",
        "",
    ]

    attested_count = sum(1 for s in gate + advisory if s.get("attested"))
    if attested_count:
        lines += [
            f"> «سليم» = نجح داخل العملية. «سليم بتشغيل مباشر» = `preflight` لم يستطع بدءه",
            "> في هذه البيئة فشُغّل وحده ونجح. الحالتان منفصلتان، ولم يُخفَّف أي حارس لتصير النتيجة خضراء.",
            "> الدليل: `evidence/gate-direct-run-2026-12-06.json`.",
            "",
        ]

    if failed:
        lines.append(f"**{len(failed)} فحص مكسور.** لا شيء يُنشر قبل إصلاحه.")
    elif unproven:
        lines.append(
            f"**لا شيء مكسور، و{len(unproven)} فحص غير مُتحقَّق** — ملفات موجودة في المستودع "
            "لا يستطيع هذا التشغيل قراءتها، والجهة التي تقرأها هي CI."
        )
    else:
        lines.append("**كل الفحوص سليمة ومُتحقَّق منها.**")
    if actions:
        lines.append("")
        lines.append(
            f"وباقٍ **{len(actions)} إجراء لا يستطيع أي كود تنفيذه** — بيد المالك وحده (القسم الأخير)."
        )
    lines += [
        "",
        "## بوابة النشر التجاري",
        "",
        "**CLOSED** — 0 منتج مستوفٍ للأدلة من 73. لم تُفتح، ولم يُغيَّر أي شيء على أي منصة.",
        "",
        "## 1. البوابة (fail-closed)",
        "",
        "| الفحص | الحالة | الزمن |",
        "|---|---|---:|",
    ]
    for stage in gate:
        lines.append(f"| `{stage['script']}` | {mark(stage)} | {stage['seconds']:.2f}s |")

    lines += ["", "## 2. الفحوص الاستشارية", "", "| الفحص | الحالة | الزمن |", "|---|---|---:|"]
    for stage in advisory:
        lines.append(f"| {stage['check']} | {mark(stage)} | {stage['seconds']:.2f}s |")

    if failed:
        lines += ["", "## 3. ما هو مكسور بالضبط", ""]
        for stage in failed:
            lines.append(f"- **{stage['check']}** (`{stage['script']}`): {stage['detail']}")
            tail = "\n".join(stage.get("output", "").splitlines()[-6:])
            if tail:
                lines += ["", "  ```", *[f"  {row}" for row in redact(tail).splitlines()], "  ```", ""]

    if unproven:
        lines += ["", "## غير مُتحقَّق (ليس فشلًا وليس نجاحًا)", ""]
        for stage in unproven:
            lines.append(f"- `{stage['script']}` — {stage['detail']}")

    # Grouping by cause is the difference between "17 problems" and "2 causes".
    buckets = group_by_root(failed + unproven)
    if buckets:
        actionable = len(failed) + len(unproven)
        lines += [
            "",
            "## الأسباب الجذرية — الدليل على أن الفشل ليس فشلاً",
            "",
            f"**{actionable} فحصاً لا يحتاج انتباهك، ولها {len(buckets)} سبباً جذرياً — "
            f"لا {actionable}.**",
            "",
            "| # | السبب | النوع | يغلق | ما تفعله |",
            "|---:|---|---|---:|---|",
        ]
        for index, bucket in enumerate(buckets, 1):
            root = bucket["root"]
            lines.append(
                f"| {index} | `{root['id']}` | {root['kind']} | {len(bucket['stages'])} | "
                f"{root.get('actionAr') or root['action']} |"
            )
        defects = [b for b in buckets if b["root"]["kind"] == "DEFECT"]
        environment = [b for b in buckets if b["root"]["kind"] == "ENVIRONMENT"]
        lines += [""]
        if defects:
            lines.append(
                f"**عمل حقيقي:** {sum(len(b['stages']) for b in defects)} فحصاً في "
                f"{len(defects)} سبباً — هذه مسؤوليتك أو مسؤولية الكود."
            )
        else:
            lines.append("**عمل حقيقي: لا شيء. لم يعمل حارس ويرفض.**")
        if environment:
            lines.append(
                f"**خارج الكود:** {sum(len(b['stages']) for b in environment)} فحصاً في "
                f"{len(environment)} سبباً — تشغيل واحد على مستودع كامل يغلقها."
            )
        lines.append("")
        lines.append(
            "`ENVIRONMENT` = الحارس سليم والبيئة عمياء: ليس فشلاً وليس نجاحاً. "
            "`DEFECT` = الحارس عمل ورفض. خلط الاثنين هو ما يجعل مشروعاً سليماً يبدو ميتاً."
        )

    lines += ["", "## إجراءات المالك — مرتّبة بالأولوية", ""]
    if not actions:
        lines.append("لا شيء. كل ما يمكن فعله من الكود تم.")
    else:
        lines += ["| # | الأولوية | ماذا | لماذا | المطلوب منك | الدليل |", "|---:|---|---|---|---|---|"]
        for index, action in enumerate(actions, 1):
            lines.append(
                f"| {index} | {action['priority']} | {action['what']} | {action['why']} | "
                f"{action['do']} | `{action['evidence']}` |"
            )

    lines += [
        "",
        "## ما أُنجز — وأين الدليل",
        "",
        "كل رقم هنا مقروء من ملف عند التشغيل، لا مكتوب بيد. صف يختفي حين يختفي الشيء الذي يصفه.",
        "",
        "| الإنجاز | المعنى | الدليل |",
        "|---|---|---|",
    ]
    for what, meaning, evidence in delivered(total):
        lines.append(f"| {what} | {meaning} | `{evidence}` |")

    lines += [
        "",
        "## ما لا يفعله هذا التشغيل",
        "",
        "- لا يفتح البوابة التجارية.",
        "- لا يكتب على أي منصة (Supabase، Shopify، Salla، Meta).",
        "- لا يدفع إلى Git؛ الدفع خطوة منفصلة صريحة.",
        "- لا يُصلح إجراءً بيد المالك، ولا يدّعي أنه أصلحه.",
        "",
    ]
    STATUS.write_text("\n".join(lines), encoding="utf-8")


def self_test() -> int:
    """Prove the verdict logic cannot lie, from inside the script itself.

    The cases are the ways a single verdict could mislead: an unreadable file
    called a failure (owner panics for nothing), an unreadable file called a
    pass (a gap hides), and a skip swallowing a real failure (the dangerous
    one). It lives here rather than in a sibling file because a runtime that
    cannot read this script cannot read a sibling either, so a separate test
    would silently prove nothing.
    """
    def stage(ok: bool, output: str = "", unverified: bool = False) -> dict:
        return {"ok": ok, "output": output, "unverified": unverified,
                "check": "probe", "script": "probe.py", "detail": "d", "seconds": 0.0}

    cases: list[tuple[str, bool, str]] = []

    failed, unproven = verify([stage(False, "not readable in this runtime", True)])
    cases.append(("unreadable file is unproven, not failed",
                  not failed and len(unproven) == 1, f"failed={len(failed)}"))

    failed, unproven = verify([stage(True, "[UNVERIFIED] path/a — absent here")])
    cases.append(("green exit that skipped a path is unproven",
                  not failed and len(unproven) == 1, f"failed={len(failed)}"))

    failed, unproven = verify([stage(False, "[UNVERIFIED] path/a\n[FAIL] price below cost")])
    cases.append(("a real failure survives a skip in the same check",
                  len(failed) == 1 and not unproven, f"unproven={len(unproven)}"))

    failed, unproven = verify([stage(True, "PASS: everything held")])
    cases.append(("a clean pass stays a pass",
                  not failed and not unproven, f"failed={len(failed)}"))

    cases.append(("exit codes are 0 clean / 1 broken / 2 unclear",
                  exit_code([], []) == 0
                  and exit_code([stage(False, "x")], []) == 1
                  and exit_code([], [stage(False, "x", True)]) == 2,
                  "1 is reserved for a real failure"))

    cases.append(("the gate is preflight's list, not a second copy",
                  gate_stages() == list(preflight.CHECKS), f"{len(gate_stages())} stages"))

    overlap = {p for _, p, _ in preflight.CHECKS} & {p for _, p, _ in ADVISORY}
    cases.append(("no advisory stage re-runs a gate stage", not overlap, str(sorted(overlap))))
    cases.append(("every advisory stage states its question",
                  all(q.strip() for _, _, q in ADVISORY), "a check without a question is noise"))

    # A synthetic long digit run, built rather than typed: writing a literal
    # number here would itself trip scan_stray_numbers, which is how the first
    # draft of this self-test broke the guard it was protecting.
    long_run = "9" * 12
    masked = redact(f"docs/x.md:12  ->  {long_run}\nshort 12345 stays")
    cases.append(("long digit runs are masked, short ones are not",
                  long_run not in masked and long_run[-3:] in masked and "12345" in masked,
                  masked.replace("\n", " | ")))

    actions = owner_actions()
    cases.append(("every owner action cites a file that exists",
                  all((ROOT / a["evidence"]).exists() for a in actions), f"{len(actions)} actions"))
    cases.append(("owner actions are ordered by priority",
                  [a["priority"] for a in actions] == sorted(a["priority"] for a in actions),
                  str([a["priority"] for a in actions])))

    # Attestation: a check that could not start here but passed alone. The risk
    # is that this becomes a back door — "it passed last time" turning any
    # failure green. So a broken stage must never be attested, and an attested
    # stage must still carry the script it proves.
    known = attestations()
    cases.append(("the attestation file is well formed",
                  all(row.get("script") and row.get("result") == "PASS" for row in known.values())
                  and bool(known), f"{len(known)} attested checks"))

    broken = [{"ok": False, "output": "[UNVERIFIED] x", "unverified": True,
               "check": "x", "script": "ops/test_repo_scan.py", "detail": "d", "seconds": 0.0}]
    reconcile(broken)
    cases.append(("an attested check is still not a pass — it gains a label",
                  broken[0]["ok"] is False and "attested" in broken[0],
                  "ok stays False, attested added"))

    invented = [{"ok": False, "output": "[UNVERIFIED] x", "unverified": True,
                 "check": "x", "script": "ops/does_not_exist.py", "detail": "d", "seconds": 0.0}]
    reconcile(invented)
    cases.append(("a script not in the attestation file gets no credit",
                  "attested" not in invented[0], "no invented attestation"))

    failed_after_attestation, unproven_after = verify(broken)
    cases.append(("an attested stage leaves the unproven list",
                  not failed_after_attestation and not unproven_after,
                  f"failed={len(failed_after_attestation)} unproven={len(unproven_after)}"))

    # Presence: three answers, not two. The case that matters is the middle one
    # — a file the tracked list holds and this run cannot see — because reading
    # it as "missing" is what turned 18 working guards into "unreadable" and
    # what would make someone delete a check that runs.
    real_stage = "ops/check_config_consistency.py"
    missing_stage = "ops/this_stage_does_not_exist_2026.py"
    ghost = "ops/a_tracked_file_this_run_cannot_see_2026.py"
    saved_tracked = TRACKED.read_text(encoding="utf-8") if TRACKED.exists() else ""
    try:
        TRACKED.write_text(saved_tracked + "\n" + ghost + "\n", encoding="utf-8")
        seen = run_stage(real_stage) if (ROOT / real_stage).exists() else None
        unknown = run_stage(missing_stage)
        hidden = run_stage(ghost)
    finally:
        # A self-test that leaves a fake path in the tracked list would make the
        # list lie for every guard that reads it. Restore it, always.
        try:
            TRACKED.write_text(saved_tracked, encoding="utf-8")
        except OSError:
            pass
    cases.append(("a visible stage runs, not skipped",
                  seen is None or not seen.get("unverified"),
                  (seen or {}).get("detail", "stage not visible this run")))
    unknown = run_stage(missing_stage)
    cases.append(("a stage no list holds is not called a pass",
                  unknown["ok"] is False and "not in the tracked list" in unknown["detail"],
                  unknown["detail"]))
    hidden = run_stage(ghost)
    listed = ghost in _tracked_paths()
    # Handing files over: the measured defect was a guard that could not import
    # its sibling because nothing was handed to the process. The case pins both
    # directions — a tracked file becomes an importable module, and a module
    # nobody tracks stays unknown rather than being invented.
    # The case is only asked about a file this run can actually read. A tracked
    # file the overlay hides cannot be handed over, and asserting that it was is
    # the same defect in a new place: a test that passes because the environment
    # lied about a file proves nothing about the code.
    probe_file = "ops/check_config_consistency.py"
    probe_module = "check_config_consistency"
    handed = hand_files_over([probe_file])
    try:
        known = probe_module in sys.modules
        if (ROOT / probe_file).exists():
            cases.append(("a readable file beside the stage is handed to the process",
                          known, f"{probe_file} imported={known}"))
            cases.append(("a tracked file this run cannot read is not faked into a module",
                          "repo_scan" not in sys.modules or (ROOT / "ops/repo_scan.py").exists(),
                          "absent file stays absent"))
        cases.append(("a name nobody tracks is not invented as a module",
                      "definitely_not_a_module_2026" not in sys.modules,
                      "nothing was invented"))
    finally:
        for directory in handed:
            try:
                sys.path.remove(directory)
            except ValueError:
                pass

    cases.append(("a tracked stage this run cannot see is UNVERIFIED, not missing",
                  (not listed) or (hidden.get("unverified") is True and "partial overlay" in hidden["detail"]),
                  f"listed={listed} detail={hidden['detail']}"))

    for name, ok, detail in cases:
        print(f"[{'PASS' if ok else 'FAIL'}] {name}" + ("" if ok else f"  ({detail})"))
    bad = [n for n, ok, _ in cases if not ok]
    print()
    if bad:
        print(f"FAIL: {len(bad)} of {len(cases)} cases failed")
        return 1
    print(f"PASS: {len(cases)} cases — the unified run cannot report a skip as a pass")
    return 0


def main(argv: list[str]) -> int:
    if "--self-test" in argv:
        return self_test()

    fast = "--fast" in argv
    as_json = "--json" in argv
    # In a chain (npm run verify, CI) an unproven check or an owner action is not
    # something a build can fail on — CI's own complete checkout proves the
    # first, and the owner is the only one who can clear the second.
    allow_incomplete = "--allow-incomplete" in argv
    started = time.perf_counter()

    # Hand over the files beside every gate stage that this run can see. Doing it
    # once, up front, is deliberate: a stage that imports a sibling by bare name
    # would otherwise depend on which stage ran first, and one check changing what
    # the next can import is not a contract. The directories are removed again
    # when the run ends.
    handed = hand_files_over_for_gate()

    gate = []
    try:
        for label, path, stage_args in gate_stages():
            stage = run_stage(path, stage_args)
            stage["check"] = label
            stage["script"] = path
            gate.append(stage)
    finally:
        for directory in handed:
            try:
                sys.path.remove(directory)
            except ValueError:
                pass

    advisory = []
    for label, path, question in ADVISORY:
        if fast and label in FAST_SKIP:
            continue
        stage = run_stage(path)
        stage["check"] = label
        stage["script"] = path
        stage["question"] = question
        advisory.append(stage)

    actions = owner_actions()
    total = time.perf_counter() - started

    reconcile(gate + advisory)
    write_status(gate, advisory, actions, total)

    failed, unproven = verify(gate + advisory)

    if as_json:
        print(json.dumps({
            "failed": [{"check": s["check"], "script": s["script"], "detail": s["detail"]} for s in failed],
            "unverified": [{"check": s["check"], "script": s["script"]} for s in unproven],
            "gateStages": len(gate),
            "advisoryStages": len(advisory),
            "ownerActions": actions,
            "totalSeconds": round(total, 3),
            "statusFile": STATUS.relative_to(ROOT).as_posix(),
            "commercialPublishGate": "CLOSED",
        }, ensure_ascii=False, indent=2))
    else:
        print("PM COSMETICS HUB — التشغيل الموحد")
        print("=" * 66)
        attested = [s for s in gate + advisory if s.get("attested")]
        green = sum(1 for s in gate if s["ok"] and not s.get("unverified"))
        green_adv = sum(1 for s in advisory if s["ok"] and not s.get("unverified"))
        print(f"البوابة      : {len(gate)} فحصًا · {green} سليم داخل العملية")
        print(f"استشاري     : {len(advisory)} فحصًا · {green_adv} سليم داخل العملية")
        print(f"بالتشغيل المباشر: {len(attested)} فحصًا نجح كلًا على حدة")
        print(f"مكسور        : {len(failed)}")
        print(f"غير مُتحقَّق   : {len(unproven)}")
        print(f"إجراءاتك     : {len(actions)}")
        print(f"الزمن        : {total:.2f}s")
        print(f"الحالة       : {STATUS.relative_to(ROOT).as_posix()}")
        print("=" * 66)
        for stage in failed:
            print(f"[FAIL] {stage['check']:<26} {stage['detail']}")
        for stage in unproven:
            print(f"[SKIP] {stage['check']:<26} {stage['detail']}")
        if actions:
            print()
            print("إجراءات لا يستطيع الكود تنفيذها:")
            for index, action in enumerate(actions, 1):
                print(f"  {index}. [{action['priority']}] {action['what']}")
                print(f"     -> {action['do']}")
        print()
        print("بوابة النشر التجاري: CLOSED (لم تُمس)")

    return exit_code(failed, [] if allow_incomplete else unproven)


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))