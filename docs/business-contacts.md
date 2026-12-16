# PM COSMETICS HUB — Business Contacts

**Status:** Approved contact-data record; documentation only.
**Updated:** 2026-12-07 — catalog WhatsApp line restored; a second phone contact added.

## Canonical contact details (one number, one email)

- **Phone + WhatsApp:** 01203151461 — master controlling number for calls, WhatsApp, orders, invoices
- **International:** 201203151461
- **Call link:** tel:+201203151461
- **WhatsApp link:** https://wa.me/201203151461
- **Email (only routing address):** shukrypeter79@gmail.com

## The two WhatsApp lines

| Number | WhatsApp | Calls |
|---|:---:|:---:|
| 01203151461 | yes | yes |
| 01055655649 | yes | **no** |
| 01277981581 | no | yes |

The owner on 2026-12-07 assigned `01055655649` to WhatsApp only. It was recorded
as retired on 2026-11-18, and that record was wrong; it is now removed from
`policy.retiredNumbers` and listed under `policy.unRetiredNumbers`, so the
correction is visible rather than silent. It never takes a voice call and it is
not the master controller.

The catalog link `policy.whatsappCatalog` points at `01055655649`. Declared in
`policy.whatsappNumbers`; the guards allow any number on that list and no other.

## Retired numbers

`01270677739`, `01211549000`, `01205363249`, `01213190660`
are retired for routing and fold into `01203151461` (see
`numberAliases` in `config/brand-identity.json`).

`01055655649` is **not** on this list any more — see above.

## Change controls

- `config/brand-identity.json` is the single source of truth:
  `policy.approvedNumbers == ["01203151461", "01055655649", "01277981581"]`
  with the master controller first, plus `policy.whatsappNumbers` and
  `policy.callNumbers` declaring which number may do which.
- The approved list is now read from that file by every guard rather than being
  repeated in each one, so adding a contact is a one-line config change and
  cannot make the guards disagree.
- Do not add a number or a public email without the owner's explicit approval.
- Do not infer that a public website, app listing, social profile, or deployed
  service has been updated merely because this documentation changes.
  Publishing still requires a deploy, and the commercial publish gate stays
  **CLOSED**.

**Approved scope:** contact details only. No product data, commercial publish
gates, integrations, or deployment settings are changed.
