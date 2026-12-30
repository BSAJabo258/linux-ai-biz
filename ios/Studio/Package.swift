// swift-tools-version: 6.0
// BAUBSA Studio for iPhone (docs/APP-STUDIO.md): the reusable app starter and ten working
// demonstrations for customers. StudioCore is plain Foundation (records, offline store,
// reminders, reports, the assistant's model call), tested on Linux with `swift test`; Studio
// is the SwiftUI app built on it.

import PackageDescription

let package = Package(
    name: "Studio",
    platforms: [.iOS(.v17), .macOS(.v14)],
    products: [
        .library(name: "Studio", targets: ["Studio"]),
        .library(name: "StudioCore", targets: ["StudioCore"]),
    ],
    targets: [
        .target(name: "StudioCore"),
        .target(name: "Studio", dependencies: ["StudioCore"]),
        .testTarget(name: "StudioCoreTests", dependencies: ["StudioCore"]),
    ],
    swiftLanguageModes: [.v5]
)
