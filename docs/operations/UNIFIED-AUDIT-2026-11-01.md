# PM COSMETICS HUB — Unified Operations Audit
**Audit date:** 2026-11-01  
**Scope:** Connected commercial and personal platform inventory, brand consistency, catalog readiness, deployment health, security and evidence governance.  
**Mode:** Evidence-led remediation. This document records verified findings and blockers; it does not assert that unavailable systems have been repaired.

## Executive status
- Brand identity update is merged into the primary GitHub repository (PR #127; merge commit `1daab8614c5e040539e3db758339bb768985b48a`).
- Fresh Shopify Admin API count: exactly 0 Active, 2,572 Draft and 40 Archived products (2,612 total); the Draft/Archived/Active counts are exact for the current query.
- Railway Production's environment status currently reports Offline with no active deployment; service config still points to failed deployment `0ffc7df2-ce3f-4096-96b8-bc79b542342f` and old source commit. GitHub source reconnection previously failed with an access error.
- Vercel team-scoped access returned HTTP 403. A fresh one-time SSO authorization link was generated and is awaiting the account owner's approval; it expires after 10 minutes.
- Supabase advisor checks surfaced a security configuration warning and performance advisories; no database changes are recorded.
- No claim is made that all connected apps, domains, or external ownership have been exhaustively verified.

## Confirmed findings

### Brand and repository
- Primary repository: `Pmcosmetics/pmcosmetics-empire-11countries`.
- Brand identity configuration was updated and merged by PR #127.
- Canonical brand string: **PM COSMETICS HUB**.
- Brand palette: black `#0A0A0A`, gold `#D4AF37`.
- Tagline in repository configuration: **EMPOWERING BEAUTY ACROSS 11 COUNTRIES**.
- Logo asset observed at `public/pmcosmetics-logo.svg`.
- Package metadata specifies Node.js 20+ and npm 9+; package-lock is present.
- No `railway.json`, `nixpacks.toml`, or root `Dockerfile` was found in the checked paths.

### Railway
- Production project: `Pmcosmetics Hub Production`.
- Service: `pmcosmetics-empire-11countries`.
- Environment status: Offline; no active deployments. Service metadata still reports state `live`, but latest deployment is `FAILED` — do not interpret service metadata state as an available running app.
- Recorded pinned source commit: `bc032422f256ec02ecd7a2c02565590fbe16cfd8`.
- GitHub main was observed 75 commits ahead of the Railway-pinned commit during the audit.
- Previously observed build failure: `npm: not found`.
- Reconnecting the GitHub source returned an access error. No successful redeployment is recorded.
- Separate legacy project `Pmcosmetics Hub Empire` contains service `pmcosmetics-api`, configured from `/archive/legacy-nextjs-boilerplate`, with Offline status. Preserve pending role assessment.

### Vercel
- Four personal-scope projects were visible: `pmcosmetics`, `introduction-to-github-x6hy`, `introduction-to-github`, `nextjs-boilerplate`.
- Team-scoped project/domain listing returned 403. No team domains were verified.
- Historical deployment errors for `pmcosmetics` require a fresh deployment check after authorization.

### Shopify
- Connected Shopify links resolve to the same store:
  `pmcosmetics-lgdc2mrf.myshopify.com`.
- Store currency: EGP; country: Egypt.
- Fresh exact product counts from Shopify Admin API: 2,612 total; 2,572 Draft, 40 Archived, 0 Active. A sampled Draft product had `evidence-pending`, zero inventory, and no SKU; do not infer that all drafts share those exact issues.
- A product-level discrepancy was previously observed for DERMAELLE007: Supabase base price 239 EGP versus Shopify draft price 138 EGP; cost 260 EGP was recorded in the earlier audit. Do not publish or overwrite until reconciled.
- Do not activate bulk product publication without identity, SKU/GTIN, image, price, stock and category validation.

### Airtable Product Master
- Base: `PM Cosmetics Hub`.
- Product table: 73 records in the retrieved result.
- Product evidence gate distribution: 51 Identity Blocked; 21 Image/Stock Blocked; 1 Ready.
- The retrieved records showed incomplete SKU, barcode, stock, cost and image coverage. These are evidence gaps, not proof that products do not exist.
- A similarly named Copy base exists; do not merge or delete either base until record-level reconciliation is complete.

### Supabase
- Main project reference: `rhozehqlpnmzmknlpmvf`.
- Advisor results surfaced a leaked-password protection warning, five RLS/performance advisories, and twenty unused-index advisories.
- No SQL, DDL, policy, index, or auth setting changes are recorded by this audit.
- Validate policy semantics and query plans before changing RLS or dropping indexes.

### Other connected systems observed
- Notion: Command Center, Products OS and platform registry pages were found.
- Dropbox: PM enterprise dossier and PM folder assets were found; restrict sensitive file sharing and create a redacted external-facing copy.
- Canva: a 35-page presentation named `P.M COSMETICS` was found; it is not yet verified as the canonical logo master.
- Linear: Pmcosmetics team and project/issue records were returned; reconcile tasks against the operating backlog.
- Stripe: two connected account links returned Sandbox accounts; no live payment-processing readiness is established.
- Windsor.ai: Facebook, Google Ads and Google Business connectors returned account records. Connector visibility does not itself prove business ownership or production analytics correctness.
- Coupler.io returned no datasets in the checked call.
- Gmail profile lookups returned empty results; mailbox identity/security state remains unverified.
- Outlook profile result displayed a Gmail address; account identity and mailbox scope require clarification from provider metadata.

## Unverified / blocked items
1. Registrar ownership, DNS records and renewal state for candidate domains `pmcosmetics-empire.com` and `pmcosmeticshub.com`.
2. Vercel team authorization (SSO approval pending) and current deployment state.
3. Railway GitHub App repository permission and a successful production build.
4. Full pagination and per-repository visibility/archive/default-branch/workflow audit for both connected GitHub identities.
5. Fresh Shopify full catalog pagination and product-by-product evidence reconciliation.
6. Supabase policy/query-plan review and remediation.
7. Full mailbox, Meta, Google, Microsoft, Apple and device security evidence.
8. Ownership and permission validation for every connector account before treating it as a PM asset.

## Publication and change-control policy
A product may be published only after all required evidence passes:
- Cosmetic-product scope confirmed; exclude medicines and medical devices.
- Product identity, brand, SKU/GTIN and variant mapping verified.
- Original product image and description verified.
- Cost, approved retail price, wholesale price rule and currency confirmed.
- Available stock and inventory location verified.
- Duplicate and archived status checked.
- Channel-specific publication preview validated.

No blanket activation of all drafts. No automatic currency conversion, placeholder prices, assumed stock, or unverified product claims.

## Remediation sequence
1. Restore Railway GitHub App access; inspect buildpack/root directory; deploy a tested commit to a non-destructive preview or controlled deployment, then verify health endpoint.
2. Reauthorize Vercel team access; inspect project domains and deployment logs; do not alter DNS until registrar ownership is confirmed.
3. Reconcile Airtable Product Master, Supabase and Shopify by stable identifiers; generate blocked/ready batches.
4. Fix Supabase security configuration and RLS/query performance only after impact review and backup/rollback plan.
5. Establish a single canonical brand asset package and apply it consistently to verified owned channels.
6. Complete account/domain/repository inventory with owner, visibility, archive state, permission, environment, evidence and last-verified timestamp.
7. Publish only the validated batch; verify storefront visibility, pricing, inventory and checkout behavior after each controlled release.

## Evidence classification
- **Confirmed:** explicit connector/API response or merged repository commit.
- **Indicator:** historical snapshot, warning, inferred duplicate, or partial listing.
- **Gap:** inaccessible, incomplete, stale, or unverified source.
- **Not done:** no successful result is recorded for a write/deploy action unless a subsequent verification confirms it.

**Current commercial publication gate: CLOSED pending product evidence and live deployment validation.**


## Startup benefits and partner outreach register (2026-11-01)

### Programs to assess — no award or eligibility implied
- **Google for Startups Cloud:** Start tier advertises $2,000 for eligible early-stage digital-native startups; funded tiers advertise up to $200,000, or up to $350,000 for AI startups. Eligibility depends on company age, funding, business model, active website, matching business email/domain, and billing-account ownership. Confirm current tier and regional eligibility before applying.
- **AWS Activate:** Founders tier advertises $1,000 in credits (some startups may qualify for up to $5,000); Portfolio tier advertises up to $200,000 and requires an Activate Provider affiliation/Org ID. The official guide requires a functioning company website and startup details.
- **Microsoft for Startups:** direct entry currently describes starter Azure credits and a path to up to $150,000 for eligible companies; higher benefits may require investor-network referral. Check country eligibility and current account history before creating or changing an Azure subscription.
- **Vercel AI Accelerator:** the 2026 cohort article advertised over $6M in combined partner credits; the stated application deadline was 16 February 2026, so that cohort is not an open application as of this audit. Monitor the next cohort rather than claiming current eligibility.
- **OpenAI startup support:** official startup page describes founder resources and API credits via eligible VC partners; it is not a universal direct credit application.
- **Railway:** current official docs describe a $5 one-time trial grant and $1/month Free plan credit after trial. This is a product trial, not a startup grant.
- **Supabase:** current official docs describe paid credit top-ups, not a general free startup-credit award. No credit purchase/top-up was made.
- **Metricool and Klaviyo:** discovered as optional marketing integrations; suggestion surfaced, but neither is confirmed installed or connected. No paid plan activated.

### Outreach drafts prepared — not sent
Five Gmail drafts were created in the connected primary PM mailbox. They have no recipient addresses yet because verified official partner contacts were not established. Drafts:
1. GitHub / Railway / Vercel — startup support, cloud credits and deployment partnership.
2. Shopify — commerce, catalog API and AI integration support.
3. Supabase — startup support and secure AI commerce architecture.
4. Meta — AI developer programs and project showcase inquiry.
5. Canva / Adobe — creative technology partnership and startup plan inquiry.

Draft IDs:
- `r-6032934323097580322`
- `r3959736626088469808`
- `r-3103507354742089640`
- `r1984841604085437108`
- `r7122381548519120932`

No email was sent. Do not claim partner outreach has occurred until a send action is separately confirmed.

### Subscription entitlement verification standard
For each provider, record plan name, billing owner, billing period, renewal date, included quota/credits, overage rates, active usage, connected organization/workspace, and evidence timestamp. A connector being available in ChatGPT or an OAuth connection being present is not proof of a paid subscription or entitlement. Do not upgrade, renew, top up, or add payment methods without an explicit cost-specific approval.

### Evidence references
- Google for Startups Cloud: https://cloud.google.com/startup and https://cloud.google.com/startup/faq
- AWS Activate guide: https://aws.amazon.com/aws-startups/learn/applying-for-aws-activate-credits-a-step-by-step-guide/
- Microsoft for Startups: https://learn.microsoft.com/en-us/azure/signups/
- Vercel AI Accelerator 2026 cohort announcement: https://vercel.com/blog/the-vercel-ai-accelerator-is-back-with-6-million-in-credits
- OpenAI Startups: https://openai.com/business/why-openai/startups/
- Railway Free Trial: https://docs.railway.com/pricing/free-trial
- Supabase Credits: https://supabase.com/docs/guides/platform/credits

**Outreach state: drafts prepared; recipient verification and user review required before sending.**


## Partner outreach execution update — 2026-11-01

### Sent successfully from connected primary Gmail
- GitHub for Startups: `startups@github.com`; message ID `1a195a670e5573d3`.
- Canva Strategic Partnerships: `strategic-partnerships@canva.com`; message ID `1a195a67df98285c`.
- Google for Startups Cloud support: `cloudstartupsupport@google.com`; message ID `1a195a684c211eff`.

These are confirmed provider send-tool successes. Delivery, receipt, reply, eligibility or award is not yet confirmed.

### Blocked / not sent
- Railway sales inquiry to `team@railway.com`: send attempt was blocked by platform safety checks. No retry attempted.
- Shopify: official support/partner contact is routed through Shopify Contact/Partner channels; no verified direct recipient address was found, so no email was sent.
- Vercel: startup credits are submitted through its official form, not a verified email contact. The program requires an approved partner affiliation, proof of partnership, a company website and matching domain email; up to $30,000 is advertised but not guaranteed.
- Supabase: no general startup-credit application was verified. The official events inbox is for event sponsorship requests, not a general startup grant, so it was not used.
- Meta: no verified direct recipient for the relevant developer/startup partnership was established; no email sent.

### Officially verified contact / application routes
- GitHub for Startups: https://github.com/enterprise/startups and `startups@github.com`. Eligibility page indicates partner affiliation and outside funding requirements; no eligibility claim made for PM.
- Railway sales: `team@railway.com`; platform send blocked. General support is through Central Station, not email.
- Canva partnerships: `strategic-partnerships@canva.com`; the official page states new brand/marketing/sponsorship programs are currently closed, but invites future proposals.
- Google Cloud Startups: `cloudstartupsupport@google.com`; official FAQ confirms eligibility is case-by-case and AI Scale requires AI-first startup status.
- Vercel Startup Credits: https://vercel.com/startups/credits. Up to $30,000 advertised; application requires approved startup partner proof and other eligibility conditions.
- Shopify: https://www.shopify.com/contact and Shopify Partner Program route.
- Supabase contact routes: https://supabase.com/contact-us; `help-events@supabase.com` is event sponsorship only.

### Next state
Three outreach messages sent; one blocked; remaining providers routed to official forms/support paths. No credit application submitted, no subscription upgraded, and no paid service purchased.
