# مراجعة رسائل وحسابات البريد — ما أُصلح

**التاريخ:** 2026-12-11 · **الفرع:** `contact/master-number-01277981581` (PR #7)
**بوابة النشر:** CLOSED طوال الوقت — لم يُنشر ولم يُدمج شيء.

## 0. الخلاصة في ثلاثة أسطر

1. **«الرسائل» لا وجود لها في المستودع.** لا كود يقرأ بريدًا: صفر IMAP، صفر Gmail API، صفر SMTP.
   الموجود خمس مسودات أُنشئت في الصندوق الأساسي بلا عنوان مستلم، موثّقة في
   `docs/operations/UNIFIED-AUDIT-2026-11-01.md`. **الوارد مجهول — وليس فارغًا.** الفرق بين
   الجملتين هو كل الفرق.
2. **الحسابات كانت ستة، والملفات تعرف أربعة.** صُلحت الملفات الثلاثة التي كانت تنقص،
   وأُضيف حارس يمنع تكرار النقص.
3. **ادعاء ملكية GitHub كان خاطئًا.** القياس أعطى جوابًا مخالفًا للسجل، فصُحّح السجل ليطابق
   القياس، لا العكس.

## 1. حساب GitHub: الادعاء لم يصمد

`docs/APPLE-BUSINESS-AND-THE-FIVE-EMAILS-AR.md` كان يقول إن `pmcosmeticshub@gmail.com` هو
**مالك منظمة `PMCOSMETICSHUB`**، وإن `shukrypeter79-max` «عنده 3 مستودعات كلها forks —
مفيش صلاحية دفع على المنظمة».

| ما قِيس اليوم بـGitHub API | النتيجة |
|---|---|
| المنظمة `PMCOSMETICSHUB` | id `316262186`، أُنشئت 2026-08-12 |
| أعضاء المنظمة بأدمن | **اثنان**: `shukrypeter79-max` و`shukrypeter102-arch` |
| المتعاونون على المستودع | الاثنان `admin: true` |
| التوكن الحالي | يعمل بحساب `shukrypeter79-max` |
| مؤلفو الكوميتات | `shukrypeter102@gmail.com` → `shukrypeter102-arch`، **1014 كوميت** |
| البحث عن حساب بالبريد | **404 لكل الستة**، حتى للاثنين المعروف أنهما حسابان حقيقيان |

**الاستنتاج:** البحث بالبريد **لا يصلح دليلًا** — أعطى 404 لعنوانين نعلم يقينًا أن لهما حسابًا.
القياس الذي يصمد هو **تأليف الكوميتات**، وهو يشير إلى **عنوان واحد**: `shukrypeter102@gmail.com`.
ولا توجد طريقة متاحة هنا تُثبت أي عنوان **يملك** المنظمة؛ فلم أكتب أن أحدًا يملكها، بل كتبت ما
قيس: حسابان بشريان بأدمن، والتأليف لواحد منهما.

| الملف | قبل | بعد |
|---|---|---|
| `config/gmail-registration-hub-2026-10-03.json` | مالك GitHub = `shukrypeter79@gmail.com` | `shukrypeter102@gmail.com` + تعليل وحدود الدليل |
| `config/account-integration-matrix.json` | 4 حسابات | 6 + `identityEvidence` يحمل القياس |
| `config/store-platform-account-registry.json` | `accountEmail` واحد | `adminEmails` = الاثنان، وملاحظة تمنع قراءته كمالك واحد |
| `config/platform-identity.json` | «ownership unconfirmed in every config file» | GitHub محسوم بالقياس، Railway مجهول صراحةً |

## 2. الستة إيميلات

| العنوان | كان في المصفوفة | دخول | الوضع بعد التصحيح |
|---|---|---|---|
| `shukrypeter79@gmail.com` | ✅ | ✅ | الأساسي — Shopify، Windsor، Google Ads، Google Business، Take App |
| `shukrypeter102@gmail.com` | ✅ | ✅ | الهندسة — GitHub (بالتأليف)، Notion، Windsor، Railway (غير مؤكد) |
| `shukrypeter72@gmail.com` | ✅ | ❌ | باك أب، عضو Notion |
| `petershukry67@gmail.com` | ✅ | ❌ | باك أب، عضو Notion |
| `pmcosmeticshub@gmail.com` | ❌ **أُضيف** | ❌ | مالك البيانات (العميل، الدفتر، الأسعار) — لا خدمة مُثبتة عليه، فلا أدمن |
| `petershukry622@gmail.com` | ❌ **أُضيف** | ❌ | حساب أجهزة Apple فقط |

كل حساب يحمل الآن `loginAllowed: true/false` صريحًا، مطابقًا لـ`config/auth-identity.json`.

## 3. الحارس الجديد `check_account_registry`

في `ops/check_config_consistency.py`. ستة فحوص، كل واحد منها كان عيبًا حيًّا أو كان سيصير عيبًا:

1. كل حساب يقول **هل يجوز له الدخول**، بقيمة منطقية صحيحة.
2. `loginAllowed` يطابق `auth-identity.json` **في الاتجاهين**.
3. **أي عنوان تذكره أي ملف هوية يجب أن يكون حسابًا في المصفوفة.** هذا هو نصف الفحص الذي
   كان ليمسك العيب وحده: `pmcosmeticshub@gmail.com` مذكور كمالك ثلاث عائلات بيانات وغير موجود
   في أي قائمة دخول — أي أنه كان يمكن **حذفه** من المصفوفة ويبقى كل شيء أخضر.
4. لا يخدم Matrix وregistration-hub جهةً واحدة بعنوانين.
5. ادعاء الملكية لا يمر بلا `identityEvidence` يحمل القياس وتاريخه.
6. لا عنوان مكرر، ولا حساب بلا دور.

**استثناء مقصود:** `config/estate-census-*.json` خارج مسح العناوين، لأن أحد أسماء الملفات فيه
هو `vercel-recovery-codes-<address>.txt`، والمسح الخام يقرأه عنوانًا سابعًا **غير موجود**.
فحص يخترع عنوانًا فحص سيُعطّله أحد بعد أسبوع.

**الإثبات:** `ops/test_config_guards.py` صار **22/22** بدل 15. سبع حالات جديدة، ست منها تخريب
متعمّد يفشل كما يجب، والملفات الحقيقية تمرّ.

## 4. باقي الحراس — أُعيد تشغيلها على الشجرة المعدّلة

| الحارس | النتيجة |
|---|---|
| `check_config_consistency.py` | exit 0 — كل الملفات متوافقة |
| `test_config_guards.py` | exit 0 — 22/22 |
| `check_verified_claims.py` | exit 0 — كل ادعاء يسمّي حارسًا موجودًا |
| `check_approved_numbers.py` | exit 0 — سياسة الرقم الواحد سليمة |
| `check_master_controller.py` | exit 0 — رقم تحكم واحد |
| `scripts/audit_config_numbers.py` | exit 0 |
| `scan_stray_numbers.py` | exit 0 — 364 ملفًا، صفر رقم غير قانوني |
| `check_no_credentials.py` | exit 0 — 693 ملفًا، صفر سرّ |
| `check_walk_consistency.py` | exit 0 — كل walk خاص معلَن بسببه |
| `check_merchant_pii.py` | exit 0 — `violations=0 allowed=168 third_party=3` |
| `verify_logo_hash.py` | exit 0 — MATCH |
| `build_estate_report_ar.py` · `build_inventory_ar.py` | exit 0 — أُعيد توليد التقريرين |

هذا مهم لأن الدورة السابقة فشلت في CI **ثلاث مرات** لأن حراسًا تقرأ `config/` لم تكن تعرف
ملفًا جديدًا. هذه المرة لم يُضَف ملف `config` جديد، ومع ذلك شُغِّل كل حارس يقرأها.

## 5. ما لم أفعله، عن قصد

- **لم أوسّع قائمة الدخول.** `pmcosmeticshub@gmail.com` بقي مرفوضًا، لأن
  `doNotExpandAuthAllowlistAutomatically: true`، ولا قياس يجعله أحق بالدخول من غيره.
  الصلاحية وسيلة لا تشريف. قل «افتحه» وأفتحه مع تحديث الحارس في نفس الكوميت.
- **لم ألمس `docs/APPLE-BUSINESS-AND-THE-FIVE-EMAILS-AR.md`.** وثيقة مؤرَّخة تحكي ما قيل
  وقتها؛ الصح أن يُصحَّح السجل الذي تقرأ منه الأنظمة. والتصحيح مسجَّل في `identityEvidence`:
  «القراءة السابقة لم تكن قابلة لإعادة الإنتاج ولا شيء يعتمد عليها الآن».
- **لم أفتح بوابة النشر، ولم أدمج PR، ولم أحذف تاريخًا.**

العوائق التي لا يحلّها كود في الملف المنفصل: `docs/ACCOUNTS-BLOCKERS-AR.md`.
