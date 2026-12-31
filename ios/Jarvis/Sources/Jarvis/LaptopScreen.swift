// The laptop over the whole screen, laid out like BAU Watch on the tablet (docs/TABLET.md):
// the laptop's own pages edge to edge, a bar along the bottom with World, Workstation, Tasks
// and Jarvis, the status line (live, or not connected and why, trying again every 15 s),
// Full screen (the bar goes, "Exit full screen" stays in the corner) and close.
#if canImport(UIKit)
import JarvisCore
import SwiftUI

struct LaptopScreen: View {
    /// The tablet's views: the world as a game, and everything technical in Tech.
    static let views: [(label: String, icon: String, path: String)] = [
        ("World", "globe", "/world"), ("Workstation", "person.3.sequence", "/workstation"),
        ("Tasks", "checklist", "/watch"), ("Tech", "wrench.and.screwdriver", "/tech"),
        ("Jarvis", "waveform", "/"),
    ]

    var start: String? = nil
    @EnvironmentObject var store: Store
    @Environment(\.dismiss) private var dismiss
    @AppStorage("laptopView") private var view = "/world"   // remembered, as on the tablet
    @AppStorage("laptopFull") private var full = true
    @State private var reload = 0
    @State private var live = false
    @State private var status = "connecting…"
    private let tick = Timer.publish(every: 15, on: .main, in: .common).autoconnect()

    private static let bg = Color(red: 8 / 255, green: 11 / 255, blue: 18 / 255)
    private static let cyan = Color(red: 63 / 255, green: 214 / 255, blue: 1)
    private static let dim = Color(red: 135 / 255, green: 151 / 255, blue: 174 / 255)

    var body: some View {
        ZStack {
            Self.bg.ignoresSafeArea()
            if let url = Laptop.page(address: store.laptopAddress, key: store.laptopKey,
                                     path: view) {
                // /world and / pad themselves for the notch; the other pages do not
                LaptopPage(url: url, edgeToEdge: view == "/world" || view == "/",
                           onStatus: { ok, said in live = ok; status = said })
                    .id("\(view)#\(reload)")
                    .ignoresSafeArea(edges: ignored)
            } else {
                Text("Put the laptop's https address and Jarvis's key in Settings.")
                    .foregroundStyle(Self.dim).padding()
            }
        }
        .safeAreaInset(edge: .bottom, spacing: 0) { if !full { bar } }
        .overlay(alignment: .topTrailing) { if full { exitFull } }
        .statusBarHidden(full)
        .persistentSystemOverlays(full ? .hidden : .automatic)
        .onAppear { if let s = start { view = s } }
        .onReceive(tick) { _ in if !live { reload += 1 } }   // the tablet's 15 s retry
    }

    /// Full screen: the page takes every edge. With the bar: /world and / still go under the
    /// notch (they pad for it themselves), the other pages stay inside the safe area.
    private var ignored: Edge.Set {
        full ? .all : (view == "/world" || view == "/" ? .top : [])
    }

    private var bar: some View {
        VStack(spacing: 4) {
            HStack(spacing: 6) {
                Circle().fill(live ? .green : .orange).frame(width: 7, height: 7)
                Text(status).font(.caption2).foregroundStyle(Self.dim).lineLimit(1)
                Spacer(minLength: 0)
            }
            HStack(spacing: 0) {
                ForEach(Self.views, id: \.path) { v in
                    item(v.label, v.icon, selected: view == v.path) {
                        if view == v.path { reload += 1 } else { view = v.path }
                        live = false
                        status = "connecting…"
                    }
                }
                item("Full screen", "arrow.up.left.and.arrow.down.right", selected: false) {
                    full = true
                }
                item("Close", "xmark", selected: false) { dismiss() }
            }
        }
        .padding(.horizontal, 8).padding(.top, 6).padding(.bottom, 2)
        .background(Self.bg.opacity(0.92))
    }

    private func item(_ label: String, _ icon: String, selected: Bool,
                      action: @escaping () -> Void) -> some View {
        Button(action: action) {
            VStack(spacing: 2) {
                Image(systemName: icon).font(.system(size: 17))
                Text(label).font(.system(size: 10)).lineLimit(1).minimumScaleFactor(0.7)
            }
            .frame(maxWidth: .infinity).padding(.vertical, 4)
            .foregroundStyle(selected ? Self.cyan : .white.opacity(0.8))
        }
        .accessibilityLabel(label)
    }

    private var exitFull: some View {
        Button { full = false } label: {
            Text("Exit full screen").font(.caption.bold())
                .padding(.horizontal, 10).padding(.vertical, 6)
                .background(.black.opacity(0.5), in: Capsule())
                .foregroundStyle(.white.opacity(0.75))
        }
        .padding(.trailing, 10).padding(.top, 4)
        .ignoresSafeArea(edges: .top)
    }
}
#endif
