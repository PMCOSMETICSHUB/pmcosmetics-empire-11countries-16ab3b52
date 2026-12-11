"""Generate a self-contained master control panel from the unified registry.

Why a generator: a hand-written dashboard drifts from the truth the moment
someone edits the registry. This reads config/empire-unified-registry.json and
evidence/live-surface-audit-2026-11-20.json and emits one static HTML file with
the data embedded, so it opens on a phone with no server, no API and no Railway.

    python3 ops/build_control_panel.py
Then open public/ops/master-control.html
"""
from __future__ import annotations

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
REGISTRY = ROOT / "config/empire-unified-registry.json"
AUDIT = ROOT / "evidence/live-surface-audit-2026-11-20.json"
OUT = ROOT / "public/ops/master-control.html"

# Where the owner actually goes to change each surface. Kept here because it is
# control knowledge, not catalog data.
CONTROL_MAP = {
    "manus_storefront": {
        "login": "https://manus.im",
        "steps": [
            "افتح مشروع الموقع في Manus",
            "ابحث عن رقم لوحة الطلبات واحذفه",
            "وجّه المساعدَين إلى wa.me/201277981581",
            "أعد النشر",
        ],
    },
    "take_app_store": {
        "login": "https://take.app/admin",
        "steps": [
            "الإعدادات ← الهاتف: 201277981581",
            "الإعدادات ← الشعار: ارفع public/pmcosmetics-logo.svg",
            "الإعدادات ← المنطقة الزمنية: Africa/Cairo",
            "الإعدادات ← البكسل: أضف Facebook Pixel",
        ],
    },
    "shopify_store": {
        "login": "https://admin.shopify.com/store/pmcosmetics-lgdc2mrf",
        "steps": [
            "لا تفعل شيئًا الآن — البوابة مغلقة",
            "بعد فتح البوابة فقط: Preferences ← أزل كلمة سر المتجر",
        ],
    },
    "railway_runtime": {
        "login": "https://railway.app/dashboard",
        "steps": [
            "افتح خدمة pmcosmetics-empire-11countries",
            "تحقّق من النطاق العام أو أعد نشره",
            "اختبر /api/health",
        ],
    },
}

CHANNEL_GROUPS = [
    ("connected", "متصل ومتحقّق", ("connected_verified", "active_verified", "connected")),
    ("ready", "الهوية جاهزة — بانتظار بيانات دخول", ("public_identity_ready",)),
    ("pending", "بانتظار OAuth أو بيانات", ("oauth_pending", "credentials_pending", "api_token_pending",
                                            "api_pending", "authorization_pending", "seller_api_pending",
                                            "partner_api_pending", "seller_connection_pending",
                                            "direct_integration_pending", "bot_credentials_pending",
                                            "manual_credentials_pending")),
    ("staged", "مرجع فقط — غير مربوط", ("reference_staged", "unverified_marketplace",
                                        "unverified_target", "staged")),
]


def classify(status: str) -> str:
    for key, _label, prefixes in CHANNEL_GROUPS:
        if any(prefix in status for prefix in prefixes):
            return key
    return "other"


