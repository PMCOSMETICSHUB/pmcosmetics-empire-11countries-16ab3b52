import assert from "node:assert/strict";

process.env.SUPABASE_URL = "https://supabase.example.test";
process.env.SUPABASE_PUBLISHABLE_KEY = "test-publishable-key";

const originalFetch = globalThis.fetch;
const requests = [];
globalThis.fetch = async (input, init = {}) => {
  requests.push({ url: new URL(String(input)), init });
  return new Response(JSON.stringify([{ id: "active-1", sku: "PM-001", is_active: true }]), {
    status: 200,
    headers: { "content-type": "application/json" }
  });
};

try {
  const { listActiveProducts, getActiveProductsBySkus } = await import("../server/integrations/supabase.mjs");

  const listed = await listActiveProducts();
  assert.equal(listed.length, 1);
  assert.equal(requests.length, 1);
  assert.equal(requests[0].url.pathname, "/rest/v1/products");
  assert.equal(requests[0].url.searchParams.get("is_active"), "eq.true");
  assert.equal(
    requests[0].url.searchParams.get("select"),
    "id,sku,name,description,category_id,base_price,currency,is_active,image_url,updated_at"
  );
  assert.equal(requests[0].init.method, "GET");

  const bySku = await getActiveProductsBySkus(["PM-001", "PM-001", "PM-002"]);
  assert.equal(bySku.length, 1);
  assert.equal(requests.length, 2);
  assert.equal(requests[1].url.searchParams.get("is_active"), "eq.true");
  assert.equal(requests[1].url.searchParams.get("sku"), 'in.("PM-001","pm-001","pm-001 ","PM-002","pm-002","pm-002 ")');

  const beforeEmptyLookup = requests.length;
  const empty = await getActiveProductsBySkus([]);
  assert.deepEqual(empty, []);
  assert.equal(requests.length, beforeEmptyLookup);

  // Mixed casing/whitespace in the caller is one lookup; rows come back filtered
  // to exact normalized SKUs because PostgREST `in` entries are LIKE patterns.
  const originalResponse = globalThis.fetch;
  globalThis.fetch = async () => new Response(
    JSON.stringify([{ sku: "PM-001" }, { sku: "pm-002 " }, { sku: "PM-%" }]),
    { status: 200, headers: { "content-type": "application/json" } }
  );
  try {
    const mixed = await getActiveProductsBySkus([" pm-001 ", "Pm-002", "pm-001"]);
    assert.deepEqual(mixed.map((row) => row.sku), ["PM-001", "pm-002 "]);
  } finally {
    globalThis.fetch = originalResponse;
  }

  console.log("Supabase public-product active-filter tests passed");
} finally {
  globalThis.fetch = originalFetch;
}
