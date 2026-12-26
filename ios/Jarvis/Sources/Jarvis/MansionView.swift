// The mansion floor, the app's front door (the owner's ask 2026-12-26; JarvisCore/Mansion.swift):
// a night-time mansion cut open from above, every room lit in its own colour, the AI assistants
// as their own characters where their real jobs put them, the money kept at the top, the cards
// waiting for him in the Inbox, and Jarvis one tap away. Pinch to zoom, drag to look around.
// What moves is only what a record says: she walks only when her room changes, works only while
// her job runs. The Team, Talk, Workstation, My laptop and Settings open over it.
#if canImport(UIKit)
import JarvisCore
import SwiftUI
import UIKit

private let night = Color(red: 5 / 255, green: 6 / 255, blue: 14 / 255)
private let violet = Color(red: 169 / 255, green: 139 / 255, blue: 1)
private let gold = Color(red: 1, green: 207 / 255, blue: 77 / 255)
private let amber = Color(red: 1, green: 179 / 255, blue: 64 / 255)
private let glass = Color(red: 14 / 255, green: 18 / 255, blue: 32 / 255).opacity(0.82)
private let dim = Color(red: 150 / 255, green: 165 / 255, blue: 190 / 255)

private func roomColor(_ p: Mansion.Plot) -> Color {
    Color(red: Double(p.rgb.0) / 255, green: Double(p.rgb.1) / 255, blue: Double(p.rgb.2) / 255)
}

struct MansionView: View {
    @EnvironmentObject var store: Store
    @State private var snap: MansionSnapshot?
    @State private var problem: String?
    @State private var zoom: CGFloat = 1
    @State private var pinch: CGFloat = 1
    @State private var pan: CGSize = .zero
    @State private var drag: CGSize = .zero
    @State private var picked: MansionAgent?
    @State private var inbox = false
    @State private var team = false
    private let client = MansionClient()

    var body: some View {
        GeometryReader { geo in
            ZStack {
                night.ignoresSafeArea()
                Stars().ignoresSafeArea()
                floor(geo.size)
                    .scaleEffect(zoom * pinch)
                    .offset(x: pan.width + drag.width, y: pan.height + drag.height)
                    .gesture(moves)
                    .onTapGesture(count: 2) { withAnimation(.spring) { zoom = 1; pan = .zero } }
                VStack(spacing: 0) {
                    topBar
                    Spacer()
                    bottomBar
                }
                .padding(.horizontal, 10)
            }
        }
        .statusBarHidden()
        .persistentSystemOverlays(.hidden)
        .preferredColorScheme(.dark)
        .task { await keepReading() }
        .sheet(item: $picked) { a in herSheet(a).presentationDetents([.medium, .large]) }
        .sheet(isPresented: $inbox) { inboxSheet.presentationDetents([.medium, .large]) }
        .fullScreenCover(isPresented: $team) {
            TeamView().environmentObject(store)
                .safeAreaInset(edge: .top) {
                    Button { team = false } label: { Label("Back to the mansion", systemImage: "house.fill") }
                        .buttonStyle(.borderedProminent).tint(violet)
                }
        }
        // While the team is open it presents these itself (TeamView's own cover).
        .fullScreenCover(isPresented: Binding(get: { store.tab >= 0 && !team }, set: { if !$0 { store.tab = -1 } })) {
            Group {
                switch store.tab {
                case 0: TalkView()
                case 1: WorkstationView()
                case 2: LaptopView()
                default: SettingsView()
                }
            }
            .safeAreaInset(edge: .bottom) {
                Button { store.tab = -1 } label: { Label("Back to the mansion", systemImage: "house.fill") }
                    .buttonStyle(.borderedProminent).tint(violet).padding(.bottom, 4)
            }
            .environmentObject(store)
        }
    }

    // MARK: the mansion

    private var moves: some Gesture {
        SimultaneousGesture(
            MagnificationGesture()
                .onChanged { pinch = $0 }
                .onEnded { zoom = min(max(zoom * $0, 0.8), 3.5); pinch = 1 },
            DragGesture()
                .onChanged { drag = $0.translation }
                .onEnded { pan.width += $0.translation.width; pan.height += $0.translation.height; drag = .zero })
    }

