# كل الأرقام — تقرير واحد، ومَن قاس كل رقم

> **مُولَّد آليًا** بواسطة `ops/build_estate_report_ar.py` — لا تُحرِّره، عدّل المصدر ثم أعد التوليد.
> كل رقم هنا أعاد السكربت حسابه من الملف الذي يملكه في لحظة التوليد. أي رقم لا يمكن إعادة حسابه
> يُطبع `غير معروف` بدل أن يُنقل من ذاكرة.

## الحكم في سطر

- `list_repositories()` رجّع **46** مدخلًا. `list_items()` نُودي على **كل** id واحدًا واحدًا:
  **20** فتح، و**26** رجّع خطأ الـbookmark.
- من الـ20 المقروءة: **17** مشروعًا + **3** مجموعة.
- دمج المشاريع: **0** من 8 مكوّنًا موجود فعلًا في المستودع؛ الباقي
  مصنّف صراحةً واحدًا واحدًا، ولا واحد منها «مدموج» بالكلام.
- البوابة التجارية **CLOSED** ولم تُمس.

## 1. الأملاك — 46 مدخلًا، مقيسة بالـid

| البند | العدد | كيف قيس |
|---|---|---|
| إجمالي المدخلات | 46 | `list_repositories()` |
| مقروء | 20 | `list_items()` نجح على الـid |
| محجوب | 26 | `list_items()` رجّع خطأ bookmark — مجهول، لا فارغ |
| منها مشاريع مقروءة | 17 | نوع المدخل `project` |
| منها مجموعات مقروءة | 3 | نوع المدخل `collection` |

**غير مقروء بحسب الاسم** (الاسم وحده، وهذا ليس وصفًا لمحتواها):

| الاسم | عدد المجلدات غير المقروءة |
|---|---|
| `Documents` | 9 |
| `File Provider Storage` | 8 |
| `Downloads` | 4 |
| `com~apple~CloudDocs` | 3 |
| `Repositories` | 2 |

مجموع الأسماء = **26** = عدد المحجوب. لو ما طابقش، الحارس يفشل.

## 2. الدمج والتوحيد — 8 مكوّنات، كل واحد بمصير مسمّى

| الحالة | العدد | المكوّنات |
|---|---|---|
| superseded | 2 | `siri-gateway-candidate-1.0.2`, `pm-cosmetics-monorepo` |
| unrelated | 2 | `pm-cosmetics-hub-exercise`, `orchestrator-rust-framework` |
| blocked-readonly | 1 | `unreadable-imports` |
| partially-merged | 1 | `b2b-distribution-pack` |
| pending-owner-decision | 1 | `pm-ai-swift-starter` |
| targets-missing | 1 | `airtable-contract-checks` |

### قاعدة الدمج

> المكوّن لا يُعد «مدموجًا» إلا إذا وُجد في مسار مسمّى داخل المستودع ثم **شغّله فحص**. 
> مكوّن موصوف فقط = غير مدموج. مكوّن مساراته غير موجودة = غير مدموج، مهما قال السجل.

#### `b2b-distribution-pack` — partially-merged

- المصدر: 04P2G4_M1E-_W6Keu-BLS (PMCOSMETICS Merchant Distribution)
- ماذا: Standard-library-only generator of per-distributor wholesale packs; fail-closed on the same evidence gates.
- المسارات في المستودع: `ops/b2b/README.md`, `ops/b2b/src/pmcosmetics_distribution.py`, `ops/b2b/src/run_all.py`, `ops/b2b/src/preflight.py`, `ops/b2b/data/commercial-rules.json`, `ops/b2b/data/catalog-groups.json`, `ops/b2b/tests/test_gate.py`
- المطلوب: Copy ops/b2b/src/{pmcosmetics_distribution,run_all,preflight}.py and ops/b2b/tests/test_gate.py from the source folder, then set this row back to `merged` once the guard agrees. Until then the merge is partial and this row says so.

#### `airtable-contract-checks` — targets-missing

- المصدر: xJmOQOvz8WzTP3VuD8Nwj (Review Checks)
- ماذا: Pure-Python Airtable mapping contract: pagination, 403 handling, price coercion, image-link rejection.
- المسارات في المستودع: `tests/airtable/checks/airtable_contract.py`, `tests/airtable/checks/run_airtable.py`
- المطلوب: Copy tests/airtable/checks/{airtable_contract,run_airtable}.py in, then set this row to `merged` once the guard sees both files.

