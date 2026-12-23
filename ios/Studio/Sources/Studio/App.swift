// BAUBSA Studio: the portfolio app. The home screen lists ten working demonstrations, each
// with the problem it solves; every one keeps its records on the phone. docs/APP-STUDIO.md.
#if canImport(UIKit)
import StudioCore
import SwiftUI
import UserNotifications

@main struct StudioApp: App {
    var body: some Scene {
        WindowGroup {
            HomeView()
                .preferredColorScheme(.dark)
                .tint(.mint)
                .task { _ = try? await UNUserNotificationCenter.current().requestAuthorization(options: [.alert, .sound]) }
        }
    }
}

struct HomeView: View {
    var body: some View {
        NavigationStack {
            List {
                Section {
                    Text("Tell BAUBSA what you need your iPhone to do. We'll help turn your idea into an application.")
                        .font(.headline)
                    Text("Working demonstrations. They show what the building blocks do; a customer's app is designed for their own work.")
                        .font(.caption).foregroundStyle(.secondary)
                }
                ForEach(Demos.all) { d in
                    NavigationLink {
                        if d.isAssistant { AssistantView(spec: d) } else { DemoView(spec: d) }
                    } label: {
                        HStack(alignment: .top, spacing: 12) {
                            Image(systemName: d.symbol).font(.title2).frame(width: 34)
                            VStack(alignment: .leading, spacing: 3) {
                                Text(d.name).font(.headline)
                                Text(d.problem).font(.caption).foregroundStyle(.secondary).lineLimit(3)
                            }
                        }
                    }
                }
            }
            .navigationTitle("BAUBSA Studio")
        }
    }
}
#endif
