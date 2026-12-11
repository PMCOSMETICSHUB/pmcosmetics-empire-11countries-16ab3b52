// Siri gateway: a read-only HTTP surface Apple Shortcuts can call.
//
// Read-only by construction:
//   * every route is GET; mutating verbs are answered with 403 APPROVAL_REQUIRED
//   * the only writes anywhere in this surface are audit-log lines
//   * stock, price, order and publish changes are refused here with
//     403 APPROVAL_REQUIRED, so an accidental "set stock" shortcut cannot
//     alter the store
//
// Auth: Authorization: Bearer $SIRI_GATEWAY_TOKEN (constant-time compare).
// Fails closed with 503 SIRI_GATEWAY_NOT_CONFIGURED when the token is unset.

import express from "express";
import { createHash, timingSafeEqual } from "node:crypto";
import { rateLimit as createRateLimit } from "express-rate-limit";
import { recordAudit } from "./audit.mjs";
import { buildDailyReport, speakableSummary } from "./report.mjs";
import {
  fetchProducts,
  fetchRecentOrders,
  fetchVariantInventory,
  isShopifyReadOnlyConfigured,
  shopifyConfigSnapshot,
} from "./shopify-readonly.mjs";

const GATEWAY_TOKEN = String(process.env.SIRI_GATEWAY_TOKEN || "").trim();

const digest = (value) => createHash("sha256").update(String(value)).digest();

const tokenMatches = (presented) => {
  if (!GATEWAY_TOKEN) return false;
  const a = digest(presented);
  const b = digest(GATEWAY_TOKEN);
  return a.length === b.length && timingSafeEqual(a, b);
};

const presentedToken = (req) => {
  const header = String(req.headers.authorization || "");
  if (header.toLowerCase().startsWith("bearer ")) return header.slice(7).trim();
  // Apple Shortcuts can send a custom header; accept it as a fallback.
  return String(req.headers["x-pm-token"] || "").trim();
};

const router = express.Router();

// Shortcuts can misfire in a loop; keep the read budget bounded per client.
const gatewayRateLimit = createRateLimit({
  windowMs: Number(process.env.SIRI_RATE_LIMIT_WINDOW_MS || 60 * 1000),
  limit: Number(process.env.SIRI_RATE_LIMIT_MAX_REQUESTS || 30),
  standardHeaders: "draft-8",
  legacyHeaders: false,
  handler: (_req, res) =>
    res.status(429).json({ ok: false, reason: "SIRI_GATEWAY_RATE_LIMITED" }),
});

router.use(gatewayRateLimit);

router.use(async (req, res, next) => {
  res.setHeader("Cache-Control", "no-store");
  if (!GATEWAY_TOKEN) {
    await recordAudit({ route: req.path, method: req.method, outcome: "not_configured" });
    return res.status(503).json({
      ok: false,
      reason: "SIRI_GATEWAY_NOT_CONFIGURED",
      action: "Set SIRI_GATEWAY_TOKEN in Railway variables, then retry.",
    });
  }
  if (!tokenMatches(presentedToken(req))) {
    await recordAudit({ route: req.path, method: req.method, outcome: "unauthorized" });
    return res.status(401).json({ ok: false, reason: "SIRI_GATEWAY_UNAUTHORIZED" });
  }
  return next();
});

// Anything that is not a GET is a write attempt against a read-only surface.
router.use(async (req, res, next) => {
  if (req.method !== "GET" && req.method !== "HEAD") {
    await recordAudit({
      route: req.path,
      method: req.method,
      outcome: "approval_required",
    });
    return res.status(403).json({
      ok: false,
      reason: "APPROVAL_REQUIRED",
      readOnly: true,
      message:
        "تعديل المخزون أو الأسعار أو الطلبات أو النشر يحتاج موافقة صريحة منفصلة، ولا يُنفَّذ من بوابة Siri.",
      allowedVerbs: ["GET", "HEAD"],
    });
  }
  return next();
});

router.get("/status", async (req, res) => {
  const status = {
    ok: true,
    service: "pm-cosmetics-siri-gateway",
    readOnly: true,
    writesEnabled: false,
    approvalRequiredFor: ["inventory", "prices", "orders", "publication"],
    shopify: shopifyConfigSnapshot(),
    auditLog: true,
  };
  await recordAudit({ route: req.path, method: req.method, outcome: "ok" });
  return res.json(status);
});