#### `siri-gateway-candidate-1.0.2` — superseded

- المصدر: c8uWWCpKCPZviAm5d841q and 1 other readable copy
- ماذا: Standalone Express read-only gateway for Apple Shortcuts.
- المسارات في المستودع: `server/siri/index.mjs`, `server/siri/shopify-readonly.mjs`, `server/siri/audit.mjs`, `server/siri/report.mjs`
- السبب: The canonical server already mounts the same contract as server/siri/*: GET-only, 403 APPROVAL_REQUIRED on every mutating verb, constant-time bearer compare, 503 when unconfigured, rate limited. Its guard ops/check_siri_gateway.py passes. Copying the standalone app in would create a second gateway with its own dependency set, which is the opposite of one operation.
- المطلوب: Do not merge. Delete the 8 duplicate imports when the owner wants the folder clutter gone.
- العدّ المقيس: readableVerified = 2 · unreadableSameName = 8 · foldersOnRecord = 10

#### `pm-ai-swift-starter` — pending-owner-decision

- المصدر: R5C-L4bNlqFNC5jp83CgS and 4 other readable copies
- ماذا: PM_COSMETICS_HUB_PM_AI_Starter Swift package (PMAICore, Segmenter, Siri intents, asset downloader, audit policy).
- المسارات في المستودع: `ios/PMBeautyAssistantCoreAI`, `ios/PMBeautyAssistantFoundationModels`
- السبب: The canonical repository already holds two Swift packages with overlapping names and no shared Package.swift product. Merging them is a real code merge that changes the app target, not a file copy, and the starter's Siri intents would have to be reconciled with server/siri. Guessing here would produce a package that compiles nowhere.
- المطلوب: Owner picks which package survives, then one Swift package is assembled and built on a Mac.
- العدّ المقيس: readableVerified = 5 · unreadableSameName = 9 · foldersOnRecord = 14

#### `pm-cosmetics-monorepo` — superseded

- المصدر: RR0hEJtqHBva8J_TrGplw (PM Cosmetics)
- ماذا: An earlier monorepo with its own PLAN/PLAN_STATUS/REVIEW and Airtable import.
- السبب: Its open items are exactly the ones the canonical gates now enforce (publish gate, evidence, SKU contract, single number). Keeping it as a second source of truth is how the estate accumulated duplicates — five of them measured on 2026-12-08, not the nineteen this line used to claim.
- المطلوب: Reference only. Read it for history; never cite it as evidence.
- مكرّرات مقيسة: 5

#### `pm-cosmetics-hub-exercise` — unrelated

- المصدر: tAbTs92o84fY_bxIe-Rgx (PM-COSMETICS-HUB)
- ماذا: GitHub's 'Introduction to GitHub' exercise template.
- السبب: The repository name is the brand but the contents are a tutorial. Nothing to merge.

#### `orchestrator-rust-framework` — unrelated

- المصدر: Kny7VuoDkEnbyxdxK4gS6 (orchestrator)
- ماذا: A Rust/Android declarative resource-management framework.
- السبب: Third-party framework with PMCosmetics branding patched into its README. Not a commerce asset.

#### `unreadable-imports` — blocked-readonly

- المصدر: 26 imported folders the app cannot open
- ماذا: unknown
- السبب: Failed to resolve the bookmark — permission denied. Unknown is not empty, and unknown is also not identical to a folder that happens to share its name. Nothing may be merged from, counted as a copy of, or deleted on the strength of a folder nobody can read.
- المطلوب: Re-import the folders from Files, then re-run ops/rebuild_estate_census.py --write and ops/check_estate_inventory.py.
- العدّ المقيس: unreadable = 26

## 3. المحجوب — 26 مجلدًا لا يعرف عن محتواها شيء

> **مجهول ≠ فارغ**، و**مجهول ≠ نسخة مكرّرة**.
> مجلد لم يُفتح لا يُحذف، ولا يُعد نسخة من مجلد آخر، ولا يدخل في الحصر كأنه مقروء.

الاستثناء الوحيد في السجل: `6T2SwREn1NoScHB9KRw4U` **مقروء فعلًا** وبلا محتوى — هذا «فارغ» بدليل، لا «فارغ» بالافتراض.

## 4. الأرقام الثمانية التي طلبتها

| المحور | الملف الذي يملكه | المقيس الآن |
|---|---|---|
| الأرقام | `config/brand-identity.json` | متحكّم واحد `01277981581` · معتمد 3 · مسحوب يُحوَّل 4 |
| السجلات | `config/canonical-state.json` | سجلات 73 · جاهز للنشر **0** · البوابة CLOSED |
| الموصلات | `config/empire-unified-registry.json#channels` | معلَن 23 · يوصل زبونًا فعلًا 2 |
| الحسابات | `config/account-integration-matrix.json` | بريدان (shukrypeter79@gmail.com, shukrypeter102@gmail.com) · باك-أب 2 |
| الأجهزة | `config/plans-devices-memory.json#devices` | 3 جهازًا معروف الوجود · **0** معروف الطراز/السعة |
| المنصات | `config/platform-identity.json` | 18 اسمًا · 11 منصة خارجية حقيقية |
| الخطط | `config/plans-devices-memory.json#plans` | 8 خطة · **1** بسعر/مقاعد مقروءة من المزوّد |
| الذاكرة | `config/plans-devices-memory.json#memory` | 4 مخزنًا · **1** مقيس فعلًا |

الرقم الرابع في كل سطر — «جاهز»، «مقيس»، «معروف» — هو الفرق بين الاسم والواقع. هذه أرقام صفرية
بشكلها، وهذا هو الخبر: عندك 8 خطط و0 سعر مقروء، 3 أجهزة و0 طراز معروف، 4 مخازن و1 مقيس.

## 5. المجموعة `default` — حيث الأعداد الثلاثة لحقيقة واحدة

| البند | العدد | ما الذي يعدّه بالضبط |
|---|---|---|
| طلبات | 13 | إجمالي |
| سكربتات | 30 | الجذر فقط — وهو ما يعلنه التطبيق |
| سكربتات داخل مجلدات | 47 | `list_items` المتكرر |
| **إجمالي السكربتات** | **77** | مجموع الاثنين — والاثنان صحيحان عن مجموعتين مختلفتين |
| SSH | 3 | على 2 مضيفًا |
| متصفحات | 39 | إجمالي |
| متغيرات | 13 | منها **10** فارغة |
| طلبات بلا endpoint | 9 | 7 عنوانًا — كلها مُعدَّدة سطرًا سطرًا في السجل |

المتغيرات غير الفارغة: `SALLA_API_BASE`, `SALLA_REDIRECT_URI`, `SALLA_SCOPES`. و`SALLA_REDIRECT_URI` مضبوط على `https://localhost/callback` — هذا إعداد خاطئ حقيقي،
لأن callback على localhost لا يصل إليه أي هاتف ولا أي خادم.

## 6. GitHub — ما قيس بلا توكن، وما لم يُثبت

| ادعاء جرى اختباره | النتيجة |
|---|---|
| PMCOSMETICSHUB/pmcosmetics-empire-11countries-16ab3b52 | HTTP 200 |
| PMCOSMETICSHUB/pmcosmetics-empire-11countries | HTTP 404 Not Found |
| branch fix/launch-gate-2026-11-29 exists on the remote | does not exist |
| shukrypeter79-max is the organisation PMCOSMETICSHUB | false — two different accounts with the same display name |
| the org has one repository | false — it has 8 |

**ما لم يُثبت:** أي من الاثنين يمنع الدفع — صلاحية كتابة المفتاح، أم قاعدة حماية على الفرع. 
المفتاح نفسه **مقبول** (GitHub رد بـ`Invalid command` بعد التوثيق، لا `Permission denied`).

## 7. التصحيحات — كل رقم غلط، وأين مكتوب صح

> هذا الجدول **مقروء** من الملفات (حقول `earlierClaim` و`note` والتصحيحات المسجّلة).
> التصحيح المكتوب في المصدر يظهر هنا؛ والتصحيح المسحوب يختفي.

| أين | الادعاء القديم والحقيقة |
|---|---|
| `config/estate-census-2026-12-08.json → note` | 46 = 20 readable (17 projects + 3 collections) + 26 unreadable. An earlier revision said 34 / 12. The twelve were the entries that failed on first measurement; the other twenty-two were never re-asked, and the totals were typed rather than derived. ops/check_estate_inventory.py now compares id SETS against the observation and fails on any disagreement. |
| `config/estate-census-2026-12-08.json → whyTheFirstDiagnosisLookedRight` | Because the 404 is real — PMCOSMETICSHUB/pmcosmetics-empire-11countries genuinely does not exist. The mistake was inferring that the working copy pointed at it. A true fact, used to answer a question it did not address, is how a confident wrong diagnosis gets written down. |
| `config/estate-census-2026-12-08.json → note` | The app shows this entry's source as git@github.com:PMCOSMETICSHUB/pmcosmetics-empire-11countries.git, and that address DOES NOT EXIST: api.github.com answers 404 Not Found for it. Only the -16ab3b52 name resolves (id 1360904454). An earlier revision of this file claimed 'both names exist on GitHub' — that was wrong, and it was wrong in the most expensive place: a repo-name claim nobody had queried. Verified 2026-12-08 by direct API read, see githubState below. |
| `config/estate-census-2026-12-08.json → note` | Earlier monorepo with its own PLAN/PLAN_STATUS/REVIEW. Its open items are superseded by the canonical repository's gates; it must not be treated as a second source of truth. |
| `config/estate-census-2026-12-08.json → note` | 23 channels are declared and each carries an explicit pending reason; two of them actually reach a customer: the Take App storefront and the WordPress+Paymob site. This said 24 in the first draft — a number typed from memory while the registry listed 23, which is the whole reason ops/check_estate_inventory.py now recomputes it instead of trusting this line. |
| `config/estate-census-2026-12-08.json → note` | This line said two addresses while the matrix held four and, from 2026-12-11, six. It is now recounted by ops/check_estate_inventory.py from the matrix itself, so the next address added cannot leave this axis behind. |
| `config/merge-ledger.json → earlierClaim` | This row said 'and 8 identical copies'. It was wrong twice over: only 2 copies were readable, and the other 8 were never opened, so 'identical' was an assumption from a folder name. ops/check_merge_ledger.py now refuses a sourceCount whose parts do not add up to the folders on record. |
| `config/merge-ledger.json → earlierClaim` | This row said 'and 7 identical copies', implying 8 readable. Five were measured. Identical contents across the rest is unproven because the rest cannot be opened. |
| `config/merge-ledger.json → earlierClaim` | This said 19 duplicates. The 2026-11-29 snapshot did list 19 duplicate-import rows, but 14 of those entries were folders that never opened: they were classified as duplicates from a display name matching a readable folder. A name is not a fingerprint. Unknown is not a duplicate. |
| `config/merge-ledger.json → earlierClaim` | This row said 12. Twelve was the count of entries that failed on first measurement; the other fourteen were never re-asked until 2026-12-08. |

## 8. ما بقي بيدك — ولا يستطيع أي كود تنفيذه

| # | ماذا | لماذا لا يستطيع الكود |
|---:|---|---|
| 1 | إعادة استيراد الـ26 مجلدًا المحجوب من تطبيق Files | خطأ bookmark لا يُصلح من داخل ملف |
| 2 | تدوير 5 بيانات اعتماد مكشوفة ثم حذف الملفات | المفاتيح نفسها لا تُقرأ من هنا |
| 3 | `DERMAELLE007`: تكلفة 260 مقابل سقف سوق 239 | يحتاج فاتورة مورد أو إعادة تسعير |
| 4 | Supabase: تفعيل حماية الكلمات المسربة وإيقاف التسجيل المجهول | إعداد على اللوحة |
| 5 | نشر `github_pages` و`railway` | لا شيء منشور فعلًا |
| 6 | اختيار حزمة Swift التي تبقى | قرار يغيّر هدف التطبيق |
| 7 | منح المفتاح صلاحية كتابة أو رفع قاعدة الحماية عن `fix/**` | إعداد مستودع على GitHub |

## 9. ما لم يفعله هذا التقرير

- لم يفتح البوابة، ولم ينشر منتجًا، ولم يغيّر سعرًا أو رمزًا أو قائمة دخول.
- لم يكتب على أي منصة، ولم يدفع إلى Git، ولم يحذف مجلدًا.
- لم يقرأ أي سر، ولم يُطبع أي قيمة اعتماد.
- لم يقل عن مجلد محجوب إنه فارغ أو مكرّر.

*كل رقم في هذا الملف بلا تاريخ كان سيتحول إلى حقيقة مؤكدة. تاريخ التوليد: 2026-12-08 — وأي رقم مقيس بعده يحمل تاريخه بجانبه.*
