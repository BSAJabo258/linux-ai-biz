// BAU Team, the app's front door (the owner, 2026-12-26: the AI assistants are the whole
// application, full screen). Jarvis and the four workers fill the screen as their own characters
// from the laptop's world, alive (idle, and working while they write). Tap one and she does her
// own work with the phone's brains (the keys in Settings): the day's plan, first messages to
// leads, affiliate videos, clip captions, product posts, the money report, or any question. The
// business comes from the laptop's Jarvis (GET /api/desk). What a text must carry is put in by
// JarvisCore's Business. Nothing is sent: the owner copies each text and sends it himself.
// Talk, Workstation, My laptop and Settings open from the menu over the whole screen.
#if canImport(UIKit)
import JarvisCore
import SwiftUI
import UIKit

private let bg = Color(red: 8 / 255, green: 11 / 255, blue: 18 / 255)
private let card = Color(red: 20 / 255, green: 27 / 255, blue: 40 / 255)
private let cyan = Color(red: 63 / 255, green: 214 / 255, blue: 1)
private let dim = Color(red: 135 / 255, green: 151 / 255, blue: 174 / 255)

/// The world's sprite sheet, cut into frames once.
@MainActor final class Sprites {
    static let shared = Sprites()
    private var sheet: CGImage?
    private var meta: SpriteSheet?
    private var cache: [String: [UIImage]] = [:]

    init() {
        if let u = Bundle.module.url(forResource: "characters", withExtension: "png"),
           let img = UIImage(contentsOfFile: u.path) { sheet = img.cgImage }
        if let u = Bundle.module.url(forResource: "characters", withExtension: "json"),
           let d = try? Data(contentsOf: u) { meta = try? JSONDecoder().decode(SpriteSheet.self, from: d) }
    }

    func frames(_ look: String, _ anim: String) -> [UIImage] {
        let key = look + "/" + anim
        if let c = cache[key] { return c }
        let out = (meta?.frames(look, anim) ?? []).compactMap { r in
            sheet?.cropping(to: CGRect(x: r.x, y: r.y, width: r.w, height: r.h)).map { UIImage(cgImage: $0) }
        }
        cache[key] = out
        return out
    }
}

/// Her character, animated: idle, or working while she writes.
struct Character: View {
    let look: String
    var working = false
    var height: CGFloat = 170

    var body: some View {
        TimelineView(.periodic(from: .now, by: working ? 0.16 : 0.48)) { t in
            let f = Sprites.shared.frames(look, working ? "work" : "idle")
            Group {
                if f.isEmpty {
                    Image(systemName: "person.crop.circle.fill").resizable().scaledToFit().foregroundStyle(cyan)
                        .padding(height / 5)
                } else {
                    let k = Int(t.date.timeIntervalSinceReferenceDate / (working ? 0.16 : 0.48)) % f.count
                    Image(uiImage: f[k]).resizable().interpolation(.high).scaledToFit()
                }
            }
            .frame(height: height)
            .frame(maxWidth: .infinity)
            .background(LinearGradient(colors: [cyan.opacity(0), cyan.opacity(0.22)], startPoint: .top,
                                       endPoint: .bottom), in: RoundedRectangle(cornerRadius: 14))
        }
    }
}

struct TeamView: View {
    @EnvironmentObject var store: Store
    @State private var desk: Desk?
    @State private var problem: String?
    @State private var loading = false
    @State private var open: TeamMember?
    private let client = DeskClient()

    var body: some View {
        ZStack {
            bg.ignoresSafeArea()
            if let m = open, let d = desk {
                MemberView(member: m, desk: d) { withAnimation { open = nil } }
                    .transition(.move(edge: .trailing))
            } else {
                teamScreen
            }
        }
        .statusBarHidden()
        .persistentSystemOverlays(.hidden)
        .preferredColorScheme(.dark)
        .task { if desk == nil { await load() } }
        // store.tab picks the screen over the team (-1: none), so Talk's "decisions wait" still
        // opens My laptop
        .fullScreenCover(isPresented: Binding(get: { store.tab >= 0 }, set: { if !$0 { store.tab = -1 } })) {
            Group {
                switch store.tab {
                case 0: TalkView()
                case 1: WorkstationView()
                case 2: LaptopView()
                default: SettingsView()
                }
            }
            .safeAreaInset(edge: .bottom) {
                Button { store.tab = -1 } label: { Label("Back to the team", systemImage: "person.3.fill") }
                    .buttonStyle(.borderedProminent).padding(.bottom, 4)
            }
            .environmentObject(store)
        }
    }

