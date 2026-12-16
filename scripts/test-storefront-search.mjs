import assert from "node:assert/strict";

process.env.SUPABASE_URL = "https://supabase.example.test";
process.env.SUPABASE_PUBLISHABLE_KEY = "test-publishable-key";
process.env.RATE_LIMIT_MAX_REQUESTS = "30";

const originalFetch = globalThis.fetch;
const requests = [];
let failSupabase = false;
const fixtures = [
  {
    id: "active-1",
    sku: "PM-001",
    name: "Vitamin C Serum",
    description: "Niacinamide brightening serum",
    category_id: "Skincare",
    is_active: true
  },
  {
    id: "active-2",
    sku: "PM-002",
    name: "Gentle Cleanser",
    description: "Daily face wash",
    category_id: "Skincare",
    is_active: true
  },
  {
    id: "inactive-1",
    sku: "PM-003",
    name: "Unpublished Night Cream",
    description: "Hidden staging item",
    category_id: "Skincare",
    is_active: false
  }
];

globalThis.fetch = async (input, init) => {
  const url = new URL(String(input));
  if (url.hostname !== "supabase.example.test") return originalFetch(input, init);
  requests.push(url);
  if (failSupabase) {
    return new Response("sensitive upstream detail", { status: 500 });
  }
  const activeOnly = url.searchParams.get("is_active") === "eq.true";
  const rows = activeOnly ? fixtures.filter((product) => product.is_active === true) : fixtures;
  return new Response(JSON.stringify(rows), {
    status: 200,
    headers: { "content-type": "application/json" }
  });
};

const { default: app } = await import("../server/index.mjs");
const server = app.listen(0);
const { port } = server.address();
const base = `http://127.0.0.1:${port}`;

try {

  const publicCatalog = await fetch(`${base}/api/catalog/master.csv`);
  assert.equal(publicCatalog.status, 200);
  const publicCatalogCsv = await publicCatalog.text();
  assert.match(publicCatalogCsv, /PM-001/);
  assert.match(publicCatalogCsv, /PM-002/);
  assert.doesNotMatch(publicCatalogCsv, /PM-003|Unpublished Night Cream|Hidden staging item/);
  assert.equal(requests.at(-1).searchParams.get("is_active"), "eq.true");

  const search = await fetch(`${base}/api/storefront/search?q=niacinamide`);
  assert.equal(search.status, 200);
  const body = await search.json();
  assert.equal(body.ok, true);
  assert.equal(body.count, 1);
  assert.equal(body.products.length, 1);
  assert.equal(body.products[0].sku, "PM-001");
  assert.equal(body.limit, 50);
  assert.equal(body.truncated, false);
  assert.equal(requests.length, 2);
  assert.equal(requests[1].searchParams.get("is_active"), "eq.true");

  const skuSearch = await fetch(`${base}/api/storefront/search?q=PM-002`);
  assert.equal(skuSearch.status, 200);
  assert.equal((await skuSearch.json()).products[0].sku, "PM-002");

  const tooLong = await fetch(`${base}/api/storefront/search?q=${"x".repeat(121)}`);
  assert.equal(tooLong.status, 400);
  assert.equal((await tooLong.json()).reason, "SEARCH_QUERY_TOO_LONG");
  assert.equal(requests.length, 3);

  const empty = await fetch(`${base}/api/storefront/search`);
  assert.equal(empty.status, 200);
  assert.deepEqual((await empty.json()).products, []);
  assert.equal(requests.length, 3);

  failSupabase = true;
  const unavailable = await fetch(`${base}/api/storefront/search?q=serum`);
  assert.equal(unavailable.status, 503);
  const unavailableBody = await unavailable.json();
  assert.equal(unavailableBody.reason, "STOREFRONT_SEARCH_UNAVAILABLE");
  assert.equal("message" in unavailableBody, false);
  assert.equal(JSON.stringify(unavailableBody).includes("sensitive upstream detail"), false);

  const detailRoute = await fetch(`${base}/api/products/active-1`);
  assert.equal(detailRoute.status, 404);

  console.log("Storefront search API tests passed: active-only source, SKU matching, query bounds, empty query, sanitized errors, and no dynamic product-detail route");
} finally {
  server.close();
  globalThis.fetch = originalFetch;
  delete process.env.SUPABASE_URL;
  delete process.env.SUPABASE_PUBLISHABLE_KEY;
  delete process.env.RATE_LIMIT_MAX_REQUESTS;
}