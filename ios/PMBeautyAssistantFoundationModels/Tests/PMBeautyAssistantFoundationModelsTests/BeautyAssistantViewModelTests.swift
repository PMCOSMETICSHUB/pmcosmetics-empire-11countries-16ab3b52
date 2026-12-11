import XCTest
@testable import PMBeautyAssistantFoundationModels

@MainActor
final class BeautyAssistantViewModelTests: XCTestCase {
    func testBeginGenerationClearsPreviousPresentation() {
        let model = BeautyAssistantViewModel(query: "مرطب")
        model.fail(with: "Previous error")

        model.beginGeneration()

        XCTAssertEqual(model.status, .generating)
        XCTAssertEqual(model.message, "")
        XCTAssertEqual(model.productSearchQuery, "")
        XCTAssertEqual(model.followUpQuestion, "")
    }

    func testFailureAndResetUpdateObservablePresentationState() {
        let model = BeautyAssistantViewModel()

        model.fail(with: "Try again")

        XCTAssertEqual(model.status, .failed("Try again"))

        model.reset()

        XCTAssertEqual(model.status, .idle)
        XCTAssertEqual(model.message, "")
    }
}
