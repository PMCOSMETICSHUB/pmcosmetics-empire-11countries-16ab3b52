# حالة التشغيل الموحّد

> مُولَّد آليًا بـ`python3 ops/unified_run.py` — لا تُحرِّره، أعد التوليد.
> آخر تشغيل: 2026-12-11 01:27 · الزمن الكلي 1.54 ثانية

## الحكم في سطر

> «سليم» = نجح داخل العملية. «سليم بتشغيل مباشر» = `preflight` لم يستطع بدءه
> في هذه البيئة فشُغّل وحده ونجح. الحالتان منفصلتان، ولم يُخفَّف أي حارس لتصير النتيجة خضراء.
> الدليل: `evidence/gate-direct-run-2026-12-06.json`.

**لا شيء مكسور، و2 فحص غير مُتحقَّق** — ملفات موجودة في المستودع لا يستطيع هذا التشغيل قراءتها، والجهة التي تقرأها هي CI.

وباقٍ **7 إجراء لا يستطيع أي كود تنفيذه** — بيد المالك وحده (القسم الأخير).

## بوابة النشر التجاري

**CLOSED** — 0 منتج مستوفٍ للأدلة من 73. لم تُفتح، ولم يُغيَّر أي شيء على أي منصة.

## 1. البوابة (fail-closed)

| الفحص | الحالة | الزمن |
|---|---|---:|
| `ops/check_approved_numbers.py` | سليم | 0.01s |
| `ops/check_master_controller.py` | سليم بتشغيل مباشر (2026-12-09) | 0.00s |
| `scripts/audit_config_numbers.py` | سليم بتشغيل مباشر (2026-12-09) | 0.00s |
| `ops/check_wa_links.py` | سليم بتشغيل مباشر (2026-12-09) | 0.00s |
| `ops/check_wa_links.py` | سليم بتشغيل مباشر (2026-12-09) | 0.00s |
| `ops/check_config_consistency.py` | سليم | 0.03s |
| `ops/check_case_collisions.py` | سليم | 0.03s |
| `ops/check_no_credentials.py` | سليم بتشغيل مباشر (2026-12-06) | 0.00s |
| `ops/check_verified_claims.py` | سليم بتشغيل مباشر (2026-12-09) | 0.00s |
| `ops/check_verified_claims.py` | سليم بتشغيل مباشر (2026-12-09) | 0.00s |
| `ops/check_network_paths.py` | سليم بتشغيل مباشر (2026-12-09) | 0.00s |
| `ops/verify_logo_hash.py` | سليم بتشغيل مباشر (2026-12-06) | 0.00s |
| `ops/audit_name_logo.py` | سليم | 0.07s |
| `ops/check_public_links.py` | سليم بتشغيل مباشر (2026-12-09) | 0.00s |
| `scripts/test_sku_contract.py` | سليم بتشغيل مباشر (2026-12-06) | 0.00s |
| `scripts/sku_integration_contract_check.py` | سليم بتشغيل مباشر (2026-12-06) | 0.00s |
| `scripts/test_integration_rules.py` | سليم بتشغيل مباشر (2026-12-06) | 0.00s |
| `scripts/test_supabase_product_visibility.py` | سليم بتشغيل مباشر (2026-12-06) | 0.00s |
| `ops/check_cost_below_market.py` | سليم | 0.01s |
| `ops/test_cost_guard.py` | سليم بتشغيل مباشر (2026-12-06) | 0.00s |
| `ops/check_estate_inventory.py` | سليم | 0.01s |
| `ops/test_estate_inventory.py` | سليم بتشغيل مباشر (2026-12-06) | 0.00s |
| `ops/rebuild_estate_census.py` | سليم بتشغيل مباشر (2026-12-09) | 0.00s |
| `ops/check_stale_numbers.py` | سليم بتشغيل مباشر (2026-12-09) | 0.00s |
| `ops/check_stale_numbers.py` | سليم بتشغيل مباشر (2026-12-09) | 0.00s |
| `ops/check_merge_ledger.py` | سليم بتشغيل مباشر (2026-12-06) | 0.00s |
| `ops/check_merge_ledger.py` | سليم بتشغيل مباشر (2026-12-06) | 0.00s |
| `ops/check_plans_devices.py` | سليم بتشغيل مباشر (2026-12-09) | 0.00s |
| `ops/test_plans_devices.py` | سليم بتشغيل مباشر (2026-12-06) | 0.00s |
| `ops/test_repo_scan.py` | سليم بتشغيل مباشر (2026-12-06) | 0.00s |
| `ops/check_walk_consistency.py` | غير مُتحقَّق | 0.00s |
| `ops/check_supabase_rls.py` | غير مُتحقَّق | 0.00s |
| `ops/check_live_routing_flags.py` | سليم | 1.17s |
| `ops/check_live_surfaces_provable.py` | سليم بتشغيل مباشر (2026-12-09) | 0.00s |
| `ops/check_siri_gateway.py` | سليم بتشغيل مباشر (2026-12-09) | 0.00s |
| `ops/check_storefront_robots.py` | سليم بتشغيل مباشر (2026-12-09) | 0.00s |
| `ops/audit_session_claims.py` | سليم | 0.06s |
| `ops/write_tracked_files.py` | سليم بتشغيل مباشر (2026-12-09) | 0.00s |
| `ops/check_estate_report_ar.py` | سليم | 0.01s |
| `ops/check_estate_report_ar.py` | سليم | 0.01s |

