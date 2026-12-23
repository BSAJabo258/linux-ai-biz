// Career for iPhone: Today, Opportunities, Learn, Notebook and Settings, built for the owner's
// opportunity-to-employment plan. docs/CAREER-APP.md.
#if canImport(UIKit)
import SwiftUI

@main struct CareerApp: App {
    @StateObject private var store = Store()
    @Environment(\.scenePhase) private var phase

    var body: some Scene {
        WindowGroup {
            TabView(selection: $store.tab) {
                TodayView().tabItem { Label("Today", systemImage: "sun.max") }.tag(0)
                OpportunitiesView().tabItem { Label("Opportunities", systemImage: "briefcase") }.tag(1)
                LearnView().tabItem { Label("Learn", systemImage: "graduationcap") }.tag(2)
                NotebookView().tabItem { Label("Notebook", systemImage: "book.closed") }.tag(3)
                SettingsView().tabItem { Label("Settings", systemImage: "gearshape") }.tag(4)
            }
            .environmentObject(store)
            .preferredColorScheme(.dark)
            .tint(.orange)
            .task { await store.askPermission(); await store.sync() }
            .onChange(of: phase) { _, p in if p == .active { Task { await store.sync() } } }
        }
    }
}
#endif
