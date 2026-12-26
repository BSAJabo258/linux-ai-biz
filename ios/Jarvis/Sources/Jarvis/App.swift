// Jarvis for iPhone: BAU Team full screen (Jarvis and the workers doing the business work with the
// phone's brains), with Talk (Jarvis himself, on the phone), Workstation (the laptop's AI
// workstation, drawn natively), My laptop (the laptop's Jarvis
// page when it is reachable) and Settings (keys in the Keychain). docs/IPHONE-APP.md.
#if canImport(UIKit)
import SwiftUI

@main struct JarvisApp: App {
    @StateObject private var store = Store()

    var body: some Scene {
        WindowGroup {
            // the team is the app, full screen; Talk, Workstation, My laptop and Settings open from
            // its menu (TeamView.swift)
            TeamView()
                .environmentObject(store)
                .tint(.cyan)
        }
    }
}
#endif
