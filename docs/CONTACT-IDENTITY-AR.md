# دليل هوية الاتصال — PM COSMETICS HUB

مصدر واحد للحقيقة: صورتك من ملف الاتصال صورة من WhatsApp، لكن هذا الملف سجل
**مرجعي** للناس والأدوات والمستودع. لا مشمّلات في المستودع: أي تغيير مستقبلي
يُكتب هنا تحت "قرار".

## الرقم الرئيسي المتحكم (Master Controller)

**01203151461 / 201203151461** هو الرقم الوحيد المتحكم في كل شيء: المكالمات، واتساب،
كتالوج واتساب، الطلبات، الاستفسارات، المرتجعات، المتاجر، الأسواق، السوشيال،
Google Business، الإعلانات المدفوعة، الفواتير والتغليف. لا يوجد رقم ثانٍ أو احتياطي:
`secondary` و`tertiary` في `config/empire-unified-registry.json` صارا `aliasOf: primary`.

- التعريف الآلي: `masterController` في `config/brand-identity.json` هو المصدر الوحيد،
  وكل الملفات تشتق منه.
- التحقق: `python3 ops/check_master_controller.py` (يعيد PASS بوجود رقم واحد فقط).

## الواجهة الوحيدة (كل شيء يمر منها)

| القناة | القيمة |
|---|---|
| جوال — الإدخال المحلي | **01203151461** |
| جوال — الإدخال الدولي | **201203151461** |
| واتساب | https://wa.me/201203151461 |
| البريد الإلكتروني | **shukrypeter79@gmail.com** |

- كل طلبات، استفسارات، مرتجعات، أسعار، صور، تصاميم وبيانات دخول → الاثنتان أعلاه.
- أي رقم أو بريد آخر مسجل في المستودع **مرجعي فقط** ولا يستقبل شيء.

## الأرقام القديمة (مسحوبة — لا تُوجَّه)

| الرقم القديم | الحالة |
|---|---|
| 01055655649 | مسحوب، كان رقم حساب الكتالوج القديم → يُطوى إلى 01203151461 |
| 01270677739 | مسحوب → يُطوى إلى 01203151461 |
| 01211549000 / 01205363249 / 01213190660 | مسحوبة (aliases) → تُطوى إلى 01203151461 |

الرقم الوحيد المعتمد في `config/brand-identity.json` هو **01203151461**
(`policy.approvedNumbers`)، و`policy.singleNumberEnforced = true`. لا تُضاف أرقام
جديدة إلا بقرارك.

## البريد (حسابات المنصة)

| البريد | الدور |
|---|---|
| shukrypeter79@gmail.com | **الأساسي: التجارة والتصميم، وكل الاتصال** (Shopify، Figma، Facebook، Windsor، Supabase) |
| shukrypeter102@gmail.com | ثانوي: الهندسة والتشغيل (GitHub، Notion، Railway) |
| shukrypeter72@gmail.com | نسخة احتياطية (Notion) |
| petershukry67@gmail.com | نسخة احتياطية (Notion) |

قبول دخول Empire: `shukrypeter79@gmail.com` ثم `shukrypeter102@gmail.com` فقط
(`config/auth-identity.json`). لا توسيع تلقائي.

## المستحقات والقابض

- بياناتك المالية **لا** تُنشر هنا ولا في أي ملف بالإسم. أرقام Instapay وفودافون
  كاش المسربة سابقاً في المسودة تبقى "تحتاج تأكيداً" ولا تُنشر.
- تتبع المستحقات والقيض يكون في النظام المُشتغل (Supabase / Airtable / Shopify).

## المنصات والدومينات — الحالة الراهنة

| المنصة | الحالة | ملاحظة |
|---|---|---|
| Shopify | متصل محلياً، تفويض Windsor معلق | `pmcosmetics-lgdc2mrf.myshopify.com` |
| Meta / Instagram | Facebook عبر Windsor متصل | إنستغرام: OAuth معلق؛ @pm_cosmetics1 هو الحساب المرجعي |
| TikTok / TikTok Shop / Amazon SP / Google Merchant / Snapchat / WooCommerce | تفويض معلق | تحتاج موافقتك عند كل ربط |
| Etsy / Temu / Noon / Jumia / Salla / Talabat / OLX | لا رابط عام مؤكد | لا تُعلن قبل التوثيق |
| Jordan | غير متصل | — |
| GitHub | مستودع المنظمة `PMCOSMETICSHUB/pmcosmetics-empire-11countries` | الحساب المالك: 102 / 79 غير مؤكد بعد |
| Railway | **غير متاح** (404 Application not found، تحقق 2026-11-19) | `pmcosmetics-empire-11countries-production` |

الملفات الرسمية التي تُصحح عند أي تغيير:
`config/brand-identity.json`، `config/empire-unified-registry.json`،
`config/store-platform-account-registry.json`، `config/auth-identity.json`،
`config/account-integration-matrix.json`، `config/gmail-registration-hub-2026-10-03.json`.

## قرار

- الرقم الرئيسي المتحكم هو **01203151461 / 201203151461** في كل قناة (مكالمات، واتساب، كتالوج، طلبات، أسواق، فواتير)، ولا يوجد رقم ثانوي أو احتياطي — المكرر في `config/empire-unified-registry.json` أصبح مجرد alias.
- بوابة النشر التجاري تبقى **مغلقة** كما هي (1 منتج جاهز، 72 محجوب من 73 سجلًا).
- مالك المستودع هو `PMCOSMETICSHUB` وليس `Pmcosmetics` — تحقق 2026-11-19 من الـ remote الفعلي.
- خادم الإنتاج على Railway **غير متاح الآن**: الرابط يعيد 404 من حافة Railway (`Application not found`) على `/` و`/api/health`. لا شيء "حي" حتى يُعاد النشر.

## ما زال معلقاً (يحتاج موافقتك على الربط)

- تفويض Windsor لمنصة إنستغرام وتيك توك وأمازون وجوجل وميرشنت.
- تأكيد مالك GitHub و Railway.
- لا يوجد كتالوج WhatsApp منشور على أي رقم، فلا شيء يُرحَّل. لا يُكتب رابط `wa.me/c/...` ولا يُعلن «كتالوج واتساب» حتى يوجد كتالوج فعلي مربوط بالرقم المتحكم.
- تفعيل حماية كلمات مرور مسربة في Supabase Auth.
