// Pure, dependency-free helpers for the Siri gateway daily report.
//
// No I/O, no credentials, no Shopify import: this module only shapes numbers
// that the read-only Shopify client already returned. Keeping it pure is what
// lets the contract test run offline.

const toNumber = (value) => {
  const n = typeof value === "number" ? value : Number.parseFloat(String(value ?? ""));
  return Number.isFinite(n) ? n : 0;
};

const money = (set) => {
  const shopMoney = set?.shopMoney ?? set?.presentmentMoney ?? set ?? {};
  const amount = toNumber(shopMoney.amount);
  const currency = String(shopMoney.currencyCode || shopMoney.currency || "EGP").toUpperCase();
  return { amount, currency };
};

/** Flattens Shopify order nodes into the few fields the report needs. */
export function normalizeOrders(nodes) {
  return (Array.isArray(nodes) ? nodes : []).map((order) => {
    const total = money(order?.totalPriceSet ?? order?.total ?? null);
    const items = (order?.lineItems?.nodes ?? order?.lineItems ?? []) || [];
    return {
      name: String(order?.name ?? "").trim(),
      createdAt: String(order?.createdAt ?? "").trim(),
      financialStatus: String(order?.displayFinancialStatus ?? "").trim(),
      totalAmount: total.amount,
      currency: total.currency,
      items: items.map((item) => ({
        sku: String(item?.sku ?? "").trim(),
        name: String(item?.name ?? "").trim(),
        quantity: toNumber(item?.quantity)
      }))
    };
  });
}

/** Flattens Shopify product nodes into the fields the report needs. */
export function normalizeProducts(nodes) {
  const rows = Array.isArray(nodes) ? nodes : [];
  const counts = { ACTIVE: 0, DRAFT: 0, ARCHIVED: 0, OTHER: 0 };
  let totalInventory = 0;

  const products = rows.map((product) => {
    const status = String(product?.status || "OTHER").toUpperCase();
    counts[status in counts ? status : "OTHER"] += 1;
    const quantity = toNumber(product?.totalInventory);
    totalInventory += quantity;
    const price = money(product?.priceRangeV2?.minVariantPrice ?? null);
    return {
      id: String(product?.id ?? "").replace(/^gid:\/\/shopify\/Product\//, ""),
      title: String(product?.title ?? "").trim(),
      status,
      totalInventory: quantity,
      minPrice: price.amount,
      currency: price.currency
    };
  });

  return { products, counts, totalInventory };
}

/** Flattens variant nodes into low-stock candidates. */
export function normalizeInventory(nodes) {
  return (Array.isArray(nodes) ? nodes : []).map((variant) => ({
    id: String(variant?.id ?? "").replace(/^gid:\/\/shopify\/ProductVariant\//, ""),
    sku: String(variant?.sku ?? "").trim(),
    name: String(variant?.displayName ?? "").trim(),
    quantity: toNumber(variant?.inventoryQuantity)
  }));
}

/**
 * Builds the "PM Cosmetics today" report object.
 *
 * @param {object} input
 * @param {Array} input.orderNodes raw Shopify order nodes
 * @param {Array} input.productNodes raw Shopify product nodes
 * @param {Array} [input.variantNodes] raw Shopify variant nodes
 * @param {number} [input.lowStockThreshold] default 5
 */
export function buildDailyReport({
  orderNodes = [],
  productNodes = [],
  variantNodes = [],
  lowStockThreshold = 5
} = {}) {
  const orders = normalizeOrders(orderNodes);
  const { products, counts, totalInventory } = normalizeProducts(productNodes);
  const inventory = normalizeInventory(variantNodes);
  const threshold = Number.isFinite(lowStockThreshold) ? lowStockThreshold : 5;

  const revenueByCurrency = {};
  const unitsBySku = new Map();

  for (const order of orders) {
    revenueByCurrency[order.currency] = (revenueByCurrency[order.currency] || 0) + order.totalAmount;
    for (const item of order.items) {
      const key = item.sku || item.name || "unknown";
      const entry = unitsBySku.get(key) || { sku: item.sku, name: item.name, quantity: 0 };
      entry.quantity += item.quantity;
      unitsBySku.set(key, entry);
    }
  }

  const topItems = [...unitsBySku.values()]
    .sort((a, b) => b.quantity - a.quantity || String(a.sku).localeCompare(String(b.sku)))
    .slice(0, 5);

  const lowStock = inventory
    .filter((variant) => variant.quantity <= threshold)
    .sort((a, b) => a.quantity - b.quantity || String(a.sku).localeCompare(String(b.sku)))
    .slice(0, 20);

  const unitsSold = topItems.reduce((sum, item) => sum + item.quantity, 0);

  return {
    source: "shopify_readonly",
    generatedAt: new Date().toISOString(),
    orders: {
      count: orders.length,
      revenueByCurrency,
      unitsSold
    },
    catalog: {
      sampled: products.length,
      statusCounts: counts,
      totalInventory,
      lowStockThreshold: threshold,
      lowStockCount: inventory.filter((variant) => variant.quantity <= threshold).length,
      lowStock
    },
    topItems,
    currencyPolicy:
      "Amounts are reported in the store currency exactly as Shopify returned them; no conversion is applied."
  };
}

/** One-line Arabic + English summary for a Siri spoken reply. */
export function speakableSummary(report) {
  if (!report || !report.orders) return "لا توجد بيانات.";

  const revenue = Object.entries(report.orders.revenueByCurrency || {})
    .map(([currency, amount]) => `${amount.toFixed(2)} ${currency}`)
    .join(" + ");

  const revenueText = revenue || "0 EGP";
  const lines = [
    `تقرير PM Cosmetics: ${report.orders.count} طلب، إجمالي ${revenueText}.`,
    `منتجات نشطة ${report.catalog.statusCounts.ACTIVE}، مخزون منخفض ${report.catalog.lowStockCount}.`,
    `English: ${report.orders.count} orders, revenue ${revenueText}, ${report.catalog.lowStockCount} low-stock variants.`
  ];
  return lines.join(" ");
}
