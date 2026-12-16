import FoundationModels

/// Structured language output only. Product facts must always come from the
/// verified catalog tool, never from generated prose.
@available(iOS 26.0, macOS 26.0, *)
@Generable
public struct GuidedBeautyResponse {
    @Guide(description: "A brief, friendly response in the user's language. Do not invent product facts, prices, ingredients, or availability.")
    public var message: String

    @Guide(description: "A concise catalog search query, or an empty string when product search is not needed.")
    public var productSearchQuery: String

    @Guide(description: "One useful follow-up question, or an empty string when none is needed.")
    public var followUpQuestion: String
}
