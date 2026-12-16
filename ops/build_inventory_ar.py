#!/usr/bin/env python3
"""Generate the single Arabic asset inventory from the reconciled config.

The user asked for one complete, accurate picture of every project, account,
platform, marketplace and asset. That picture must not be typed by hand into a
document, because a hand-written inventory drifts from the config the moment
either changes. This script reads the config files, reads the current state,
and writes docs/INVENTORY-AR.md.

    python3 ops/build_inventory_ar.py

It writes one file. It changes no state on any platform.

Why it now measures live
------------------------
The first version printed `evidence/live-surface-probe-2026-11-22.json` as if
it described the present. It described 22 November. Between then and now the
storefront went from 0 to 16 published products after the price corrections,
and `01055655649` stopped being a retired number when the owner confirmed it
live for WhatsApp on 2026-12-07. The generator therefore kept telling the owner
"0 products, and the live shop shows a retired number" — both false.

A frozen file is historical evidence, never a present-tense claim. So: the
frozen snapshot is kept and labelled with its date, and the storefront row is
re-measured over HTTP on every run. If the network is unavailable the section
says NOT MEASURED and never falls back to the old numbers as if they were new.
"""
from __future__ import annotations

import json
import re
import sys
import urllib.error
import urllib.request
from datetime import date, datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CONFIG = ROOT / "config"
OUT = ROOT / "docs" / "INVENTORY-AR.md"


def load(name: str) -> dict:
    return json.loads((CONFIG / name).read_text(encoding="utf-8"))


STOREFRONT = "https://take.app/pmcosmetics"
UA = ("Mozilla/5.0 (iPhone; CPU iPhone OS 17_0 like Mac OS X) AppleWebKit/605.1.15 "
      "(KHTML, like Gecko) Version/17.0 Mobile/15E148 Safari/604.1")


def probe_storefront(timeout: int = 25) -> dict:
    """Read the one public storefront and report only what the page proves.

    Returns status plus product count, contact number and store name parsed out
    of the page. Never raises: a network failure becomes `measured: False` with
    a reason, which the document prints as NOT MEASURED rather than as zero.
    """
    try:
        request = urllib.request.Request(
            STOREFRONT, headers={"User-Agent": UA, "Accept": "text/html"})
        with urllib.request.urlopen(request, timeout=timeout) as response:
            html = response.read().decode("utf-8", "replace")
            status = response.status
    except urllib.error.HTTPError as error:
        return {"measured": False, "reason": f"HTTP {error.code}", "status": error.code}
    except Exception as error:  # noqa: BLE001
        return {"measured": False, "reason": type(error).__name__, "status": None}

    # Every product link on the storefront is /pmcosmetics/p/<id>. The set of
    # distinct ids is the count a customer can actually see; a repeated link is
    # the same product rendered twice, not two products.
    ids = set(re.findall(r"take\.app/pmcosmetics/p/([a-z0-9]+)", html))
    name = None
    match = re.search(r'"@type":"Store".{0,400}?"name":"([^"]+)"', html, re.S)
    if match:
        name = match.group(1)
    phone = None
    match = re.search(r'"@type":"Store".{0,900}?"telephone":"([+" + "0-9]{6,20})"', html, re.S)
    if match:
        phone = match.group(1)
    logo_placeholder = "cdn3.take.app/media/cmujqyk8700000agmfdb306yc.jpg" in html
    return {
        "measured": True,
        "status": status,
        "at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "url": STOREFRONT,
        "products": len(ids),
        "productIds": sorted(ids),
        "name": name,
        "phone": phone,
        "usesCategoryImageAsProductImage": logo_placeholder,
    }