    private func floor(_ size: CGSize) -> some View {
        let tile = min(size.width / 7.2, size.height / 5.2)
        let origin = CGPoint(x: size.width / 2 + tile * 0.5, y: size.height * 0.2)
        let agents = snap?.agents ?? []
        let spots = Mansion.spots(agents)
        return ZStack(alignment: .topLeading) {
            Canvas { ctx, _ in
                drawMansion(ctx, tile: tile, origin: origin, agents: agents)
            }
            ForEach(Mansion.plots, id: \.id) { p in
                let c = point(Double(p.col) + Double(p.w) / 2, Double(p.row) + 0.15, tile, origin)
                Text(p.label.uppercased())
                    .font(.system(size: max(tile * 0.11, 7), weight: .heavy, design: .rounded))
                    .tracking(1).foregroundStyle(roomColor(p)).shadow(color: roomColor(p), radius: 4)
                    .position(c).allowsHitTesting(false)
            }
            ForEach(agents.sorted { depth(spots[$0.name]) < depth(spots[$1.name]) }) { a in
                let s = spots[a.name] ?? (x: 6, y: 2)
                Walker(agent: a, height: tile * 0.95)
                    .position(point(s.x, s.y, tile, origin).applying(.init(translationX: 0, y: -tile * 0.38)))
                    .animation(.easeInOut(duration: 2.2), value: a.room)
                    .onTapGesture { picked = a }
            }
        }
        .frame(width: size.width, height: size.height)
    }

    private func depth(_ s: (x: Double, y: Double)?) -> Double { (s?.x ?? 0) + (s?.y ?? 0) }

    private func point(_ x: Double, _ y: Double, _ tile: CGFloat, _ o: CGPoint) -> CGPoint {
        let p = Mansion.iso(x: x, y: y, tile: Double(tile))
        return CGPoint(x: o.x + p.x, y: o.y + p.y)
    }

    private func drawMansion(_ ctx: GraphicsContext, tile: CGFloat, origin o: CGPoint, agents: [MansionAgent]) {
        let W = Double(Mansion.width), D = Double(Mansion.depth)
        // The slab under the house, its front edges lit violet (reference 1).
        let slab = diamond(-0.4, -0.4, W + 0.8, D + 0.8, tile, o)
        ctx.fill(slab, with: .color(Color(red: 12 / 255, green: 12 / 255, blue: 26 / 255)))
        var front = Path()
        front.move(to: point(-0.4, D + 0.4, tile, o))
        front.addLine(to: point(W + 0.4, D + 0.4, tile, o))
        front.addLine(to: point(W + 0.4, -0.4, tile, o))
        ctx.stroke(front, with: .color(violet), lineWidth: 3)
        ctx.drawLayer { g in
            g.addFilter(.blur(radius: 8))
            g.stroke(front, with: .color(violet.opacity(0.9)), lineWidth: 6)
        }
        let busy = Set(agents.filter { $0.animation == "work" }.map { Mansion.plot($0.room).id })
        for p in Mansion.plots {
            let c = roomColor(p)
            let f = diamond(Double(p.col) + 0.06, Double(p.row) + 0.06, Double(p.w) - 0.12, Double(p.h) - 0.12, tile, o)
            ctx.fill(f, with: .color(c.opacity(p.id == "pool" ? 0.35 : 0.13)))
            // The room's own light pool, always on; brighter while someone really works here.
            let mid = point(Double(p.col) + Double(p.w) / 2, Double(p.row) + Double(p.h) / 2, tile, o)
            let r = tile * CGFloat(min(p.w, p.h)) * 0.55
            ctx.fill(Path(ellipseIn: CGRect(x: mid.x - r, y: mid.y - r / 2, width: r * 2, height: r)),
                     with: .radialGradient(Gradient(colors: [c.opacity(busy.contains(p.id) ? 0.55 : 0.25), .clear]),
                                           center: mid, startRadius: 0, endRadius: r))
            backWalls(ctx, p, c, tile, o)
            furnish(ctx, p, c, tile, o)
        }
    }

