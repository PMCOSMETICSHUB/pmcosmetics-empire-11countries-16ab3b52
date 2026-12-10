# WhatsApp Business Routing — PM Cosmetics Hub

## Canonical customer contact

- **Only WhatsApp number for orders, enquiries, catalog and every customer CTA:**
  `01203151461` → https://wa.me/201203151461
- **Master controlling number:** `01203151461` → https://wa.me/201203151461 — controls calls, WhatsApp, catalog, orders, marketplaces and invoices. Defined once in `masterController` (`config/brand-identity.json`).
- The catalog link is https://wa.me/201203151461 (no separate catalog account).
- `01055655649`, `01270677739`, `01211549000`, `01205363249`, `01213190660` are
  retired (`numberAliases` in `config/brand-identity.json`) and must not appear in
  any customer-facing route.

## Verification status

- The owner confirmed `01203151461` as the official PM COSMETICS HUB WhatsApp number,
  and on 2026-11-18 confirmed it as the **only** number.
- Meta Business Manager / WABA ownership, Cloud API phone-number ID, access token,
  webhook verification, and production message delivery remain **not independently
  verified**.
- No WhatsApp Cloud API credentials are stored in GitHub.
- The existing legacy webhook implementation is archived under
  `archive/legacy-Pm/services/whatsapp-webhook`; it is not accepted as the canonical
  production runtime.

## Routing policy

- All website, product, market, marketplace and business-profile enquiry/order CTAs
  use `01203151461` / https://wa.me/201203151461 — there is no secondary CTA.
- Do not initiate outbound campaigns without approved templates, consent, and current
  WhatsApp Business policy compliance.

## Runtime endpoints

- GET `/api/whatsapp/webhook` — Meta verification handshake.
- POST `/api/whatsapp/webhook` — signed webhook delivery endpoint.
- GET `/api/whatsapp/status` — configuration state without exposing secrets.

Expected server-side variables (store only in Railway secrets or an equivalent secret manager):

- `WHATSAPP_BUSINESS_ACCESS_TOKEN`
- `WHATSAPP_BUSINESS_PHONE_NUMBER_ID`
- `WHATSAPP_BUSINESS_VERIFY_TOKEN`
- `WHATSAPP_WEBHOOK_SECRET`
- `WHATSAPP_PRIMARY_PUBLIC_NUMBER`

The runtime may override the repository primary number through
`WHATSAPP_PRIMARY_PUBLIC_NUMBER`. Verify the deployed value before claiming
production routing is updated.
