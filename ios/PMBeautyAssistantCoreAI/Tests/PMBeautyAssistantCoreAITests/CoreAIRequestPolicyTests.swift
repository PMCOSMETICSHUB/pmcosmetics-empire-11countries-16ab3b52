import XCTest
@testable import PMBeautyAssistantCoreAI

final class CoreAIRequestPolicyTests: XCTestCase {
    func testPromptIsTrimmed() throws {
        XCTAssertEqual(try CoreAIRequestPolicy.validatedPrompt("  moisturizer  "), "moisturizer")
    }

    func testEmptyPromptIsRejected() {
        XCTAssertThrowsError(try CoreAIRequestPolicy.validatedPrompt(" \n "))
    }

    func testOversizedPromptIsRejected() {
        XCTAssertThrowsError(try CoreAIRequestPolicy.validatedPrompt(String(repeating: "x", count: 301)))
    }

    func testImagePromptHasTighterLimit() {
        XCTAssertThrowsError(try CoreAIRequestPolicy.validatedImagePrompt(String(repeating: "x", count: 81)))
    }
}
