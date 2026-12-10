# التلاتة حساب واحد بثلاث أبواب — والفرع مش مرفوع

راجعت التلاتة من GitHub API مباشرة. كلهم موجودين، ومش متكررين: كل واحد بيخدم غرض.

## التحقق

| الحساب | النوع | معرّف | مستودعات عامة | اتعمل | آخر نشاط |
|---|---|---|---:|---|---|
| `shukrypeter79-max` | User | 294992624 | 3 | 2026-06-19 | 2026-11-27 |
| `shukrypeter102-arch` | User | 298946643 | 11 | 2026-07-02 | 2026-12-06 |
| `PMCOSMETICSHUB` | Organization | 316262186 | 8 | 2026-08-12 | 2026-11-21 |

**ملاحظة**: حساب `shukrypeter79-max` اسمه المعروض **PMCOSMETICSHUB** — فإنت ممكن تشوف نفس الاسم في مكانين وهو حساب شخصي مش المنظمة.

## إيه اللي في كل واحد

### `shukrypeter79-max` — مستودعات الشوكة
- `-P.M-Cosmetics` (fork) · `deepl-cli` (fork) · `PMCOSMETICSHUB` (fork)

التلاتة **forks**، مفيش مستودع أصلي. فالحساب ده بيستخدم للنسخ، مش للبناء.

### `shukrypeter102-arch` — المستودعات الأصلية (البناء الحقيقي)
- `pmcosmetics-empire-11countries` — **fork**، 3,098 كيلو، آخر دفع 2026-10-13، الصفحة `pmcosmetics-empire-11countries.vercel.app`
- `PM-COSMETICS-HUB` · `Pmcosmetics` · `pm_cosmetics_central` · `react-contribution-empire`
- شوكات لمنتجات جوجل/ميتا العامة: `orchestrator` · `documentation` · `node-v26.10.0-win-x64` · `Unreal-MRUtilityKitSample` · `Unreal-OBBSample`

ده أغنى حساب. لكن ركّز: المستودع الكبير اللي فيه الـvercel **هو fork**.

### `PMCOSMETICSHUB` — المنظمة
8 مستودعات: `astryx` · `github-app-js-sample` · `introduction-to-github` · `codespaces-blank` · `pmcosmetics-hub-11-countries` (**archived**) · `PMCOSMETICSHUB` · `pmcosmetics-empire-11countries-16ab3b52` · `pmcosmetics-hub-11-countries-634f76ab`

## المشروع مبعوز على عشرة

| # | المستودع | مالك | وصف |
|---|---|---|---|
| 1 | `pmcosmetics-empire-11countries` | `shukrypeter102-arch` | fork · 3,098 كيلو · vercel |
| 2 | `pmcosmetics-empire-11countries-16ab3b52` | **المنظمة** | **remote بتاعنا** · 1,310 كيلو |
| 3 | `pmcosmetics-hub-11-countries` | المنظمة | **archived** |
| 4 | `pmcosmetics-hub-11-countries-634f76ab` | المنظمة | fork |
| 5 | `pm_cosmetics_central` | `shukrypeter102-arch` | فاضي (size 0) |
| 6 | `PM-COSMETICS-HUB` | `shukrypeter102-arch` | TypeScript |
| 7 | `-P.M-Cosmetics` | `shukrypeter79-max` | fork |
| 8 | `PMCOSMETICSHUB` | المنظمة | صفحة المنظمة |
| 9 | `PMCOSMETICSHUB` | `shukrypeter79-max` | fork للصفحة |
| 10 | `Pmcosmetics` | `shukrypeter102-arch` | TypeScript |

**ده مفيش فيه مشكلة تقنية.** ده عشر نسخ من نفس الفكرة، كلها باسم متقارب، في تلات حسابات.
وقبل «دمج وتوحيد كل المشاريع» لازم يتحدد **واحد** كنُسخة الشغل الرسمية. المسألة مش
هندسية — دي قراءة ملكية، وإنت اللي بتقراها.

## الفرع بتاعنا مش على الريموت — ده سبب فشل الرفع

الريموت الفعلي (مقروء من `git remote -v`, مش من الذاكرة):

```
git@github.com:PMCOSMETICSHUB/pmcosmetics-empire-11countries-16ab3b52.git
```

الفرع`fix/launch-gate-2026-11-29` اللي بنينا عليه ~40 كوميت. فروع الريموت السبعة:

`audit/pmhub-review-2026-12-01` · `fix/cosmetics-only-catalog-schema` ·
`fix/railway-node-runtime-provider-2026-11-23` · `fix/restore-real-image-staging-contract-2026-11-05` ·
`fix/slsa-generator-v2-1-0` · **`main`** (`88dd91a`) · `sync/canonical-empire-20260930`

**فرعنا مش ضمنهم.** يعني مفيش كوميت واحد من الأربعين وصل الريموت. الرفع مش «اتعطّل» — الرفع **لم يحدث أبدًا**.

السبب الأرجح: مفتاح SSH بتاع الجهاز مش مسجّل على حساب عنده صلاحية الدفع للمستودع ده.
`git ls-remote` رجّع رفض مصادقة، وده رفض صلاحية، مش رفض شبكة.

### الطريق لإصلاحه — مفيش منه مفر
الدفع لازم يعدّي بالتصريح من إنت، لأني مش بقدر أدخل إعدادات حسابك ولا أضيف مفتاح.
خيارين، وأنا بعمل الجزء التقني في كل واحد:

**أ) مفتاح SSH (الأنضف)**: يتضاف مفتاح الجهاز في GitHub → Settings → SSH and GPG keys
على الحساب اللي عنده الدفع على `PMCOSMETICSHUB/...-16ab3b52`. بعدها `git_push` بيشتغل مباشرة.
وأنا أعرف البصمة الحالية تقول «مش مسجّل» — بس محتاج أطبع المفتاح العام عشان تقراه.

**ب) رفع بـHTTPS بتوكن**: أحوّل الريموت لـ`https://`، و`git_push` بيطلب توكن مرة واحدة
والتوكن بيتخزن في الـkeychain. أسهل، بس التوكن بيبقى Personal Access Token بصلاحية `repo`.

أنا **مش غيّرت الريموت ولا حاولت ترفع تاني في الرسالة دي**. أول ما تقول أنهي طريق،
أنفّذه وأراجع إن الأربعين كوميت بقوا على الريموت بالأرقام.

## الحدود
- كل الأرقام فوق من GitHub API حاليًا، مش من ذاكرة ولا من نسخة محفوظة.
- عدد المستودعات ده **العام** بس. لو فيه مستودعات خاصة، الـAPI بلا تصريح مش هيشوفها،
  فممكن العدد الحقيقي أكبر.
- مفيش تصريح للدفع عندي على أي من التلاتة، فمش هأكّد مين Admin على مين.