    private func diamond(_ x: Double, _ y: Double, _ w: Double, _ h: Double, _ tile: CGFloat, _ o: CGPoint) -> Path {
        var path = Path()
        path.move(to: point(x, y, tile, o))
        path.addLine(to: point(x + w, y, tile, o))
        path.addLine(to: point(x + w, y + h, tile, o))
        path.addLine(to: point(x, y + h, tile, o))
        path.closeSubpath()
        return path
    }

    /// Glass back walls only (the cut-away), with posts and a lit rim in the room's colour.
    private func backWalls(_ ctx: GraphicsContext, _ p: Mansion.Plot, _ c: Color, _ tile: CGFloat, _ o: CGPoint) {
        let h = tile * 0.55
        let a = point(Double(p.col), Double(p.row + p.h), tile, o)
        let b = point(Double(p.col), Double(p.row), tile, o)
        let e = point(Double(p.col + p.w), Double(p.row), tile, o)
        var wall = Path()
        wall.move(to: a); wall.addLine(to: b); wall.addLine(to: e)
        wall.addLine(to: CGPoint(x: e.x, y: e.y - h)); wall.addLine(to: CGPoint(x: b.x, y: b.y - h))
        wall.addLine(to: CGPoint(x: a.x, y: a.y - h)); wall.closeSubpath()
        ctx.fill(wall, with: .linearGradient(Gradient(colors: [c.opacity(0.18), c.opacity(0.04)]),
                                             startPoint: CGPoint(x: b.x, y: b.y - h), endPoint: b))
        var rim = Path()
        rim.move(to: CGPoint(x: a.x, y: a.y - h)); rim.addLine(to: CGPoint(x: b.x, y: b.y - h))
        rim.addLine(to: CGPoint(x: e.x, y: e.y - h))
        ctx.stroke(rim, with: .color(c.opacity(0.9)), lineWidth: 1.5)
        for q in [a, b, e] {
            var post = Path(); post.move(to: q); post.addLine(to: CGPoint(x: q.x, y: q.y - h))
            ctx.stroke(post, with: .color(c.opacity(0.6)), lineWidth: 1)
        }
    }

    /// A few pieces of furniture per room, drawn flat in its colour: desks for work rooms, a
    /// pool of water on the deck, the core in the Grand Hall. Decoration only, never a signal.
    private func furnish(_ ctx: GraphicsContext, _ p: Mansion.Plot, _ c: Color, _ tile: CGFloat, _ o: CGPoint) {
        if p.id == "pool" {
            let water = diamond(Double(p.col) + 0.8, Double(p.row) + 0.4, Double(p.w) - 1.6, Double(p.h) - 0.8, tile, o)
            ctx.fill(water, with: .linearGradient(Gradient(colors: [Color.cyan.opacity(0.7), Color.blue.opacity(0.5)]),
                                                  startPoint: point(Double(p.col), Double(p.row), tile, o),
                                                  endPoint: point(Double(p.col + p.w), Double(p.row + p.h), tile, o)))
            ctx.stroke(water, with: .color(.white.opacity(0.5)), lineWidth: 1)
            return
        }
        if p.id == "hq" {
            let m = point(Double(p.col) + 2, Double(p.row) + 1.3, tile, o)
            let r = tile * 0.22
            ctx.fill(Path(ellipseIn: CGRect(x: m.x - r, y: m.y - r * 2.6, width: r * 2, height: r * 2.6)),
                     with: .linearGradient(Gradient(colors: [violet, violet.opacity(0.1)]),
                                           startPoint: CGPoint(x: m.x, y: m.y - r * 2.6), endPoint: m))
            return
        }
        let desks = min(p.w - 1, 2)
        for i in 0..<desks {
            let x = Double(p.col) + Double(p.w) * Double(i + 1) / Double(desks + 1)
            let d = diamond(x - 0.35, Double(p.row) + 0.35, 0.7, 0.35, tile, o)
            ctx.fill(d, with: .color(Color(white: 0.16)))
            ctx.stroke(d, with: .color(c.opacity(0.7)), lineWidth: 1)
        }
    }

