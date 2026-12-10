# Apple Platform Integration — PM AI Beauty Assistant

## Scope and repository finding

This branch contains an isolated Swift package implementation prototype and documentation. It does not contain a native Xcode app project. The current canonical repository is a Node.js/Express commerce platform with a bilingual web assistant at `/ai-beauty-assistant.html`. The inspected project files do not establish an existing Xcode project, Swift target, bundle identifier, or iOS deployment target. Do not represent the web prototype as a native iOS app.

Implementation branch: `hackathon/pm-ai-beauty-assistant-indie`.

## Implemented isolated Swift package prototype

An Apple-platform-only Swift package now lives at `ios/PMBeautyAssistantFoundationModels`. It contains:

- A Foundation Models `SearchProductsTool` using generated, bounded arguments.
- An injected `ProductCatalogSearching` read-only adapter contract; no live backend is wired until the native app's authentication and API contract are confirmed.
- Defense-in-depth filtering for published, evidence-verified products, unique IDs, non-empty identity, and a maximum of 10 results.
- A public-only output projection that excludes costs, margins, supplier/customer data, unpublished products, and stock quantities.
- Unit tests for eligibility filtering and limits.
- A dedicated macOS 26 GitHub Actions workflow for `swift test`.

This is source-level native implementation, **not** an Xcode app target. The package cannot be considered compiled or tested until the macOS workflow reports a result. No app bundle ID, navigation integration, Siri registration, or production API connection has been assumed.

## Phase A — native iOS foundation (after the Xcode project is located)

- Add a SwiftUI app target in a separate iOS repository or confirmed app project; do not add speculative project.pbxproj files to this web repository.
- Use a feature-oriented structure: App, Features/Search, Features/Assistant, Domain, Data, DesignSystem, Integrations/AppIntents.
- Inject a read-only ProductSearchService dependency. Keep network and catalog access outside SwiftUI views.
- Build a dedicated Search experience with `.searchable`, clear empty/loading/error states, recent searches with user-controlled clearing, and scopes for All, Skincare, Makeup, Haircare, and Fragrance.
- Support Arabic RTL and English LTR; verify VoiceOver labels, Dynamic Type, keyboard navigation, and reduced motion.

## Phase B — Siri, Spotlight, and Shortcuts

- Model only public, evidence-eligible product fields as App Entities. Never expose customer records, internal supplier notes, costs, or unpublished products.
- Add App Shortcuts for safe read-only actions such as searching the verified catalog or opening a product detail.
- Route free-form search into the app's results screen; do not make Siri or Spotlight the only way to search.
- Keep all commerce mutations out of App Intents. No cart, order, payment, inventory, product, or publication writes.

## Phase C — on-device intelligence (optional)

- Evaluate Foundation Models only when the target OS, device, language, and model availability are supported.
- Use it for query understanding and intent/category extraction, not as a source of product facts.
- Retrieve product facts from the existing evidence-gated Product Master and validate every returned product identifier against those results.
- Provide deterministic search fallback when the model is unavailable or produces invalid output.
- Do not send sensitive health or personal data to a model. Keep any external model processing opt-in with a clear disclosure.

## Phase D — visual discovery (separate experiment)

- Prototype image-based product discovery behind an explicit user action.
- Match images only against verified product images; show no result when confidence or evidence is insufficient.
- Do not infer medical conditions or diagnose skin concerns from photographs.

## Non-negotiable safety invariants

- Commercial Publish Gate stays CLOSED.
- Existing checkout, authentication, database, payment, order, inventory, and product-publication safeguards remain unchanged.
- Assistant catalog access is read-only and limited to products passing the authoritative Product Evidence gate.
- No production deployment, secret rotation, schema migration, or live provider write is part of this plan.

## Acceptance criteria

1. A real Xcode project and supported deployment target are identified before Swift implementation begins.
2. Search returns only server-authorized, evidence-eligible product records.
3. Arabic and English queries, no-match, offline, timeout, and catalog-unavailable cases are tested.
4. App Intents expose only safe read-only actions and are tested without Siri availability assumptions.
5. Model-disabled fallback works; model output cannot invent or override product facts.
6. Existing web build, validation, and commerce-gate tests pass in isolated CI.
7. No production or publication-gate state changes occur.

## Immediate next step

Locate the actual Xcode project/repository and inspect its bundle ID, deployment target, existing navigation, authentication boundary, and API client before creating a native target. Until then, keep this work as a documented integration plan and continue validating the existing isolated web prototype.