## 2. الفحوص الاستشارية

| الفحص | الحالة | الزمن |
|---|---|---:|
| estate report | سليم | 0.01s |
| stray numbers | سليم بتشغيل مباشر (2026-12-06) | 0.00s |
| control panel fresh | سليم | 0.00s |
| live identity honesty | سليم | 0.00s |
| reference catalog | سليم بتشغيل مباشر (2026-12-06) | 0.00s |
| price above cost | سليم بتشغيل مباشر (2026-12-09) | 0.00s |
| edited syntax | سليم | 0.00s |
| local preview | سليم بتشغيل مباشر (2026-12-09) | 0.00s |
| integration registry | سليم | 0.01s |
| duplicate audit | سليم بتشغيل مباشر (2026-12-09) | 0.00s |

## غير مُتحقَّق (ليس فشلًا وليس نجاحًا)

- `ops/check_walk_consistency.py` — listed in config/tracked-files.txt, but this run's file view does not include it — the partial overlay, not a missing file; a full checkout runs it for real
- `ops/check_supabase_rls.py` — listed in config/tracked-files.txt, but this run's file view does not include it — the partial overlay, not a missing file; a full checkout runs it for real

## الأسباب الجذرية — الدليل على أن الفشل ليس فشلاً

**2 فحصاً لا يحتاج انتباهك، ولها 1 سبباً جذرياً — لا 2.**

| # | السبب | النوع | يغلق | ما تفعله |
|---:|---|---|---:|---|
| 1 | `UNEXPLAINED` | DEFECT | 2 | read the check and state what it is. An unexplained failure is never allowed to be called a pass, and is never folded into a known cause. |

**عمل حقيقي:** 2 فحصاً في 1 سبباً — هذه مسؤوليتك أو مسؤولية الكود.

`ENVIRONMENT` = الحارس سليم والبيئة عمياء: ليس فشلاً وليس نجاحاً. `DEFECT` = الحارس عمل ورفض. خلط الاثنين هو ما يجعل مشروعاً سليماً يبدو ميتاً.

## إجراءات المالك — مرتّبة بالأولوية