    // MARK: the bars

    private var topBar: some View {
        let inc = snap?.income ?? MansionIncome()
        return VStack(spacing: 6) {
            HStack(spacing: 8) {
                money("TODAY", inc.today_usd)
                money("7 DAYS", inc.week_usd)
                money("ALL TIME", inc.all_usd)
                Menu {
                    Button { team = true } label: { Label("The team", systemImage: "person.3.fill") }
                    Button { store.tab = 1 } label: { Label("Workstation", systemImage: "person.3.sequence") }
                    Button { store.tab = 2 } label: { Label("My laptop", systemImage: "laptopcomputer") }
                    Button { store.tab = 3 } label: { Label("Settings", systemImage: "gearshape") }
                    Button { Task { await read() } } label: { Label("Refresh", systemImage: "arrow.clockwise") }
                } label: {
                    Image(systemName: "line.3.horizontal.circle.fill").font(.title).foregroundStyle(violet)
                }
            }
            if let h = snap?.hold {
                banner("HOLD: \(h)", .red)
            } else if let p = problem {
                banner(p, .orange)
            } else if let m = snap?.money, let r = m.ready, let of = m.of {
                banner(r == of ? "Money machine: all \(of) links ready"
                       : "Money machine \(r)/\(of) · next: \(m.next ?? "")", r == of ? .green : amber)
            }
        }
        .padding(.top, 6)
    }

    private func money(_ label: String, _ v: Double) -> some View {
        VStack(spacing: 1) {
            Text(label).font(.system(size: 9, weight: .bold)).foregroundStyle(dim)
            Text(Mansion.dollars(v)).font(.system(.headline, design: .rounded).monospacedDigit())
                .foregroundStyle(gold).shadow(color: gold.opacity(0.6), radius: 4)
        }
        .frame(maxWidth: .infinity).padding(.vertical, 6)
        .background(glass, in: RoundedRectangle(cornerRadius: 12))
        .overlay(RoundedRectangle(cornerRadius: 12).stroke(gold.opacity(0.35)))
    }

    private func banner(_ text: String, _ c: Color) -> some View {
        Text(text).font(.caption.bold()).lineLimit(2).foregroundStyle(c)
            .padding(.horizontal, 10).padding(.vertical, 5)
            .background(glass, in: Capsule()).overlay(Capsule().stroke(c.opacity(0.5)))
    }

    private var bottomBar: some View {
        let waiting = snap?.pending.count ?? 0
        return HStack(spacing: 10) {
            Button { inbox = true } label: {
                Label(waiting == 0 ? "Inbox" : "Inbox \(waiting)", systemImage: waiting == 0 ? "tray" : "tray.full.fill")
                    .frame(maxWidth: .infinity)
            }
            .buttonStyle(.borderedProminent).tint(waiting == 0 ? .gray : amber)
            Button { store.tab = 0 } label: {
                Label("Talk to Jarvis", systemImage: "waveform").frame(maxWidth: .infinity)
            }
            .buttonStyle(.borderedProminent).tint(violet)
        }
        .controlSize(.large)
        .padding(.bottom, 8)
    }

    // MARK: sheets

    private func herSheet(_ a: MansionAgent) -> some View {
        VStack(alignment: .leading, spacing: 12) {
            HStack(alignment: .top, spacing: 14) {
                Walker(agent: a, height: 150).frame(width: 110)
                VStack(alignment: .leading, spacing: 6) {
                    Text(a.name.capitalized).font(.title.bold())
                    Text("\(Mansion.plot(a.room).label) · \(a.state)").foregroundStyle(roomColor(Mansion.plot(a.room)))
                    if let h = a.health {
                        ProgressView(value: Double(h), total: 100) { Text("Health \(h)").font(.caption) }
                            .tint(h > 60 ? .green : (h > 30 ? .orange : .red))
                    }
                    if let q = a.quiet_minutes { Text("No word from her job for \(q) min").font(.caption).foregroundStyle(.orange) }
                }
            }
            Text(a.task ?? "Nothing on her desk right now.").foregroundStyle(a.task == nil ? dim : .primary)
            Button { picked = nil; team = true } label: {
                Label("Put her to work with the phone's AI", systemImage: "sparkles").frame(maxWidth: .infinity)
            }
            .buttonStyle(.borderedProminent).tint(violet)
            Spacer()
        }
        .padding()
        .preferredColorScheme(.dark)
    }

