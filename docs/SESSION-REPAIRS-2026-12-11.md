# جلسة 2026-12-11 — تشغيل كل ما هو قابل للتشغيل، وإصلاح قارئين لحقيقة واحدة

> مكمّلة لـ`docs/SESSION-REPAIRS-2026-12-08.md`. كل رقم هنا **مُشتق من تشغيل
> فعلي** على نفس الالتزام المشحون، ولا شيء منه مقدَّر أو منقول.

**نقطة الاستئناف (اقرأ هذا أولًا):**

| | |
|---|---|
| الفرع | `contact/master-number-01277981581` |
| HEAD | `85cf3556ff855a540ddbdd9e3319bc1552638a58` |
| PR | **#7** → `review/launch-gate-2026-12-10` (لم يُدمج) |
| CI | `48823396456` = **success** |
| بوابة النشر | **CLOSED** — لم تُمسّ |
| الخطوة التالية | قرارك: إضافة `npm run failures` إلى `ci.yml` (انظر §7) |

---

## 1. ما طُلب

«إصلاح وتشغيل كل ما هو قابل للتشغيل.»

المقصود العملي: لا تُبلّغ عن عطل قبل أن تُشغّل، ولا تُسمِّ شيئًا عطلًا قبل أن
تقرأ ما يقوله عن نفسه.

## 2. ما شُغِّل فعلًا: 66 ملف بايثون

شغّلت **كل** ملف `.py` في المستودع على شجرة نظيفة، مع `jsonschema` و`yaml`،
ومع تسجيل وحدة `__main__` حقيقية كي يجمع `unittest` حالاته.

| النتيجة | العدد | معناها |
|---|---:|---|
| خرج ٠ | **٥٨** | تعمل وتقول ما فعلت |
| خرج ٢ | ٢ | أداة تحتاج وسيطًا (تصميمها، ليست عطلًا) |
| غير مقروء من هنا | ٣ | تحتاج منصة لا تُقرأ من هذا الوقت |
| **عطل حقيقي** | **١** | مُصلَح في هذه الجلسة |
| مستبعَد بقصد | ٢ | `write_probe` يكتب ملفًا بقصد الاختبار |

الملفان `ops/test_evidence_negative.py` و`ops/test_evidence_record.py` كانا
يفشلان عندي بسبب `jsonschema` غير المحمَّل، و**يمرّان** بعد تحميله. أي أن الفشل
كان في القياس لا في المقيس.

## 3. العيب الأول: قاعدة واحدة بقراءتين

`config/gate-absent-scripts.json` يسجّل ستة سكربتات تُسمّيها البوابة ولا
يحتويها المستودع، ولكل واحد `reason` و`closesWhen`.

- `ops/preflight.py` **يقرأه**، ويصنّف الغياب المُعلَن `UNVERIFIED`، و
  `--self-test` عنده يثبّت ذلك.
- `ops/failure_ledger.py` **لم يكن يقرأه**. فكان يرى كل سكربت غير موجود على
  القرص ويقول `ABSENT_SCRIPT / DEFECT`.

**المقيس قبل:** `FAIL: 5 real defect(s) to fix` — عن عمل لا وجود له، وهو نفس
الأربعة/الخمسة التي قال `preflight` عنها `[SKIP] … declared absent … with a
reason and what closes it`.

نفس هذا المستودع يوثّق في `config/failure-roots.json` أنه دفع ثمن هذا مرة:
«one runner called a missing module a failure while another called it unverified
… for the same fact, at the same moment». كان الـledger هو القارئ الأخير الذي
لم يسأل.

**الإصلاح:** `load_absent()` تقرأ السجلات، والغياب المُعلَن صار
`ABSENT_DECLARED / ENVIRONMENT` مع `reason` و`closesWhen` ظاهرين تحت
«NOT OURS». الغياب غير المُعلَن يبقى `DEFECT` — **التسجيل ليس طريقة للتهرّب.**

ثلاث حالات `--self-test` جديدة تثبّت الوجهين:

| الحالة | النتيجة |
|---|---|
| سكربت ناقص **مُعلَن** | ENVIRONMENT، لا عمل |
| نفس السكربت **بلا إعلان** | DEFECT، لا يُعفى |
| سجل «غياب» يشير إلى ملف موجود | فشل — السجل الذي يعيش أطول من فجوته |

**المقيس بعد:** `PASS: 16 case(s) hold` و
`PASS: no real defect in this measurement — and 7 check(s) this runtime could
not run are counted as unproven, not as passed`

## 4. العيب الثاني: سبب لا تعرفه أي قاعدة

`ops/preflight.py` سجّل لفحص «live routing flags» السبب:

> `the check exited 0 but reported it could not verify`

والفحص سليم: طبع سبع رايات، واحدة `PASS` وست `[SKIP]` كل واحدة تقول **أي**
منصة لم تُقرأ ولماذا (OLX يحتاج دخول بائع، سنابشات Business، واتساب تسجيل
دخول…). لكن `config/failure-roots.json` لم يكن فيه نمط يطابق الجملة، فوقع في
`unmatchedBecomes` ← `UNEXPLAINED / DEFECT`.

**الإصلاح قرار لا كود:** قاعدة `SELF_DECLARED_UNVERIFIED` نوعها `ENVIRONMENT`،
**مُدرجة أولًا** لأن `firstMatchWins: true` يحترم ترتيب الإعلان.

