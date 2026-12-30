// The intelligence core on the Talk screen (Core.swift says where each state comes from).
// Drawn natively with SwiftUI Canvas: layered rotating rings with fine ticks, a nucleus with
// counter-rotating hexagons, particles, the departments on an orbit (a working one lights up
// and wires into the core), sparks along real events, rings that follow the microphone's real
// level, amber pulses while decisions wait, a red sweep after a failure. Reduce Motion slows
// it almost still.
#if canImport(UIKit)
import JarvisCore
import SwiftUI
import UIKit

typealias RGB = (Double, Double, Double)

private func shade(_ c: RGB, _ a: Double) -> Color {
    Color(red: c.0 / 255, green: c.1 / 255, blue: c.2 / 255).opacity(max(0, min(1, a)))
}

private let cyan: RGB = (34, 228, 255), ice: RGB = (185, 243, 255), violet: RGB = (143, 107, 255)
private let amber: RGB = (255, 181, 71), red: RGB = (255, 77, 94), white: RGB = (225, 255, 255)

private func palette(_ m: CoreMood) -> (core: RGB, ring: RGB, speed: Double) {
    switch m {
    case .idle: return (cyan, (120, 200, 255), 0.25)
    case .listening: return (ice, ice, 0.5)
    case .speaking: return ((150, 240, 255), cyan, 0.45)
    case .thinking: return (violet, cyan, 1.6)
    case .executing: return (cyan, cyan, 1.1)
    case .coordinating: return ((170, 130, 255), cyan, 1.35)
    case .approval: return (amber, amber, 0.35)
    case .delivered: return ((200, 255, 255), cyan, 0.6)
    case .error: return (red, red, 0.3)
    }
}

/// The core's moving parts. A class, so the Canvas can advance it frame by frame.
final class CoreScene {
    private var core: RGB = cyan, ring: RGB = (120, 200, 255), speed = 0.25
    private var rot = 0.0
    private var last: Date?
    private var parts: [(a: Double, r: Double, y: Double, sp: Double)]
    private var rings: [(r: Double, a: Double, col: RGB)] = []
    private var pulses: [(i: Int, t: Double, col: RGB, hit: Bool)] = []
    private var lastAmber = Date.distantPast

    init(particles: Int = 80) {
        parts = (0..<particles).map { _ in
            (Double.random(in: 0..<6.283), Double.random(in: 1.1..<2.4),
             Double.random(in: -0.45..<0.45), Double.random(in: 0.2..<0.8))
        }
    }

    /// A spark from a department to the nucleus: one per real start, finish or failure.
    /// node nil = the owner's command travelling in from the console.
    func spark(_ node: String?, _ kind: String) {
        let i = node.flatMap { n in Departments.ring.firstIndex { $0.node == n } } ?? -1
        if node != nil && i < 0 { return }
        let col: RGB = kind == "error" ? red : kind == "done" ? white : node == nil ? violet : cyan
        pulses.append((i, 0, col, false))
    }

