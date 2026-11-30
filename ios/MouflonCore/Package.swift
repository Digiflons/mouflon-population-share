// swift-tools-version:5.10
// Pure logic of the iOS companion (MOUL-63): no UI, no audio, no network.
// Runs on macOS, iOS and Linux, so CI can test it without a macOS runner.
import PackageDescription

let package = Package(
    name: "MouflonCore",
    platforms: [.iOS(.v17), .macOS(.v14)],
    products: [
        .library(name: "MouflonCore", targets: ["MouflonCore"]),
    ],
    targets: [
        .target(name: "MouflonCore"),
        .testTarget(name: "MouflonCoreTests", dependencies: ["MouflonCore"]),
    ]
)
