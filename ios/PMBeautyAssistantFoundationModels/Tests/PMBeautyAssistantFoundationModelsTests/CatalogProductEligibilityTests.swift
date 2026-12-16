import XCTest
@testable import PMBeautyAssistantCatalogContracts

final class CatalogProductEligibilityTests: XCTestCase {
    func testOnlyPublishedEvidenceVerifiedProductsAreReturned() {
        let records = [
            CatalogProductRecord(
                productID: "SKU-001",
                name: "Verified moisturizer",
                isPublished: true,
                evidenceVerified: true
            ),
            CatalogProductRecord(
                productID: "SKU-002",
                name: "Unpublished item",
                isPublished: false,
                evidenceVerified: true
            ),
            CatalogProductRecord(
                productID: "SKU-003",
                name: "Unverified item",
                isPublished: true,
                evidenceVerified: false
            )
        ]

        let result = CatalogProductEligibility.filter(records, limit: 10)

        XCTAssertEqual(result.map(\.productID), ["SKU-001"])
    }

    func testDuplicateIdentifiersAreRemovedAndLimitIsEnforced() {
        let records = (1...12).map {
            CatalogProductRecord(
                productID: "SKU-\($0)",
                name: "Product \($0)",
                isPublished: true,
                evidenceVerified: true
            )
        } + [
            CatalogProductRecord(
                productID: "SKU-1",
                name: "Duplicate",
                isPublished: true,
                evidenceVerified: true
            )
        ]

        let result = CatalogProductEligibility.filter(records, limit: 3)

        XCTAssertEqual(result.count, 3)
        XCTAssertEqual(result.map(\.productID), ["SKU-1", "SKU-2", "SKU-3"])
    }

    func testBlankIdentityAndNameAreRejected() {
        let records = [
            CatalogProductRecord(
                productID: " ",
                name: "Invalid identifier",
                isPublished: true,
                evidenceVerified: true
            ),
            CatalogProductRecord(
                productID: "SKU-002",
                name: "  ",
                isPublished: true,
                evidenceVerified: true
            )
        ]

        XCTAssertTrue(CatalogProductEligibility.filter(records, limit: 10).isEmpty)
    }

    func testLimitIsCappedAtTenAndZeroReturnsNoRecords() {
        let records = (1...12).map {
            CatalogProductRecord(
                productID: "SKU-\($0)",
                name: "Product \($0)",
                isPublished: true,
                evidenceVerified: true
            )
        }

        XCTAssertEqual(CatalogProductEligibility.filter(records, limit: 100).count, 10)
        XCTAssertTrue(CatalogProductEligibility.filter(records, limit: 0).isEmpty)
    }
}
