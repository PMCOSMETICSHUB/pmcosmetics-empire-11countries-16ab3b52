import Foundation

/// Small deterministic guardrails shared by the on-device model adapters.
public enum CoreAIRequestPolicy {
    public enum ValidationError: Error, Equatable, Sendable {
        case emptyPrompt
        case promptTooLong
    }

    /// Prevents empty or unbounded free-form prompts from reaching local models.
    public static func validatedPrompt(_ prompt: String, maximumLength: Int = 300) throws -> String {
        let value = prompt.trimmingCharacters(in: .whitespacesAndNewlines)
        guard !value.isEmpty else {
            throw ValidationError.emptyPrompt
        }
        guard maximumLength > 0, value.count <= maximumLength else {
            throw ValidationError.promptTooLong
        }
        return value
    }

    /// Image segmentation is limited to a short object/category phrase.
    public static func validatedImagePrompt(_ prompt: String) throws -> String {
        try validatedPrompt(prompt, maximumLength: 80)
    }
}
