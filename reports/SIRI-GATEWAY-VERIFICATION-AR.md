# بوابة Siri — تقرير التحقق الفعلي

تاريخ التحقق: 2026-11-19
المستودع: `PMCOSMETICSHUB/pmcosmetics-empire-11countries` (فرع `fix/ci-verify-evidence`)

## ما تم التحقق منه فعلياً (لا ادعاء)

| البند | الأداة | النتيجة |
| --- | --- | --- |
| فحص عقد البوابة | `ops/check_siri_gateway.py` | **PASS** |
| بوابات ما قبل الإطلاق الثمانية | `ops/preflight.py` | **8/8 PASS** |
| منطق التقرير على بيانات ثابتة | WebKit + `reports/siri-report-test.html` | **PASS** |
| بوابة النشر التجاري | `ops/preflight.py` | **CLOSED** (لم تُفتح) |
| المضيف الحقيقي `/api/health` | طلب HTTP فعلي | **404 Application not found** |
| المضيف الحقيقي `/api/siri/status` | طلب HTTP فعلي | **404 Application not found** |

## المشكلة الحاجزة الأولى الآن

```
https://pmcosmetics-empire-11countries-production.up.railway.app/api/health
→ 404 {"status":"error","code":404,"message":"Application not found"}
```

هذا ردّ Railway نفسه، ومعناه أن النطاق لم يعد مربوطاً بخدمة تعمل: الخدمة محذوفة أو موقوفة أو أُعيدت تسميتها. أي اختصار Siri سيصطدم بـ 404 حتى لو كان كل الكود سليماً. هذا يفسّر أيضاً لماذا `railwayRuntimeVerification` في `config/empire-unified-registry.json` ما زال `NOT_CERTIFIED_STALE_RUNTIME`: لا يوجد وقت تشغيل حقيقي يُعتمد.

**ما يلزم من المالك (لا يمكن تنفيذه من هنا):** فتح Railway، والتأكد من أن الخدمة `pmcosmetics-empire-11countries` موجودة وتعمل، ثم نسخ النطاق العام الفعلي منها. بمجرد وجود نطاق، يكفي تحديث متغير واحد.

## ما بُني في هذه الجلسة

```
server/siri/shopify-readonly.mjs   عميل Shopify GraphQL — استعلامات فقط، بلا mutation
server/siri/report.mjs             بناء التقرير اليومي + الملخص المنطوق
server/siri/audit.mjs              سجل تدقيق append-only مع تنقية الأسرار
server/siri/index.mjs              المسارات + المصادقة + رفض الكتابة
server/index.mjs                   تركيب /api/siri
ops/check_siri_gateway.py          فحص العقد (ثابت، بلا شبكة)
ops/build_siri_report_test.py      توليد صفحة الاختبار من المصدر الحقيقي
reports/siri-report-test.html      نتيجة PASS في WebKit (مُولَّد، مستبعد من Git)
docs/SIRI-GATEWAY-AR.md            تعليمات الاختصار بالعربية
```

## ضمانات البوابة (مُتحقَّق منها آلياً)

1. **قراءة فقط هيكلياً**: لا يوجد نص `mutation` ولا `productUpdate` ولا `inventoryAdjustQuantities` في أي ملف من `server/siri/`.
2. **رفض الكتابة**: أي `POST/PUT/PATCH/DELETE` يعود `403 APPROVAL_REQUIRED` قبل لمس Shopify.
3. **فشل مغلق**: بدون `SIRI_GATEWAY_TOKEN` تعود كل المسارات `503` ولا تُنفَّذ أي قراءة.
4. **مقارنة ثابتة الزمن**: `timingSafeEqual` على SHA-256، لا مقارنة نصية.
5. **سجل تدقيق**: سطر JSON لكل طلب، مع تنقية `authorization`/`email`/`phone`/`address`.
6. **حدّ معدل**: 30 طلباً في الدقيقة افتراضياً لتفادي حلقة اختصار.

## الخطوات التالية بالترتيب

1. إعادة تشغيل خدمة Railway أو تأكيد النطاق الجديد.
2. توليد `SIRI_GATEWAY_TOKEN` ووضعه في Railway Variables فقط.
3. إنشاء تطبيق Shopify بصلاحيات `read_products, read_orders, read_inventory` فقط — بلا أي `write_*` — ووضع التوكن في Railway.
4. تشغيل الاختصار الحقيقي على iPhone والتأكد من وصول تقرير بأرقام المتجر.
5. أي تعديل مخزون/سعر/طلب/نشر: مسار منفصل + مفتاح منفصل + موافقة صريحة مسجَّلة.
