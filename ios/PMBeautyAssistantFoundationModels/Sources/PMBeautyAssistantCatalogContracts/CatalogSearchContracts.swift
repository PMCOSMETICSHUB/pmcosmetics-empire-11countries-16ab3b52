import Foundation

/// A deliberately small, public-safe projection of a product record.
/// Internal costs, supplier data, customer data, unpublished records, and stock
/// quantities are intentionally not represented by this type.
public struct CatalogProductRecord: Sendable, Equatable {
    public let productID: String
    public let name: String
    public let brand: String?
    public let category: String?
    public let publicPrice: Decimal?
    public let currency: String?
    public let isPublished: Bool
    public let evidenceVerified: Bool

    public init(
        productID: String,
        name: String,
        brand: String? = nil,
        category: String? = nil,
        publicPrice: Decimal? = nil,
        currency: String? = nil,
        isPublished: Bool,
        evidenceVerified: Bool
    ) {
        self.productID = productID
        self.name = name
        self.brand = brand
        self.category = category
        self.publicPrice = publicPrice
        self.currency = currency
        self.isPublished = isPublished
        self.evidenceVerified = evidenceVerified
    }
}

/// Adapter implemented by the native app using its existing authenticated,
/// read-only Product Master/catalog client.
public protocol ProductCatalogSearching: Sendable {
    func searchPublishedProducts(
        matching query: String,
        limit: Int
    ) async throws -> [CatalogProductRecord]
}

public enum CatalogProductEligibility {
    /// Defense-in-depth filtering: only published, evidence-verified products
    /// with stable identifiers and names can reach the model.
    public static func filter(
        _ records: [CatalogProductRecord],
        limit: Int
    ) -> [CatalogProductRecord] {
        guard limit > 0 else { return [] }

        var seen = Set<String>()
        return records
            .filter {
                $0.isPublished &&
                $0.evidenceVerified &&
                !$0.productID.trimmingCharacters(in: .whitespacesAndNewlines).isEmpty &&
                !$0.name.trimmingCharacters(in: .whitespacesAndNewlines).isEmpty
            }
            .filter { seen.insert($0.productID).inserted }
            .prefix(min(limit, 10))
            .map { $0 }
    }
}
