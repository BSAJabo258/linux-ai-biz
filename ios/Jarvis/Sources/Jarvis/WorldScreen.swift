// The laptop's virtual AI world (/world) over the whole screen: no navigation bar, no tab
// bar, no status bar, the web view edge to edge. The page pads itself with the safe-area
// insets (viewport-fit=cover, docs/IPHONE.md), so the web view must not add its own.
// Two small buttons float in the top corner: close (back to the app) and reload.
#if canImport(UIKit)
import SwiftUI

struct WorldScreen: View {
    let url: URL
    @Environment(\.dismiss) private var dismiss
    @State private var reload = 0

    var body: some View {
        ZStack(alignment: .topLeading) {
            Color.black.ignoresSafeArea()
            LaptopPage(url: url, edgeToEdge: true).id(reload).ignoresSafeArea()
            HStack(spacing: 8) {
                corner("xmark", "Close") { dismiss() }
                corner("arrow.clockwise", "Reload") { reload += 1 }
            }
            .padding(.leading, 12)
            .padding(.top, 4)
            .ignoresSafeArea(edges: .top)
        }
        .statusBarHidden(true)
        .persistentSystemOverlays(.hidden)
    }

    private func corner(_ symbol: String, _ label: String,
                        action: @escaping () -> Void) -> some View {
        Button(action: action) {
            Image(systemName: symbol).font(.system(size: 13, weight: .bold))
                .frame(width: 30, height: 30)
                .background(.black.opacity(0.45), in: Circle())
                .foregroundStyle(.white.opacity(0.85))
        }
        .accessibilityLabel(label)
    }
}
#endif
