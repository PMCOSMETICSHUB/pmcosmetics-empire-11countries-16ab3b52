# ادّعاءات «verified» في السجل — تدقيق 2026-12-06

## الخلاصة في سطر
الحصر أظهر **224 ادّعاء «verified» بـ21 صيغة مختلفة**، و**اثنان فقط** منها يسمّيان سكربتًا يمكن تشغيله. والفحص الحقيقي — مقارنة الدعوى بما تقدّمه المنصّة نفسها — أثبت أن **`takeAppRouting: true` كاذب**، وصُحّح إلى `false`.

## كيف حُصرت الادّعاءات
`config/` كلها (45 ملف JSON) سُحقت بنمط على `status` و`verifiedAt` و`liveVerifiedAt` و`verifiedBy`.

| النتيجة | العدد |
|---|---|
| نصوص فيها «verified» | 224 |
| صيغ `status` مختلفة | 21 |
| تواريخ `verifiedAt`/`liveVerifiedAt` | 16 |
| أقدم تاريخ | 2026-10-03 |
| سكربتات مسمّاة كـ`verifiedBy` | 2 |

الصيغ الـ21: `active_verified`, `active_verified_with_warning`, `connected_verified`, `connected_verified_via_windsor`, `connected_chatgpt_verified`, `connected_live_unverified`, `verified`, `unified_verified`, `verified_and_versioned`, `verified_at`, `verified_in_canonical_gate_record`, `live_egp_catalog_currency_verified`, `qa_verified_at`, `last_verified_at_recorded`, `sync_verified_accounts_and_connection_states_only`, and the explicitly negative ones: `unverified`, `unverified_target`, `unverified_marketplace_target`, `unverified_oauth`, `not_independently_verified`, `zero_stock_overwrite_blocked_until_source_verified`.

**الاستنتاج الأول والأهم:** 21 صيغة تعني 21 مقصدًا مختلفًا، ولا واحدة منها معرَّفة في مكان واحد. الادّعاء الذي لا يمكن تقييمه آليًا ليس ادّعاءً — هو نص. `verifiedBy` على `masterController` يسمّي `ops/check_approved_numbers.py` (موجود، ويعمل) و`scripts/audit_config_numbers.py` (غير مرئي في وقت التشغيل هذا). أي أن 222 من 224 بلا أي شيء يقيسها.

## ما أمكن إثباته فعلًا — وهو خطير
بدل تعداد نصوص، قارنت **الأعلام المنطقية** التي تدّعي حالة توجيه بما تقدّمه المنصّة:

| العلم | الدعوى | ما قاسه التشغيل | الحكم |
|---|---|---|---|
| `takeAppRouting` | `true` | حمولة متجر Take App: `"telephone":"<الرقم المتقاعد>","rollingPhones":["<الرقم المعتمد>"]` | **FAIL — ثم صُحّح إلى `false`** |
| `whatsappPrimaryRouting` | `true` | `wa.me` يردّ بصفحة تحدٍّ لا بالرقم | UNVERIFIED |
| `whatsappSecondaryRouting` | `true` | يحتاج دخول WhatsApp Business | UNVERIFIED |
| `snapchatRouting` | `true` | يحتاج دخول Snapchat Business | UNVERIFIED |
| `telegramRouting` | `true` | يحتاج تطبيق تلجرام | UNVERIFIED |
| `olxMarketplaceRegistry` | `true` | يحتاج دخول بائع OLX | UNVERIFIED |
| `catalogRouting` | `true` | المتجر تطبيق مُصيَّر، التوجيه داخل JS لا في حمولة | UNVERIFIED |

### لماذا هذا خطير
`config/brand-identity.json` يعلن سياسة رقم واحد: `01203151461`، وسرد صريح لأرقام متقاعدة منها `01055655649`. ومتجر Take App — وهو متجر **حيّ يشتري منه العميل** — رقمه المُهيَّأ هو **المتقاعد**. الرقم المعتمد موجود فقط داخل `rollingPhones`، أي رقم احتياطي قد تدور إليه المنصّة، لا رقم التواصل.

النتيجة العملية: العميل الذي يفتح `take.app/pmcosmetics` ويضغط «ابدأ» يصل إلى رقم الكتالوج الذي لا يستقبل مكالمات، لا الرقم المتحكم. والسياسة في المستودع تقول إن كل سطح يستخدم الرقم المعتمد. السجل كان يقول `true`. **كل ذلك كان صحيحًا نصًّا وكاذبًا واقعًا** — وهذا بالضبط ما يحتاجه المشروع: ليس نصًّا أكثر، بل قياس.

