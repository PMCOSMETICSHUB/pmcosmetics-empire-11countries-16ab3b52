// Read-only Shopify Admin GraphQL client for the Siri gateway.
//
// Guarantees, asserted by ops/check_siri_gateway.py:
//   * only `query` operations are declared here; there is no mutation string
//   * a missing token fails closed with SHOPIFY_NOT_CONFIGURED
//   * every request has a timeout and no credential is ever returned to a caller
// Nothing here writes to the store.

const API_VERSION = String(process.env.SHOPIFY_API_VERSION || "2026-01").trim();
const STORE_DOMAIN = String(process.env.SHOPIFY_STORE_DOMAIN || process.env.SHOPIFY_STORE_URL || "")
  .trim()
  .replace(/^https?:\/\//, "")
  .replace(/\/+$/, "");
const ACCESS_TOKEN = String(
  process.env.SHOPIFY_ADMIN_ACCESS_TOKEN || process.env.SHOPIFY_ACCESS_TOKEN || ""
).trim();

const REQUEST_TIMEOUT_MS = Number(process.env.SHOPIFY_TIMEOUT_MS || 15000);

export const shopifyConfigSnapshot = () => ({
  configured: Boolean(STORE_DOMAIN && ACCESS_TOKEN),
  storeDomain: STORE_DOMAIN || null,
  apiVersion: API_VERSION,
  mode: "read_only",
  writesEnabled: false
});

export const isShopifyReadOnlyConfigured = () => Boolean(STORE_DOMAIN && ACCESS_TOKEN);

const ORDERS_QUERY = `
  query PMDailyOrders($first: Int!) {
    orders(first: $first, sortKey: CREATED_AT, reverse: true) {
      nodes {
        name
        createdAt
        displayFinancialStatus
        totalPriceSet { shopMoney { amount currencyCode } }
        lineItems(first: 50) { nodes { sku name quantity } }
      }
    }
  }
`;

const PRODUCTS_QUERY = `
  query PMProducts($first: Int!) {
    products(first: $first, sortKey: UPDATED_AT, reverse: true) {
      nodes {
        id
        title
        status
        totalInventory
        priceRangeV2 { minVariantPrice { amount currencyCode } }
      }
    }
  }
`;

const VARIANTS_QUERY = `
  query PMVariants($first: Int!) {
    productVariants(first: $first, sortKey: INVENTORY_QUANTITY, reverse: false) {
      nodes { id sku displayName inventoryQuantity }
    }
  }
`;

const clamp = (value, min, max, fallback) => {
  const n = Number.parseInt(String(value ?? ""), 10);
  if (!Number.isFinite(n)) return fallback;
  return Math.min(max, Math.max(min, n));
};

async function graphql(query, variables) {
  if (!isShopifyReadOnlyConfigured()) {
    const error = new Error("SHOPIFY_NOT_CONFIGURED");
    error.code = "SHOPIFY_NOT_CONFIGURED";
    throw error;
  }

  const endpoint = `https://${STORE_DOMAIN}/admin/api/${API_VERSION}/graphql.json`;
  const response = await fetch(endpoint, {
    method: "POST",
    headers: {
      "X-Shopify-Access-Token": ACCESS_TOKEN,
      "Content-Type": "application/json",
      Accept: "application/json"
    },
    body: JSON.stringify({ query, variables }),
    signal: AbortSignal.timeout(REQUEST_TIMEOUT_MS)
  });

  const text = await response.text();
  let payload = {};
  try {
    payload = text ? JSON.parse(text) : {};
  } catch {
    payload = {};
  }

  if (!response.ok) {
    const error = new Error(`SHOPIFY_HTTP_${response.status}`);
    error.code =
      response.status === 401 || response.status === 403
        ? "SHOPIFY_AUTH_FAILED"
        : "SHOPIFY_REQUEST_FAILED";
    error.status = response.status;
    throw error;
  }
  if (Array.isArray(payload.errors) && payload.errors.length > 0) {
    const error = new Error(
      payload.errors
        .map((item) => String(item?.message || "unknown"))
        .join("; ")
        .slice(0, 300)
    );
    error.code = "SHOPIFY_GRAPHQL_ERROR";
    throw error;
  }
  return payload.data ?? {};
}

export async function fetchRecentOrders(limit = 25) {
  const first = clamp(limit, 1, 50, 25);
  const data = await graphql(ORDERS_QUERY, { first });
  return data?.orders?.nodes ?? [];
}

export async function fetchProducts(limit = 50) {
  const first = clamp(limit, 1, 100, 50);
  const data = await graphql(PRODUCTS_QUERY, { first });
  return data?.products?.nodes ?? [];
}

export async function fetchVariantInventory(limit = 100) {
  const first = clamp(limit, 1, 100, 100);
  const data = await graphql(VARIANTS_QUERY, { first });
  return data?.productVariants?.nodes ?? [];
}
