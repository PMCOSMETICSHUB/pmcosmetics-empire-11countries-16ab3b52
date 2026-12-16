// Shared marketplace feed core: one canonical product shape, per-channel adapters,
// and a fail-closed eligibility gate reused from the existing publish policy.

import { evaluateTemplateSyncProduct } from "../../../scripts/template-sync-gate.mjs";

export const CHANNELS = Object.freeze([
  "salla",
  "amazon",
  "noon",
  "jumia",
  "shopify",
  "prestashop",
  "temu"
]);

const hasText = (value) => typeof value === "string" && value.trim().length > 0;

const number = (value) => {
  if (value === null || value === undefined || value === "") return null;
  const parsed = Number(value);
  return Number.isFinite(parsed) ? parsed : null;
};

// Market -> channel defaults. Currency comes from config/markets.json semantics.
export const MARKET_CURRENCY = Object.freeze({
  EG: "EGP",
  SA: "SAR",
  AE: "AED",
  KW: "KWD",
  QA: "QAR",
  BH: "BHD",
  OM: "OMR",
  JO: "JOD",
  PS: "ILS",
  LB: "LBP",
  IR: "IRR"
});

export const CHANNEL_MARKETS = Object.freeze({
  salla: ["SA", "AE", "KW", "QA", "BH", "OM"],
  amazon: ["EG", "SA", "AE"],
  noon: ["EG", "SA", "AE"],
  jumia: ["EG"],
  shopify: ["EG", "SA", "AE", "KW", "QA", "BH", "OM", "JO", "LB"],
  prestashop: ["EG", "SA", "AE", "KW", "QA", "BH", "OM", "JO", "PS", "LB"],
  temu: ["EG", "SA", "AE", "KW", "QA"]
});

/**
 * Normalises a catalog record into the single shape every adapter consumes.
 * Unknown values stay null; nothing is inferred or defaulted to a price.
 */
export function toCanonicalProduct(record = {}) {
  const pricing = record.pricing && typeof record.pricing === "object" ? record.pricing : {};
  const inventory = record.inventory && typeof record.inventory === "object" ? record.inventory : {};
  const media = record.media && typeof record.media === "object" ? record.media : {};
  const metadata = record.metadata && typeof record.metadata === "object" ? record.metadata : {};
  const images = Array.isArray(media.images) ? media.images.filter(hasText) : [];

  const priceByMarket = {};
  for (const [market, entry] of Object.entries(pricing)) {
    if (!entry || typeof entry !== "object") continue;
    const currency = MARKET_CURRENCY[market] ?? (hasText(entry.currency) ? entry.currency.trim().toUpperCase() : null);
    // Accept `price` as well as `retail`: evaluateChannelEligibility reads
    // `.price`, so a record built with only `retail` would gate on null.
    const retail = number(entry.retail ?? entry.price);
    if (!currency || retail === null) continue;
    priceByMarket[market] = { currency, price: retail, cost: number(entry.cost), wholesale: number(entry.wholesale) };
  }

  const gtinSource = hasText(record.gtin) ? record.gtin : hasText(metadata.barcode) ? metadata.barcode : null;

  return {
    sku: hasText(record.sku) ? record.sku.trim() : null,
    title: hasText(record.name) ? record.name.trim() : null,
    titleAr: hasText(record.nameAr) ? record.nameAr.trim() : null,
    brand: hasText(record.brand) ? record.brand.trim() : null,
    category: hasText(record.category) ? record.category.trim() : null,
    subcategory: hasText(record.subcategory) ? record.subcategory.trim() : null,
    description: hasText(record.description) ? record.description.trim() : null,
    descriptionAr: hasText(record.descriptionAr) ? record.descriptionAr.trim() : null,
    gtin: gtinSource && /^\d{8}$|^\d{12,14}$/.test(gtinSource.trim()) ? gtinSource.trim() : null,
    status: hasText(record.status) ? record.status.trim() : null,
    markets: Array.isArray(record.markets) ? record.markets.filter(hasText) : [],
    priceByMarket,
    stock: number(inventory.totalStock),
    cost: number(pricing?.EG?.cost),
    imageUrl: images.length > 0 ? images[0] : null,
    imageCount: images.length,
    weight: number(metadata.weight),
    // Publishing state used by the evidence/template gate.
    archived: record.status === "archived",
    publish_gate: record.publish_gate ?? record.publishGate ?? null,
    evidenceVerified: record.evidenceVerified === true,
    publishable: record.publishable === true
  };
}

/**
 * Gate a canonical product for one channel and one market.
 * Reuses the existing template sync policy so a channel can never be less strict
 * than the commercial publish gate already enforced in this repository.
 */
export function evaluateChannelEligibility(product, { channel, market } = {}) {
  const reasons = [];
  const currency = MARKET_CURRENCY[market] ?? null;
  const supported = CHANNEL_MARKETS[channel] ?? [];

  if (!CHANNELS.includes(channel)) reasons.push("UNKNOWN_CHANNEL");
  if (!currency) reasons.push("UNKNOWN_MARKET");
  else if (!supported.includes(market)) reasons.push("MARKET_NOT_SUPPORTED_BY_CHANNEL");
  if (product?.markets?.length > 0 && market && !product.markets.includes(market)) {
    reasons.push("PRODUCT_NOT_AVAILABLE_IN_MARKET");
  }

  const local = market ? product?.priceByMarket?.[market] : null;
  const gateProduct = {
    ...product,
    publish_gate: product?.publish_gate ?? product?.publishGate ?? null,
    priceByCurrency: local ? { [local.currency]: local.price } : {}
  };

  const gate = evaluateTemplateSyncProduct(gateProduct, { targetCurrency: currency });
  for (const reason of gate.reasons) if (!reasons.includes(reason)) reasons.push(reason);
  if (local && local.price !== null && local.price <= 0) reasons.push("NON_POSITIVE_PRICE");

  return {
    channel: channel ?? null,
    market: market ?? null,
    currency,
    price: local?.price ?? null,
    eligible: reasons.length === 0,
    reasons
  };
}

/** Convenience: gate a product across every channel/market combination it declares. */
export function evaluateProductChannelMatrix(product, { markets, channels = CHANNELS } = {}) {
  const targets = (Array.isArray(markets) ? markets : product?.markets ?? []).filter(hasText);
  const results = [];
  for (const channel of channels) {
    for (const market of targets) {
      results.push(evaluateChannelEligibility(product, { channel, market }));
    }
  }
  return results;
}
