# إصلاحات الجلسة — 2026-11-20

> **تحديث 2026-11-24 — هذا الملف تاريخي في جزئه المالي.** السجل لم يعد `Publish-Ready` بل **`BLOCKED_COST`**: الصورة الرسمية نُزِّلت وتحققت ببصمة sha256، فزال حاجز الصورة، لكن ظهر حاجز أخطر — سعر المتجر الرسمي للعلامة نفسه **239 EGP**، أي أن التكلفة 260 تتجاوز سقف السوق. لذلك حساب «هامش 30% = 338 ج» أدناه **لم يعد صالحًا**: 338 أعلى من سعر العلامة الرسمي. التفاصيل الحالية في `evidence/DERMAELLE007/MISSING-EVIDENCE-AR.md`.

## الاكتشاف الأهم: «جاهز للنشر» لا تصدّقه قواعد المستودع

`DERMAELLE007` كان مصنَّفًا في السجل **Publish-Ready**، لكن عند تطبيق قواعد المستودع نفسها (`BR006`–`BR009`) عليه:

```
BR001 GTIN evidence          -> satisfied
BR006/7/8/9 publish evidence -> BLOCKS: primary image must be FULLY_VERIFIED
```

**السبب:** `scripts/validate_product_evidence.py` لا يفحص أدلة النشر إلا عندما `publishable=true`، والبوابة `CLOSED` — فالقواعد لا تُنفَّذ أبدًا. التصنيف «جاهز» **لم يُختبر قط**.

**الأثر:** لو فُتحت البوابة قبل إصلاح الأدلة، لظهرت الفجوة في الإنتاج مباشرة.

**الأداة:** `python3 ops/diagnose_publish_ready_claim.py` — تشخيص لا بوابة، تُخرج 0 دائمًا وتطبع النتيجة.

## الخطر المالي: كل الأسعار المرصودة تحت التكلفة

| السعر | التكلفة | الخسارة/وحدة | عند بيع 48 |
|---|---|---|---|
| 239 ج | 260 ج | **−21 ج** | **−1,008 ج** |
| 138 ج | 260 ج | **−122 ج** | **−5,856 ج** |

لا يوجد سعر معتمد (`approved_price_egp: null`). الحارس `ops/check_price_above_cost.py` يمنع أي سعر معتمد ≤ التكلفة، ويحذّر من الأسعار المرصودة غير المعتمدة دون تلوين CI بالأحمر كذبًا.

الهامش 30% يضع السعر عند **338 ج** — وهو رقم كان مقبولًا قبل معرفة سقف السوق، وأصبح اليوم أعلى من سعر العلامة الرسمي 239 ج، فلا يجوز اعتماده.

## ما أُنشئ

| الملف | الغرض |
|---|---|
| `evidence/DERMAELLE007/evidence-record.yaml` | سجل أدلة كامل يطابق المخطط v3.1 — **مرّ بالمدقّق** |
| `evidence/DERMAELLE007/MISSING-EVIDENCE-AR.md` | الفجوات الأربع بالأرقام |
| `ops/check_price_above_cost.py` | يمنع النشر تحت التكلفة |
| `ops/test_price_guard.py` | يثبت الحارس يفشل فعلًا (٨/٨) |
| `ops/test_evidence_record.py` | يتحقق من GTIN والسكيمة وقاعدة `null` آليًا |
| `ops/test_evidence_negative.py` | يثبت رفض GTIN مُحرَّف |
| `ops/test_wiring.py` | يثبت الربط بـ`verify` وCI |
| `ops/diagnose_publish_ready_claim.py` | يكشف فجوة التصنيف |

## ما أُصلح في الدورة

- `package.json`: أُضيف `check:price`، ورُبط بـ`verify`.
- `.github/workflows/ci.yml`: أُضيفت خطوة «Verify no price sits at or below cost» (١٤ خطوة).

## ما كان مُصلَحًا سلفًا ولم أعده

`package-lock.json` صار متتبَّعًا، `tmpcheck/` مهمَلًا، `fix/**` في مشغّلات CI، `verify-evidence.mjs` و`audit_config_numbers.py` مربوطين. العيوب التي رصدتها في تحليل سابق لم تكن قائمة.

## نتيجة الفحوص بعد التعديل (منفَّذة فعليًا)

| الفحص | النتيجة |
|---|---|
| `scripts/validate_product_evidence.py` | **PASS** — ٤ عقبات، `publishable=false` |
| `tmpcheck/port_full_validate.py` (سلسلة `validate` كاملة) | **PASS — ٠ فشل** |
| `ops/check_approved_numbers.py` | **PASS** |
| `ops/check_config_consistency.py` | **PASS** — ٧٣ سجلًا، بوابة CLOSED |
| `ops/scan_stray_numbers.py` | **PASS** — ٢٥٤ ملفًا، صفر تسريب |
| `scripts/audit_config_numbers.py` | **PASS** |
| `ops/check_control_panel_fresh.py` | **PASS** — ٤ أسطح، ٢٣ قناة، ٩ عوائق |
| `ops/check_price_above_cost.py` | **PASS** + تحذيران |
| `ops/test_price_guard.py` | **PASS — ٨/٨** |
| `ops/test_evidence_record.py` | **PASS** |
| `ops/test_evidence_negative.py` | **PASS** |
| `ops/test_wiring.py` | **PASS** |

## ما لم يُفعل (مقصود)

- لم تُفتح بوابة النشر.
- لم يُنشر منتج ولم يُكتب على أي منصّة.
- لم يُختلق رقم فاتورة ولا سعر ولا بصمة صورة.
- لم يُلتزَم (commit) شيء ولم يُدفع — التغييرات في العمل فقط.
