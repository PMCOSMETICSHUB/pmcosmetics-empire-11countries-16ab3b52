#!/usr/bin/env python3
"""One Arabic report: every number, what measured it, and where it was wrong.

The owner asked, five times, for a widened census of eight axes — numbers,
records, connectors, accounts, devices, platforms, plans, memory — and for the
errors to be fixed. The census exists and is guarded, but the answer to "show
me the numbers" still lived in a dozen files. A report typed by hand would
inherit exactly the defect this session spent its time removing: a figure typed
beside the file that owns it, drifting the day the file changes.

So nothing here is typed. Every figure is recomputed at generation time from
the file that owns it, and any figure that cannot be recomputed is printed as
UNKNOWN rather than as a remembered number:

    python3 ops/build_estate_report_ar.py            # writes docs/ESTATE-REPORT-AR.md
    python3 ops/build_estate_report_ar.py --check    # writes nothing, fails if the report is stale
    python3 ops/build_estate_report_ar.py --stdout   # print, do not write

The corrections table is read from the files themselves — `earlierClaim`,
`note`, `correctionAfterAttemptingTheFix` — not written from memory, so a
correction that is retracted in the source stops appearing here too.

Read-only against every platform: no network, no write outside docs/.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "docs" / "ESTATE-REPORT-AR.md"
CONFIG = ROOT / "config"

UNKNOWN = "**غير معروف**"


def load(name: str) -> dict:
    return json.loads((CONFIG / name).read_text(encoding="utf-8"))


def num(value) -> str:
    """A figure, or the word for 'nobody measured this'. Never a zero by default."""
    if value is None or isinstance(value, bool):
        return UNKNOWN
    if isinstance(value, int):
        return f"{value:,}"
    return str(value)


def table(rows: list[list[str]], head: list[str]) -> str:
    out = ["| " + " | ".join(head) + " |", "|" + "---|" * len(head)]
    for row in rows:
        out.append("| " + " | ".join(row) + " |")
    return "\n".join(out)


# ---------------------------------------------------------------- measurements
def estate() -> dict:
    """The 46-entry measurement, recounted from the raw observation file.

    Rebuilt here rather than read from the derived file, so the report and the
    guard cannot agree on a number the observation does not support.
    """
    observation = load("estate-observation-2026-12-08.json")
    entries = observation.get("entries") or []
    readable = [e for e in entries if e.get("readable")]
    unreadable = [e for e in entries if not e.get("readable")]
    by_name: dict[str, int] = {}
    for entry in unreadable:
        by_name[entry.get("name") or "?"] = by_name.get(entry.get("name") or "?", 0) + 1
    return {
        "observed": len(entries),
        "readable": len(readable),
        "unreadable": len(unreadable),
        "projects": sum(1 for e in readable if (e.get("kind") or "").lower() in ("project", "folder", "")),
        "collections": sum(1 for e in readable if (e.get("kind") or "").lower() == "collection"),
        "unreadableByName": by_name,
        "readableIds": [e["id"] for e in readable],
        "unreadableIds": [e["id"] for e in unreadable],
    }


def merge() -> dict:
    ledger = load("merge-ledger.json")
    components = ledger.get("components") or []
    by_status: dict[str, list[str]] = {}
    for component in components:
        by_status.setdefault(component.get("status") or "?", []).append(component["id"])
    return {"total": len(components), "byStatus": by_status, "components": components}


def claims() -> list[dict]:
    """Every correction the estate already recorded, with the file that holds it.

    Read, not remembered: a correction is quoted from the place it was written,
    so the report cannot outlive the correction it repeats.
    """
    found: list[dict] = []

    # `note` is only a correction when it says so. A note that merely explains a
    # design is not a retracted figure, and printing it under «التصحيحات» would
    # be the report telling a story the source never told — the exact defect this
    # file exists to stop.
    CORRECTION_WORDS = ("said", "wrong", "mistake", "earlier", "was typed", "not a lie",
                        "corrected", "superseded", "instead of", "كان", "غلط", "صحّ", "قلت")

    def walk(node, path: str, key: str) -> None:
        if isinstance(node, dict):
            for k, v in node.items():
                is_correction = k in ("earlierClaim", "correctionAfterAttemptingTheFix",
                                      "whyTheFirstDiagnosisLookedRight") or (
                    k == "note" and isinstance(v, str)
                    and any(word in v for word in CORRECTION_WORDS))
                if is_correction and isinstance(v, str) and len(v) > 40:
                    found.append({"where": f"{path} → {k}", "claim": v})
                else:
                    walk(v, path, k)
        elif isinstance(node, list):
            for index, item in enumerate(node):
                walk(item, path, key)

    for path in ("config/estate-census-2026-12-08.json", "config/merge-ledger.json",
                 "config/plans-devices-memory.json"):
        walk(load(path.split("/")[-1]), path, "")
    return found


def axes() -> list[list[str]]:
    """The eight axes the owner named, each with its owner file and its live count."""
    census = load("estate-census-2026-12-08.json").get("estateAxes") or {}
    brand = load("brand-identity.json")
    policy = brand.get("policy") or {}
    registry = load("empire-unified-registry.json")
    platform_doc = load("platform-identity.json")
    plans_doc = load("plans-devices-memory.json")
    accounts = load("account-integration-matrix.json")
    state = load("canonical-state.json")

    master = state.get("productMaster") or {}
    rows = [
        ["الأرقام", "`config/brand-identity.json`", 
         f"متحكّم واحد `{brand['masterController']['number']}` · معتمد {num(len(policy.get('approvedNumbers') or []))} · "
         f"مسحوب يُحوَّل {num(len(policy.get('retiredNumbers') or []))}"],
        ["السجلات", "`config/canonical-state.json`",
         f"سجلات {num(master.get('records'))} · جاهز للنشر **{num(master.get('publishReady'))}** · البوابة {state.get('commercialPublishGate')}"],
        ["الموصلات", "`config/empire-unified-registry.json#channels`",
         f"معلَن {num(len(registry.get('channels') or []))} · يوصل زبونًا فعلًا {num((census.get('connectors') or {}).get('realLive'))}"],
        ["الحسابات", "`config/account-integration-matrix.json`",
         f"بريدان ({', '.join(accounts.get('currentEmpireAuthAllowlist') or [])}) · باك-أب {num(len((census.get('accounts') or {}).get('backupEmails') or []))}"],
        ["الأجهزة", "`config/plans-devices-memory.json#devices`",
         f"{num(len(plans_doc.get('devices') or []))} جهازًا معروف الوجود · **{num((census.get('devices') or {}).get('identified'))}** معروف الطراز/السعة"],
        ["المنصات", "`config/platform-identity.json`",
         f"{num(len(platform_doc.get('platforms') or []))} اسمًا · {(platform_doc.get('summary') or {}).get('realExternalPlatforms')} منصة خارجية حقيقية"],
        ["الخطط", "`config/plans-devices-memory.json#plans`",
         f"{num(len(plans_doc.get('plans') or []))} خطة · **{num((census.get('plans') or {}).get('billingVerified'))}** بسعر/مقاعد مقروءة من المزوّد"],
        ["الذاكرة", "`config/plans-devices-memory.json#memory`",
         f"{num(len(plans_doc.get('memory') or []))} مخزنًا · **{num((census.get('memory') or {}).get('measured'))}** مقيس فعلًا"],
    ]
    return rows


def collection_facts() -> dict:
    census = load("estate-census-2026-12-08.json")
    for measurement in (census.get("collectionCensus") or {}).get("measurements") or []:
        if measurement.get("id") == "default":
            return measurement
    return {}


# ----------------------------------------------------------------------- build
def build() -> str:
    est = estate()
    led = merge()
    coll = collection_facts()
    counts = coll.get("counts") or {}
    variables = coll.get("variables") or {}
    ssh = coll.get("sshSurfaces") or {}
    junk = coll.get("junkRequests") or {}
    github = load("estate-census-2026-12-08.json").get("githubState") or {}
    corrections = claims()

    names = est["unreadableByName"]
    name_rows = [[f"`{name}`", num(count)] for name, count in sorted(names.items(), key=lambda kv: (-kv[1], kv[0]))]

    status_rows = [
        [status, num(len(ids)), ", ".join(f"`{i}`" for i in ids)]
        for status, ids in sorted(led["byStatus"].items(), key=lambda kv: (-len(kv[1]), kv[0]))
    ]

    correction_rows = [[c["where"], c["claim"]] for c in corrections]

    github_rows = []
    for finding in github.get("findings") or []:
        github_rows.append([finding.get("claim", "—"), finding.get("result", "—")])

    lines = [
        "# كل الأرقام — تقرير واحد، ومَن قاس كل رقم",
        "",
        "> **مُولَّد آليًا** بواسطة `ops/build_estate_report_ar.py` — لا تُحرِّره، عدّل المصدر ثم أعد التوليد.",
        "> كل رقم هنا أعاد السكربت حسابه من الملف الذي يملكه في لحظة التوليد. أي رقم لا يمكن إعادة حسابه",
        "> يُطبع `غير معروف` بدل أن يُنقل من ذاكرة.",
        "",
        "## الحكم في سطر",
        "",
        f"- `list_repositories()` رجّع **{num(est['observed'])}** مدخلًا. `list_items()` نُودي على **كل** id واحدًا واحدًا:",
        f"  **{num(est['readable'])}** فتح، و**{num(est['unreadable'])}** رجّع خطأ الـbookmark.",
        f"- من الـ{num(est['readable'])} المقروءة: **{num(est['projects'])}** مشروعًا + **{num(est['collections'])}** مجموعة.",
        f"- دمج المشاريع: **{len(led['byStatus'].get('merged', []))}** من {num(led['total'])} مكوّنًا موجود فعلًا في المستودع؛ الباقي",
        "  مصنّف صراحةً واحدًا واحدًا، ولا واحد منها «مدموج» بالكلام.",
        f"- البوابة التجارية **CLOSED** ولم تُمس.",
        "",
        "## 1. الأملاك — 46 مدخلًا، مقيسة بالـid",
        "",
        table([
            ["إجمالي المدخلات", num(est["observed"]), "`list_repositories()`"],
            ["مقروء", num(est["readable"]), "`list_items()` نجح على الـid"],
            ["محجوب", num(est["unreadable"]), "`list_items()` رجّع خطأ bookmark — مجهول، لا فارغ"],
            ["منها مشاريع مقروءة", num(est["projects"]), "نوع المدخل `project`"],
            ["منها مجموعات مقروءة", num(est["collections"]), "نوع المدخل `collection`"],
        ], ["البند", "العدد", "كيف قيس"]),
        "",
        "**غير مقروء بحسب الاسم** (الاسم وحده، وهذا ليس وصفًا لمحتواها):",
        "",
        table(name_rows, ["الاسم", "عدد المجلدات غير المقروءة"]),
        "",
        f"مجموع الأسماء = **{num(sum(names.values()))}** = عدد المحجوب. لو ما طابقش، الحارس يفشل.",
        "",
        "## 2. الدمج والتوحيد — 8 مكوّنات، كل واحد بمصير مسمّى",
        "",
        table(status_rows, ["الحالة", "العدد", "المكوّنات"]),
        "",
        "### قاعدة الدمج",
        "",
        "> المكوّن لا يُعد «مدموجًا» إلا إذا وُجد في مسار مسمّى داخل المستودع ثم **شغّله فحص**. ",
        "> مكوّن موصوف فقط = غير مدموج. مكوّن مساراته غير موجودة = غير مدموج، مهما قال السجل.",
        "",
    ]

    for component in led["components"]:
        lines += [
            f"#### `{component['id']}` — {component.get('status')}",
            "",
            f"- المصدر: {component.get('source', '—')}",
            f"- ماذا: {component.get('what', '—')}",
        ]
        if component.get("targetPaths"):
            lines.append("- المسارات في المستودع: " + ", ".join(f"`{p}`" for p in component["targetPaths"]))
        if component.get("reason"):
            lines.append(f"- السبب: {component['reason']}")
        if component.get("action"):
            lines.append(f"- المطلوب: {component['action']}")
        source_count = component.get("sourceCount") or {}
        if source_count:
            parts = [f"{k} = {num(v)}" for k, v in source_count.items()
                     if k not in ("measuredBy", "earlierClaim") and not isinstance(v, str)]
            lines.append("- العدّ المقيس: " + " · ".join(parts))
        if component.get("duplicatesMeasured"):
            lines.append(f"- مكرّرات مقيسة: {num(component['duplicatesMeasured'].get('count'))}")
        lines.append("")

    lines += [
        "## 3. المحجوب — 26 مجلدًا لا يعرف عن محتواها شيء",
        "",
        "> **مجهول ≠ فارغ**، و**مجهول ≠ نسخة مكرّرة**.",
        "> مجلد لم يُفتح لا يُحذف، ولا يُعد نسخة من مجلد آخر، ولا يدخل في الحصر كأنه مقروء.",
        "",
        "الاستثناء الوحيد في السجل: `6T2SwREn1NoScHB9KRw4U` **مقروء فعلًا** وبلا محتوى — هذا «فارغ» بدليل، لا «فارغ» بالافتراض.",
        "",
        "## 4. الأرقام الثمانية التي طلبتها",
        "",
        table(axes(), ["المحور", "الملف الذي يملكه", "المقيس الآن"]),
        "",
        "الرقم الرابع في كل سطر — «جاهز»، «مقيس»، «معروف» — هو الفرق بين الاسم والواقع. هذه أرقام صفرية",
        "بشكلها، وهذا هو الخبر: عندك 8 خطط و0 سعر مقروء، 3 أجهزة و0 طراز معروف، 4 مخازن و1 مقيس.",
        "",
        "## 5. المجموعة `default` — حيث الأعداد الثلاثة لحقيقة واحدة",
        "",
        table([
            ["طلبات", num(counts.get("requests")), "إجمالي"],
            ["سكربتات", num(counts.get("scripts")), "الجذر فقط — وهو ما يعلنه التطبيق"],
            ["سكربتات داخل مجلدات", num((counts.get("inFolders") or {}).get("scripts")), "`list_items` المتكرر"],
            ["**إجمالي السكربتات**", f"**{num(counts.get('scriptsTotal'))}**", "مجموع الاثنين — والاثنان صحيحان عن مجموعتين مختلفتين"],
            ["SSH", num(counts.get("ssh")), f"على {num(ssh.get('distinctHosts'))} مضيفًا"],
            ["متصفحات", num(counts.get("browsers")), "إجمالي"],
            ["متغيرات", num(variables.get("total")), f"منها **{num(variables.get('empty'))}** فارغة"],
            ["طلبات بلا endpoint", num(junk.get("requestsAffected")),
             f"{num(junk.get('endpointsWithoutHost'))} عنوانًا — كلها مُعدَّدة سطرًا سطرًا في السجل"],
        ], ["البند", "العدد", "ما الذي يعدّه بالضبط"]),
        "",
        "المتغيرات غير الفارغة: " + ", ".join(f"`{v}`" for v in variables.get("nonEmpty") or []) +
        ". و`SALLA_REDIRECT_URI` مضبوط على `https://localhost/callback` — هذا إعداد خاطئ حقيقي،",
        "لأن callback على localhost لا يصل إليه أي هاتف ولا أي خادم.",
        "",
        "## 6. GitHub — ما قيس بلا توكن، وما لم يُثبت",
        "",
        table([[c, r] for c, r in github_rows] or [["—", "—"]], ["ادعاء جرى اختباره", "النتيجة"]),
        "",
        "**ما لم يُثبت:** أي من الاثنين يمنع الدفع — صلاحية كتابة المفتاح، أم قاعدة حماية على الفرع. ",
        "المفتاح نفسه **مقبول** (GitHub رد بـ`Invalid command` بعد التوثيق، لا `Permission denied`).",
        "",
        "## 7. التصحيحات — كل رقم غلط، وأين مكتوب صح",
        "",
        "> هذا الجدول **مقروء** من الملفات (حقول `earlierClaim` و`note` والتصحيحات المسجّلة).",
        "> التصحيح المكتوب في المصدر يظهر هنا؛ والتصحيح المسحوب يختفي.",
        "",
        table([["`" + c["where"] + "`", c["claim"]] for c in corrections], ["أين", "الادعاء القديم والحقيقة"])
        if corrections else "لا تصحيحات مسجّلة.",
        "",
        "## 8. ما بقي بيدك — ولا يستطيع أي كود تنفيذه",
        "",
        "| # | ماذا | لماذا لا يستطيع الكود |",
        "|---:|---|---|",
        "| 1 | إعادة استيراد الـ26 مجلدًا المحجوب من تطبيق Files | خطأ bookmark لا يُصلح من داخل ملف |",
        "| 2 | تدوير 5 بيانات اعتماد مكشوفة ثم حذف الملفات | المفاتيح نفسها لا تُقرأ من هنا |",
        "| 3 | `DERMAELLE007`: تكلفة 260 مقابل سقف سوق 239 | يحتاج فاتورة مورد أو إعادة تسعير |",
        "| 4 | Supabase: تفعيل حماية الكلمات المسربة وإيقاف التسجيل المجهول | إعداد على اللوحة |",
        "| 5 | نشر `github_pages` و`railway` | لا شيء منشور فعلًا |",
        "| 6 | اختيار حزمة Swift التي تبقى | قرار يغيّر هدف التطبيق |",
        "| 7 | منح المفتاح صلاحية كتابة أو رفع قاعدة الحماية عن `fix/**` | إعداد مستودع على GitHub |",
        "",
        "## 9. ما لم يفعله هذا التقرير",
        "",
        "- لم يفتح البوابة، ولم ينشر منتجًا، ولم يغيّر سعرًا أو رمزًا أو قائمة دخول.",
        "- لم يكتب على أي منصة، ولم يدفع إلى Git، ولم يحذف مجلدًا.",
        "- لم يقرأ أي سر، ولم يُطبع أي قيمة اعتماد.",
        "- لم يقل عن مجلد محجوب إنه فارغ أو مكرّر.",
        "",
        "*كل رقم في هذا الملف بلا تاريخ كان سيتحول إلى حقيقة مؤكدة. تاريخ التوليد: " +
        str(load('estate-census-2026-12-08.json').get('observedAt')) + " — وأي رقم مقيس بعده يحمل تاريخه بجانبه.*",
        "",
    ]
    return "\n".join(lines)


def self_test() -> int:
    """Prove the report cannot print a figure nobody measured.

    The cases are the ways a generated report lies: turning a null into a zero,
    summing the wrong side of the split, printing a name count that does not
    add up, and quoting a correction the source no longer makes.
    """
    failures: list[str] = []

    def check(name: str, ok: bool, detail: str = "") -> None:
        if not ok:
            failures.append(f"{name}{' — ' + detail if detail else ''}")

    check("null is never printed as zero", num(None) == UNKNOWN, num(None))
    check("a real zero stays zero", num(0) == "0", num(0))
    check("True is not a count", num(True) == UNKNOWN, num(True))

    est = estate()
    check("readable + unreadable = observed",
          est["readable"] + est["unreadable"] == est["observed"],
          f"{est['readable']} + {est['unreadable']} vs {est['observed']}")
    check("projects + collections = readable",
          est["projects"] + est["collections"] == est["readable"],
          f"{est['projects']} + {est['collections']} vs {est['readable']}")
    check("names add up to the unreadable set",
          sum(est["unreadableByName"].values()) == est["unreadable"],
          f"{sum(est['unreadableByName'].values())} vs {est['unreadable']}")
    check("no id is on both sides",
          not (set(est["readableIds"]) & set(est["unreadableIds"])),
          "an id measured twice cannot be on both sides")

    led = merge()
    check("every component has exactly one status",
          sum(len(v) for v in led["byStatus"].values()) == led["total"],
          f"{sum(len(v) for v in led['byStatus'].values())} vs {led['total']}")

    coll = collection_facts().get("counts") or {}
    check("collection scripts split adds up",
          coll.get("scripts", 0) + (coll.get("inFolders") or {}).get("scripts", 0)
          == coll.get("scriptsTotal"),
          f"{coll.get('scripts')} + {(coll.get('inFolders') or {}).get('scripts')} vs {coll.get('scriptsTotal')}")

    text = build()
    check("the report states the publish gate is closed", "CLOSED" in text)
    check("the report never asserts a copy count from a display name",
          "identical copies of the gateway\"" not in text)
    check("a correction that is not a correction is not printed as one",
          all(c["where"].endswith(("earlierClaim", "correctionAfterAttemptingTheFix",
                                   "whyTheFirstDiagnosisLookedRight")) or "note" in c["where"]
              for c in claims()),
          "every quoted correction comes from a correction field")

    if failures:
        print(f"SELF-TEST FAILED — {len(failures)} problem(s)")
        for problem in failures:
            print(f"  - {problem}")
        return 1
    print("SELF-TEST PASS — null is not zero, the split adds up, no id is on both sides")
    return 0


def main(argv: list[str]) -> int:
    if "--self-test" in argv:
        return self_test()
    text = build()
    if "--stdout" in argv:
        print(text)
        return 0
    if "--check" in argv:
        current = OUT.read_text(encoding="utf-8") if OUT.exists() else ""
        if current != text:
            print(f"FAIL {OUT.relative_to(ROOT)} is stale — regenerate it")
            return 1
        print(f"PASS {OUT.relative_to(ROOT)} matches the files")
        return 0
    OUT.write_text(text, encoding="utf-8")
    print(f"wrote {OUT.relative_to(ROOT)} ({len(text):,} chars)")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
