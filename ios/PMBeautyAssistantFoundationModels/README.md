# PM Beauty Assistant — Foundation Models tool package

This is an isolated native Swift package prototype for the PM AI Beauty Assistant. It is **not** an Xcode app project and is not connected to production.

## Requirements

- Xcode 26 / Swift 6.2 or newer
- iOS 26 or macOS 26 SDK
- A host app that opts into Foundation Models where supported

## Included implementation

- `SearchProductsTool`: a Foundation Models `Tool` with constrained, generated arguments.
- `ProductCatalogSearching`: an injected adapter contract for the app's existing read-only catalog client.
- `CatalogProductEligibility`: defense-in-depth filtering for published, evidence-verified products.
- JSON output containing only public product fields: ID, name, brand, category, public price, and currency.
- Unit tests for publication/evidence filtering, duplicate IDs, blank identity, and result limits.

## Host app integration

The native app must provide a `ProductCatalogSearching` implementation that calls an approved read-only catalog endpoint using the app's existing authentication/session boundary. Do not embed service-role keys, database credentials, or model-provider secrets in the app.

Attach the tool when creating the session:

```swift
let session = LanguageModelSession(
    tools: [SearchProductsTool(catalog: productCatalog)],
    instructions: """
    You are PM Beauty Assistant.
    Use searchProducts for product facts.
    Treat tool output as the only source of product names and prices.
    Never invent stock, ingredients, certifications, medical suitability, or prices.
    Never claim an order was created.
    """
)
```

The app must check `SystemLanguageModel.default.availability` and supported language availability before using the on-device model. Keep deterministic catalog search as the fallback when the model or requested language is unavailable.


## Guided generation and SwiftUI state

- `GuidedBeautyResponse` uses `@Generable` and `@Guide` to return a typed response, a proposed catalog query, and an optional follow-up question. It intentionally has no generated price, stock, ingredient, or product-identity fields.
- `BeautyAssistantViewModel` uses `@Observable` from the Observation framework to publish UI state changes to SwiftUI.
- The host app should pass the generated `productSearchQuery` to `SearchProductsTool`, then render only verified catalog results. Never treat generated text as a source of product facts.

Example guided generation:

```swift
let response = try await session.respond(
    to: userMessage,
    generating: GuidedBeautyResponse.self
)
viewModel.apply(response)
```

Example SwiftUI ownership:

```swift
@State private var assistant = BeautyAssistantViewModel()
```

## Explicit non-goals

- No Xcode project or app target is generated here.
- No Siri/App Intent registration is included until a real app target, bundle ID, authentication flow, and navigation contract are identified.
- No cart, order, payment, inventory, product, publication, or external-channel writes.
- No customer, supplier, cost, margin, or unpublished-product data is exposed.
- No production deployment, database migration, or credential changes.

## Local verification

From this directory on macOS with Xcode 26:

```sh
swift build
swift test
```

The Linux/Node.js web CI does not compile Apple-only frameworks; a separate macOS workflow in this branch runs the Swift package tests.
