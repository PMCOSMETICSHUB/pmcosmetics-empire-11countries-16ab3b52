// Channel adapters: canonical product -> each platform's bulk-upload row.
// Adapters are pure functions. They emit rows only for products the gate marked
// eligible, and they never sign, upload, or call a marketplace API.

import { evaluateChannelEligibility, CHANNEL_MARKETS } from "./core.mjs";

const s = (value) => (value === null || value === undefined ? "" : String(value));
const num = (value) => (typeof value === "number" && Number.isFinite(value) ? value : "");
const strip = (value) => s(value).replace(/<[^>]*>/g, "").replace(/\s+/g, " ").trim();

export const salla = {
  id: "salla",
  name: "Salla",
  marketplaces: CHANNEL_MARKETS.salla,
  columns: ["sku", "name", "name_ar", "price", "currency", "quantity", "barcode", "brand", "description", "image"],
  row: (p, price) => ({
    sku: s(p.sku),
    name: s(p.title),
    name_ar: s(p.titleAr),
    price: num(price),
    currency: s(p.currency),
    quantity: num(p.stock),
    barcode: s(p.gtin),
    brand: s(p.brand),
    description: strip(p.descriptionAr || p.description),
    image: s(p.imageUrl)
  })
};

export const shopify = {
  id: "shopify",
  name: "Shopify",
  marketplaces: CHANNEL_MARKETS.shopify,
  columns: [
    "Handle", "Title", "Body (HTML)", "Vendor", "Type", "Tags", "Published",
    "Option1 Name", "Option1 Value", "Variant SKU", "Variant Barcode",
    "Variant Price", "Variant Inventory Qty", "Variant Inventory Policy", "Image Src"
  ],
  row: (p, price) => ({
    Handle: s(p.sku).toLowerCase(),
    Title: s(p.title),
    "Body (HTML)": strip(p.description),
    Vendor: s(p.brand),
    Type: s(p.category),
    Tags: s(p.markets.join(",")),
    Published: "false",
    "Option1 Name": "Title",
    "Option1 Value": "Default Title",
    "Variant SKU": s(p.sku),
    "Variant Barcode": s(p.gtin),
    "Variant Price": num(price),
    "Variant Inventory Qty": num(p.stock),
    "Variant Inventory Policy": "deny",
    "Image Src": s(p.imageUrl)
  })
};

export const prestashop = {
  id: "prestashop",
  name: "PrestaShop",
  marketplaces: CHANNEL_MARKETS.prestashop,
  columns: [
    "id", "Active", "Name", "Reference", "EAN13", "Price tax excluded",
    "Wholesale price", "Quantity", "Category", "Currency", "Image URLs"
  ],
  row: (p, price) => ({
    id: "",
    Active: "0",
    Name: s(p.titleAr || p.title),
    Reference: s(p.sku),
    EAN13: s(p.gtin),
    "Price tax excluded": num(price),
    "Wholesale price": num(p.cost),
    Quantity: num(p.stock),
    Category: s(p.category),
    Currency: s(p.currency),
    "Image URLs": s(p.imageUrl)
  })
};

export const amazon = {
  id: "amazon",
  name: "Amazon Seller Central",
  marketplaces: CHANNEL_MARKETS.amazon,
  columns: [
    "item_sku", "external_product_id", "external_product_id_type", "item_name", "brand_name",
    "standard_price", "quantity", "product_description", "main_image_url", "recommended_browse_nodes"
  ],
  row: (p, price) => ({
    item_sku: s(p.sku),
    external_product_id: s(p.gtin),
    external_product_id_type: p.gtin ? (p.gtin.length === 12 ? "UPC" : p.gtin.length === 8 ? "EAN" : "EAN") : "",
    item_name: s(p.title),
    brand_name: s(p.brand),
    standard_price: num(price),
    quantity: num(p.stock),
    product_description: strip(p.description),
    main_image_url: s(p.imageUrl),
    recommended_browse_nodes: ""
  })
};

