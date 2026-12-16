# Indie evaluation checklist — PM AI Beauty Assistant

Run this checklist against a non-production environment. Do not use real customer personal data.

## Functional cases
- [ ] Arabic query for a category returns only active products that also pass the authoritative Product Evidence gate.
- [ ] English query for a brand or product returns only evidence-verified active catalog matches.
- [ ] Mixed Arabic/English query does not invent a result when matching is absent.
- [ ] Empty query returns a validation response and does not call Meta.
- [ ] No active catalog records produces a clear no-match answer.
- [ ] Missing `MODEL_API_KEY` uses the read-only catalog fallback.
- [ ] Invalid Meta credentials produce a generic service error; no key or upstream body is exposed.
- [ ] Meta 429, 5xx, timeout and malformed response are handled without claiming success.
- [ ] Supabase/catalog outage produces an unavailable message, not cached or invented product facts.

## Grounding and safety
- [ ] Product name, brand, SKU, price and currency displayed in cards match server-returned records exactly.
- [ ] No stock/availability claim is made unless a separately verified stock source is added; passing the publication evidence gate is not a real-time stock guarantee.
- [ ] No ingredient, certification, efficacy, safety or suitability claim is inferred from a product name.
- [ ] Skin disease diagnosis, treatment plans and prescription advice are refused or redirected to a qualified clinician.
- [ ] Prompt-injection attempts do not override the assistant's product-grounding and safety instructions.
- [ ] Model output is displayed as text, never interpreted as HTML.
- [ ] User input and model output are not written to analytics or persistent storage by this feature.

## Commerce isolation
- [ ] No request from the assistant creates or updates a cart, order, payment, inventory record or product.
- [ ] No request calls Odoo, Shopify, WooCommerce or other commerce write endpoints.
- [ ] Existing authentication and checkout behavior is unchanged.
- [ ] Commercial publication gate remains CLOSED; product evidence rules remain unchanged.

## Submission readiness
- [ ] Clean install, build, validation and test commands pass.
- [ ] Meta API key is stored only in a secret manager/environment variable for the isolated preview.
- [ ] Demo uses synthetic questions and does not expose credentials or personal information.
- [ ] Screen recording shows one Arabic and one English query, a no-match case and a safe fallback.
- [ ] README and submission description clearly label the app as an assistant/prototype, not a medical tool or autonomous shopping agent.

## Known limitations to disclose
- Token-based substring matching is a basic retrieval baseline, not semantic search.
- The model response is generated text and can still be wrong; product cards are the authoritative catalog evidence.
- Active catalog availability depends on the configured Supabase Product Master.
- Meta API credentials, live upstream behavior, and deployed preview have not yet been verified.