def build_payload() -> dict:
    registry = json.loads(REGISTRY.read_text(encoding="utf-8"))
    audit = json.loads(AUDIT.read_text(encoding="utf-8")) if AUDIT.exists() else {}

    live = registry.get("liveSurfaces", {})
    surfaces = []
    for surface in live.get("surfaces", []):
        entry = dict(surface)
        entry["control"] = CONTROL_MAP.get(surface["id"], {})
        surfaces.append(entry)

    channels = []
    for channel in registry.get("channels", []):
        groups = classify(channel.get("status", ""))
        labels = {key: label for key, label, _ in CHANNEL_GROUPS}
        channels.append({
            "id": channel.get("id"),
            "kind": channel.get("kind"),
            "integration": channel.get("integration"),
            "status": channel.get("status"),
            "group": groups,
            "groupLabel": labels.get(groups, "أخرى"),
            "note": channel.get("note") or channel.get("role") or "",
            "url": channel.get("url") or "",
        })
    channels.sort(key=lambda item: ([key for key, _, _ in CHANNEL_GROUPS] + ["other"]).index(item["group"]))

    catalog = registry.get("catalog", {}).get("commercial", {})
    brand = registry.get("brand", {})
    primary = (brand.get("phones") or {}).get("primary") or {}

    return {
        "generatedAt": live.get("verifiedAt"),
        "brand": {
            "name": registry.get("canonicalName"),
            "phone": primary.get("local"),
            "international": primary.get("international"),
            "whatsapp": primary.get("whatsapp"),
            "email": (brand.get("contactEmails") or {}).get("primary"),
            "logo": brand.get("canonicalLogo"),
        },
        "gate": catalog.get("commercialGate"),
        "catalog": {
            "gate": catalog.get("commercialGate"),
            "ready": catalog.get("currentPublishReadyProducts"),
            "readySkus": catalog.get("publishReadySkus", []),
        },
        "surfaces": surfaces,
        "surfaceTotals": live.get("totals", {}),
        "channels": channels,
        "channelTotals": {
            "total": len(channels),
            "connected": sum(1 for c in channels if c["group"] == "connected"),
            "pending": sum(1 for c in channels if c["group"] in {"pending", "ready"}),
            "staged": sum(1 for c in channels if c["group"] == "staged"),
        },
        "blockers": registry.get("openBlockers", []),
        "evidence": {
            "auditPath": live.get("auditEvidence"),
            "auditedAt": audit.get("auditedAt"),
            "headline": (audit.get("summary") or {}).get("headline"),
        },
        "productMaster": registry.get("lastEvidenceGateCheck", {}),
    }


