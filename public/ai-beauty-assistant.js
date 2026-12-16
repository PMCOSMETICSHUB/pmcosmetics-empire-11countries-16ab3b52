const $ = (id) => document.getElementById(id);
const messages = $("messages");
const products = $("products");
const status = $("status");
const escapeHtml = (value) => String(value ?? "").replace(/[&<>"']/g, (c) => ({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}[c]));
function addMessage(text, role) {
  const node = document.createElement("div");
  node.className = "msg " + role;
  node.textContent = text;
  messages.append(node);
  messages.scrollTop = messages.scrollHeight;
}
function productCard(p) {
  const title = p.name || p.product || "منتج من الكتالوج";
  const amount = p.price ?? p.base_price;
  const price = amount == null ? "السعر غير متاح" : String(amount) + " " + (p.currency || "EGP");
  return '<article class="product"><strong>' + escapeHtml(title) + '</strong><small>' +
    escapeHtml(p.brand || p.category || "PM COSMETICS HUB") + " · " + escapeHtml(price) +
    (p.sku ? " · SKU " + escapeHtml(p.sku) : "") + '</small></article>';
}
async function search(query) {
  const q = String(query || "").trim();
  if (!q) return;
  addMessage(q, "user");
  $("question").value = "";
  $("send").disabled = true;
  status.textContent = "جارٍ البحث في الكتالوج النشط…";
  products.replaceChildren();
  try {
    if ($("model-consent").checked) {
      const aiResponse = await fetch("/api/ai/assistant", {
        method: "POST",
        headers: { "Content-Type": "application/json", Accept: "application/json" },
        credentials: "same-origin",
        body: JSON.stringify({ question: q, consentToModel: true })
      });
      const aiData = await aiResponse.json().catch(() => ({}));
      if (aiResponse.ok && aiData.ok) {
        addMessage(aiData.answer, "bot");
        const verified = Array.isArray(aiData.products) ? aiData.products : [];
        products.innerHTML = verified.map(productCard).join("");
        status.textContent = (aiData.model ? "Meta Model API · " + aiData.model : "الكتالوج النشط") + " · " + verified.length + " نتيجة موثقة · قراءة فقط";
        return;
      }
      status.textContent = "خدمة الذكاء الاصطناعي غير متاحة؛ سيتم استخدام البحث المباشر في كتالوج PM فقط.";
    } else {
      status.textContent = "لم يتم تفعيل مشاركة السؤال مع Meta؛ يجري البحث في كتالوج PM فقط.";
    }

    const response = await fetch("/api/ai/assistant/catalog-search?q=" + encodeURIComponent(q), {
      headers: { Accept: "application/json" },
      credentials: "same-origin"
    });
    const data = await response.json();
    if (!response.ok || !data.ok) throw new Error(data.reason || "CATALOG_UNAVAILABLE");
    const rows = Array.isArray(data.products) ? data.products : [];
    if (!rows.length) {
      addMessage("لم أعثر على منتج مطابق في الكتالوج النشط حالياً. يمكنك تجربة اسم فئة أو علامة تجارية أخرى.", "bot");
      status.textContent = "اكتمل البحث · لا توجد نتائج مطابقة";
    } else {
      addMessage("وجدت " + rows.length + " نتيجة مستوفية لأدلة التحقق. هذه نتائج بحث وليست توصية طبية أو تأكيداً لتوفر المخزون لحظة الشراء.", "bot");
      products.innerHTML = rows.slice(0, 8).map(productCard).join("");
      status.textContent = "نتائج: " + rows.length + " · المصدر: الكتالوج النشط · قراءة فقط";
    }
  } catch (error) {
    addMessage("تعذر الوصول إلى الكتالوج النشط الآن. لم أستخدم بيانات بديلة أو منتجات افتراضية.", "bot");
    status.textContent = "الكتالوج غير متاح: " + (error.message || "خطأ غير معروف");
  } finally {
    $("send").disabled = false;
    $("question").focus();
  }
}
$("chat").addEventListener("submit", (event) => {
  event.preventDefault();
  search($("question").value);
});
document.querySelectorAll("[data-q]").forEach((button) => {
  button.addEventListener("click", () => search(button.dataset.q));
});
