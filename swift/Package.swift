// swift-tools-version: 6.2
import PackageDescription

let package = Package(
    name: "Audio",
    platforms: [.macOS(.v26)],
    dependencies: [
        .package(url: "https://github.com/FluidInference/FluidAudio.git", exact: "0.18.7", traits: ["Diarizer"])
    ],
    targets: [
        .executableTarget(name: "Audio", dependencies: [
            .product(name: "FluidAudio", package: "FluidAudio")
        ])
    ]
)
