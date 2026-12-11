# PM AI Beauty Assistant — Indie Hackathon

## Purpose
This folder contains a **secondary offline UI wireframe** for the PM AI Beauty Assistant. It demonstrates bilingual interaction states without making network calls or showing fictional product data.

**Primary integrated hackathon preview in this branch:** `/ai-beauty-assistant.html`, backed by `POST /api/ai/assistant`. See `docs/PM-AI-BEAUTY-ASSISTANT-HACKATHON.md` for the connected preview's architecture, Meta Model API configuration, and verification plan.

## Status of this folder
- `index.html` is a standalone Arabic/English interaction shell only.
- It is not connected to a model provider, Supabase, Odoo, Shopify, inventory, checkout, or customer accounts.
- It is not the primary demo entry point; use the integrated preview described above when the isolated preview environment and its prerequisites are available.
- No production deployment, database migration, catalog write, order creation, or publication action is part of this folder.
- No product examples, prices, stock quantities, claims, or recommendations are fabricated here.

## Trust and safety rules
- Do not infer diagnoses, prescribe treatments, or promise medical outcomes. For medical symptoms, pregnancy, allergies, medication interactions, or adverse reactions, provide a cautious handoff to a qualified professional.
- Do not invent product ingredients, benefits, certifications, country availability, prices, stock, delivery times, or reviews.
- Never recommend a product absent from verified retrieval results.
- If retrieval returns no eligible product, say so and offer a human-support route.
- Keep customer data minimal; do not send personal or sensitive health data to a model without a separately approved data-flow and consent design.
- Treat model output as untrusted and validate product IDs against retrieval results.
- The model must not write directly to commerce tables or channel APIs.

## Architecture and next steps
- Keep the assistant API server-side and isolated from publication and order-write routes.
- Use read-only retrieval from an evidence-eligible product view.
- Keep Odoo as the intended order system of record only after its deployment details and integration contract are verified.
- Verify Meta model/API access, credentials, terms, latency, and rate limits in a dedicated non-production preview.
- Validate build, tests, Arabic/English behavior, zero-result retrieval, prompt-injection handling, privacy disclosure, and no-write guarantees before recording the final demo.

## Production boundary
- Do not merge or deploy without separate review and explicit approval.
- Preserve existing checkout, authentication, database, product evidence, and commercial publication safeguards.
- Keep commercial publication CLOSED. The assistant must not create orders, payments, inventory changes, or product publication events.