HTML = """<!doctype html>
<html lang="ar" dir="rtl">
<head>
<meta charset="utf-8"><meta name="theme-color" content="#0A0A0A"><meta name="viewport" content="width=device-width,initial-scale=1">
<link rel="icon" href="/favicon.svg" type="image/svg+xml">
<link rel="icon" href="/pm-icon-192.png" sizes="192x192" type="image/png">
<link rel="apple-touch-icon" href="/pm-icon-180.png">
<link rel="manifest" href="/site.webmanifest">
<title>PM COSMETICS HUB — لوحة التحكّم</title>
<style>
:root{--bg:#08080a;--panel:#111114;--line:#26262c;--gold:#d4af37;--text:#f2f2f4;--muted:#9b9ba4;
--ok:#3ecf8e;--warn:#f0ad4e;--bad:#ff6b6b;--info:#6aa9ff}
*{box-sizing:border-box}body{margin:0;background:var(--bg);color:var(--text);
font-family:-apple-system,system-ui,"Segoe UI",Arial,sans-serif;line-height:1.6}
a{color:var(--gold)}.wrap{max-width:1100px;margin:auto;padding:18px}
header{display:flex;gap:14px;align-items:center;border-bottom:1px solid var(--line);
padding-bottom:16px;margin-bottom:18px;flex-wrap:wrap}
header img{width:48px;height:48px}
h1{font-size:19px;margin:0}h2{font-size:16px;margin:0 0 12px;color:var(--gold)}
.sub{color:var(--muted);font-size:12px}
.gate{display:inline-flex;gap:7px;align-items:center;border:1px solid #5b4a1e;
background:#171307;color:var(--gold);padding:7px 12px;border-radius:999px;font-size:12px;font-weight:700}
.gate.open{border-color:#1f5c3c;background:#0c1a13;color:var(--ok)}
.grid{display:grid;grid-template-columns:repeat(4,1fr);gap:10px;margin-bottom:16px}
.card{background:var(--panel);border:1px solid var(--line);border-radius:14px;padding:14px}
.label{color:var(--muted);font-size:11px}.value{font-size:26px;font-weight:800;margin-top:4px}
.section{background:var(--panel);border:1px solid var(--line);border-radius:16px;padding:16px;margin-bottom:14px}
.row{border-top:1px solid var(--line);padding:12px 0}.row:first-of-type{border-top:0}
.rowhead{display:flex;gap:9px;align-items:center;justify-content:space-between;flex-wrap:wrap}
.name{font-weight:700;font-size:14px;word-break:break-all}
.badge{display:inline-block;padding:3px 9px;border-radius:999px;font-size:11px;
border:1px solid var(--line);white-space:nowrap}
.badge.ok{color:var(--ok);border-color:#1f5c3c;background:#0b1712}
.badge.warn{color:var(--warn);border-color:#5b4a1e;background:#171307}
.badge.bad{color:var(--bad);border-color:#5c2020;background:#170b0b}
.badge.info{color:var(--info);border-color:#1e3a5b;background:#0b1217}
ul{margin:8px 0 0;padding-inline-start:20px;font-size:13px;color:#d6d6dc}
li{margin:4px 0}.mono{font-family:ui-monospace,Menlo,monospace;font-size:12px;color:var(--gold);word-break:break-all}
.note{font-size:12px;color:var(--muted);margin-top:6px}
.btn{display:inline-block;background:#1a1a20;border:1px solid var(--line);color:var(--text);
border-radius:999px;padding:8px 14px;font-size:12px;text-decoration:none;margin-top:8px}
.btn.gold{background:var(--gold);color:#08080a;border-color:var(--gold);font-weight:700}
.identity{display:grid;grid-template-columns:repeat(2,1fr);gap:10px}
.idcard{background:#0d0d10;border:1px solid var(--line);border-radius:12px;padding:12px}
table{width:100%;border-collapse:collapse;font-size:12px}th,td{border-bottom:1px solid var(--line);
padding:8px;text-align:right}th{color:var(--gold)}
@media(max-width:820px){.grid{grid-template-columns:repeat(2,1fr)}.identity{grid-template-columns:1fr}}
@media(max-width:460px){.grid{grid-template-columns:1fr}.wrap{padding:12px}}
</style>
</head>
<body>
<div class="wrap">
<header>
  <img src="/pmcosmetics-logo.svg" alt="">
  <div style="flex:1;min-width:180px">
    <h1>PM COSMETICS HUB</h1>
    <div class="sub">لوحة التحكّم الموحّدة — كل ما تملكه في شاشة واحدة</div>
  </div>
  <span class="gate" id="gate"></span>
</header>

<div class="grid" id="kpis"></div>

<section class="section">
  <h2>الهوية — لا تُخالف</h2>
  <div class="identity" id="identity"></div>
</section>

<section class="section">
  <h2>الأسطح الحيّة — ما يراه العميل الآن</h2>
  <div class="note" id="surfaceNote"></div>
  <div id="surfaces"></div>
</section>

<section class="section">
  <h2>قنوات البيع والتسويق</h2>
  <div class="note" id="channelNote"></div>
  <div id="channels"></div>
</section>

<section class="section">
  <h2>العوائق — بالترتيب</h2>
  <div id="blockers"></div>
</section>

<footer class="sub" style="padding:14px 0;border-top:1px solid var(--line)">
  مولّدة آليًا من <span class="mono">config/empire-unified-registry.json</span> —
  لا تُحرّر يدويًا. أعد التوليد بالأمر <span class="mono">python3 ops/build_control_panel.py</span>.
  آخر تحقّق حيّ: <span id="stamp"></span>
</footer>
</div>

<script>
const DATA = __DATA__;

const $ = (id) => document.getElementById(id);
const esc = (s) => String(s ?? "").replace(/[&<>"]/g, c => ({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;"}[c]));

function badge(text, tone) {
  return `<span class="badge ${tone}">${esc(text)}</span>`;
}

// ---- gate ---------------------------------------------------------------
const gateOpen = DATA.gate === "OPEN";
$("gate").className = "gate" + (gateOpen ? " open" : "");
$("gate").textContent = "بوابة النشر: " + (DATA.gate || "?");

// ---- KPIs ---------------------------------------------------------------
const compliant = DATA.surfaces.filter(s => s.status === "live" && s.identityCompliant === true).length;
const liveCount = DATA.surfaces.filter(s => s.status === "live").length;
const kpis = [
  ["أسطح حيّة", liveCount + " / " + DATA.surfaces.length, "قابلة لوصول العميل"],
  ["مطابقة للهوية", compliant + " / " + liveCount, "من الأسطح الحيّة فقط"],
  ["منتجات جاهزة للنشر", String(DATA.catalog.ready ?? "?"), "من أصل 73 سجلًا"],
  ["قنوات متصلة", DATA.channelTotals.connected + " / " + DATA.channelTotals.total, "متبقٍ " + DATA.channelTotals.pending],
];
$("kpis").innerHTML = kpis.map(([label, value, sub]) =>
  `<div class="card"><div class="label">${esc(label)}</div>
   <div class="value">${esc(value)}</div><div class="sub">${esc(sub)}</div></div>`).join("");

// ---- identity -----------------------------------------------------------
const id = DATA.brand;
$("identity").innerHTML = [
  ["رقم واتساب الوحيد", id.phone],
  ["دولي", id.international],
  ["البريد الأساسي", id.email],
  ["رابط واتساب", id.whatsapp],
].map(([k, v]) => `<div class="idcard"><div class="label">${esc(k)}</div>
   <div class="mono">${esc(v)}</div></div>`).join("");

// ---- surfaces -----------------------------------------------------------
$("surfaceNote").textContent =
  "التحقّق بقراءة HTTP مباشرة. السطح يُعدّ حيًّا فقط إذا أعاد 200 ومحتوى معروضًا.";

$("surfaces").innerHTML = DATA.surfaces.map(s => {
  const tone = s.identityCompliant === true ? "ok" : (s.status === "live" ? "bad" : "warn");
  const stateText = s.status === "live" ? "حيّ"
    : s.status === "locked_by_password" ? "محمي بكلمة سر" : "غير حيّ";
  const defects = (s.blockingDefects || []).map(d => `<li>${esc(d)}</li>`).join("");
  const c = s.control || {};
  const steps = (c.steps || []).map(x => `<li>${esc(x)}</li>`).join("");
  return `<div class="row">
    <div class="rowhead">
      <span class="name">${esc(s.id)}</span>
      <span>${badge(stateText, s.status === "live" ? "info" : "warn")}
      ${badge(s.identityCompliant === true ? "مطابق للهوية" : "غير مطابق", tone)}</span>
    </div>
    <div class="mono">${esc(s.url)}</div>
    ${defects ? `<ul>${defects}</ul>` : ""}
    ${steps ? `<div class="note">كيف تتحكّم: <a href="${esc(c.login)}" target="_blank" rel="noopener">${esc(c.login)}</a></div><ul>${steps}</ul>` : ""}
  </div>`;
}).join("");

// ---- channels -----------------------------------------------------------
$("channelNote").textContent =
  `الإجمالي ${DATA.channelTotals.total} قناة — متصل ${DATA.channelTotals.connected}، بانتظار بيانات ${DATA.channelTotals.pending}، مرجعي ${DATA.channelTotals.staged}.`;

const groups = {};
DATA.channels.forEach(c => { (groups[c.groupLabel] = groups[c.groupLabel] || []).push(c); });
$("channels").innerHTML = Object.entries(groups).map(([label, items]) => {
  const tone = label.includes("متصل") ? "ok" : label.includes("جاهزة") ? "info"
    : label.includes("بانتظار") ? "warn" : "bad";
  return `<div class="row"><div class="rowhead">
    <span class="name">${esc(label)}</span>${badge(items.length, tone)}</div>
    <div class="note" style="margin-top:8px">
    ${items.map(c => `<span class="badge" style="margin:3px 3px 0 0">${esc(c.id)}</span>`).join("")}
    </div></div>`;
}).join("");

// ---- blockers -----------------------------------------------------------
$("blockers").innerHTML = DATA.blockers.map((b, i) => {
  const bad = /CRITICAL|VIOLATION|REQUIRED|CLOSED/.test(b.status || "");
  return `<div class="row"><div class="rowhead">
    <span class="name">${i + 1}. ${esc(b.id)}</span>
    ${badge(b.status, bad ? "bad" : "warn")}</div>
    <div class="note">${esc(b.detail)}</div></div>`;
}).join("");

$("stamp").textContent = DATA.generatedAt || DATA.evidence.auditedAt || "";
</script>
</body>
</html>
"""


def main() -> int:
    payload = build_payload()
    OUT.parent.mkdir(parents=True, exist_ok=True)
    html = HTML.replace("__DATA__", json.dumps(payload, ensure_ascii=False, indent=1))
    OUT.write_text(html, encoding="utf-8")

    surfaces = payload["surfaces"]
    channels = payload["channels"]
    print("لوحة التحكّم مُولّدة:", OUT.relative_to(ROOT))
    print(f"  أسطح: {len(surfaces)} | حيّة: {sum(1 for s in surfaces if s['status']=='live')}")
    print(f"  قنوات: {len(channels)} | متصلة: {payload['channelTotals']['connected']}")
    print(f"  عوائق: {len(payload['blockers'])} | بوابة: {payload['gate']}")
    print(f"  حجم الملف: {OUT.stat().st_size:,} بايت")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
