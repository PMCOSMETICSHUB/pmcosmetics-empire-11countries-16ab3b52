// swift-tools-version: 6.2
import PackageDescription

let package = Package(
    name: "PMBeautyAssistantCoreAI",
    platforms: [
        .iOS("27.0"),
        .macOS("27.0")
    ],
    products: [
        .library(name: "PMBeautyAssistantCoreAI", targets: ["PMBeautyAssistantCoreAI"])
    ],
    dependencies: [
        .package(
            url: "https://github.com/apple/coreai-models",
            revision: "d3382a59ecce6ba13536130aa87367611b6c4676"
        ),
        .package(path: "../PMBeautyAssistantFoundationModels")
    ],
    targets: [
        .target(
            name: "PMBeautyAssistantCoreAI",
            dependencies: [
                .product(name: "CoreAILM", package: "coreai-models"),
                .product(name: "CoreAISegmentation", package: "coreai-models"),
                .product(
                    name: "PMBeautyAssistantFoundationModels",
                    package: "pmbeautyassistantfoundationmodels"
                )
            ]
        ),
        .testTarget(
            name: "PMBeautyAssistantCoreAITests",
            dependencies: ["PMBeautyAssistantCoreAI"]
        )
    ],
    swiftLanguageModes: [.v6]
)
