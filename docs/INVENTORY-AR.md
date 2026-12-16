# الجرد الموحد لكل الأصول — PM COSMETICS HUB

> **مُولَّد آليًا** بواسطة `ops/build_inventory_ar.py` من ملفات `config/` في
> 2026-12-11. لا تُحرِّره يدويًا: عدّل المصدر ثم أعد التوليد،
> وإلا اختلف الجرد عن الحقيقة. آخر تحقق من اتساق الملفات: `python3 ops/check_config_consistency.py`.

## الحالة في سطر واحد

**الكود موحّد، والمتجر الوحيد المفتوح للعميل صار يعرض 16 منتجًا
بأسعار مصحّحة.** ما زال ناقصًا: بوابة النشر التجاري **مغلقة**، ولا خادم إنتاج
حي (Railway 404)، و**0 طلب**، وDERMAELLE007 غير مربح (تكلفة 260 مقابل سقف 174).

## 0. المتجر العام — مُقاس الآن، لا منقولًا من ملف

> كل رقم في هذا القسم قرأه هذا التشغيل من الصفحة نفسها.
> حالة الشبكة: **حي وسليم جزئيًا**.

المتجر العام يعرض **16 منتجًا** ورقم الاتصال `201055655649`، مقيسًا الآن (2026-12-11T15:27:50Z).

| البند | القيمة المقيسة |
|---|---|
| العنوان | https://take.app/pmcosmetics |
| HTTP | 200 |
| وقت القياس | 2026-12-11T15:27:50Z |
| المنتجات الظاهرة | **16** |
| رقم الاتصال على الصفحة | `201055655649` — رقم معتمد (كتالوج واتساب)، وليس الرقم المتحكم `01277981581` |
| اسم المتجر | Pmcosmetics Hub |

هذا هو **السطح الوحيد** الذي يصل إليه العميل بلا كلمة مرور، لذلك هو المتجر
الحقيقي، والباقي إما مقفول أو ميت.

## 0-ب. الأسطح الخمسة — لقطة **تاريخية** بتاريخ 2026-11-22T01:48:00Z

| # | العنصر | النوع | الحالة | ملاحظة |
|---|---|---|---|---|
| 1 | `railway` | 404 | غير حي | أعد نشر الخدمة في Railway، أو أكد إلى أي مشروع انتقل النشر. |
| 2 | `shopify` | 200 | مقفول بكلمة مرور | إبقاء كلمة المرور صحيح حتى تُفتح البوابة التجارية. إزالتها لا تفتح البوابة. |
| 3 | `manus` | 200 | متوقف — فاتورة غير مسددة | سدّد فاتورة Manus، ثم أصلح الرقم المسحوب ورابط 404 قبل الترويج له مرة أخرى. |
| 4 | `take_app` | 200 | حي بمخالفات هوية | اضبط هاتف الاتصال على 201277981581، وسمِّ المتجر PM COSMETICS HUB، وارفع الشعار، واضبط التوقيت Africa/Cairo، وثبّت بكسل Meta، ثم حمّل المنتجات. |
| 5 | `github_pages` | 404 | غير حي | انشر Pages أو توقف عن تسمية صفحة رئيسية. ملفا config يحملان الآن null بدل رابط ميت. |

الملخص: من 5 أسطح، **0** سليم،
1 حي بمخالفات، 1 مقفول،
3 غير حي، و2 مانع إطلاق.

**تصحيح لما كان مكتوبًا هنا:** كان النص يقول إن المتجر «0 منتج» وإن رقمه
`201055655649` «مسحوب». الاثنان لم يعودا صحيحين. المنتجات صارت **16**(وهذا ما يقيسه القسم 0 أعلاه)، و`01055655649` **أعاد المالك تأكيده حيًّا للواتساب
في 2026-12-07** فخرج من `retiredNumbers` وصار رقم الكتالوج. لذلك هو رقم معتمد،
لا مخالفة — والمخالفة الحقيقية هي أنه ليس الرقم المتحكم `01277981581`،
فيصل العميل إلى خط الكتالوج بدل خط الطلبات.

**ما يبقى صحيحًا ومخالفًا فعلًا في المتجر الحي:**