export const noon = {
  id: "noon",
  name: "Noon",
  marketplaces: CHANNEL_MARKETS.noon,
  columns: [
    "Partner SKU", "Product Title", "Brand", "Price", "Currency", "Stock",
    "Barcode", "Category", "Long Description", "Main Image"
  ],
  row: (p, price) => ({
    "Partner SKU": s(p.sku),
    "Product Title": s(p.titleAr || p.title),
    Brand: s(p.brand),
    Price: num(price),
    Currency: s(p.currency),
    Stock: num(p.stock),
    Barcode: s(p.gtin),
    Category: s(p.category),
    "Long Description": strip(p.descriptionAr || p.description),
    "Main Image": s(p.imageUrl)
  })
};

export const jumia = {
  id: "jumia",
  name: "Jumia",
  marketplaces: CHANNEL_MARKETS.jumia,
  columns: [
    "SKU", "Name", "Brand", "Price", "Currency", "Quantity", "GTIN",
    "Description", "Product Image", "Category"
  ],
  row: (p, price) => ({
    SKU: s(p.sku),
    Name: s(p.title),
    Brand: s(p.brand),
    Price: num(price),
    Currency: s(p.currency),
    Quantity: num(p.stock),
    GTIN: s(p.gtin),
    Description: strip(p.description),
    "Product Image": s(p.imageUrl),
    Category: s(p.category)
  })
};

export const temu = {
  id: "temu",
  name: "Temu",
  marketplaces: CHANNEL_MARKETS.temu,
  columns: [
    "skuId", "goodsName", "brandName", "price", "currency", "inventory",
    "productCode", "catName", "desc", "mainImage"
  ],
  row: (p, price) => ({
    skuId: s(p.sku),
    goodsName: s(p.title),
    brandName: s(p.brand),
    price: num(price),
    currency: s(p.currency),
    inventory: num(p.stock),
    productCode: s(p.gtin),
    catName: s(p.category),
    desc: strip(p.description),
    mainImage: s(p.imageUrl)
  })
};

export const ADAPTERS = Object.freeze({ salla, amazon, noon, jumia, shopify, prestashop, temu });

export function getAdapter(channel) {
  return ADAPTERS[channel] ?? null;
}

/** Builds one channel's upload file: gated rows plus a blocked report. No network calls. */
export function buildChannelFeed(products, { channel, market, now = new Date() } = {}) {
  const adapter = getAdapter(channel);
  if (!adapter) return { channel, market, ok: false, reason: "UNKNOWN_CHANNEL", rows: [], blocked: [] };

  const rows = [];
  const blocked = [];
  for (const product of Array.isArray(products) ? products : []) {
    const gate = evaluateChannelEligibility(product, { channel, market });
    if (!gate.eligible) {
      blocked.push({ sku: product?.sku ?? null, reasons: gate.reasons });
      continue;
    }
    rows.push(adapter.row({ ...product, currency: gate.currency }, gate.price));
  }

  return {
    channel,
    market,
    ok: true,
    generatedAt: now.toISOString(),
    columns: adapter.columns,
    rowCount: rows.length,
    blockedCount: blocked.length,
    // Publication stays blocked until a human uploads after gate review.
    dryRun: true,
    rows,
    blocked
  };
}

/** RFC 4180 CSV: quote every field, escape quotes, CRLF rows. */
export function toCsv(columns, rows) {
  const escape = (value) => `"${s(value).replace(/"/g, '""')}"`;
  const header = columns.map(escape).join(",");
  const body = rows.map((row) => columns.map((column) => escape(row[column])).join(","));
  return [header, ...body].join("\r\n");
}

export function feedToCsv(feed) {
  const adapter = getAdapter(feed?.channel);
  if (!adapter) throw new Error("UNKNOWN_CHANNEL");
  return toCsv(adapter.columns, feed.rows ?? []);
}
