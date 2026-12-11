import CoreAIImageSegmenter
import CoreAILanguageModels
import CoreGraphics
import Foundation
import FoundationModels
import PMBeautyAssistantFoundationModels

/// Creates opt-in, on-device Core AI runtimes from model resource directories.
///
/// The host app obtains model assets only after the user chooses the feature,
/// then passes the local resource directory here. No network download,
/// account credential, or commerce API is owned by this type.
@available(iOS 27.0, macOS 27.0, *)
public enum CoreAIModelFactory {
    /// Loads a Core AI language model and returns a Foundation Models session
    /// using the existing typed PM assistant response contract.
    public static func makeBeautyAssistantSession(
        resourcesAt modelDirectoryURL: URL
    ) async throws -> LanguageModelSession {
        let model = try await CoreAILanguageModel(resourcesAt: modelDirectoryURL)
        return LanguageModelSession(model: model)
    }

    /// Loads a text-prompted image segmenter, such as an exported SAM 3 bundle.
    ///
    /// The directory must contain model metadata, the model asset, and
    /// tokenizer resources produced by the matching Core AI export recipe.
    public static func makeProductImageSegmenter(
        resourcesAt modelDirectoryURL: URL
    ) async throws -> ImageSegmenter {
        try await ImageSegmenter(resourcesAt: modelDirectoryURL.path)
    }

    /// Runs text-prompted segmentation after validating a short object/category prompt.
    public static func segmentProductImage(
        _ image: CGImage,
        prompt: String,
        resourcesAt modelDirectoryURL: URL
    ) async throws -> SegmentationResponse {
        let validatedPrompt = try CoreAIRequestPolicy.validatedImagePrompt(prompt)
        let segmenter = try await makeProductImageSegmenter(resourcesAt: modelDirectoryURL)
        return try await segmenter.segment(image: image, prompt: validatedPrompt)
    }

    /// Generates the existing structured response type. Product facts must
    /// still be fetched separately through SearchProductsTool and the
    /// authoritative read-only catalog adapter.
    public static func generateGuidedResponse(
        to prompt: String,
        resourcesAt modelDirectoryURL: URL
    ) async throws -> GuidedBeautyResponse {
        let validatedPrompt = try CoreAIRequestPolicy.validatedPrompt(prompt)
        let session = try await makeBeautyAssistantSession(resourcesAt: modelDirectoryURL)
        let response = try await session.respond(
            to: validatedPrompt,
            generating: GuidedBeautyResponse.self
        )
        return response.content
    }
}