1. رقم الاتصال ليس الرقم المتحكم — العميل يرى خط الكتالوج.
2. اسم المتجر `Pmcosmetics Hub` لا `PM COSMETICS HUB`.
3. الشعار هو شعار Take App الافتراضي لا `/pmcosmetics-logo.svg`.
4. صورة منتج واحد (يورياج سيكا ديلي) هي **صورة التصنيف** نفسها، لا صورة المنتج.
5. صفر بكسل تتبع (Meta / TikTok / Google) — فلا قياس لأي زيارة.
6. **صفر طلب** — وهذا أهم من كل ما سبق.

المصدر التاريخي: `evidence/live-surface-probe-2026-11-22.json` — لم يُكتب شيء على أي منصة.

## 1. الهوية والعلامة

| البند | القيمة |
|---|---|
| العلامة القانونية | **PM COSMETICS HUB** |
| الاسم التجاري | PM Cosmetics Hub |
| الشعار | `/pmcosmetics-logo.svg` |
| الذهبي / الأسود | `#D4AF37` / `#0A0A0A` |
| البريد الأساسي | `shukrypeter79@gmail.com` |
| بوابة النشر | **CLOSED** |

### الرقم الوحيد المتحكم

| # | العنصر | النوع | الحالة | ملاحظة |
|---|---|---|---|---|
| 1 | `01277981581` | محلي | الرقم المتحكم الوحيد | كل المكالمات وواتساب والكتالوج والطلبات والأسواق والفواتير |
| 2 | `201277981581` | دولي | نفس الرقم | https://wa.me/201277981581 |
| 3 | `01270677739` | مسحوب | لا يُوجَّه | يُطوى إلى 01277981581 |
| 4 | `01211549000` | مسحوب | لا يُوجَّه | يُطوى إلى 01277981581 |
| 5 | `01205363249` | مسحوب | لا يُوجَّه | يُطوى إلى 01277981581 |
| 6 | `01213190660` | مسحوب | لا يُوجَّه | يُطوى إلى 01277981581 |

## 2. الحسابات والهويات

| # | العنصر | النوع | الحالة | ملاحظة |
|---|---|---|---|---|
| 1 | `shukrypeter79@gmail.com` | commerce and design primary | primary commerce/design identity | Shopify (متصل ومتحقق)، Figma (unverified_no_public_surface) |
| 2 | `shukrypeter102@gmail.com` | engineering and operations secondary | engineering/integration identity | GitHub (متصل ومتحقق)، Notion (unverified_no_public_surface)، Windsor.ai (متصل)، Railway (المالك غير مؤكد) |
| 3 | `shukrypeter72@gmail.com` | backup identity | backup only | Notion (workspace_member) |
| 4 | `petershukry67@gmail.com` | backup identity | backup only | Notion (workspace_member) |
| 5 | `pmcosmeticshub@gmail.com` | brand and data owner | brand and data ownership only - no service is proven to sit on this address, so it holds no admin anywhere in the Empire | Google Drive (declared_only)، GitHub (not_linked_to_an_account) |
| 6 | `petershukry622@gmail.com` | device account | Apple/iCloud device account only; it registers devices and no Empire service sits on it | لا تكاملات متحققة |

- قائمة الدخول الفعلية إلى Empire: `shukrypeter79@gmail.com`, `shukrypeter102@gmail.com` — لا توسيع تلقائي.
- قائمة `allowedEmails` في `config/auth-identity.json`: `shukrypeter79@gmail.com`, `shukrypeter102@gmail.com`.
- Apple: not_verified_as_direct_Empire_connector — جهاز/منظومة حساب فقط، ليس موصلًا.

## 3. المشاريع والبنية التحتية

| المكوّن | الحالة | التفاصيل |
|---|---|---|
| GitHub | نشط ومتحقق | `PMCOSMETICSHUB/pmcosmetics-empire-11countries-16ab3b52` — الفرع `main` |
| Railway | **غير متاح** | `https://pmcosmetics-empire-11countries-production.up.railway.app/` يعيد HTTP 404 (`Application not found`) على `/` و`/api/health` — تحقق 2026-11-19 |
| Supabase | نشط مع تحذير | `rhozehqlpnmzmknlpmvf` — تحذير أمني: حماية كلمات المرور المسربة معطلة، وتسجيل مجهول مفعّل |
| Airtable | متصل | قاعدة `PM Cosmetics Hub` — 73 سجلًا في Product Master |
| Vercel | صلاحية الفريق 403 | 4 مشاريع شخصية مرئية؛ لا نطاقات فريق متحققة |
| Notion | متصل بحد الـ blocks | لا إنشاء صفحات جديدة على الخطة الحالية |