    private var inboxSheet: some View {
        NavigationStack {
            List {
                let cards = snap?.pending ?? []
                if cards.isEmpty {
                    Text("Nothing waits for you.").foregroundStyle(dim)
                }
                ForEach(cards) { c in
                    VStack(alignment: .leading, spacing: 8) {
                        Text(c.tool.replacingOccurrences(of: "_", with: " ").capitalized).font(.caption.bold()).foregroundStyle(amber)
                        Text(c.summary)
                        if c.needsLaptop {
                            Button("This one has boxes to fill: open My laptop") { inbox = false; store.tab = 2 }
                        } else {
                            HStack {
                                Button("Accept") { Task { await answer(c, true) } }.buttonStyle(.borderedProminent).tint(.green)
                                Button("Not now") { Task { await answer(c, false) } }.buttonStyle(.bordered)
                            }
                        }
                    }
                    .padding(.vertical, 4)
                }
            }
            .navigationTitle("Waiting for you")
        }
        .preferredColorScheme(.dark)
    }

    // MARK: the laptop

    private func keepReading() async {
        while !Task.isCancelled {
            await read()
            try? await Task.sleep(nanoseconds: 8_000_000_000)
        }
    }

    private func read() async {
        do {
            let s = try await client.fetch(address: store.laptopAddress, key: store.laptopKey)
            withAnimation(.easeInOut(duration: 2.2)) { snap = s }
            problem = nil
        } catch {
            problem = (error as? WorkstationError)?.description ?? "The laptop could not be reached."
        }
    }

    private func answer(_ c: MansionCard, _ yes: Bool) async {
        do {
            try await client.answer(address: store.laptopAddress, key: store.laptopKey, card: c.id, approve: yes)
            await read()
        } catch {
            problem = (error as? WorkstationError)?.description ?? "The answer did not reach the laptop."
        }
    }
}

/// One assistant: her own character from the world's sprite sheet. She walks (walk_front) for
/// the two seconds after her room changes, else plays the animation her real state names.
struct Walker: View {
    let agent: MansionAgent
    let height: CGFloat
    @State private var walkingUntil = Date.distantPast

    var body: some View {
        TimelineView(.periodic(from: .now, by: 0.18)) { t in
            let walking = t.date < walkingUntil
            let anim = walking ? "walk_front" : agent.animation
            let f = Sprites.shared.frames(agent.look, anim)
            let step = anim == "idle" ? 0.5 : 0.18
            ZStack(alignment: .bottom) {
                Ellipse().fill(.black.opacity(0.45)).frame(width: height * 0.45, height: height * 0.12)
                if f.isEmpty {
                    Image(systemName: "person.fill").resizable().scaledToFit().frame(height: height * 0.8)
                } else {
                    Image(uiImage: f[Int(t.date.timeIntervalSinceReferenceDate / step) % f.count])
                        .resizable().interpolation(.high).scaledToFit()
                }
            }
            .frame(height: height)
        }
        .onChange(of: agent.room) { _, _ in walkingUntil = Date().addingTimeInterval(2.2) }
        .accessibilityLabel("\(agent.name), \(agent.state)")
    }
}

/// A few fixed stars over the night (the building's own sky, never a signal).
struct Stars: View {
    var body: some View {
        Canvas { ctx, size in
            for i in 0..<70 {
                let x = Double((i * 7919) % 1000) / 1000 * size.width
                let y = Double((i * 104_729) % 1000) / 1000 * size.height * 0.45
                let r = i % 5 == 0 ? 1.6 : 0.9
                ctx.fill(Path(ellipseIn: CGRect(x: x, y: y, width: r, height: r)), with: .color(.white.opacity(0.55)))
            }
        }
        .allowsHitTesting(false)
    }
}
#endif
