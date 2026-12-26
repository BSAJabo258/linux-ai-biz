// Jarvis for iPhone: Talk (Jarvis himself, on the phone), Workstation (the laptop's AI
// workstation, drawn natively), Business (the department desk, texts written by the phone's brains), My laptop (the laptop's Jarvis
// page when it is reachable) and Settings (keys in the Keychain). docs/IPHONE-APP.md.
#if canImport(UIKit)
import SwiftUI

@main struct JarvisApp: App {
    @StateObject private var store = Store()

    var body: some Scene {
        WindowGroup {
            TabView(selection: $store.tab) {
                TalkView().tabItem { Label("Talk", systemImage: "waveform") }.tag(0)
                WorkstationView().tabItem { Label("Workstation", systemImage: "person.3.sequence") }.tag(1)
                BusinessView().tabItem { Label("Business", systemImage: "briefcase") }.tag(4)
                LaptopView().tabItem { Label("My laptop", systemImage: "laptopcomputer") }.tag(2)
                SettingsView().tabItem { Label("Settings", systemImage: "gearshape") }.tag(3)
            }
            .environmentObject(store)
            .preferredColorScheme(.dark)
            .tint(.cyan)
        }
    }
}
#endif
