import { normalizeSku, skuStorageKey } from "../lib/sku.mjs";

const SUPABASE_URL = (process.env.SUPABASE_URL || "").replace(/\/+$/, "");
const SUPABASE_PUBLISHABLE_KEY = process.env.SUPABASE_PUBLISHABLE_KEY || "";

export const isSupabaseConfigured = () =>
  Boolean(SUPABASE_URL && SUPABASE_PUBLISHABLE_KEY);

const assertConfigured = () => {
  if (!isSupabaseConfigured()) {
    const error = new Error("SUPABASE_NOT_CONFIGURED");
    error.code = "SUPABASE_NOT_CONFIGURED";
    throw error;
  }
};

export async function listActiveProducts() {
  assertConfigured();

  const url = new URL(`${SUPABASE_URL}/rest/v1/products`);
  url.searchParams.set(
    "select",
    "id,sku,name,description,category_id,base_price,currency,is_active,image_url,updated_at"
  );
  url.searchParams.set("is_active", "eq.true");
  url.searchParams.set("order", "updated_at.desc");

  const response = await fetch(url, {
    method: "GET",
    headers: {
      apikey: SUPABASE_PUBLISHABLE_KEY,
      Authorization: `Bearer ${SUPABASE_PUBLISHABLE_KEY}`,
      Accept: "application/json"
    }
  });

  const body = await response.text();

  if (!response.ok) {
    const error = new Error(`Supabase REST ${response.status}: ${body.slice(0, 500)}`);
    error.code = "SUPABASE_REST_ERROR";
    error.status = response.status;
    throw error;
  }

  try {
    return JSON.parse(body);
  } catch {
    const error = new Error("SUPABASE_INVALID_JSON");
    error.code = "SUPABASE_INVALID_JSON";
    throw error;
  }
}

export async function getActiveProductsBySkus(skus) {
  assertConfigured();
  const values = [...new Set((Array.isArray(skus) ? skus : [])
    .map((sku) => normalizeSku(sku))
    .filter(Boolean))];
  if (values.length === 0) return [];
  // Rows are stored lower-cased, but legacy rows may keep the original casing
  // or a trailing space, so query every form the shared rule folds together.
  const candidates = [...new Set(values.flatMap((sku) => [sku, skuStorageKey(sku), `${skuStorageKey(sku)} `]))];

  const url = new URL(`${SUPABASE_URL}/rest/v1/products`);
  url.searchParams.set("select", "sku,name,base_price,currency,is_active,image_url");
  url.searchParams.set("is_active", "eq.true");
  url.searchParams.set("sku", `in.(${candidates.map((sku) => `"${sku.replace(/"/g, '""')}"`).join(",")})`);

  const response = await fetch(url, {
    method: "GET",
    headers: {
      apikey: SUPABASE_PUBLISHABLE_KEY,
      Authorization: `Bearer ${SUPABASE_PUBLISHABLE_KEY}`,
      Accept: "application/json"
    }
  });

  const body = await response.text();
  if (!response.ok) {
    const error = new Error(`Supabase REST ${response.status}: ${body.slice(0, 500)}`);
    error.code = "SUPABASE_REST_ERROR";
    error.status = response.status;
    throw error;
  }

  let rows;
  try {
    rows = JSON.parse(body);
  } catch {
    const error = new Error("SUPABASE_INVALID_JSON");
    error.code = "SUPABASE_INVALID_JSON";
    throw error;
  }
  // PostgREST `in` entries are LIKE patterns, so filter to exact normalized SKUs.
  const wanted = new Set(values);
  return (Array.isArray(rows) ? rows : []).filter((row) => wanted.has(normalizeSku(row?.sku)));
}