    private var teamScreen: some View {
        ScrollView {
            VStack(alignment: .leading, spacing: 14) {
                HStack {
                    VStack(alignment: .leading) {
                        Text("BAU Team").font(.largeTitle.bold())
                        Text(status).font(.caption).foregroundStyle(dim)
                    }
                    Spacer()
                    Menu {
                        Button { store.tab = 0 } label: { Label("Talk to Jarvis", systemImage: "waveform") }
                        Button { store.tab = 1 } label: { Label("Workstation", systemImage: "person.3.sequence") }
                        Button { store.tab = 2 } label: { Label("My laptop", systemImage: "laptopcomputer") }
                        Button { store.tab = 3 } label: { Label("Settings", systemImage: "gearshape") }
                        Button { Task { await load() } } label: { Label("Refresh the business", systemImage: "arrow.clockwise") }
                    } label: {
                        Image(systemName: "line.3.horizontal.circle.fill").font(.largeTitle).foregroundStyle(cyan)
                    }
                }
                if let d = desk {
                    LazyVGrid(columns: [GridItem(.adaptive(minimum: 160), spacing: 12)], spacing: 12) {
                        ForEach(Team.roster(d)) { m in
                            Button { withAnimation { open = m } } label: { MemberCard(member: m) }
                                .buttonStyle(.plain)
                        }
                    }
                    Text("Tap someone to put her to work. You send everything yourself.")
                        .font(.footnote).foregroundStyle(dim)
                } else {
                    VStack(spacing: 10) {
                        Character(look: "jarvis", height: 220)
                        Text("Jarvis").font(.title2.bold())
                        if loading { ProgressView("Asking the laptop for the business…") }
                        Text(problem ?? "Asking the laptop for the business…").multilineTextAlignment(.center)
                            .foregroundStyle(problem == nil ? dim : .orange)
                        if problem != nil {
                            Button("Try again") { Task { await load() } }.buttonStyle(.borderedProminent)
                            Button("Settings") { store.tab = 3 }
                        }
                    }
                    .padding().frame(maxWidth: .infinity).background(card, in: RoundedRectangle(cornerRadius: 16))
                }
            }
            .padding()
        }
        .refreshable { await load() }
    }

    private var status: String {
        (desk == nil ? "No business yet" : "Business from the laptop")
            + " · " + (store.hasModel ? "AI ready on this phone" : "add a model key in Settings")
    }

    private func load() async {
        guard !loading else { return }
        loading = true
        defer { loading = false }
        do {
            desk = try await client.fetch(address: store.laptopAddress, key: store.laptopKey)
            problem = nil
        } catch let e as WorkstationError {
            problem = e.description
        } catch {
            problem = "The laptop did not answer. Is it on, with Tailscale running on both?"
        }
    }
}

private struct Health: View {
    let value: Int
    var body: some View {
        ProgressView(value: Double(min(max(value, 0), 100)), total: 100)
            .tint(value > 66 ? .green : value > 33 ? .yellow : .red)
    }
}

private struct MemberCard: View {
    let member: TeamMember
    var body: some View {
        VStack(spacing: 6) {
            Character(look: member.look)
            Text(member.name).font(.headline)
            Text(member.job).font(.caption).foregroundStyle(cyan)
            if member.role != "jarvis" { Health(value: member.health) }
            if !member.next.isEmpty {
                Text(member.next).font(.caption2).foregroundStyle(dim).lineLimit(3).multilineTextAlignment(.center)
            }
        }
        .padding(10)
        .background(card, in: RoundedRectangle(cornerRadius: 16))
    }
}

