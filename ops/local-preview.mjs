import express from "express";
import brandConfig from "../config/brand-identity.json" with { type: "json" };
import storefrontConfig from "../config/storefront-cosmetics.json" with { type: "json" };
import marketConfig from "../config/markets.json" with { type: "json" };
import realApp from "../server/index.mjs";

const app = express();
const phoneLabel = (p) => `0${p.international.replace(/^20/, "")}`;

app.get("/api/health", (_req, res) => res.json({ ok: true }));
app.get("/api/start", (_req, res) =>
  res.json({ ok: true, runtime: "local-dev", port: Number(process.env.PORT || 3000), message: "Local preview running" })
);
app.get("/api/brand", (_req, res) => res.json({ ok: true, ...brandConfig }));
app.get("/api/storefront", (_req, res) =>
  res.json({ ok: true, brand: brandConfig.brandName, ...storefrontConfig, gate: "CLOSED" })
);
app.get("/api/markets", (_req, res) => res.json({ ok: true, markets: marketConfig.markets }));

const cards = [brandConfig.phones.primary, brandConfig.phones.secondary, brandConfig.phones.tertiary].filter(Boolean);
const cardHtml = cards
  .map(
    (p, i) =>
      `<a class="card${i === 0 ? " primary" : ""}" href="${p.wa}">` +
      `<span class="num">${phoneLabel(p)}</span><span class="tag">${i === 0 ? "الرقم الأساسي" : "رقم معتمد"}</span></a>`
  )
  .join("");

app.get(["/", "/index.html"], (_req, res) =>
  res.type("html").send(`<!doctype html><html lang="ar" dir="rtl"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1"><title>PM COSMETICS HUB</title>
<style>body{margin:0;font-family:Arial,system-ui,sans-serif;background:#0A0A0A;color:#fff;text-align:center}
main{padding:48px 20px}h1{margin:0;font-size:30px;letter-spacing:1px;color:#D4AF37}p{color:#bbb}
.cards{display:flex;gap:14px;flex-wrap:wrap;justify-content:center;margin-top:28px}
.card{display:flex;flex-direction:column;gap:6px;min-width:200px;padding:18px 22px;border-radius:16px;
border:1px solid #D4AF37;color:#fff;text-decoration:none}.card.primary{background:#D4AF37;color:#0A0A0A}
.num{font-size:20px;font-weight:700;direction:ltr}.tag{font-size:12px;opacity:.8}
small{display:block;margin-top:30px;color:#777}</style></head><body><main>
<h1>PM COSMETICS HUB</h1><p>${brandConfig.tagline} — ${cards.length} أرقام معتمدة</p>
<div class="cards">${cardHtml}</div>
<small>local-dev preview · ${brandConfig.whatsappCatalog}</small></main></body></html>`)
);

app.use(realApp);

app.listen(Number(process.env.PORT || 3000), () => console.log("local preview listening"));
