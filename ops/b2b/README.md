# PMCOSMETICS — حزمة التوزيع التجاري الجماعي (B2B)

حزمة مستقلة (بايثون قياسي فقط، بلا اعتماديات) تولّد عرض جملة جاهز لكل موزع معتمد،
وتحجب أي منتج لا يستوفي أدلة النشر (fail-closed).

## التشغيل
1. `python src/run_all.py` — يولّد حزم كل موزع في `data/commercial-rules.json` إلى `out/`.
2. `python src/preflight.py` — يفحص البوابات والمخرجات (checksum، GTIN، الهوامش).
3. `python tests/test_gate.py` — اختبارات البوابات والتسعير.

## المخرجات لكل موزع (`out/<slug>-<region>-*`)
- `overview.md` — جدول الجملة.
- `whatsapp-01.txt` — رسالة عرض عربية مقسّمة تحت 4096 حرف.
- `shopify.csv` / `woocommerce.csv` / `salla-hidden_draft.csv` — مسودات (draft/hidden) فقط.
- `csv-images_csv.csv` — خريطة SKU → رابط الصورة.
- `pack.json` + `summary.json` مع `checksum`.
- `REPORT-fixes.md` — تقرير المنتجات المحجوبة وجاهزية القنوات.

## البوابات
لا تُفتح أي كتابة تجارية فعلية ما لم تكن كلها OPEN:
`COMMERCIAL_PUBLISH_GATE`, `PRODUCT_EVIDENCE_GATE`, `BATCH_COMMERCIAL_PUBLISH_GATE`, `COMMERCIAL_CATALOG_LIVE=true`.
الخطوة التي لا يمكن تنفيذها هنا: فحص `gate-probe.pmcosmetics.com` (لا يوجد اتصال شبكة في
بيئة التشغيل)، فيُشغَّل `scripts/test-gate.mjs` و`scripts/start.mjs` على مضيف Railway/Vercel.

## البيانات
`data/products.csv` بيانات تجريبية (fixtures) — استبدلها بتصدير الكتالوج الحقيقي بنفس الأعمدة.
