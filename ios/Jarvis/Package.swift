// swift-tools-version: 6.0
// Jarvis for iPhone (docs/IPHONE-APP.md). Built with xtool (MIT, github.com/xtool-org/xtool):
// `xtool dev` packs Sources/Jarvis into the app. JarvisCore is plain Foundation, so its tests
// run on Linux too: `swift test`.

import PackageDescription

let package = Package(
    name: "Jarvis",
    platforms: [.iOS(.v17), .macOS(.v14)],
    products: [
        .library(name: "Jarvis", targets: ["Jarvis"]),
        .library(name: "JarvisCore", targets: ["JarvisCore"]),
    ],
    targets: [
        .target(name: "JarvisCore"),
        .target(name: "Jarvis", dependencies: ["JarvisCore"]),
        .testTarget(name: "JarvisCoreTests", dependencies: ["JarvisCore"]),
    ],
    swiftLanguageModes: [.v5]
)