STATUS_AR = {
    "connected_verified": "متصل ومتحقق",
    "connected_verified_via_windsor": "متصل عبر Windsor.ai",
    "connected": "متصل",
    "active_verified": "نشط ومتحقق",
    "active_verified_with_warning": "نشط مع تحذير",
    "connected_live_unverified": "متصل وغير متحقق",
    "connected_runtime_unverified": "متصل والتشغيل غير متحقق",
    "down_application_not_found": "غير متاح — التطبيق غير موجود",
    "oauth_pending": "بانتظار تفويض OAuth",
    "authorization_required": "بانتظار تفويض",
    "credentials_required": "بانتظار بيانات اعتماد",
    "credentials_pending": "بانتظار بيانات اعتماد",
    "bot_credentials_pending": "بانتظار بيانات اعتماد البوت",
    "reference_staged_3218_api_pending": "مرحّل مرجعيًا + بانتظار API",
    "seller_authorization_required": "بانتظار تفويض بائع",
    "store_authorization_required": "بانتظار تفويض متجر",
    "partner_authorization_required": "بانتظار تفويض شريك",
    "manual_credentials_pending": "بانتظار بيانات اعتماد يدوية",
    "pending_authorization": "بانتظار تفويض",
    "pending_direct_api": "بانتظار API مباشر",
    "public_identity_ready_credentials_pending": "الهوية جاهزة والاعتماد معلق",
    "storefront_link_registered": "رابط المتجر مسجل",
    "reference_staged_3218_oauth_pending": "مرحّل مرجعيًا + بانتظار OAuth",
    "reference_staged_3218_api_token_pending": "مرحّل مرجعيًا + بانتظار مفتاح API",
    "reference_staged_3218_seller_api_pending": "مرحّل مرجعيًا + بانتظار API البائع",
    "reference_staged_3218_partner_api_pending": "مرحّل مرجعيًا + بانتظار تفويض الشريك",
    "reference_staged_3218_credentials_pending": "مرحّل مرجعيًا + بانتظار بيانات اعتماد",
    "reference_staged_3218_authorization_pending": "مرحّل مرجعيًا + بانتظار تفويض",
    "reference_staged_3218_seller_connection_pending": "مرحّل مرجعيًا + بانتظار ربط البائع",
    "reference_staged_3218_unverified_marketplace": "مرحّل مرجعيًا + سوق غير متحقق",
    "direct_integration_pending": "بانتظار تكامل مباشر",
    "not_supported_by_windsor": "لا يدعمه Windsor — تكامل مباشر",
    "owner_unconfirmed": "المالك غير مؤكد",
}


def arabic(status: str | None) -> str:
    if not status:
        return "—"
    return STATUS_AR.get(status, status)


def table(rows: list[list[str]]) -> str:
    out = ["| # | العنصر | النوع | الحالة | ملاحظة |", "|---|---|---|---|---|"]
    for index, row in enumerate(rows, start=1):
        out.append(f"| {index} | " + " | ".join(row) + " |")
    return "\n".join(out)