router.get("/daily-report", async (req, res) => {
  if (!isShopifyReadOnlyConfigured()) {
    await recordAudit({ route: req.path, method: req.method, outcome: "shopify_not_configured" });
    return res.status(503).json({
      ok: false,
      reason: "SHOPIFY_NOT_CONFIGURED",
      action: "Set SHOPIFY_STORE_DOMAIN and SHOPIFY_ADMIN_ACCESS_TOKEN in Railway variables.",
    });
  }

  const threshold = req.query.lowStockThreshold ?? 5;
  try {
    const [orderNodes, productNodes, variantNodes] = await Promise.all([
      fetchRecentOrders(req.query.orders ?? 25),
      fetchProducts(req.query.products ?? 50),
      fetchVariantInventory(req.query.variants ?? 100),
    ]);
    const report = buildDailyReport({
      orderNodes,
      productNodes,
      variantNodes,
      lowStockThreshold: Number(threshold),
    });
    const payload = { ok: true, speakable: speakableSummary(report), report };
    await recordAudit({
      route: req.path,
      method: req.method,
      outcome: "ok",
      orders: report.orders.count,
      lowStock: report.catalog.lowStockCount,
    });
    return res.json(payload);
  } catch (error) {
    const code = error?.code || "SHOPIFY_READ_FAILED";
    await recordAudit({ route: req.path, method: req.method, outcome: "error", code });
    const status = code === "SHOPIFY_NOT_CONFIGURED" ? 503 : code === "SHOPIFY_AUTH_FAILED" ? 401 : 502;
    return res.status(status).json({ ok: false, reason: code });
  }
});

router.get("/products", async (req, res) => {
  try {
    const nodes = await fetchProducts(req.query.limit ?? 50);
    const products = nodes.map((product) => ({
      id: String(product?.id || "").replace(/^gid:\/\/shopify\/Product\//, ""),
      title: String(product?.title || ""),
      status: String(product?.status || ""),
      totalInventory: Number(product?.totalInventory || 0),
    }));
    await recordAudit({ route: req.path, method: req.method, outcome: "ok", count: products.length });
    return res.json({ ok: true, readOnly: true, count: products.length, products });
  } catch (error) {
    const code = error?.code || "SHOPIFY_READ_FAILED";
    await recordAudit({ route: req.path, method: req.method, outcome: "error", code });
    return res.status(code === "SHOPIFY_NOT_CONFIGURED" ? 503 : 502).json({ ok: false, reason: code });
  }
});

router.get("/orders", async (req, res) => {
  try {
    const nodes = await fetchRecentOrders(req.query.limit ?? 25);
    const report = buildDailyReport({ orderNodes: nodes });
    await recordAudit({ route: req.path, method: req.method, outcome: "ok", count: report.orders.count });
    return res.json({ ok: true, readOnly: true, ...report.orders });
  } catch (error) {
    const code = error?.code || "SHOPIFY_READ_FAILED";
    await recordAudit({ route: req.path, method: req.method, outcome: "error", code });
    return res.status(code === "SHOPIFY_NOT_CONFIGURED" ? 503 : 502).json({ ok: false, reason: code });
  }
});

router.get("/inventory", async (req, res) => {
  try {
    const nodes = await fetchVariantInventory(req.query.limit ?? 100);
    const report = buildDailyReport({
      variantNodes: nodes,
      lowStockThreshold: Number(req.query.lowStockThreshold ?? 5),
    });
    await recordAudit({
      route: req.path,
      method: req.method,
      outcome: "ok",
      lowStock: report.catalog.lowStockCount,
    });
    return res.json({ ok: true, readOnly: true, ...report.catalog });
  } catch (error) {
    const code = error?.code || "SHOPIFY_READ_FAILED";
    await recordAudit({ route: req.path, method: req.method, outcome: "error", code });
    return res.status(code === "SHOPIFY_NOT_CONFIGURED" ? 503 : 502).json({ ok: false, reason: code });
  }
});

export default router;
