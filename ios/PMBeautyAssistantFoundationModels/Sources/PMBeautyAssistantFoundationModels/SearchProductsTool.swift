import Foundation
import FoundationModels
import PMBeautyAssistantCatalogContracts

/// Read-only Foundation Models tool. The catalog adapter must use the app's
/// existing authentication boundary and an authoritative, read-only product view.
@available(iOS 26.0, macOS 26.0, *)
public struct SearchProductsTool: Tool {
    public let name = "searchProducts"
    public let description = "Searches the published, evidence-verified PM Cosmetics Hub product catalog."

    private let catalog: any ProductCatalogSearching

    public init(catalog: any ProductCatalogSearching) {
        self.catalog = catalog
    }

    @Generable
    public struct Arguments {
        @Guide(description: "A product name, brand, or beauty category to search for.")
        public var query: String

        @Guide(description: "Maximum number of products to return.", .range(1...10))
        public var limit: Int
    }

    private struct ProductSummary: Encodable {
        let productID: String
        let name: String
        let brand: String?
        let category: String?
        let publicPrice: String?
        let currency: String?
    }

    private struct SearchResponse: Encodable {
        let source: String
        let count: Int
        let products: [ProductSummary]
    }

    @concurrent
    public func call(arguments: Arguments) async throws -> String {
        let query = arguments.query.trimmingCharacters(in: .whitespacesAndNewlines)
        guard !query.isEmpty, query.count <= 120 else {
            throw SearchProductsToolError.invalidQuery
        }
        guard (1...10).contains(arguments.limit) else {
            throw SearchProductsToolError.invalidLimit
        }

        // The service is read-only. Eligibility is checked again here because
        // model-generated arguments and upstream records are untrusted inputs.
        let records = try await catalog.searchPublishedProducts(
            matching: query,
            limit: arguments.limit
        )
        let eligible = CatalogProductEligibility.filter(records, limit: arguments.limit)

        let products = eligible.map { record in
            ProductSummary(
                productID: record.productID,
                name: record.name,
                brand: record.brand,
                category: record.category,
                publicPrice: record.publicPrice.map { NSDecimalNumber(decimal: $0).stringValue },
                currency: record.currency
            )
        }

        let response = SearchResponse(
            source: "verified_published_catalog",
            count: products.count,
            products: products
        )
        let encoder = JSONEncoder()
        encoder.outputFormatting = [.sortedKeys]
        let data = try encoder.encode(response)
        return String(decoding: data, as: UTF8.self)
    }
}

public enum SearchProductsToolError: Error, Sendable {
    case invalidQuery
    case invalidLimit
}