لماذا هذا ليس تهاونًا: لو جعلناها `DEFECT` لبقيت رايات واتساب وOLX وسنابشات
وتيليجرام «عملًا» أبديًّا لا يُغلقه كود؛ ولو حذفنا السجل لاختفت الفجوة من
التقرير. القاعدة تسمّيها وتُبقيها مرئية حتى تُقرأ منصتها.

## 5. الحالة النهائية المقيسة

على شجرة نظيفة بعد مسح كل ما حملته التشغيلات السابقة:

```
preflight: 40 checks · 33 PASS · 0 FAIL · 7 SKIP
unified:   43 ok · 9 unverified · 0 broken
ledger:    REAL WORK (0) · NOT OURS (7) · exit 0
```

والـ٧ التي لم تُتحقَّق هي **بالاسم**: ستة سكربتات مُعلَنة الغياب في
`config/gate-absent-scripts.json`، و`check_live_routing_flags` الذي لم يرصد
إلا واحدة من سبع.

## 6. ثلاثة انهيارات كانت في القياس، لا في المقيس

أذكرها بالاسم لأن أرقامًا سابقة كانت ستُقرأ كعطل في المستودع:

1. **`repo_scan` بقي في `sys.modules`** من شجرة استُخرجت قبلها ←
   `check_wa_links` رمى `ValueError` عن مسار `/tmp/clean1/…` غير موجود. بعد مسح
   الوحدات: `PASS`، و`preflight` صار **0 FAIL**.
2. **`exec` في قاموس مجرّد** ← `unittest` طبع `NO TESTS RAN` لأنه يقرأ
   `sys.modules['__main__']`. بعد تسجيل وحدة حقيقية: كل الحالات `OK`.
3. **شيم `argparse` كتبته أنا** (لأن Pyodide يحذف `argparse` من المكتبة
   القياسية) كان يتجاهل `default`، فأعاد `None` لـ`args.target` وكسر
   `find_margin_products.py` و`first_sale_path.py` بـ
   `TypeError: '<' not supported between 'int' and 'NoneType'`. بعد أن صار
   يحترم `default`: الأول `[UNVERIFIED]` حسب تصميمه، والثاني `exit 0`.

## 7. ما لم يُفعَل — ولماذا (هذا ما نكمل منه)

### ٧.١ `package.json` يشير إلى ستة ملفات غير موجودة

لم أُصلحه لأنه قرارك: كل هدف إمّا يُكتب أو يُحذف من `package.json`.

| الهدف | يُستخدم في |
|---|---|
| `ops/check_storefront_discoverable.py` | `check:discoverable` |
| `ops/sale_kit.py` | `kit`, `kit:verify` |
| `ops/sync_logo_hash.py` | `check:brand:strict` |
| `ops/unify_brand_surface.py` | `brand:unify` |
| `ops/viability_model.py` | `plan:viability` |
| `scripts/scan_numbers.py` | `check:numbers` |

**النتيجة المباشرة:** `npm run verify` يستدعيها كلها، فلا يمكن أن يمرّ اليوم
بأي حال. الـCI أخضر لأنه يشغّل `ops/unified_run.py` لا `verify`.
**هذا هو أول شيء سيجعل CI أحمر لو أُضيف `verify`.**

### ٧.٢ الـCI لا يشغّل الـledger

`.github/workflows/ci.yml` لا يذكر `ops/failure_ledger.py` إطلاقًا. فـCI الأخضر
يُثبت أن بقية المستودع لم ينكسر، **لا** أن الـledger يصنّف بصدق. دليله الوحيد
`--self-test` (16 حالة، أُعيد تشغيله على الالتزام المشحون).

**السؤال المعلَّق عليك:** أُضيف `npm run failures` إلى `ci.yml`؟ أنا لم أضفه
لأنه يغيّر ما يدخل البوابة.

### ٧.٣ `ops/run_brand_guards.py` لا يعمل من هنا

`[Errno 138] emscripten does not support processes` — يحتاج `subprocess`.
يعمل على CI/محلي، وهذا حدّ بيئة لا عيب كود.

### ٧.٤ ملفات `.mjs`

`npm run build` و`validate` و`test` تحتاج Node، ولا Node هنا. الـCI يشغّلها
ويمرّ، فهذا مُغطّى هناك.

## 8. ما تغيّر في هذه الجلسة

| ملف | blob | التغيير |
|---|---|---|
| `ops/failure_ledger.py` | `5f68232fab04` | يقرأ `gate-absent-scripts.json`؛ +٣ حالات self-test |
| `config/failure-roots.json` | `6eb132474ce8` | + قاعدة `SELF_DECLARED_UNVERIFIED` أولًا |
| `docs/REPAIR-2026-12-11-AR.md` | `b81649e13db0` | تقرير الإصلاح الكامل |

الالتزامات في هذه السلسلة: `2b503d2` (الإصلاح) ثم `85cf355` (حدود التقرير).

## 9. ما تحتاجه أنت — ولا يحتاجه كود

1. **قرار §٧.١**: الستة أهداف في `package.json` — تُكتب أم تُحذف؟
2. **قرار §٧.٢**: `npm run failures` في CI؟
3. **دمج PR #7** أم إبقاء البوابة مغلقة؟ (البوابة لم تُمسّ.)

**لا شيء نُشر، ولا سعر تغيّر، ولا توكن أو قائمة دخول عُدِّل.**
