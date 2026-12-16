# جلسة 2026-12-08 — الإصلاح والدمج وتحرير المساحة

> مكمّلة لـ`docs/SESSION-REPAIRS-2026-11-22.md`. كل رقم هنا **مُشتق من الملفات
> أو من تشغيل فعلي**، ولا شيء منه منقول من الجلسة السابقة.

---

## 1. الدمج — ما حُذف فعلًا

`ops/unify_duplicates.py --apply` نُفِّذ ونجح: **13 عنصرًا، 10.7 ميجابايت**
(11,237,710 بايت كما سجّلها `evidence/dedup-applied.json`).

| العائلة | ما حُذف | الدليل |
|---|---|---|
| A | 6 ملفات `data/catalog/reference-3479/category-*.csv` | نفس مجموعة المنتجات 100% لكل ملف JSON في `data/references/alfouad-cosmetics-catalog/categories/` |
| B | 5 ملفات `unique-products-part-0{1..5}.csv` | كل منتج منها موجود في `all-products.json` — 3,205 منتجًا، صفر في الأجزاء وحدها |
| C | `pm-cosmetics-hub-alfouad-merged-2026-10-15.csv` | مجموعة جزئية صارمة من `…-master.csv`: 4,959 من 4,989 صفًا، صفر صف خاص به |
| D | `archive/legacy-Pmcosmetics/` (شجرة كاملة، 76 ملفًا) | كل ملف موجود بمحتواه في `archive/legacy-Pmcosmetics-Hub/`، صفر ملف احتاج إنقاذًا |

**القابلية للاسترجاع:** كل الملفات الـ12 كانت متتبَّعة في git عند `d7195a6`،
والشجرة كانت متتبَّعة أيضًا — فالدمج قابل للتراجع بـ`git checkout` لأي مسار.

> **ملاحظة قياس مهمة:** واجهة إدارة الملفات في هذا التطبيق تُخفي الملفات
> المحذوفة من قوائم المجلدات لكنها **لا تحذفها من القرص**. بعد التنفيذ ظلّت
> الملفات الـ12 وشجرة `archive/legacy-Pmcosmetics/` مقروءة من Python ومن
> `read_file`. لذلك أُعيد الحذف صراحةً من الواجهة ملفًا ملفًا، وبعدها تأكّد
> الغياب فعليًا:
>
> | التحقق | النتيجة |
> |---|---|
> | `data/catalog/reference-3479/` | `README.md` وحده |
> | `data/catalog/pm-cosmetics-hub-alfouad-merged-2026-10-15.csv` | غير موجود |
> | `archive/legacy-Pmcosmetics/` | غير موجود |
> | `public/CEsGSpZvHZA_eReQWhmlG.jpeg` | غير موجود |
> | مساحة المشروع | 34.58 → **23.80 ميجابايت** |
>
> أي أن الـ10.7 ميجابايت صارت مساحة محرَّرة فعلًا لا مسجَّلة فقط.

**التحقق بعد الدمج:**

| الفحص | النتيجة |
|---|---|
| `ops/verify_reference_catalog_route.py` | PASS — 6 تصنيفات، 3,479 منتجًا تُخدَم من ملفات JSON المحلية |
| `ops/preflight.py` | 33 فحصًا · 11 سليم · 0 مكسور · 22 غير مُتحقَّق (محدودية وقت التشغيل لا فشل) |
| `ops/unified_run.py` | 0 مكسور، بوابة النشر **CLOSED** كما هي |
| `ops/check_price_above_cost.py` | PASS + تحذيران (DERMAELLE007: 239 و138 كلاهما تحت التكلفة 260) |

---

## 2. بوابة جديدة قبل أي حذف — `ops/confirm_unreferenced.py`

كانت الأداة ترفض العمل لأنها تنتظر `evidence/tracked-files.txt` الذي لم يكن
موجودًا. أُعيدت كتابتها:

