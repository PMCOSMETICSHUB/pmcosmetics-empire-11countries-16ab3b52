# PM AI Beauty Assistant — Indie Hackathon

## Branch and isolation
Work is isolated on `hackathon/pm-ai-beauty-assistant-indie`, based on `main`. No changes are made to the default branch, production environment, commerce credentials, checkout, authentication, inventory, order flows, or publication gates.

## Current implementation
- Arabic-first interface with Arabic/English query support: `/ai-beauty-assistant.html`.
- Server endpoint: `POST /api/ai/assistant`.
- Read-only fallback: `GET /api/ai/assistant/catalog-search?q=...`.
- Product facts shown in result cards are taken only from active Product Master records that also pass the authoritative Product Evidence gate (identity, positive stock/cost, GTIN, image evidence, resolved source, and required authorization). Active status alone is not sufficient.
- The model receives at most eight matched active catalog records that pass the evidence gate; its answer is instructed to avoid unsupported product claims, medical diagnosis, and claims that an order was placed.
- Meta processing is opt-in: the UI sends a question to Meta only after the shopper checks an explicit disclosure. Without consent, the browser uses PM's read-only catalog search and does not call the model endpoint.
- The model endpoint independently requires `consentToModel: true`, rejects empty or over-300-character questions, and uses a dedicated rate limit (default 10 requests per configured rate-limit window).
- The browser displays assistant text with `textContent` and escapes product-card fields before rendering.
- No cart mutation, order creation, payment, inventory write, product publication, external-channel sync, or Odoo write is part of this feature.

## Meta Model API
The adapter uses Meta's OpenAI-compatible Chat Completions endpoint: `https://api.meta.ai/v1/chat/completions`, with default model `muse-spark-1.3`. This endpoint and model are documented by Meta. See the official [Chat Completions guide](https://dev.meta.ai/docs/protocols/chat-completions), [Quickstart](https://dev.meta.ai/docs/cookbook/quickstart-chat-completions), and [Authentication](https://dev.meta.ai/docs/authentication).

Configure `MODEL_API_KEY` only in a dedicated non-production preview environment. Never place it in browser JavaScript, Git, or a committed `.env` file. The key must be created in Meta Model API and provided by an authorized project operator; it has not been verified or configured as part of this branch preparation. The UI falls back to the existing read-only catalog search when the key is absent.

`META_MODEL_NAME` may override the default only after confirming model access for the hackathon account. Do not rely on an unverified model-list endpoint; validate access with Meta's documented API call.

## Local verification
Run from a clean checkout with Node.js 20+ and npm 9+:
```bash
npm ci
npm run build
npm run validate
npm test
npm start
```
Then open `/ai-beauty-assistant.html`. A successful local build does not prove that the Meta key, Supabase connection, or remote preview is configured.

## Demo and evaluation
Use the cases in [the indie evaluation checklist](./hackathon/INDIE-EVALUATION.md). The demo must distinguish:
- **Verified catalog facts:** product name, brand, SKU, price and currency returned from active Product Master data.
- **Assistant language:** generated text that must not be treated as authoritative evidence for stock, ingredients, certifications, efficacy, or medical suitability.
- **Unavailable data:** say so explicitly; never fill gaps with plausible values.

## Next milestones
1. Run build, validation and tests in a clean isolated checkout.
2. Configure Meta credentials only in an isolated preview and test Arabic/English, empty results, upstream errors and catalog outages.
3. Add structured response validation and product-record references before presenting recommendations as grounded.
4. Record a short indie-track demo only after the above checks pass.
5. Consider a checkout handoff only as a separately reviewed feature with explicit customer confirmation.

## Safety invariants
- `COMMERCIAL_PUBLISH_GATE=CLOSED` remains the default.
- Product publication evidence requirements remain authoritative.
- The assistant has no write path to products, orders, inventory, checkout, payment, or commerce channels.
- No production deployment or live integration credentials are part of this branch preparation.