## 4. القنوات والأسواق
| # | العنصر | النوع | الحالة | ملاحظة |
|---|---|---|---|---|
| 1 | `facebook` | social | متصل ومتحقق | windsor.ai |
| 2 | `shopify` | commerce | متصل ومتحقق | shopify_native |
| 3 | `instagram` | social | بانتظار تفويض OAuth | windsor.ai |
| 4 | `tiktok` | social | بانتظار تفويض OAuth | windsor.ai |
| 5 | `tiktok_shop` | commerce | بانتظار تفويض OAuth | windsor.ai |
| 6 | `amazon_sp` | marketplace | مرحّل مرجعيًا + بانتظار OAuth | windsor.ai |
| 7 | `google_merchant` | commerce | بانتظار تفويض OAuth | windsor.ai |
| 8 | `woocommerce` | commerce | بانتظار بيانات اعتماد يدوية | windsor.ai |
| 9 | `salla` | commerce | مرحّل مرجعيًا + بانتظار مفتاح API | direct_api |
| 10 | `instashop` | marketplace | بانتظار تكامل مباشر | direct_api |
| 11 | `etsy` | marketplace | مرحّل مرجعيًا + بانتظار OAuth | direct_api |
| 12 | `temu` | marketplace | مرحّل مرجعيًا + بانتظار تفويض | direct_api |
| 13 | `jumia` | marketplace | مرحّل مرجعيًا + بانتظار API البائع | direct_api |
| 14 | `talabat` | marketplace | مرحّل مرجعيًا + بانتظار تفويض الشريك | direct_api |
| 15 | `whatsapp_primary` | messaging | الهوية جاهزة والاعتماد معلق | meta_waba |
| 16 | `whatsapp_secondary` | messaging | الهوية جاهزة والاعتماد معلق | meta_waba |
| 17 | `take_app` | commerce | مرحّل مرجعيًا + بانتظار API | public_store_link |
| 18 | `olx_dubizzle_egypt` | marketplace | مرحّل مرجعيًا + بانتظار ربط البائع | public_classifieds |
| 19 | `snapchat` | social | بانتظار تفويض OAuth | windsor.ai |
| 20 | `telegram` | messaging | بانتظار بيانات اعتماد البوت | direct_bot_api — No Telegram connector exposed in current ChatGPT/Windsor integrations; Bot API credentials and channel/bot identifier are required |
| 21 | `noon` | marketplace | مرحّل مرجعيًا + بانتظار بيانات اعتماد | direct_api |
| 22 | `kenz` | marketplace | مرحّل مرجعيًا + سوق غير متحقق | unverified_target — Verified as a brand/product presence on Jumia, not as a standalone marketplace account |
| 23 | `knooz` | marketplace | مرحّل مرجعيًا + سوق غير متحقق | unverified_target — Public identity is ambiguous; no verified seller integration surface found |

القنوات المتحققة فعليًا: **Shopify (أصلي)** + **Facebook / Google Ads / Google Business Profile عبر Windsor.ai**.
كل ما عداها بانتظار تفويض أو بيانات اعتماد أو لا يدعمه Windsor، و12 سوقًا مرحّلة
**مرجعيًا فقط** (3,218 منتجًا فريدًا في 3,479 صفًا).

## 4-ب. دمج المنصات التي طلبتها (لوجو واحد / رقم واحد / جيميل واحد)