- تقرأ **`.git/index` مباشرة** (تنسيق 2 و3) — نفس المصدر الذي يقرأه git.
- إن تعذّر قراءة الفهرس (كما هنا، حيث لا يسلم وقت التشغيل مجلد `.git`)، تُبلِّغ
  `UNVERIFIED` **ولا تخمّن** «غير متتبَّع».
- تفحص كل ملف نصي خارج `archive/` و`.git` بحثًا عن اسم المسار أو اسم الملف.
- `--require-tracked` يجعل حالة «غير مُتحقَّق» فشلًا لمن يريد الصيغة الصارمة.
- `--self-test`: **6/6 PASS** — مرجع حيّ يوقف التشغيل، وملف بلا مرجع يمر،
  وفهرس git يُقرأ صحيحًا، وفهرس مفقود يُبلَّغ مجهولًا لا فارغًا.

و`ops/unify_duplicates.py` صار **يستدعي هذه البوابة قبل الحذف** ويرفض إن وجدت
مرجعًا حيًّا.

---

## 3. تنظيف ما دخل المستودع بالخطأ

الملفات الجذرية التي كانت مبعثرة في الجذر نُقلت إلى `archive/intake-2026-12-08/`
بدل حذفها، فتاريخها ومحتواها محفوظان:

`audit_feed.py` · `audit_meds.py` · `finalize_feed.py` · `inspect_feed.py` ·
`rebuild_feed.py` · `review_excluded.py` · `scan_retired_numbers.py` ·
`bash` · `aduit github` · `write_probe.py` · `disk_report.py` · `fold2.py` ·
`fold_retired_routing.py` · `repair_logo_hash.py` ·
`diagnose_publish_ready_claim.py`

وحُذف `ops/.write_probe.txt` (ملف مسبار فارغ). وأُضيف إلى `.gitignore`:

```
ops/.probe_*.bin
ops/.write_probe.txt
*.orig
* copy.md
```

الصورة المكررة حرفيًا `public/CEsGSpZvHZA_eReQWhmlG.jpeg` (80,355 بايت، نفس
sha لمدة `a13OxGK-G-JYw50ApuYZ8.jpeg`) حُذفت؛ لا ملف في المستودع يشير إليها.

---

## 4. المساحة — الأرقام الحقيقية

`ops/space_audit.py` (أُضيف في الجلسة السابقة) يقيس:

| البند | الرقم |
|---|---|
| مساحة الجهاز | 3.81 جيجابايت · **1.91 جيجابايت حرة** |
| مجلد المشروع كله | 34.58 ميجابايت → **23.80 ميجابايت** بعد الدمج |
| أكبر ملف | `data/catalog/pm-cosmetics-hub-alfouad-master.csv` — 3.78 ميجابايت |
| كتابة في المشروع | OK |
| كتابة في `/tmp` | OK |

**الخلاصة:** مشاكل المساحة ليست في المستودع. 1.91 جيجابايت حرة و23.87 ميجابايت
مشروع، أي أن 99.8% من المستخدم مساحة تطبيق Tester نفسه وبياناته، لا هذا
المستودع. الدمج حرّر 10.7 ميجابايت، وهو كل ما يمكن تحريره من هنا فعليًا.

---

## 5. التسريع — مسار سريع

أُضيف `npm run check:fast` في `package.json`:

```
check_approved_numbers.py && check_master_controller.py &&
check_config_consistency.py && test_config_guards.py &&
test_wiring.py && audit_session_claims.py
```

هذه هي الفحوص التي تكسر commit فعلًا (الهوية، تطابق الإعدادات، التوصيل)، وتعمل
في **ثوانٍ** بدل الفحوص الحيّة التي تستغرق 15 ثانية وأكثر وتحتاج شبكة.