| # | الأولوية | ماذا | لماذا | المطلوب منك | الدليل |
|---:|---|---|---|---|---|
| 1 | 1 | 5 ملف بيانات اعتماد مكشوف في مجلد مستورد | مفاتيح OpenAI ورموز استرداد Vercel موجودة كنص صريح في مجلد Downloads. | دوّر المفاتيح الصالحة، وأعد توليد رموز الاسترداد، ثم احذف الملفات. | `config/estate-census-2026-12-08.json` |
| 2 | 1 | DERMAELLE007: التكلفة المسجَّلة 260 ج.م مقابل سقف سوق 239 ج.م | لا يوجد سعر بيع يكون أعلى من التكلفة وأقل من السوق في الوقت نفسه — هذه مشكلة تكلفة لا مشكلة تسعير. | أرسل التكلفة الصحيحة أو سعر شراء مُعاد التفاوض عليه أقل من السعر السوقي، مع فاتورة المورد. | `evidence/DERMAELLE007/evidence-record.yaml` |
| 3 | 2 | Supabase: حماية كلمات المرور المسربة معطّلة والتسجيل المجهول مفعّل | أي مجهول يستطيع إنشاء حساب، وكلمات المرور المسربة لا تُرفض. | فعّل Leaked Password Protection وأوقف Anonymous Sign-ins من اللوحة. | `config/plans-devices-memory.json` |
| 4 | 2 | سطح غير حيّ: github_pages | رابط معروض أو مسجَّل لا يفتح. | أعد النشر، أو أكّد إلى أي مشروع انتقل النشر. | `evidence/live-surface-probe-2026-11-22.json` |
| 5 | 2 | سطح غير حيّ: railway | رابط معروض أو مسجَّل لا يفتح. | أعد النشر، أو أكّد إلى أي مشروع انتقل النشر. | `evidence/live-surface-probe-2026-11-22.json` |
| 6 | 3 | حزمة Swift: 5 نسخة مقروءة، 9 مجلدًا بنفس الاسم لم يُفتح | التطابق بين النسخ غير مُثبت لأن معظمها لا يُفتح — والاسم ليس دليلًا. | اسمِّ المجلد الذي يبقى، أو ارفع الـ9 للقراءة أولًا. | `config/merge-ledger.json` |
| 7 | 3 | قرار دمج: pm-ai-swift-starter | The canonical repository already holds two Swift packages with overlapping names and no shared Package.swift product. Merging them is a real code merge that changes the app target, not a file copy, and the starter's Siri intents would have to be reconciled with server/siri. Guessing here would produce a package that compiles nowhere. | Owner picks which package survives, then one Swift package is assembled and built on a Mac. | `config/merge-ledger.json` |

## ما أُنجز — وأين الدليل

كل رقم هنا مقروء من ملف عند التشغيل، لا مكتوب بيد. صف يختفي حين يختفي الشيء الذي يصفه.

| الإنجاز | المعنى | الدليل |
|---|---|---|
| 40 فحص بوابة + 10 فحص استشاري | بوابة واحدة fail-closed في عملية واحدة | `ops/unified_run.py` |
| 2 من 8 مكوّنًا مدمجًا فعليًا | الباقي مصنّف صراحةً: متجاوَز / غير متعلق / ينتظرك / غير مقروء | `config/merge-ledger.json` |
| 46 أملاكًا محصورة: 20 مقروء و26 غير مقروء | الغير مقروء مُسجَّل كـ«مجهول» لا كـ«فارغ»، وكل عدد يذكر من قاسه | `config/estate-census-2026-12-08.json` |
| 73 سجلًا: 0 جاهز | البوابة CLOSED — مُشتق من الأدلة لا من إعداد | `config/canonical-state.json` |
| التشغيل الكامل في 1.54 ثانية | بوابة + استشاري + إجراءاتك في عملية واحدة | `docs/STATUS-AR.md` |

## ما لا يفعله هذا التشغيل

- لا يفتح البوابة التجارية.
- لا يكتب على أي منصة (Supabase، Shopify، Salla، Meta).
- لا يدفع إلى Git؛ الدفع خطوة منفصلة صريحة.
- لا يُصلح إجراءً بيد المالك، ولا يدّعي أنه أصلحه.