| # | العنصر | النوع | الحالة | ملاحظة |
|---|---|---|---|---|
| 1 | Claude (Anthropic) | ai-assistant | حساب شخصي — لا واجهة علامة | Set the workspace name to PM COSMETICS HUB and the account email to the master Gmail where the plan allows it. No API here changes an Anthropic profile, so this is a manual task. |
| 2 | GPT / OpenAI | ai-assistant | لا واجهة تعديل متاحة | Organisation name to PM COSMETICS HUB, billing and owner email to the master Gmail, API project renamed and its key kept server-side only. |
| 3 | Grok (xAI) | ai-assistant | حساب شخصي — لا واجهة علامة | Profile name and handle aligned to the brand; no Empire connector exists, so this is manual. |
| 4 | Liner | ai-assistant | لا واجهة تعديل متاحة | Evidence-support only. Never a commercial gate. Align the profile name if it is ever used for public output. |
| 5 | Manus | ai-agent | يحتاج توحيدًا | Storefront and any public output must carry the canonical logo and wa.me/201277981581. Intake is staging only via /api/manus/import. |
| 6 | Meta (Facebook / Instagram / WhatsApp) | social-and-messaging | يحتاج توحيدًا | Facebook Page and Instagram profile must use the canonical logo and the single wa.me number. WhatsApp Business must register 201277981581 as its display number before any template is sent. |
| 7 | Airtable | data | يحتاج توحيدًا | Base is already 'PM Cosmetics Hub'. Align capitalisation to PM COSMETICS HUB and confirm no public share view leaks evidence. |
| 8 | Notion | data | يحتاج توحيدًا | Set the workspace icon to the canonical logo and the workspace name to PM COSMETICS HUB. |
| 9 | Apple (iCloud / Developer) | device-and-platform | لا واجهة تعديل متاحة | Organisation name in App Store Connect, app icon from the canonical logo, and the master Gmail as the developer contact. |
| 10 | Microsoft (Outlook / Azure / 365) | productivity-and-cloud | لا واجهة تعديل متاحة | Tenant and sender display name to PM COSMETICS HUB, signature carries the single number and the master Gmail. |
| 11 | Orgasoft | unverified | لا واجهة تعديل متاحة | Identify what this is before it is given any credential or brand asset. No Orgasoft reference exists anywhere in this repository, so nothing is assumed about it. |
| 12 | Workspace hub | internal | ليس منصة (وظيفة داخلية) | Already serves the canonical brand from config. No separate branding is needed. |
| 13 | Files | internal | ليس منصة (وظيفة داخلية) | Governed by the logo and asset rules already applied in public/. |
| 14 | Data | internal | ليس منصة (وظيفة داخلية) | Governed by the evidence gate. |
| 15 | Backup | internal | موحّد ومتحقق | Nothing to brand. Tester data syncs through iCloud across the owner's devices; the repository is the durable copy. |
| 16 | Developer | internal | يحتاج توحيدًا | GitHub is settled: the organisation PMCOSMETICSHUB has two admin members, shukrypeter79-max and shukrypeter102-arch, and commit authorship ties shukrypeter102@gmail.com to the second. Remaining: no method available here proves which human owns the organisation, and the Railway project is renamed only once its owner is known. |
| 17 | Start now | internal | ليس منصة (وظيفة داخلية) | Cannot be honoured yet: there is no live production runtime (Railway edge 404) and the commercial gate is CLOSED. |
| 18 | After check | internal | موحّد ومتحقق | Implemented as ops/preflight.py plus ops/check_config_consistency.py: the check that runs after every change. |

الملخص: من 18 اسمًا ذكرتها،
**11 منصات خارجية حقيقية**، منها
1 موحّد ومتحقق، و5 يحتاج توحيدًا،
و6 لا واجهة تعديل لها من هنا،
و2 حساب شخصي،
و1 غير معروف يجب تحديده أولًا.

المصدر: `config/platform-identity.json` — وهذا الفحص يمنع أي ادعاء توحيد بلا دليل.

## 5. الكتالوج والمنتجات

| البند | القيمة |
|---|---|
| سجلات Product Master | 73 |
| جاهز للنشر | **0** — لا يوجد أي SKU جاهز |
| محجوب | 73 |
| توزيع الحجب | 52 هوية + 20 صورة/مخزون + 1 تكلفة = 73 |
| كتالوج المرجع (الفؤاد) | 3,218 منتجًا — مرجعي، لا يُنشر تلقائيًا |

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
| السعر في مسودة Shopify | `138` EGP |
| الحالة في Shopify | DRAFT |

**الحاجز الأول التكلفة، لا السعر:** التكلفة المسجَّلة 260 EGP أعلى من سعر المتجر
الرسمي للعلامة 239 EGP (تحقق مباشر 2026-11-24). فلا يوجد سعر بيع يعلو التكلفة
ويكون منافسًا في الوقت ذاته. المسار الوحيد: تصحيح التكلفة أو إعادة التسعير مع
المورد، ثم فاتورة مورد وتقرير مخزون مؤرَّخ ومستند تصريح استخدام الصورة.