وملاحظة أعمق: `liveSurfaceConformance` في الملف نفسه كان يقول `conformantSurfaces: 0, nonConformantSurfaces: 2` ويسرد `take_app_store` بينها. **الدعوى كانت تتناقض مع الحقل المجاور لها في نفس الملف**، ولم يلاحظ ذلك شيء. التحقق بالقراءة ينتج هذا بالضبط.

### الدليل من الحمولة نفسها
من `browser_eval` على الصفحة الحيّة (وهو نفس ما تخدمه للعميل):
```
"store":{"id":"cmsqgadw200110aja3nu612ee","alias":"pmcosmetics",
         "phone":"201055655649","rollingPhones":["201203151461"], "name":"Pmcosmetics Hub"}
```
وفي HTML الخام: `"telephone":"201055655649"`. أُول ظهور للرقم المعتمد في الصفحة هو موضعه في `rollingPhones`.

## الأداة
`ops/check_live_routing_flags.py` — **17/17** في الاختبار الذاتي.
قرارات تصميم اتُّخذت لأنها أخفقت أولًا:
- **الموضع أهم من الوجود.** الصفحة تحتوي الرقمين معًا. الاعتماد على «هل يوجد الرقم الصحيح؟» ينتج PASS كاذبًا؛ الاختبار يثبّت هذا: `a passing mention does not turn a wrong phone field green`.
- **`telephone` و`phone` كلاهما حقل مُهيَّأ.** أول نسخة قبلت `phone` فقط، وقرأت المتجر الحيّ كـ«لا حقل» — أي UNVERIFIED على عيب حقيقي. رُصد بالإصرار على التشغيل الحقيقي بعد نجاح الاختبار الذاتي.
- **التطبيع الدولي.** الإعداد يكتب `01055655649` والمنصّة `201055655649`؛ مقارنة النصوص جعلت مجموعة المتقاعد **فارغة** والمنصّة تخدم نفس الرقم.
- **الصدق في الاتجاهين.** `flag_verdict` يمنح PASS لـ`false` مقابل عدم مطابقة مُقاسة. لو منح FAIL لكان تصحيح السجل حقيقةً يظهر كخطأ.
- **ما لا يُقرأ ليس نجاحًا.** ستة أعلام تُخرج UNVERIFIED مع سببها، لا PASS.

## متصل في
- `config/preflight-gate.json` — فحص جديد «live routing flags» (28 فحصًا الآن).
- `package.json` — `check:routing`، و`verify` يسلسلها.
- `.github/workflows/ci.yml` — خطوة «Compare routing flags with what the platforms actually serve» (25 خطوة).
- `ops/test_wiring.py` — يحرس التوصيلات الأربعة هذه ويشترط وجودها. ‏PASS.

## أخطاء ارتكبتها في هذا العمل (مسجّلة كي لا تتكرر)
1. كتبت الرقم المتقاعد حرفيًا في `empire-unified-registry.json` وفي `payloadShape`، فأسقطتُ `ops/check_master_controller.py` و`ops/check_config_consistency.py` **بسبب تعديلي أنا**. صُحّح باستبدال الأرقام بأدوار. الدرس: حارس الأرقام يحرس كل ملفات `config/` بما فيها الوثائق.
2. أول نسخة من استخراج اسم الحقل نظرت للخلف 80 حرفًا فقط، ففشلت على `rollingPhones` لأن القيمة داخل مصفوفة. أُصلح بتثبيت على أقرب `"key":` مع `[` اختياري.
3. قراءة الأرقام المتقاعدة من `policy.retiredNumbers` وحدها فاتتها `numberAliases`. أُصلح بجمع المصادر الثلاثة.

## حدّ هذا الفحص — يجب أن يُقرأ
- ستة أعلام توجيه لا يمكن لأي مستودع إثباتها: تحتاج جلسات دخول بشرية. **UNVERIFIED، وليست نظيفة.**
- 217 ادّعاء `status` آخر لم تُقَس: لا شيء في هذا المستودع يعرف كيف يقيس «متصل» على Shopify أو Windsor أو Supabase من غير بيانات اعتماد.
- البيئة نفسها (غير مستقرة كالمعتاد): `import repo_scan` يُوجَّه إلى PyPI فيفشل تثبيته، و`ops/repo_scan.py` لا يُسلَّم للعملية، فثلاثة فحوص (`wa.me link contract`, `case-only path collisions`, `walk definitions declared`) تسقط بـ`ModuleNotFoundError` و**ليست عيبًا في هذا العمل**. تحقّقت بتشغيلها منفردة: نفس الخطأ، وليس لها علاقة بملف عدّلته.
- «بوابة النشر التجاري» بقيت **مغلقة**، وصفر من 73 سجلًا قابل للنشر. تشغيل هذا الفحص لم ويجب ألا يحرّك البوابة.
