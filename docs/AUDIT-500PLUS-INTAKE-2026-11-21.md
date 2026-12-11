# تقرير استلام وتصحيح مانيفست «500+ تكامل»

**التاريخ:** 2026-11-21 · **الملف:** `evidence/intake/pmcosmetics-empire-500plus-integration-manifest.json` (626,348 بايت عند الاستلام)
**الأداة:** `python3 ops/audit_integration_registry.py` → الدليل: `evidence/integration-registry-audit.json`

---

## 1) ما هو هذا الملف فعلًا

| السؤال | الجواب |
|---|---|
| عدد الصفوف المعلن | 602 |
| عدد الصفوف الفعلي | **602** (مطابق) |
| عدد التطبيقات الفريدة | 602 (لا تكرار في الأسماء) |
| صفوف معلّمة `connected_to_empire = YES` | **صفر** |
| صفوف تحتاج تفويضًا | 602 (كلها) |
| توزيع الحالة | 369 Manus catalog only · 188 Zapier directory only · 45 كلاهما |

**الحكم:** هذا **فهرس أسماء تطبيقات للاستكشاف**، وليس جرد تكاملات.
كل صف مصدره كتالوج Manus أو دليل Zapier العام، ولا صف واحد يثبت حسابًا
مملوكًا أو توكنًا أو اتصالًا. الملف نفسه يقرّ بذلك في
`authorization_statement`.

لا يجوز استخدامه كدليل على «602 تكامل». العدد الحقيقي للتكاملات المتحققة
موجود في `config/empire-unified-registry.json` و`docs/INVENTORY-AR.md`.

## 2) العيوب التي وُجدت وأُصلحت

### عيب 1 — الرقم المسحوب في كل صف (602/602)
كل صف كان يحمل رابط واتساب برقم مسحوب مدرج في
`config/brand-identity.json → policy.retiredNumbers` (لا يُعاد كتابة الرقم هنا
لأن الحراس يرفضون تكراره خارج سجل التقاعد).

- **الإصلاح:** استُبدل في 602 صفًا + سطر `verified_store.whatsapp` = 603 موضعًا
  بالرقم المتحكم الوحيد `https://wa.me/201203151461`.
- **التحقق:** `retired-number rows: 0 | approved-number rows: 602`.

### عيب 2 — رابط مستودع يعيد 404
كان `https://github.com/Pmcosmetics/pmcosmetics-empire-11countries`.

- **الفحص الحي:** هذا الاسم يعيد **404**، و`PMCOSMETICSHUB/pmcosmetics-empire-11countries`
  يعيد **404** أيضًا، والاسم الذي يعيد **200** هو
  `PMCOSMETICSHUB/pmcosmetics-empire-11countries-16ab3b52`.
- **الإصلاح:** صُحّح في `project_links` وفي قائمة `sources`.

### عيب 3 — «متجر متحقق» لا يستجيب
`verified_store.home` و`catalog` و`business_profile` كلها على
`pmcosmetics-empire-11countries-production.up.railway.app`، وهذا المضيف يعيد
**HTTP 404 `Application not found`** (تحقق حي 2026-11-21، رأس
`x-railway-fallback: true`). الرابط ليس متجرًا متحققًا؛ هو عنوان غير منشور.

### عيب 4 — نشر Vercel سابق ميت
`previous_vercel_deployment` لا يستجيب (`Network request failed`).

## 3) العيب الجذري في المستودع نفسه (الأهم)

الحراس كانوا يمرّون على اسم مستودع خاطئ لأن الحارس نفسه كان يخزّن الاسم:

```
ops/check_config_consistency.py: REPO = "PMCOSMETICSHUB/pmcosmetics-empire-11countries"
```

ثم يقارن كل `config/*.json` بهذا الثابت. أي أن الحارس كان يقارن الملفات
بنسخة ثانية من افتراضه الخاص — فيمرّ بينما كل الإعدادات تشير إلى اسم 404.

- **الإصلاح:** أُضيف `_git_remote_repo()` الذي يقرأ
  `git remote get-url origin` الحقيقي، ويسقط إلى الاسم الصحيح فقط إن غاب git.
- **إصلاح الاسم:** حُدّث في `config/canonical-state.json`,
  `config/empire-unified-registry.json`, `config/live-sync-snapshot.json`,
  `config/store-platform-account-registry.json`,
  `config/live-marketplace-connection-status-2026-10-03.json`,
  `config/reference-catalog.json`, و`docs/REPOSITORY-LINKAGE.md`، والـ
  `git remote` نفسه.

## 4) إزالة ازدواج قائمة الأرقام

خمسة سكربتات كانت تنسخ قائمة الأرقام المسحوبة كنص. صارت تقرأها من
`config/brand-identity.json`:

`scan_retired_numbers.py`, `ops/fold2.py`, `ops/fold_retired_routing.py`,
`ops/audit_shared_manifest.py`, و`ops/audit_integration_registry.py` (جديد).

**الأثر:** `ops/scan_stray_numbers.py` كان يعطي **16** مخالفة، وصار **صفرًا**
على 270 ملفًا مفحوصًا.

## 5) نتائج التحقق الكاملة بعد الإصلاح

| الفحص | النتيجة |
|---|---|
| `ops/scan_stray_numbers.py` | PASS — صفر رقم غير معتمد في 270 ملفًا |
| `ops/check_approved_numbers.py` | PASS — `01203151461` / `shukrypeter79@gmail.com` |
| `ops/audit_config_numbers.py` | PASS — كل أرقام التوجيه في `config/` |
| `ops/check_config_consistency.py` | PASS — كل الملفات متوافقة، البوابة CLOSED |
| `ops/audit_integration_registry.py` | صفر صف متقاعد، 602 بالرقم المعتمد |
| `tmpcheck/port_full_validate.py` | 0 فحوص فاشلة عبر سلسلة validate الخماسية |
| `scripts/test_sku_contract.py` | PASS |
| `scripts/test_integration_rules.py` | PASS |

## 6) ما لا يستطيع هذا الملف إصلاحه

البوابة التجارية **مغلقة**، ومنتج واحد جاهز من 73 (DERMAELLE007)، وسعره
غير متسق. لا يوجد وقت تشغيل إنتاجي حي. كل قناة غير Shopify تحتاج تفويضًا
أو بيانات اعتماد من المالك. هذه ليست أعطالًا في المستودع — هي قرارات
وامتيازات خارجية.
