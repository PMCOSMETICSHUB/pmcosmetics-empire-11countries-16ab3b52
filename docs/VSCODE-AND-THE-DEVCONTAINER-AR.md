# VS Code — «البرنامجين» وإيه اللي في المستودع

## أول حاجة: «البرنامجين» مش برنامجين
VS Code عنده **نسختين** بس، ومش تنصيبين مختلفين:

| النسخة | إيه هي |
|---|---|
| **Stable** | الإصدار المستقر، اللي بيتحدّث كل شهر |
| **Insiders** | بناء **يومي**، فيه الميزات قبل صدورها، **بيشتغل جنب Stable** |

من صفحة Microsoft نفسها: «Side-by-side install — Runs next to the Stable build,
so you can use either». يعني اللي شفته تنصيبين على الجهاز غالبًا **Stable + Insiders**،
وده **مقصود**، مش تكرار ولا خطأ.

الخطر الوحيد في Insiders (بكلام Microsoft): «Has the most recent changes and
**may occasionally break**». فلو شغل المشروع بيقع بشكل غريب، جرّب Stable الأول.

**مش عارف** أنهي اتنين عندك بالظبط — ممكن يكون Stable على الجهاز + Insiders، أو
Visual Studio (غير VS Code) + VS Code. الصورة مش موضّحة ده، ومش هأخمّن.

## اللي في المستودع فعلاً
السكربت `search` على `.vscode|devcontainer|launch.json|settings.json` رجّع:

```
.devcontainer/devcontainer.json          → صورة universal:2، features فاضية
archive/legacy-Pm/.gitignore             → .vscode/ متجاهَل
archive/legacy-Pmcosmetics/.gitignore    → .vscode/ متجاهَل
archive/legacy-Pmcosmetics-Hub/.gitignore→ .vscode/ متجاهَل
```

`/project/.vscode` **مش موجود** (صفر نتيجة). يعني مفيش إعدادات VS Code محفوظة في المشروع
الحالي — التلاتة اللي ظهروا كلهم في `archive/` (نسخ قديمة) أو `.devcontainer`.

### `.devcontainer/devcontainer.json` — سطرين
```json
{
  "image": "mcr.microsoft.com/devcontainers/universal:2",
  "features": {}
}
```

ده معناه: لو فتحت المشروع في **Codespaces** أو **Dev Container**، هيقوم على صورة
Microsoft العامة `universal:2` (بتنزّل Node وPython وغيرهم)، **ومفيش features مضافة**.

**وفيه فجوة**: المشروع فيه `requirements` بايثون وسكربتات `ops/*.py` كتير. الصورة
العامة **بتنزّل Python بس مش المكتبات**. يعني أول `python ops/unified_run.py` جوه
الكونتينر هيفشل لحد ما `pip install` تشتغل. مفيش `postCreateCommand` ولا
`requirements.txt` مربوط بالكونتينر.

## VS Code قناة بيع؟
**لأ.** زي الـ20 أداة اللي فاتوا. محرر نصوص وبيئة تطوير.

**بس** — والأهم — **قناة التعديل الوحيدة اللي أنا شغّال بيها هي مش VS Code أصلاً.**
أنا بكتب الملفات من هنا مباشرة. VS Code بتاعك مش بيدخل في الدورة، ومش هيفتح
المشروع ده تلقائيًا.

## اللي يستاهل تتصلح فعلاً
`.devcontainer` ناقص **حاجتين** يخلّوه شغّال:

1. `postCreateCommand` يثبّت مكتبات بايثون (`yaml`، وغيرها اللي السكربتات بتستوردها).
2. `features` تخصّ Node لو هتشغّل جزء الـTypeScript.

ساعتها أي إنسان (أو أي كونتينر) يفتح المشروع يلاقيه بيشتغل من أول مرة، بدل ما يقعد
يصلّح بيئة. **ده تحسين حقيقي في المشروع، مش في القايمة.**

## الحدود
- الصفحات دي اتقريت من `code.visualstudio.com/insiders` والمستودع. **مفيش تنصيب
  ولا تعديل على جهازك.** مش بقدر أشوف اللي متثبّت عندك.
- `.devcontainer` فيه سطرين بس — مفيش حاجة تانية مخفية.
- VS Code **مش هتحل** مشكلة الأوردرات. الأداة الـ21 في القايمة، والحصيلة لسه 2 قناة.
