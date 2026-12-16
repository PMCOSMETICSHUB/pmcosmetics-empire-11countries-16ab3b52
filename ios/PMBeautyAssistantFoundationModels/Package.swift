// swift-tools-version: 6.2
import PackageDescription

let package = Package(
    name: "PMBeautyAssistantFoundationModels",
    platforms: [
        .iOS(.v26),
        .macOS(.v26)
    ],
    products: [
        .library(
            name: "PMBeautyAssistantFoundationModels",
            targets: ["PMBeautyAssistantFoundationModels"]
        ),
        .library(
            name: "PMBeautyAssistantCatalogContracts",
            targets: ["PMBeautyAssistantCatalogContracts"]
        )
    ],
    targets: [
        .target(
            name: "PMBeautyAssistantCatalogContracts",
            path: "Sources/PMBeautyAssistantCatalogContracts"
        ),
        .target(
            name: "PMBeautyAssistantFoundationModels",
            dependencies: ["PMBeautyAssistantCatalogContracts"],
            path: "Sources/PMBeautyAssistantFoundationModels"
        ),
        .testTarget(
            name: "PMBeautyAssistantFoundationModelsTests",
            dependencies: ["PMBeautyAssistantCatalogContracts", "PMBeautyAssistantFoundationModels"],
            path: "Tests/PMBeautyAssistantFoundationModelsTests"
        )
    ]
)
