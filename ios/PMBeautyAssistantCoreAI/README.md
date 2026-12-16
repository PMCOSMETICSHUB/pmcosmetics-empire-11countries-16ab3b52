# PM AI Beauty Assistant — Core AI integration prototype

This is a separate, opt-in Swift package for Core AI. It does not change the existing iOS 26 Foundation Models package or create an Xcode app target.

## Compatibility

- iOS 27.0+ and macOS 27.0+
- Xcode 27.0+
- Swift 6.2+
- Apple Silicon devices supported by the selected exported model

The Core AI dependency is pinned to the reviewed Apple coreai-models commit:
d3382a59ecce6ba13536130aa87367611b6c4676.

## Included

- CoreAIModelFactory.makeBeautyAssistantSession: loads a local Core AI language-model bundle and creates a Foundation Models session.
- CoreAIModelFactory.makeProductImageSegmenter: loads a text-prompted image segmenter from a local resource directory.
- CoreAIModelFactory.generateGuidedResponse: uses the existing GuidedBeautyResponse type from the Foundation Models package.
- CoreAIRequestPolicy: bounds free-form prompts before model invocation.

## Host-app responsibilities

1. Present an optional feature introduction; Core AI must not be required for the existing shopping experience.
2. Download model resources only after explicit user opt-in. Keep model files out of the main app bundle and update payload.
3. Store the downloaded resources in an app-controlled local directory and pass that directory URL to the factory.
4. Show download and first-run preparation progress. Model specialization can add first-use latency.
5. Consider ahead-of-time compilation and Background Assets only after model/device support and asset hosting are verified.
6. Keep deterministic catalog search as the fallback when Core AI or the model assets are unavailable.

## Product-data safety

Generated text is not a source of product truth. Use the existing SearchProductsTool and the app's authenticated, read-only catalog adapter for product names, brands, categories, and public prices. Only published and evidence-verified catalog records may be shown. Do not infer live stock, ingredients, certifications, efficacy, medical suitability, or delivery availability from model output.

The image segmenter is an optional visual aid only. It must not diagnose skin conditions or infer medical traits from customer photographs. Do not upload customer images or personal data to a remote model as part of this package.

No product, price, inventory, order, checkout, payment, Odoo, Shopify, database, or publication writes are implemented here. The commercial publication gate remains CLOSED.

## Validation

On an Xcode 27 GitHub-hosted runner or a local Mac with Xcode 27:

~~~sh
swift build
swift test
~~~

The repository's existing iOS 26 package remains independently buildable and unchanged. This package does not include exported model weights, tokenizer assets, a native app target, Background Assets configuration, or production service credentials.
