# PM COSMETICS HUB — Reference catalog pack (2026-10-09)

> **تحديث 2026-12-08:** الملفات الـ11 CSV في هذا المجلد (6 ملفات تصنيف +
> 5 أجزاء) **حُذفت بعد إثبات التكرار بالمحتوى**، وهي محفوظة كاملة في
> `data/references/alfouad-cosmetics-catalog/`:
>
> | كان | البقاء |
> |---|---|
> | `category-*.csv` (6) | `categories/*.json` — نفس مجموعة المنتجات 100% |
> | `unique-products-part-0{1..5}.csv` | `all-products.json` — 3,205 منتجًا، صفر فريد |
>
> التفاصيل: `docs/SESSION-REPAIRS-2026-12-08.md` — الاسترجاع من git عند
> `d7195a6`. هذا الملف باقٍ لأنه وصف المصدر لا بيانات مكررة.

## Contents
This branch contains six category files with **3,479 category rows** and deduplicated master files with **3,218 unique source products**.

- Category rows: العناية بالبشرة 1178 • العناية بالشعر 992 • العناية بالجسم 921 • العطور 178 • العناية بالأطفال 157 • الجمال الكوري 53
- Unique source IDs/keys after deduplication: 3218
- Extra cross-category appearances beyond the unique master: 261
- Products appearing in multiple categories: 258
- Products with conflicts in source name/SKU/image/price across categories: 0
- Missing reference image URL: 0
- Missing/zero reference price: 0
- Marked unavailable at the reference source: 990
- Potential out-of-scope/regulated products to review: 18

## Important data boundaries
- Source snapshot date: **2026-10-02**. Reference provider: Al Fouad Pharmacies.
- Price is a reference listing in EGP, not PM's confirmed retail price. Wholesale reference price is calculated as 70% of source list price; it is not an approved PM selling price.
- Source SKU is the reference retailer's SKU and **must not be treated as a PM SKU or GTIN**.
- Source availability describes the reference retailer only. Every row remains "reference only" until PM proves its own stock, cost, identity, saleable image rights, and compliance.
- Product images are supplied as URLs (not embedded image files). Check usage rights before commercial use.
- Potential medicines, supplements, hygiene devices and other out-of-scope products are flagged for review, not automatically approved.
- No Shopify publication or inventory changes were made by creating these files.

## Brand/contact reference
PM COSMETICS HUB • WhatsApp +20 120 315 1461 • Contact +20 120 315 1461 • WhatsApp: https://wa.me/201203151461 • Catalog: https://wa.me/201203151461 • Instagram: https://instagram.com/pm_cosmetics1

## Source links
- Source branch: https://github.com/Pmcosmetics/pmcosmetics-empire-11countries/tree/ref/alfouad-cosmetics-catalog-2026-10-02/data/references/alfouad-cosmetics-catalog/categories
- Catalog index: https://github.com/Pmcosmetics/pmcosmetics-empire-11countries/blob/main/data/references/alfouad-cosmetics-catalog/index.json
- Recheck source price and product photo on each row before buyer-facing use.
