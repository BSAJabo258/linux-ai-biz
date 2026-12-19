// Jarvis for iPhone: Talk (Jarvis himself, on the phone), Workstation (the laptop's AI
// workstation, drawn natively), My laptop (the laptop's Jarvis
// page when it is reachable) and Settings (keys in the Keychain). docs/IPHONE-APP.md.
#if canImport(UIKit)
import SwiftUI

@main struct JarvisApp: App {
    @StateObject private var store = Store()

    var body: some Scene {
        WindowGroup {
            TabView {
                TalkView().tabItem { Label("Talk", systemImage: "waveform") }
                WorkstationView().tabItem { Label("Workstation", systemImage: "person.3.sequence") }
                LaptopView().tabItem { Label("My laptop", systemImage: "laptopcomputer") }
                SettingsView().tabItem { Label("Settings", systemImage: "gearshape") }
            }
            .environmentObject(store)
            .preferredColorScheme(.dark)
            .tint(.cyan)
        }
    }
}
#endif