    func draw(_ g: inout GraphicsContext, size: CGSize, now: Date, signals: CoreSignals,
              inLevel: Double, voiceLevel: Double, reduce: Bool) {
        let dt = min(0.05, last.map { now.timeIntervalSince($0) } ?? 0.016)
        last = now
        let m = signals.mood(at: now), p = palette(m), k = 1 - pow(0.02, dt)
        core = (core.0 + (p.core.0 - core.0) * k, core.1 + (p.core.1 - core.1) * k,
                core.2 + (p.core.2 - core.2) * k)
        ring = (ring.0 + (p.ring.0 - ring.0) * k, ring.1 + (p.ring.1 - ring.1) * k,
                ring.2 + (p.ring.2 - ring.2) * k)
        speed += (p.speed - speed) * k
        let motion = reduce ? 0.2 : 1.0
        rot += dt * speed * motion
        let t = now.timeIntervalSinceReferenceDate
        let cx = size.width / 2, cy = size.height / 2
        let R = min(size.width * 0.2, size.height * 0.26)
        let orbit = 1.85, tiltO = 1.18

        func project(_ x: Double, _ y: Double, _ z: Double, _ tilt: Double) -> (CGPoint, Double, Double) {
            let y2 = y * cos(tilt) - z * sin(tilt), z2 = y * sin(tilt) + z * cos(tilt)
            let pp = 3.2 / (3.2 + z2)
            return (CGPoint(x: cx + x * R * pp, y: cy + y2 * R * pp), z2, pp)
        }
        func dept(_ i: Int) -> (CGPoint, Double, Double) {
            let a = Double(i) / Double(Departments.ring.count) * 6.283 + t * 0.03 * motion
            return project(cos(a) * orbit, 0, sin(a) * orbit, tiltO)
        }
        func circle(_ c: CGPoint, _ r: Double) -> Path {
            Path(ellipseIn: CGRect(x: c.x - r, y: c.y - r, width: 2 * r, height: 2 * r))
        }
        let center = CGPoint(x: cx, y: cy)
        g.blendMode = .plusLighter

        // volumetric halo
        let level = max(inLevel, voiceLevel)
        g.fill(circle(center, R * 3), with: .radialGradient(
            Gradient(colors: [shade(core, 0.22 + level * 0.25), shade(core, 0.05), .clear]),
            center: center, startRadius: 0, endRadius: R * 3))

        // the departments' orbit; a working one lights up and wires into the core
        var orbitPath = Path()
        for s in 0...64 {
            let a = Double(s) / 64 * 6.283
            let q = project(cos(a) * orbit, 0, sin(a) * orbit, tiltO).0
            s == 0 ? orbitPath.move(to: q) : orbitPath.addLine(to: q)
        }
        g.stroke(orbitPath, with: .color(shade((120, 200, 255), 0.12)), lineWidth: 1)
        let busy = signals.busy
        for (i, d) in Departments.ring.enumerated() {
            let (q, z, pp) = dept(i), on = busy[d.node] != nil
            if on {
                var wire = Path(); wire.move(to: q); wire.addLine(to: center)
                g.stroke(wire, with: .linearGradient(Gradient(colors: [shade(cyan, 0.75), shade(core, 0.05)]),
                                                     startPoint: q, endPoint: center), lineWidth: 1.4)
                let pul = (sin(t * 6) + 1) / 2
                g.fill(circle(q, 10 * pp + pul * 5), with: .color(shade(cyan, 0.22 + pul * 0.25)))
                g.draw(Text(d.name.uppercased()).font(.system(size: 9, weight: .semibold))
                        .foregroundColor(shade(white, 0.95)),
                       at: CGPoint(x: q.x, y: q.y - 9 * pp), anchor: .bottom)
            }
            g.fill(circle(q, (on ? 4.2 : 2.4) * pp),
                   with: .color(on ? shade(white, 1) : shade((150, 200, 230), (z < 0 ? 0.8 : 0.4))))
        }

        // sparks along real events
        pulses = pulses.compactMap { var x = $0; x.t += dt * (reduce ? 0.9 : 1.4); return x.t < 1 ? x : nil }
        for n in pulses.indices {
            let pu = pulses[n]
            let from = pu.i < 0 ? CGPoint(x: cx, y: size.height + 20) : dept(pu.i).0
            let e = pu.t * pu.t * (3 - 2 * pu.t)
            let at = CGPoint(x: from.x + (cx - from.x) * e, y: from.y + (cy - from.y) * e)
            g.fill(circle(at, 12), with: .radialGradient(Gradient(colors: [shade(pu.col, 0.95), .clear]),
                                                         center: at, startRadius: 0, endRadius: 12))
            if pu.t > 0.92 && !pu.hit { pulses[n].hit = true; rings.append((0.9, 0.55, pu.col)) }
        }

        // layered rotating rings with fine ticks
        let specs: [(tx: Double, tz: Double, rr: Double, sp: Double, ticks: Int)] =
            [(1.15, 0.2, 1.0, 0.45, 72), (0.35, -0.6, 1.22, -0.3, 48),
             (-0.75, 0.9, 1.42, 0.22, 96), (1.4, 1.6, 0.74, -0.8, 36)]
        for (j, rg) in specs.enumerated() {
            let spin = rot * rg.sp * 2 + Double(j), tilt = rg.tx + sin(t * 0.2 + Double(j)) * 0.05 * motion
            func pt(_ th: Double) -> (CGPoint, Double, Double) {
                let x = cos(th) * rg.rr, z = sin(th) * rg.rr
                return project(x * cos(rg.tz), x * sin(rg.tz) * 0.3, z, tilt)
            }
            var path = Path()
            for s in 0...90 {
                let q = pt(Double(s) / 90 * 6.283 + spin).0
                s == 0 ? path.move(to: q) : path.addLine(to: q)
            }
            g.stroke(path, with: .color(shade(ring, 0.22 + (m == .thinking ? 0.2 : 0))), lineWidth: 1.1)
            for s in 0..<rg.ticks {
                let (q, z, _) = pt(Double(s) / Double(rg.ticks) * 6.283 + spin)
                let big = s % 6 == 0, w = big ? 2.2 : 1.3
                g.fill(Path(CGRect(x: q.x - 0.8, y: q.y - 0.8, width: w, height: w)),
                       with: .color(shade(ring, (z < 0 ? 0.75 : 0.25) * (big ? 1 : 0.5))))
            }
        }

        // a scanning sweep while thinking or coordinating
        if m == .thinking || m == .coordinating {
            g.fill(circle(center, R * 1.5), with: .conicGradient(
                Gradient(stops: [.init(color: shade(core, 0.24), location: 0),
                                 .init(color: .clear, location: 0.09), .init(color: .clear, location: 1)]),
                center: center, angle: .radians(t * 2.4 * motion)))
        }

        // particles, faster and spiralling in while thinking
        let spd = (m == .thinking || m == .coordinating) ? 2.6 : m == .executing ? 1.6 : 0.6
        for n in parts.indices {
            parts[n].a += dt * parts[n].sp * spd * motion
            let pa = parts[n], pull = m == .thinking ? 0.9 + 0.25 * sin(t * 2 + pa.a) : 1
            let (q, z, pp) = project(cos(pa.a) * pa.r * pull, pa.y, sin(pa.a) * pa.r * pull, 1.0)
            g.fill(Path(CGRect(x: q.x, y: q.y, width: 1.6 * pp, height: 1.6 * pp)),
                   with: .color(shade(core, z < 0 ? 0.7 : 0.25)))
        }

        // expanding rings: the real microphone level, decisions waiting
        if m == .listening && inLevel > 0.06 && Double.random(in: 0..<1) < inLevel {
            rings.append((0.8, 0.5 * inLevel + 0.2, ice))
        }
        if m == .approval && now.timeIntervalSince(lastAmber) > 1.5 {
            lastAmber = now; rings.append((0.8, 0.6, amber))
        }
        rings = rings.compactMap { var x = $0; x.a -= dt * 0.45; x.r += dt * (reduce ? 0.5 : 1.3); return x.a > 0 ? x : nil }
        for rr in rings {
            g.stroke(circle(center, rr.r * R), with: .color(shade(rr.col, rr.a)), lineWidth: 1.5)
        }

        // the nucleus: its size follows the real audio level
        let fresh = m == .delivered ? max(0, signals.flashUntil.timeIntervalSince(now) / 2.6) : 0
        let nr = R * (0.34 + level * 0.22 + fresh * 0.12 + (m == .idle ? sin(t * 1.2) * 0.015 * motion : 0))
        g.fill(circle(center, nr * 2.2), with: .radialGradient(
            Gradient(stops: [.init(color: .white.opacity(0.95), location: 0),
                             .init(color: shade(core, 0.9), location: 0.18),
                             .init(color: shade(core, 0.25), location: 0.5),
                             .init(color: .clear, location: 1)]),
            center: center, startRadius: 0, endRadius: nr * 2.2))
        for s in 0..<2 {
            var hex = Path()
            for v in 0...6 {
                let a = Double(v) / 6 * 6.283 + rot * (s == 1 ? -1.4 : 1) * 1.5
                let rr = nr * (s == 1 ? 0.95 : 1.25)
                let q = CGPoint(x: cx + cos(a) * rr, y: cy + sin(a) * rr * 0.96)
                v == 0 ? hex.move(to: q) : hex.addLine(to: q)
            }
            g.stroke(hex, with: .color(shade(core, 0.7)), lineWidth: 1)
        }
        if m == .error {                         // a controlled red diagnostic sweep
            let yy = cy - R * 1.4 + (t * 0.8).truncatingRemainder(dividingBy: 1) * R * 2.8
            g.fill(Path(CGRect(x: cx - R * 1.6, y: yy, width: R * 3.2, height: 2)), with: .color(shade(red, 0.2)))
        }
    }
}