/// One of them at work: her character, her jobs, what she wrote, and a question box.
private struct MemberView: View {
    @EnvironmentObject var store: Store
    let member: TeamMember
    let desk: Desk
    let back: () -> Void
    @State private var text = ""
    @State private var captions: [String] = []
    @State private var working = false
    @State private var problem: String?
    @State private var question = ""

    var body: some View {
        ScrollView {
            VStack(alignment: .leading, spacing: 14) {
                Button { back() } label: { Label("The team", systemImage: "chevron.left") }
                ViewThatFits(in: .horizontal) {
                    HStack(alignment: .top, spacing: 18) { who.frame(width: 260); work }
                    VStack(alignment: .leading, spacing: 14) { who; work }
                }
            }
            .padding()
        }
    }

    private var who: some View {
        VStack(spacing: 6) {
            Character(look: member.look, working: working, height: 280)
            Text(member.name).font(.title.bold())
            Text(member.job).foregroundStyle(cyan)
            if member.role != "jarvis" { Health(value: member.health) }
            if !member.next.isEmpty { Text("Now: " + member.next).font(.footnote).foregroundStyle(dim) }
        }
    }

    private var work: some View {
        VStack(alignment: .leading, spacing: 10) {
            Text(member.jobs.isEmpty ? "Nothing for her on the desk yet" : "Her work").font(.headline)
                .foregroundStyle(.orange)
            if !store.hasModel { Text("Add a model key in Settings first.").font(.caption).foregroundStyle(.orange) }
            ForEach(member.jobs) { j in
                Button { Task { await run(j.prompt, job: j) } } label: {
                    Label(j.label, systemImage: "sparkles").frame(maxWidth: .infinity, alignment: .leading)
                }
                .buttonStyle(.bordered)
                .disabled(working || !store.hasModel)
            }
            if working { ProgressView("\(member.name) is writing…") }
            if let p = problem { Text(p).font(.caption).foregroundStyle(.orange) }
            if !text.isEmpty {
                Text(text).textSelection(.enabled)
                let w = Business.warnings(text)
                if !w.isEmpty {
                    Text("Check before sending, it says: " + w.joined(separator: ", ")).font(.caption)
                        .foregroundStyle(.orange)
                }
                Button { UIPasteboard.general.string = text } label: { Label("Copy", systemImage: "doc.on.doc") }
            }
            ForEach(captions, id: \.self) { c in
                VStack(alignment: .leading, spacing: 4) {
                    Text(c).textSelection(.enabled)
                    Button { UIPasteboard.general.string = c } label: { Label("Copy this caption", systemImage: "doc.on.doc") }
                }
                .padding(8).background(card, in: RoundedRectangle(cornerRadius: 10))
            }
            Text("Ask \(member.name)").font(.headline).foregroundStyle(.orange).padding(.top, 6)
            TextField("A question for \(member.name)", text: $question, axis: .vertical).textFieldStyle(.roundedBorder)
            Button("Ask") {
                let q = question.trimmingCharacters(in: .whitespacesAndNewlines)
                guard !q.isEmpty else { return }
                Task { await run(Business.askHer(desk, name: member.name, job: member.job, question: q), job: nil) }
            }
            .buttonStyle(.borderedProminent)
            .disabled(working || !store.hasModel)
            Text("Everything here is a draft. You send it yourself.").font(.caption2).foregroundStyle(dim)
        }
    }

    private func run(_ prompt: String, job: TeamJob?) async {
        working = true
        problem = nil
        captions = []
        defer { working = false }
        do {
            let answer = try await Business.write(prompt, model: store.jarvis.model)
            if let c = job?.campaign {
                captions = Business.lines(answer).map { Business.caption($0, c) }
                text = ""
                if captions.isEmpty { problem = "The answer had no numbered lines. Try again." }
            } else {
                text = job?.finish(answer) ?? answer
            }
        } catch {
            problem = "\(error)"
        }
    }
}
#endif
