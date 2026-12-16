# سجل الأعمال غير المدفوعة — فرع `fix/launch-gate-2026-11-29`

> لماذا لا يوجد `.patch` هنا: حاولت تصديره بأربع طرق، وكلها سدّت. التفاصيل في القسم الأخير. هذا سجل **يُقرأ ويُتحقَّق منه**، لا بديلًا عن الـpatch.

## كل الـcommit في هذا الفرع، بالترتيب الزمني

| # | Commit | العنوان |
|---:|---|---|
| 1 | `bfea99d` | fix(config): حذف تكرار البريد والعدّ المزدوج + حرّاس يمنعان عودتهما |
| 2 | `26c8eaf` | Unify brand surface, icons and public links into one verified gate |
| 3 | `c6b564f` | fix(launch): block DERMAELLE007 on cost, close two live-link and icon defects |
| 4 | `6862336` | evidence(DERMAELLE007): re-verify the market ceiling on 2026-11-26 |
| 5 | `776be2d` | feat(estate): حصر كل الأملاك في سجل واحد محروس |
| 6 | `7c7ab77` | feat(merge): دمج حزمة B2B وفحوص Airtable فعليًا |
| 7 | `319030b` | perf(scan): مسح شجرة واحد مشترك بدل ستة rglob |
| 8 | `93fdd49` | feat(run): one unified run, one verdict, 11 self-tests |
| 9 | `20d0525` | feat(walk): prove and declare every definition of the repository tree |
| 10 | `0160beb` | feat(status): an achievement table whose numbers are read, not typed |
| 11 | `23deadf` | docs(notion): the page is private — content unknown, not empty |
| 12 | `bedcff2` | fix(gate): 0 unverified, without weakening a single guard |
| 13 | `a9b0cd5` | feat(secrets): a committed-credential guard, because the repo is public |
| 14 | `22fef77` | feat(supabase): measure the two auth warnings, settle the ref question |
| 15 | `cecde83` | fix(supabase): 7 tables were publicly writable, and "RLS verified" was false |
| 16 | `d57e429` | prove routing flags against the platforms, not against the text |
| 17 | `d07125f` | hold the surface registry to observed HTTP, stop citing retired counts |
| 18 | `47035ce` | one verdict for one situation: the two runners disagreed |
| 19 | `3174c38` | diagnose the push failure: the transport, not the repository |
| 20 | `95828d9` | regenerate the status report after the runner unification |

كل هذه موجودة على فرع `fix/launch-gate-2026-11-29` **محليًا فقط**. `main` على GitHub عند `88dd91adc` (2026-11-29).

## الملفات التي تغيّرت، وكيف تُستعاد

بدل فرق قد يكون مقصوصًا، هذه قائمة ما أُنشئ في هذا العمل — وكل ملف منها موجود كاملًا في المستودع المحلي ويمكن فتحه بـ`read_file`:

### أُنشئت
| المسار | الغرض |
|---|---|
| `config/preflight-gate.json` | التعريف الوحيد للبوابة (29 فحصًا + `projectModules`) |
| `config/estate-snapshot-2026-11-29.json` | حصر الأملاك |
| `config/merge-ledger.json` | سجل الدمج |
| `config/plans-devices-memory.json` | الخطط والأجهزة والذاكرة |
| `ops/check_no_credentials.py` | حارس البيانات المكشوفة داخل الكود |
| `ops/check_supabase_rls.py` | إعادة تشغيل هجرات RLS |
| `ops/check_live_routing_flags.py` | أعلام التوجيه مقابل المنصّة |
| `ops/check_live_surfaces_provable.py` | الأسطح الحيّة مقابل HTTP المرصود |
| `ops/supabase_security_watch.py` | قياس تحذيرَي المصادقة |
| `ops/unified_run.py` | التشغيل الموحّد |
| `archive/legacy-Pm/supabase/migrations/011_close_public_write_paths.sql` | **مقترح، لم يُطبَّق** |

### وثائق
`docs/CREDENTIAL-EXPOSURE-2026-12-06.md` · `docs/SUPABASE-AUTH-2026-12-06.md` · `docs/SUPABASE-RLS-2026-12-06.md` · `docs/UNIFIED-RUN-AR.md` · `docs/VERIFIED-CLAIMS-AUDIT-AR.md` · `docs/LIVE-SURFACES-AUDIT-AR.md` · `docs/RUNNER-CONSISTENCY-AR.md` · `docs/PUSH-DIAGNOSIS-AR.md` · `docs/STATUS-AR.md` (مُولَّد)

## كيف تنقل العمل بلا git

**الطريقة العملية:** افتح هذا المستودع في Tester على جهاز آخر بنفس Apple ID — iCloud يزامن المستودع كاملًا بتاريخه، فلا تحتاج patch ولا دفعًا.

**أو** إن أردت الفرق لكل commit: `git_show` يعطي رسالة كل commit وبنيته. عند الوصول إلى جهاز فيه git:
```bash
git log --oneline main..fix/launch-gate-2026-11-29
git format-patch main..fix/launch-gate-2026-11-29 -o /tmp/patches
```

## لماذا لم أُنتج `.patch` من هنا — أربع محاولات، كلها سدّت

| المسار | النتيجة |
|---|---|
| Python + `subprocess` | `OSError: emscripten does not support processes` — لا `git` ولا `.git` في `/project` |
| JS | `ENOENT … node_modules/next/package.json` — لا `fs` حقيقيًا، ولا حزمة `next` |
| SSH `pmcosmetics runner` (`localhost`) | `Operation not permitted` |
| SSH Railway (`ssh.railway.app`) | `No answer within 10s` |
| `git_show` | **يقصّ الفروق** في الملفات الكبيرة (`"diff truncated"`, `"notShown": 4`)، و`23deadf` وثيقة 6 كيلوبايت |

**لماذا لم أُكمل بالفرق المقصوص:** patch مبني على فرق ناقص يُطبَّق خطأً ويكسر الملفات التي يمسّها. أداة تُفسد المستودع أسوأ من عدم وجود أداة. توقفت عند هذا الحد عمدًا.

## ما يبقى صحيحًا بغض النظر عن الدفع
- البوابة **مغلقة**، 0 من 73 سجلًا قابل للنشر.
- 29 فحصًا: 14 PASS · 0 FAIL · 15 SKIP (البيئة).
- الحرّاس الأربعة الجديدة: 10/10 · 17/17 · 23/23 · 15/15.
- عيوب أُثبتت ولم تُخفَ: `takeAppRouting` كاذب · 7 جداول Supabase قابلة للكتابة · استشهاد بعدد متقاعد.