### Shopify — العدّ يتحرك، فاقتبس مع التاريخ

| تاريخ القياس | الإجمالي | مسودة | مؤرشف | نشط |
|---|---|---|---|---|
| 2026-10-04 | 215 | 140 | 75 | 1 |
| 2026-10-09 | 1,877 | 1,847 | 30 | 0 |
| 2026-11-01 | 2,612 | 2,572 | 40 | 0 |

آخر قياس هو المرجع: **2,612 منتجًا، 0 نشط**.
لا مطابقة معتمدة على مستوى SKU (`NOT_CERTIFIED`)، والمنتجات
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

| # | العنصر | النوع | الحالة | ملاحظة |
|---|---|---|---|---|
| 1 | Google Drive | غير مربوط | لا يوجد Folder ID ولا صلاحية ولا مزامنة في المشروع. المجلدات والمستندات التي ذكرها المالك (الدليل الموحد، الكتالوج الرئيسي، جهات اتصال الخليج، العروض التقديمية، ملف الشركات) **مُبلَّغة ولم تُفتح**، ولا تُعد دليلًا حتى تُربط. |
| 2 | OneDrive | مذكور في دليل واحد فقط | دليل صورة DERMAELLE007 مسجَّل كـ verified_connected_OneDrive_QA — غير قابل للتحقق من هنا |
| 3 | Dropbox | موجود | ملف الشركات وأصول PM وُجدت في تدقيق 2026-11-01؛ يلزم تقييد المشاركة وإنشاء نسخة خارجية محجوبة |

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
| 3 ملفات config تذكر أرقامًا مسحوبة كأنها توجيه | لم يبقَ أي رقم توجيه غير `01277981581` |
| `gmail-registration-hub-2026-10-03.json` ينسخ البريد الأساسي في `secondary` ويُسند دورَين لبريد واحد | صار `secondary` هو `shukrypeter102@gmail.com` بدور منفصل (هندسة/تشغيل)، ومطابقًا لـ`auth-identity.json` و`account-integration-matrix.json`. أُضيف حارس يرفض تكرار الأساسي |
| `store-platform-account-registry.json` يعلن 73 محجوبًا مع 1 جاهز (= 74 من 73 سجلًا) | صار العدّ مشتقًا من سجلات الأدلة نفسها: 0 جاهز + 73 محجوب = 73، ومربوط بحارس `check_config_consistency.py` — الحارس يرفض أي إعداد يعلن SKU جاهزًا وسجلّه محجوب |
| الحارس نفسه كان يثبّت `READY_COUNT = 1` و`READY_SKU = DERMAELLE007` | صار العدد مشتقًا من `evidence/*/evidence-record.yaml`، فلا يمكن أن يعلن الإعداد شيئًا لا يشهد به السجل |
| `scripts/scan_numbers.py` كان يفشل زورًا على ملفَّي دليل المسح الحي | الملفان مُدرجان صراحة كسجلَّي دليل، لأنهما يوثقان الرقم المسحوب الذي كشفته الجولة |

## 9. ما يمنع "الإطلاق" فعليًا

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
11. **رقم الاتصال على المتجر الحي هو `01055655649`** (خط الكتالوج) لا الرقم المتحكم `01277981581` — فطلبات العملاء تصل إلى الخط الذي أعلنت أنه لا يستقبل مكالمات. **صُحّح الادعاء القديم:** هذا الرقم لم يعد «مسحوبًا»، المالك أكّده حيًّا للواتساب في 2026-12-07.

---

*القسم 0 مقيس بـHTTP في هذا التشغيل (2026-12-11T15:27:50Z). القسم 0-ب لقطة
تاريخية بتاريخ 2026-11-22T01:48:00Z وليس قراءة اليوم. بقية الملف مأخوذة من ملفات
`config/` بعد تسويتها. لم تُفتح بوابة، ولم يُنشر منتج، ولم يُرسل شيء إلى أي منصة
خارجية، ولم تُغيَّر أي إعدادات على أي منصة — كل المخالفات المتبقية تحتاج تسجيل
دخول بشري إلى تلك المنصة لإصلاحها.*
