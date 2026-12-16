import Foundation
import Observation

/// UI state for a SwiftUI host app. This type contains presentation state only;
/// it does not own credentials, payment state, orders, or inventory mutations.
@MainActor
@Observable
public final class BeautyAssistantViewModel {
    public enum Status: Equatable, Sendable {
        case idle
        case generating
        case showingResults
        case failed(String)
    }

    public var query: String
    public private(set) var message: String
    public private(set) var productSearchQuery: String
    public private(set) var followUpQuestion: String
    public private(set) var status: Status

    public init(query: String = "") {
        self.query = query
        self.message = ""
        self.productSearchQuery = ""
        self.followUpQuestion = ""
        self.status = .idle
    }

    public func beginGeneration() {
        status = .generating
        message = ""
        productSearchQuery = ""
        followUpQuestion = ""
    }

    @available(iOS 26.0, macOS 26.0, *)
    public func apply(_ response: GuidedBeautyResponse) {
        message = response.message
        productSearchQuery = response.productSearchQuery
        followUpQuestion = response.followUpQuestion
        status = .showingResults
    }

    public func fail(with safeMessage: String) {
        status = .failed(safeMessage)
    }

    public func reset() {
        message = ""
        productSearchQuery = ""
        followUpQuestion = ""
        status = .idle
    }
}