/// The real signals the core and the Talk screen read, from the phone and from the laptop.
@MainActor final class CoreModel: ObservableObject {
    @Published var signals = CoreSignals()
    @Published var linked: Bool?                 // nil: no laptop set in Settings
    let scene = CoreScene()
    private var seq = 0
    private let pulse = LaptopPulse()

    func hook(_ jarvis: Jarvis) {
        jarvis.onEvent = { [weak self] e in Task { @MainActor in self?.handle(e) } }
    }

    func handle(_ e: CoreEvent) {
        signals.apply(e)
        switch e {
        case .toolStart(let t): scene.spark(Departments.node(forPhoneTool: t), "start")
        case .toolDone(let t): scene.spark(Departments.node(forPhoneTool: t), "done")
        case .answered: UINotificationFeedbackGenerator().notificationOccurred(.success)
        case .failed: UINotificationFeedbackGenerator().notificationOccurred(.error)
        case .thinking: break
        }
    }

    func failed(_ why: String) {
        signals.lastError = why
        signals.apply(.failed)
    }

    /// The laptop's live feed while the Talk screen is open: activity every second, the
    /// decisions waiting every 8 seconds; after a failure, try again in 5 seconds.
    func follow(address: String, key: String) async {
        seq = 0
        guard Laptop.page(address: address, key: key) != nil else {
            linked = nil; signals.laptopBusy = [:]; signals.pending = 0; return
        }
        var tick = 0
        while !Task.isCancelled {
            do {
                let feed = try await pulse.activity(since: seq, address: address, key: key)
                if seq > 0 {                     // the first read only finds its place
                    for ev in feed.events {
                        if ev.kind == "start" || ev.kind == "done" || ev.kind == "error" {
                            scene.spark(ev.node, ev.kind)
                        }
                        if ev.kind == "error" { signals.lastError = ev.text; signals.apply(.failed) }
                    }
                }
                seq = feed.seq
                signals.laptopBusy = feed.busy
                if tick % 8 == 0 {
                    let n = try await pulse.pending(address: address, key: key)
                    if n > signals.pending { UINotificationFeedbackGenerator().notificationOccurred(.warning) }
                    signals.pending = n
                }
                linked = true
                tick += 1
                try? await Task.sleep(nanoseconds: 1_000_000_000)
            } catch {
                linked = false
                signals.laptopBusy = [:]
                try? await Task.sleep(nanoseconds: 5_000_000_000)
            }
        }
    }
}

struct CoreView: View {
    let scene: CoreScene
    let signals: CoreSignals
    let inLevel: Double
    let lastWord: Date
    let speaking: Bool
    @Environment(\.accessibilityReduceMotion) private var reduce

    var body: some View {
        TimelineView(.animation(minimumInterval: reduce ? 1.0 / 12 : nil)) { tl in
            Canvas { g, size in
                let voice = speaking ? max(0, 1 - tl.date.timeIntervalSince(lastWord) / 0.35) * 0.8 : 0
                scene.draw(&g, size: size, now: tl.date, signals: signals, inLevel: inLevel,
                           voiceLevel: voice, reduce: reduce)
            }
        }
        .accessibilityElement()
        .accessibilityLabel("Jarvis: \(signals.mood().words)")
    }
}
#endif