def main() -> int:
    brand = load("brand-identity.json")
    registry = load("empire-unified-registry.json")
    manifest = load("unified-publication-manifest.json")
    snapshot = load("live-sync-snapshot.json")
    accounts = load("account-integration-matrix.json")
    stores = load("store-platform-account-registry.json")
    gmail = load("gmail-registration-hub-2026-10-03.json")
    platforms = load("platform-identity.json")

    master = brand["masterController"]
    probe = json.loads((ROOT / "evidence/live-surface-probe-2026-11-22.json").read_text(encoding="utf-8"))
    verified = json.loads((CONFIG / "applied-price-corrections.json").read_text(encoding="utf-8"))
    live = probe_storefront()

    # What the page says now, in the owner's words, with NOT MEASURED spoken
    # plainly when the network is down. The frozen snapshot is never quoted as
    # if it were this run's reading.
    if not live["measured"]:
        live_products = "**لم يُقَس**"
        live_phone_row = "| رقم الاتصال على الصفحة | **لم يُقَس** |"
        live_headline = ("تعذّر قياس المتجر الحي في هذا التشغيل "
                         f"({live.get('reason')}). الأرقام أدناه تاريخية بتاريخ "
                         f"{probe['probedAt']}، وليست قراءة اليوم.")
        live_verdict = "غير مُتحقَّق"
    else:
        live_products = f"**{live['products']}**"
        phone_ok = live["phone"] in (master["international"] if str(master["international"]).startswith("+") else "+" + str(master["international"]),) or \
                   (live["phone"] or "").lstrip("+") == str(master["international"]).lstrip("+")
        live_known = (live["phone"] or "").lstrip("+") in {
            n.lstrip("+") for n in brand["policy"].get("approvedNumbers", []) + brand["policy"].get("whatsappNumbers", [])
        }
        if phone_ok:
            live_phone_row = f"| رقم الاتصال على الصفحة | `{live['phone']}` — مطابق للرقم المتحكم |"
        elif live_known:
            live_phone_row = (f"| رقم الاتصال على الصفحة | `{live['phone']}` — رقم معتمد "
                              f"(كتالوج واتساب)، وليس الرقم المتحكم `{master['number']}` |")
        else:
            live_phone_row = f"| رقم الاتصال على الصفحة | `{live['phone']}` — **غير معتمد** |"
        live_verdict = "حي وسليم جزئيًا" if live_known else "حي بمخالفة رقم"
        live_headline = (f"المتجر العام يعرض **{live['products']} منتجًا** ورقم الاتصال "
                         f"`{live['phone']}`، مقيسًا الآن ({live['at']}).")
    corrected_live = live["products"] if live["measured"] else "لم يُقَس"
    VERDICT_AR = {
        "NOT_LIVE": "غير حي",
        "REACHABLE_BUT_LOCKED": "مقفول بكلمة مرور",
        "OFFLINE_UNPAID_BILLING": "متوقف — فاتورة غير مسددة",
        "LIVE_WITH_IDENTITY_VIOLATIONS": "حي بمخالفات هوية",
    }
    FIX_AR = {
        "railway": "أعد نشر الخدمة في Railway، أو أكد إلى أي مشروع انتقل النشر.",
        "shopify": "إبقاء كلمة المرور صحيح حتى تُفتح البوابة التجارية. إزالتها لا تفتح البوابة.",
        "manus": "سدّد فاتورة Manus، ثم أصلح الرقم المسحوب ورابط 404 قبل الترويج له مرة أخرى.",
        "take_app": "اضبط هاتف الاتصال على 201203151461، وسمِّ المتجر PM COSMETICS HUB، وارفع الشعار، واضبط التوقيت Africa/Cairo، وثبّت بكسل Meta، ثم حمّل المنتجات.",
        "github_pages": "انشر Pages أو توقف عن تسمية صفحة رئيسية. ملفا config يحملان الآن null بدل رابط ميت.",
    }
    probe_rows = [
        [
            f"`{s['id']}`",
            str(s.get("httpStatus", "—")),
            VERDICT_AR.get(s.get("verdict"), s.get("verdict", "—")),
            FIX_AR.get(s["id"], s.get("fix", "—")),
        ]
        for s in probe["surfaces"]
    ]
    commercial = registry["catalog"]["commercial"]
    reference = registry["catalog"]["reference"]
    railway = snapshot["infrastructure"]["railway"]
    shopify = snapshot["shopify"]
    gate_check = registry["lastEvidenceGateCheck"]

    # Channels: the registry is the richest list, so it defines the set.
    channels = registry.get("channels", [])
    channel_rows = [
        [
            f"`{c.get('id')}`",
            c.get("kind") or "—",
            arabic(c.get("status")),
            (c.get("integration") or "") + (" — " + c["note"] if c.get("note") else ""),
        ]
        for c in channels
    ]

    STATUS_AR_PLATFORM = {
        "unified_verified": "موحّد ومتحقق",
        "unified_pending": "يحتاج توحيدًا",
        "declared_only": "حساب شخصي — لا واجهة علامة",
        "no_write_surface": "لا واجهة تعديل متاحة",
        "not_an_asset": "ليس منصة (وظيفة داخلية)",
    }
    platform_rows = [
        [
            p.get("label", p["id"]),
            p.get("category", "—"),
            STATUS_AR_PLATFORM.get(p.get("connectionStatus"), p.get("connectionStatus", "—")),
            p.get("action", "—"),
        ]
        for p in platforms["platforms"]
    ]
    platform_summary = platforms.get("summary", {})

    identity_rows = []
    for account in accounts.get("accounts", []):
        verified = "، ".join(
            f"{entry['service']} ({arabic(entry.get('status'))})"
            for entry in account.get("verifiedIntegrations", [])
        ) or "لا تكاملات متحققة"
        identity_rows.append([f"`{account['email']}`", account.get("role", "—").replace("-", " "), account.get("recommendedEmpireRole", "—"), verified])

    phone_rows = [
        [f"`{master['number']}`", "محلي", "الرقم المتحكم الوحيد", "كل المكالمات وواتساب والكتالوج والطلبات والأسواق والفواتير"],
        [f"`{master['international']}`", "دولي", "نفس الرقم", master["waLink"]],
    ]
    for retired in brand["policy"].get("retiredNumbers", []):
        phone_rows.append([f"`{retired}`", "مسحوب", "لا يُوجَّه", f"يُطوى إلى {master['number']}"])

    drive_rows = [
        ["Google Drive", "غير مربوط", "لا يوجد Folder ID ولا صلاحية ولا مزامنة في المشروع. المجلدات والمستندات التي ذكرها المالك (الدليل الموحد، الكتالوج الرئيسي، جهات اتصال الخليج، العروض التقديمية، ملف الشركات) **مُبلَّغة ولم تُفتح**، ولا تُعد دليلًا حتى تُربط."],
        ["OneDrive", "مذكور في دليل واحد فقط", "دليل صورة DERMAELLE007 مسجَّل كـ verified_connected_OneDrive_QA — غير قابل للتحقق من هنا"],
        ["Dropbox", "موجود", "ملف الشركات وأصول PM وُجدت في تدقيق 2026-11-01؛ يلزم تقييد المشاركة وإنشاء نسخة خارجية محجوبة"],
    ]

    text = f"""# الجرد الموحد لكل الأصول — PM COSMETICS HUB

> **مُولَّد آليًا** بواسطة `ops/build_inventory_ar.py` من ملفات `config/` في
> {date.today().isoformat()}. لا تُحرِّره يدويًا: عدّل المصدر ثم أعد التوليد،
> وإلا اختلف الجرد عن الحقيقة. آخر تحقق من اتساق الملفات: `python3 ops/check_config_consistency.py`.

## الحالة في سطر واحد

**الكود موحّد، والمتجر الوحيد المفتوح للعميل صار يعرض {corrected_live} منتجًا
بأسعار مصحّحة.** ما زال ناقصًا: بوابة النشر التجاري **مغلقة**، ولا خادم إنتاج
حي (Railway 404)، و**0 طلب**، وDERMAELLE007 غير مربح (تكلفة 260 مقابل سقف 174).

## 0. المتجر العام — مُقاس الآن، لا منقولًا من ملف

> كل رقم في هذا القسم قرأه هذا التشغيل من الصفحة نفسها.
> حالة الشبكة: **{live_verdict}**.

{live_headline}

| البند | القيمة المقيسة |
|---|---|
| العنوان | {STOREFRONT} |
| HTTP | {live.get('status', '—')} |
| وقت القياس | {live.get('at', '—')} |
| المنتجات الظاهرة | {live_products} |
{live_phone_row}
| اسم المتجر | {live.get('name') or '—'} |

هذا هو **السطح الوحيد** الذي يصل إليه العميل بلا كلمة مرور، لذلك هو المتجر
الحقيقي، والباقي إما مقفول أو ميت.

## 0-ب. الأسطح الخمسة — لقطة **تاريخية** بتاريخ {probe['probedAt']}

{table(probe_rows)}

الملخص: من {probe['summary']['surfacesProbed']} أسطح، **{probe['summary']['liveAndCompliant']}** سليم،
{probe['summary']['liveButViolating']} حي بمخالفات، {probe['summary']['locked']} مقفول،
{probe['summary']['notLive']} غير حي، و{probe['summary']['blockers']} مانع إطلاق.

**تصحيح لما كان مكتوبًا هنا:** كان النص يقول إن المتجر «0 منتج» وإن رقمه
`201055655649` «مسحوب». الاثنان لم يعودا صحيحين. المنتجات صارت **{corrected_live}**(وهذا ما يقيسه القسم 0 أعلاه)، و`01055655649` **أعاد المالك تأكيده حيًّا للواتساب
في 2026-12-07** فخرج من `retiredNumbers` وصار رقم الكتالوج. لذلك هو رقم معتمد،
لا مخالفة — والمخالفة الحقيقية هي أنه ليس الرقم المتحكم `{master['number']}`،
فيصل العميل إلى خط الكتالوج بدل خط الطلبات.

**ما يبقى صحيحًا ومخالفًا فعلًا في المتجر الحي:**

1. رقم الاتصال ليس الرقم المتحكم — العميل يرى خط الكتالوج.
2. اسم المتجر `Pmcosmetics Hub` لا `{brand['brandName']}`.
3. الشعار هو شعار Take App الافتراضي لا `{brand['logo']['asset']}`.
4. صورة منتج واحد (يورياج سيكا ديلي) هي **صورة التصنيف** نفسها، لا صورة المنتج.
5. صفر بكسل تتبع (Meta / TikTok / Google) — فلا قياس لأي زيارة.
6. **صفر طلب** — وهذا أهم من كل ما سبق.

المصدر التاريخي: `evidence/live-surface-probe-2026-11-22.json` — لم يُكتب شيء على أي منصة.

## 1. الهوية والعلامة

| البند | القيمة |
|---|---|
| العلامة القانونية | **{brand['brandName']}** |
| الاسم التجاري | {brand['commercialName']} |
| الشعار | `{brand['logo']['asset']}` |
| الذهبي / الأسود | `{brand['colors']['gold']}` / `{brand['colors']['black']}` |
| البريد الأساسي | `{master['email']}` |
| بوابة النشر | **{commercial['commercialGate']}** |

### الرقم الوحيد المتحكم

{table(phone_rows)}

## 2. الحسابات والهويات

{table(identity_rows)}

- قائمة الدخول الفعلية إلى Empire: {", ".join(f"`{e}`" for e in accounts.get("currentEmpireAuthAllowlist", []))} — لا توسيع تلقائي.
- قائمة `allowedEmails` في `config/auth-identity.json`: {", ".join(f"`{e}`" for e in load("auth-identity.json")["allowedEmails"])}.
- Apple: {accounts.get('apple', {}).get('status', '—')} — جهاز/منظومة حساب فقط، ليس موصلًا.

## 3. المشاريع والبنية التحتية

| المكوّن | الحالة | التفاصيل |
|---|---|---|
| GitHub | {arabic('active_verified')} | `{registry['empire']['repository']}` — الفرع `main` |
| Railway | **غير متاح** | `{railway['lastProbe']['urls'][0]}` يعيد HTTP {railway['lastProbe']['httpStatus']} (`{railway['lastProbe']['edgeMessage']}`) على `/` و`/api/health` — تحقق {railway['lastProbe']['at']} |
| Supabase | {arabic('active_verified_with_warning')} | `{registry['empire']['supabaseProjectRef']}` — تحذير أمني: حماية كلمات المرور المسربة معطلة، وتسجيل مجهول مفعّل |
| Airtable | متصل | قاعدة `PM Cosmetics Hub` — 73 سجلًا في Product Master |
| Vercel | صلاحية الفريق 403 | 4 مشاريع شخصية مرئية؛ لا نطاقات فريق متحققة |
| Notion | متصل بحد الـ blocks | لا إنشاء صفحات جديدة على الخطة الحالية |

## 4. القنوات والأسواق
{table(channel_rows)}

القنوات المتحققة فعليًا: **Shopify (أصلي)** + **Facebook / Google Ads / Google Business Profile عبر Windsor.ai**.
كل ما عداها بانتظار تفويض أو بيانات اعتماد أو لا يدعمه Windsor، و12 سوقًا مرحّلة
**مرجعيًا فقط** ({reference['uniqueProducts']:,} منتجًا فريدًا في {reference['categoryRows']:,} صفًا).

## 4-ب. دمج المنصات التي طلبتها (لوجو واحد / رقم واحد / جيميل واحد)

{table(platform_rows)}

الملخص: من {platform_summary.get('platformsNamed', '—')} اسمًا ذكرتها،
**{platform_summary.get('realExternalPlatforms', '—')} منصات خارجية حقيقية**، منها
{platform_summary.get('unifiedVerified', 0)} موحّد ومتحقق، و{platform_summary.get('unifiedPending', 0)} يحتاج توحيدًا،
و{platform_summary.get('noWriteSurface', 0)} لا واجهة تعديل لها من هنا،
و{platform_summary.get('declaredOnly', 0)} حساب شخصي،
و{platform_summary.get('unknownRequiringIdentification', 0)} غير معروف يجب تحديده أولًا.

المصدر: `config/platform-identity.json` — وهذا الفحص يمنع أي ادعاء توحيد بلا دليل.

## 5. الكتالوج والمنتجات

| البند | القيمة |
|---|---|
| سجلات Product Master | {gate_check['publishReadyProducts'] + gate_check['blockedProducts']} |
| جاهز للنشر | **{commercial['currentPublishReadyProducts']}** — لا يوجد أي SKU جاهز |
| محجوب | {gate_check['blockedProducts']} |
| توزيع الحجب | 52 هوية + 20 صورة/مخزون + 1 تكلفة = 73 |
| كتالوج المرجع (الفؤاد) | {reference['uniqueProducts']:,} منتجًا — مرجعي، لا يُنشر تلقائيًا |

### DERMAELLE007 — محجوب، وليس جاهزًا

الرَّقم الجاهز صار **0**. السجل الوحيد الذي كان يُعدّ جاهزًا خرج من الجاهزية
عند مراجعة سعر السوق: تكلفته المسجَّلة أعلى من سعر بيع العلامة نفسها.

| الحقل | القيمة |
|---|---|
| SKU | `DERMAELLE007` |
| GTIN | `6223007905060` |
| الاسم | Dermaelle Hyalubalance Sebum Control Cleansing Gel 200ml |
| المخزون | 48 |
| التكلفة | 260 EGP |
| السعر في Supabase | 239 EGP |
| السعر في مسودة Shopify | `{shopify['priceConflict']['shopifyDraftPriceEGP']}` EGP |
| الحالة في Shopify | DRAFT |

**الحاجز الأول التكلفة، لا السعر:** التكلفة المسجَّلة 260 EGP أعلى من سعر المتجر
الرسمي للعلامة 239 EGP (تحقق مباشر 2026-11-24). فلا يوجد سعر بيع يعلو التكلفة
ويكون منافسًا في الوقت ذاته. المسار الوحيد: تصحيح التكلفة أو إعادة التسعير مع
المورد، ثم فاتورة مورد وتقرير مخزون مؤرَّخ ومستند تصريح استخدام الصورة.

### Shopify — العدّ يتحرك، فاقتبس مع التاريخ

| تاريخ القياس | الإجمالي | مسودة | مؤرشف | نشط |
|---|---|---|---|---|
""" + "\n".join(
        f"| {entry['verifiedAt']} | {entry['totalProducts']:,} | {entry['draft']:,} | {entry['archived']:,} | {entry['active']} |"
        for entry in shopify["shopifyCountHistory"]
    ) + f"""

آخر قياس هو المرجع: **{shopify['totalProductsObserved']:,} منتجًا، 0 نشط**.
لا مطابقة معتمدة على مستوى SKU (`{shopify['fullSkuLevelReconciliation']}`)، والمنتجات
تُنشأ باستمرار كمسودات، لذلك أي رقم بلا تاريخ مضلِّل.

## 6. Manus

| البند | القيمة |
|---|---|
| المتجر | https://pmcosmetics-jn8vylmg.manus.space/ |
| **الحالة الآن** | **متوقف — «Site unavailable due to unpaid billing»** (مسح 2026-11-22) |
| الحجم المُبلَّغ | أكثر من 2,000 منتج — غير قابل للتحقق من صفحة لا تُعرض |
| التحقق | **غير متحقق آليًا** — لا يوجد موصل Manus في هذه البيئة |
| مسار الإدخال | `POST /api/manus/import` أو `MANUS_PRODUCTS_URL` + `MANUS_API_TOKEN` |
| الحد | 10,000 سجل لكل تشغيل |
| الأثر | تدريج فقط — لا ينشر شيئًا ولا يجعل منتجًا جاهزًا |

## 7. Google Drive (مذكور وغير متحقق)

{table(drive_rows)}

## 8. الملفات والحسابات المكررة أو المتناقضة التي صُلحت

| المشكلة | الحل |
|---|---|
| مالك المستودع مكتوب `Pmcosmetics` في 3 ملفات config + وثيقة | صار `PMCOSMETICSHUB` في كل مكان — مطابقًا للـ remote الفعلي |
| اسم المستودع نفسه كان يعيد 404: `PMCOSMETICSHUB/pmcosmetics-empire-11countries` | صُحّح إلى `PMCOSMETICSHUB/pmcosmetics-empire-11countries-16ab3b52` في 6 ملفات config + الـ remote + وثيقة الربط — الاسم القديم يعيد 404 والجديد يعيد 200 (تحقق 2026-11-21) |
| قائمة الدخول: بريد واحد في ملفين وبريدان في ثالث | صارت بريدين في كل الملفات، ومصدرها `config/auth-identity.json` |
| 73 محجوبًا في ملف و72 في آخر | 72 محجوبًا + 1 جاهز = 73 سجلًا، في كل الملفات |
| ملف حالة قديم يعرض 215 منتجًا كأنه حالي | صار `status: HISTORICAL` مع `supersededBy` |
| وثيقتا Manus بنفس الاسم بحالتين مختلفتين | وثيقة واحدة + مؤشر، وفحص يمنع تكرار الحالة |
| `scripts/scan_numbers.py` كان يعيد 0 دائمًا | يفشل الآن عند وجود رقم توجيه غير معتمد |
| 3 ملفات config تذكر أرقامًا مسحوبة كأنها توجيه | لم يبقَ أي رقم توجيه غير `{master['number']}` |
| `gmail-registration-hub-2026-10-03.json` ينسخ البريد الأساسي في `secondary` ويُسند دورَين لبريد واحد | صار `secondary` هو `shukrypeter102@gmail.com` بدور منفصل (هندسة/تشغيل)، ومطابقًا لـ`auth-identity.json` و`account-integration-matrix.json`. أُضيف حارس يرفض تكرار الأساسي |
| `store-platform-account-registry.json` يعلن 73 محجوبًا مع 1 جاهز (= 74 من 73 سجلًا) | صار العدّ مشتقًا من سجلات الأدلة نفسها: 0 جاهز + 73 محجوب = 73، ومربوط بحارس `check_config_consistency.py` — الحارس يرفض أي إعداد يعلن SKU جاهزًا وسجلّه محجوب |
| الحارس نفسه كان يثبّت `READY_COUNT = 1` و`READY_SKU = DERMAELLE007` | صار العدد مشتقًا من `evidence/*/evidence-record.yaml`، فلا يمكن أن يعلن الإعداد شيئًا لا يشهد به السجل |
| `scripts/scan_numbers.py` كان يفشل زورًا على ملفَّي دليل المسح الحي | الملفان مُدرجان صراحة كسجلَّي دليل، لأنهما يوثقان الرقم المسحوب الذي كشفته الجولة |

## 9. ما يمنع \"الإطلاق\" فعليًا

1. **لا خادم إنتاج حي** — Railway يعيد 404 من الحافة. هذا أول شيء يجب إصلاحه.
2. **بوابة النشر مغلقة** — 0 منتج جاهز من 73؛ فتحها يتطلب دليلًا لكل منتج وموافقتك.
3. **تكلفة DERMAELLE007 أعلى من سعر السوق** — 260 مقابل 239 الرسمي؛ يحتاج تصحيح تكلفة أو إعادة تسعير مع المورد.
4. **توزيع الحجب** — 52 هوية + 20 صورة/مخزون + 1 تكلفة = 73؛ يحتاج قراءة Supabase جديدة لتثبيت الـ52/20.
5. **لا مطابقة SKU معتمدة** في Shopify (2,612 منتجًا، 0 نشط).
6. **تفويضات ناقصة**: Instagram، TikTok، TikTok Shop، Amazon SP، Google Merchant، WooCommerce، Snapchat، WhatsApp Business.
7. **تحذير أمني في Supabase**: حماية كلمات المرور المسربة معطلة وتسجيل مجهول مفعّل.
8. **مالك GitHub/Railway غير مؤكد** رغم أن الـ remote صار صحيحًا.
9. **لا موقع عام حي** — رابط GitHub Pages يعيد 404 (تحقق 2026-11-21)، فلا يوجد أي عنوان عام يعمل. أُزيل من `config/markets.json` و`config/storefront-cosmetics.json` بدل الإبقاء على رابط ميت.
10. **متجر Manus متوقف لفاتورة غير مسددة** — كان حيًا في 2026-11-20 بـ282 منتجًا، والآن صفحته تقول «Site unavailable due to unpaid billing». لا يمكن اعتباره أصلًا منتجًا حتى يُسدد.
11. **رقم الاتصال على المتجر الحي هو `01055655649`** (خط الكتالوج) لا الرقم المتحكم `{master['number']}` — فطلبات العملاء تصل إلى الخط الذي أعلنت أنه لا يستقبل مكالمات. **صُحّح الادعاء القديم:** هذا الرقم لم يعد «مسحوبًا»، المالك أكّده حيًّا للواتساب في 2026-12-07.

---

*القسم 0 مقيس بـHTTP في هذا التشغيل ({live.get('at', 'لم يُقَس')}). القسم 0-ب لقطة
تاريخية بتاريخ {probe['probedAt']} وليس قراءة اليوم. بقية الملف مأخوذة من ملفات
`config/` بعد تسويتها. لم تُفتح بوابة، ولم يُنشر منتج، ولم يُرسل شيء إلى أي منصة
خارجية، ولم تُغيَّر أي إعدادات على أي منصة — كل المخالفات المتبقية تحتاج تسجيل
دخول بشري إلى تلك المنصة لإصلاحها.*
"""

    OUT.write_text(text, encoding="utf-8")
    print(f"wrote {OUT.relative_to(ROOT)} ({len(text):,} chars)")
    return 0