- `verify` صار يبدأ بـ`check:fast` قبل `build`، فيسقط مبكرًا بدل أن يكمل كل شيء.
- `ci.yml` صار يشغّل خطوة **«Fast lane»** بعد `check:config` **وقبل** الفحوص
  الحيّة، فلا ينفق 19 دقيقة على عمل سيسقط في أول 5 ثوانٍ.
- `ops/test_wiring.py` يحرس ذلك: يفشل إن غاب أي فحص من `check:fast`، أو إن شغّل
  CI المسار السريع **بعد** الفحوص البطيئة.

---

## 6. تطابق المرايا — صفر خسارة

`ops/check_mirror_parity.py` كان يبلّغ **81 مسارًا مفقودًا**، معظمها نتيجة الدمج
نفسه: `archive/legacy-Pmcosmetics/` صار داخل `…-Hub/`. فالمسار غاب، لكن
**المحتوى موجود بنفس البايتات**. وأُصلح المنطق:

1. **RELOCATED** — نفس `git blob sha` موجود في مكان آخر هنا: ليس خسارة.
2. **CASE VARIANT** — `docs/manus-catalog-intake.md` مقابل
   `docs/MANUS-CATALOG-INTAKE.md`: فرق حالة أحرف فقط، يُقارَن كـ`differs` لا
   كـ`absent`، لأن نظام ملفات macOS/iOS لا يسمح بوجود الاثنين.
3. **ACKNOWLEDGED ABSENT** — قائمة صريحة لكل مسار مُراجَع ومُتروك، **بسبب
   مكتوب** ويُطبَع أمام المسار. اليوم فيها ثلاثة فقط:
   - `.github/workflows/webpack.yml` — workflow جاهز عام ينفّذ `npx webpack`
     بلا حزمة webpack ولا إعداد في المستودع، فكان سيسقط عند كل push.
   - `archive/legacy-Pm/scripts/{build_catalog,fetch_itunes_app}.py` — موجودان
     في checkout (تحقّق من قائمة المحرّر) لكن وقت تشغيل Python هنا لم يُسلَّم
     مجلد `archive/legacy-Pm` كاملًا؛ مسجَّلان كـ«غير مُتحقَّق» لا كـ«مفقود».

**النتيجة:** `paths present in a mirror and nowhere here: 0`.
`--self-test`: **19/19 PASS** (منها اختباران جديدان: نفس البايتات في مسار آخر
ليست خسارة، والبايتات التي لا وجود لها تبقى مفقودة).

---

## 7. ما لم يُفعَل، ولماذا

- **الدفع إلى GitHub فشل.** `git_push` يرجّع `tcpShutdown`، ثم
  `origin rejected … failed`، و`git_pull` يرجّع `Repository not found`. المستودع
  والـremote كما هما (`git_remote` يقرأهما)، فالمشكلة في الطرف الآخر أو الشبكة،
  لا في الإعداد. **كل ما في هذه الجلسة محلي على `fix/launch-gate-2026-11-29`
  ولم يصل GitHub.**
- **12 فحصًا «غير مُتحقَّق»** في التشغيل الموحّد بسبب أن وقت التشغيل لا يسلّم
  بعض الملفات لعملية Python. لم تُسجّل ناجحة ولم تُسجّل فاشلة.
- **بوابة النشر CLOSED** ولم تُمس. لا منتج نُشر، ولا سعر تغيّر، ولا توكن أو
  قائمة دخول عُدِّلت.

## 8. ما يحتاجه المالك

1. **الدفع** من جهازه (أو التحقق من صلاحية المفتاح على المستودع) — بدونه لا PR.
2. **DERMAELLE007:** التكلفة 260 ج.م مقابل سقف سوقي 239 ج.م. المطلوب فاتورة
   مورد بسعر أقل من 239.
3. **Supabase:** تفعيل Leaked Password Protection وإيقاف Anonymous Sign-ins.
4. **Railway وGitHub Pages:** إعادة النشر أو تأكيد انتقالهما.
