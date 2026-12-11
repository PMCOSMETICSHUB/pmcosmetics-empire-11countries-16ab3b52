# تشخيص فشل الدفع — 2026-12-07

## الخلاصة
**العيب في النقل/المصادقة، لا في المستودع ولا في العنوان.** ثلاثة مسارات جُرّبت، وكل واحد يفشل بطريقة مختلفة، وهذه الاختلافات تحدد المكان بدقة.

## ما جُرّب، وما قاله كل مسار

| المسار | الأمر | النتيجة الحرفية | ما تعنيه |
|---|---|---|---|
| SSH دفع | `git push origin fix/launch-gate-2026-11-29` | `origin rejected "fix/launch-gate-2026-11-29": One or more branches were not updated: refs/heads/…: failed` | SSH يرفض التحديث |
| HTTPS دفع | نفس الأمر على `https://github.com/…` | `origin refused the credentials… Either the user dismissed the token prompt or the token cannot write to this repository` | لا توكن بصلاحية كتابة |
| SSH سحب | `git pull` | `Repository not found` | المفتاح يُصادَق بهوية **بلا وصول** للمستودع |
| SSH خام | `git-upload-pack '<org>/<repo>.git'` | **لم ينتهِ في 60 ثانية** | القناة تُفتح ثم تُعلَّق |
| HTTPS قراءة | `git clone --branch main` | （لم تُنفَّذ — تعارض مسار） | — |

## ما هو مؤكد وليس تخمينًا
- **العنوان صحيح.** `api.github.com/repos/PMCOSMETICSHUB/pmcosmetics-empire-11countries-16ab3b52` يرد **200**، والمستودع **عام** (`"private": false`)، و`default_branch: main`، و`size: 1310`، و`pushed_at: 2026-12-01T16:03:38Z`.
- **الفرع غير موجود عن بُعد.** 7 فروع على GitHub: `main`, `audit/pmhub-review-2026-12-01`, `fix/cosmetics-only-catalog-schema`, `fix/railway-node-runtime-provider-2026-11-23`, `fix/restore-real-image-staging-contract-2026-11-05`, `fix/slsa-generator-v2-1-0`, `sync/canonical-empire-20260930`. **لا وجود لـ`fix/launch-gate-2026-11-29`.**
- **الـ13 commit سليمة ومحليّة.** آخرها `47035ce`. المستودع نظيف (`clean: true`).

## الاستنتاج
«Repository not found» على مستودع عام يقرأه `api.github.com` بنجاح ليس رسالة عن الغياب — هي رسالة GitHub القياسية حين تُصادَق الجلسة بهوية لا تملك وصولًا، أو حين تُعلَّق المصافحة فتنتهي بمهلة. والدليل القاطع: `git-upload-pack` **لم يُكمل**، أي أن القناة لم تُغلق برفض نظيف بل علّقت. ورفض SSH مختلفة عن «not found»، والاثنان معًا يشيران إلى مفتاح جهاز غير مُصرَّح به لدى الحساب المالك — لا إلى repo مفقود.

**ما لا يستطيع الكود فعله:** لا يمكن توليد توكن كتابة، ولا تصريح مفتاح، ولا إضافة المفتاح إلى حساب GitHub. هذه خطوة مالك واحدة.

## الحل — خطوة واحدة يملكها المالك فقط
1. **GitHub ← Settings ← SSH and GPG keys** → أضف المفتاح العام الذي يطبعه `save_ssh` لهذا الجهاز، أو
2. توكن دقيق بصلاحية `contents: write` على هذا المستودع، يُدخَل عند طلب HTTPS.

بعدها يدفع `git push -u origin fix/launch-gate-2026-11-29` الـ13 commit دفعة واحدة.

## البديل الفوري إن أردت العمل غير المدفوع الآن
كل العمل محفوظ في المستودع المحلي. يمكن تصدير الفروق كملف `.patch` واحد يُطبَّق على أي نسخة — لا يحتاج شبكة ولا بيانات اعتماد.