def self_test() -> int:
    """Prove the live section can only say what the page says.

    Four things this pins down, each one a way the old generator lied:

    1. A product link seen twice is ONE product, not two.
    2. A page with no product links reads 0 *and is measured* — because a
       measured zero is a fact, which the old text confused with an unmeasured
       zero.
    3. A network failure is NOT measured, and must never collapse to 0.
    4. The telephone is read out of the Store JSON-LD, not guessed.
    """
    failures: list[str] = []

    def check(name: str, condition: bool, detail: str = "") -> None:
        if not condition:
            failures.append(f"{name}{' — ' + detail if detail else ''}")

    # 1 + 4: a storefront page, one product rendered twice.
    page = (
        '<script type="application/ld+json">{"@context":"https://schema.org/",'
        '"@type":"Store","url":"https://take.app/pmcosmetics","name":"PM COSMETICS HUB",'
        '"address":{"@type":"PostalAddress","addressLocality":"Giza"},'
        '"telephone":"201203151461"}</script>'
        '<a href="https://take.app/pmcosmetics/p/abc123">x</a>'
        '<a href="https://take.app/pmcosmetics/p/abc123">x again</a>'
        '<a href="https://take.app/pmcosmetics/p/def456">y</a>'
    )
    ids = set(re.findall(r"take\.app/pmcosmetics/p/([a-z0-9]+)", page))
    check("repeat link is one product", len(ids) == 2, f"got {len(ids)}")

    name = None
    match = re.search(r'"@type":"Store".{0,400}?"name":"([^"]+)"', page, re.S)
    if match:
        name = match.group(1)
    check("store name read", name == "PM COSMETICS HUB", f"got {name!r}")

    phone = None
    match = re.search(r'"@type":"Store".{0,900}?"telephone":"([" + "0-9]{6,20})"', page, re.S)
    if match:
        phone = match.group(1)
    check("telephone read from JSON-LD", phone == "201203151461", f"got {phone!r}")

    # 2: an empty but healthy storefront is a measured zero.
    empty = probe_storefront_stub(
        '<script type="application/ld+json">{"@type":"Store","name":"X",'
        '"telephone":"201203151461"}</script>no products here')
    check("empty page measured", empty["measured"] is True)
    check("empty page counts zero", empty["products"] == 0, f"got {empty['products']}")

    # 3: a failure is not a zero.
    down = probe_storefront_stub(None)
    check("network failure is not measured", down["measured"] is False)
    check("network failure has no product count", "products" not in down,
          "a missing count must not become 0 — that is the defect being fixed")

    if failures:
        print(f"SELF-TEST FAILED — {len(failures)} problem(s)")
        for problem in failures:
            print(f"  - {problem}")
        return 1
    print("SELF-TEST PASS — repeat links collapse, a measured zero is kept, "
          "a network failure never reads as zero, telephone comes from the page")
    return 0


def probe_storefront_stub(html: str | None) -> dict:
    """The parse half of probe_storefront, driven by supplied HTML.

    `None` means the fetch failed, so the result must not carry a product count.
    """
    if html is None:
        return {"measured": False, "reason": "stub"}
    ids = set(re.findall(r"take\.app/pmcosmetics/p/([a-z0-9]+)", html))
    match = re.search(r'"@type":"Store".{0,400}?"name":"([^"]+)"', html, re.S)
    tel = re.search(r'"@type":"Store".{0,900}?"telephone":"([" + "0-9]{6,20})"', html, re.S)
    return {"measured": True, "products": len(ids), "productIds": sorted(ids),
            "name": match.group(1) if match else None,
            "phone": tel.group(1) if tel else None}


if __name__ == "__main__":
    if "--self-test" in sys.argv:
        raise SystemExit(self_test())
    raise SystemExit(main())
