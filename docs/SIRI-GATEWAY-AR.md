# بوابة Siri للقراءة فقط — PM Cosmetics Hub

هدفها: أن تقول «يا Siri، تقرير PM Cosmetics اليوم» فتحصل على **أرقام حقيقية من Shopify**، بدون أن تستطيع أي اختصار أن يعدّل منتجاً أو مخزوناً أو طلباً أو ينشر شيئاً.

## ما تم تنفيذه

| الطبقة | الملف | الحالة |
| --- | --- | --- |
| عميل Shopify للقراءة فقط (GraphQL) | `server/siri/shopify-readonly.mjs` | منجز |
| بناء التقرير اليومي | `server/siri/report.mjs` | منجز |
| سجل تدقيق لكل طلب | `server/siri/audit.mjs` | منجز |
| مسارات البوابة | `server/siri/index.mjs` | منجز |
| التركيب في الخادم | `server/index.mjs` → `/api/siri` | منجز |
| فحص العقد | `ops/check_siri_gateway.py` | منجز |

## القاعدة الأساسية

الإدارة الشاملة لا تعني التنفيذ دون إذن:

* كل مسارات البوابة **GET** فقط.
* أي محاولة `POST` / `PUT` / `PATCH` / `DELETE` تُرفض بـ **403 APPROVAL_REQUIRED**.
* البوابة لا تحتوي على أي `mutation` في GraphQL، ولا على تعديل مخزون أو سعر أو طلب أو نشر.
* سجل التدقيق يكتب سطراً لكل طلب: الوقت، المسار، النتيجة، والعدد — بدون أي توكن أو بريد أو هاتف.

## متغيرات Railway المطلوبة

```
SIRI_GATEWAY_TOKEN=<مفتاح سري طويل>
SHOPIFY_STORE_DOMAIN=<store>.myshopify.com
SHOPIFY_ADMIN_ACCESS_TOKEN=<Admin API access token>
SHOPIFY_API_VERSION=2026-01
SIRI_RATE_LIMIT_WINDOW_MS=60000
SIRI_RATE_LIMIT_MAX_REQUESTS=30
SIRI_AUDIT_LOG_PATH=data/audit/siri-audit.jsonl
```

لتوليد المفتاح:

```
python3 -c "import secrets;print(secrets.token_urlsafe(32))"
```

الصلاحيات المطلوبة لتطبيق Shopify داخل المتجر — قراءة فقط:

```
read_products, read_orders, read_inventory, read_analytics, read_reports
```

بدون `write_*` نهائياً. المفتاح يُوضع في Railway Variables فقط، ولا يُرسل في محادثة ولا يُحفظ في Git.

## المسارات

| المسار | ماذا يعيد |
| --- | --- |
| `GET /api/siri/status` | هل الإعداد مكتمل، ووضع القراءة فقط |
| `GET /api/siri/daily-report` | عدد الطلبات، الإيراد بعملة المتجر، ملخص منطوق بالعربية والإنجليزية |
| `GET /api/siri/products` | المنتجات (محدودة) مع الحالة والمخزون |
| `GET /api/siri/orders` | آخر الطلبات مع أصنافها |
| `GET /api/siri/inventory` | المخزون المنخفض حسب حد تحدده |

كل المسارات تحتاج:

```
Authorization: Bearer {{SIRI_GATEWAY_TOKEN}}
```

## إعداد اختصار iPhone

1. تطبيق **الاختصارات** ← اختصار جديد ← إضافة إجراء **الحصول على محتوى عنوان URL**.
2. العنوان:
   `https://pmcosmetics-empire-11countries-production.up.railway.app/api/siri/daily-report`
3. اضغط السهم ← **الطريقة**: `GET` ← **الرؤوس**:
   * `Authorization` = `Bearer <المفتاح>`
4. أضف إجراء **الحصول على قيمة في القاموس** ← المفتاح: `speakable`.
5. أضف إجراء **نطق النص**.
6. سمِّ الاختصار: `تقرير PM Cosmetics اليوم`.
7. في Siri: «يا Siri، تقرير PM Cosmetics اليوم».

## نطاق ما لم يُنفَّذ بعد (بصراحة)

* **المضيف الحقيقي متوقف الآن:** `https://pmcosmetics-empire-11countries-production.up.railway.app/api/health` يعيد `404 Application not found` من Railway نفسه، وأي اختصار سيصطدم بـ 404 حتى تُعاد الخدمة أو يُؤكَّد النطاق الجديد. التفاصيل في `reports/SIRI-GATEWAY-VERIFICATION-AR.md`.
* لم يُختبر الاتصال الحقيقي بـ Shopify من هذه البيئة: لا يوجد توكن إنتاجي هنا، والفحص الحالي يتحقق من العقد والكود فقط.
* بوابة Shopify الحالية محجوبة عن النشر (`COMMERCIAL_PUBLISH_GATE=CLOSED`) وهذا لا يتغير بهذه البوابة: هي تقرأ، لا تنشر.
* أي تعديل مستقبلي على المخزون أو الأسعار أو الطلبات أو النشر يحتاج مساراً منفصلاً، ومفتاحاً منفصلاً، وسجلاً لموافقة صريحة قبل التنفيذ.
