// swift-tools-version: 6.0
// Career for iPhone (docs/CAREER-APP.md): the owner's opportunities, deadlines, lessons and
// notebook, with reminders on the phone. Built with xtool like ios/Jarvis. CareerCore is plain
// Foundation, so its tests run on Linux too: `swift test`.

import PackageDescription

let package = Package(
    name: "Career",
    platforms: [.iOS(.v17), .macOS(.v14)],
    products: [
        .library(name: "Career", targets: ["Career"]),
        .library(name: "CareerCore", targets: ["CareerCore"]),
    ],
    targets: [
        .target(name: "CareerCore"),
        .target(name: "Career", dependencies: ["CareerCore"]),
        .testTarget(name: "CareerCoreTests", dependencies: ["CareerCore"]),
    ],
    swiftLanguageModes: [.v5]
)
