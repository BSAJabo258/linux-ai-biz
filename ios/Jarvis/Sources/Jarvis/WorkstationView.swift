// The Workstation tab: the laptop's AI workstation, drawn natively and refreshed every 15
// seconds: what got done today, what waits on the owner, every worker with health, mood and
// tasks. Read-only; "Full workstation" opens the laptop's own page for assigning and approving.
#if canImport(UIKit)
import JarvisCore
import SwiftUI

struct WorkstationView: View {
    @EnvironmentObject var store: Store
    @State private var snap: WorkstationSnapshot?
    @State private var problem: String?
    @State private var loading = false
    @State private var updated: Date?
    private let client = WorkstationClient()
    private let tick = Timer.publish(every: 15, on: .main, in: .common).autoconnect()

    var body: some View {
        NavigationStack {
            ScrollView {
                VStack(alignment: .leading, spacing: 16) {
                    if let s = snap {
                        stats(s)
                        if !s.waitingOnOwner.isEmpty { waiting(s.waitingOnOwner) }
                        Text("Workers").font(.headline).padding(.top, 4)
                        LazyVGrid(columns: [GridItem(.adaptive(minimum: 160), spacing: 12)],
                                  spacing: 12) {
                            ForEach(s.workers) { w in WorkerCard(worker: w, tasks: s.tasks(for: w)) }
                        }
                        if s.workers.isEmpty {
                            Text("No workers on the floor yet.").foregroundStyle(.secondary)
                        }
                    } else if let p = problem {
                        Label(p, systemImage: "exclamationmark.triangle")
                            .foregroundStyle(.orange)
                    } else {
                        ProgressView("Asking the laptop…").frame(maxWidth: .infinity)
                    }
                    if let p = problem, snap != nil {
                        Label(p, systemImage: "wifi.exclamationmark").font(.footnote)
                            .foregroundStyle(.orange)
                    }
                    if let u = updated {
                        Text("Updated \(u.formatted(date: .omitted, time: .standard))")
                            .font(.caption).foregroundStyle(.secondary)
                    }
                }
                .padding()
            }
            .refreshable { await load() }
            .navigationTitle("Workstation")
            .toolbar {
                if let full = Laptop.page(address: store.laptopAddress, key: store.laptopKey,
                                          path: "/workstation") {
                    NavigationLink {
                        LaptopPage(url: full).ignoresSafeArea(edges: .bottom)
                            .navigationTitle("Full workstation")
                            .navigationBarTitleDisplayMode(.inline)
                    } label: { Label("Full workstation", systemImage: "rectangle.expand.vertical") }
                }
            }
            .task { await load() }
            .onReceive(tick) { _ in Task { await load() } }
        }
    }

    private func load() async {
        guard !loading else { return }
        loading = true
        defer { loading = false }
        do {
            snap = try await client.fetch(address: store.laptopAddress, key: store.laptopKey)
            problem = nil
            updated = Date()
        } catch let e as WorkstationError {
            problem = e.description
        } catch {
            problem = "The laptop did not answer. Is it on, with Tailscale running on both?"
        }
    }

    private func stats(_ s: WorkstationSnapshot) -> some View {
        HStack(spacing: 12) {
            Stat(value: s.doneToday, label: "done today", color: .green)
            Stat(value: s.tasks.count, label: "open tasks", color: .cyan)
            Stat(value: s.waitingOnOwner.count, label: "wait on you",
                 color: s.waitingOnOwner.isEmpty ? .secondary : .orange)
        }
    }

    private func waiting(_ tasks: [WorkTask]) -> some View {
        VStack(alignment: .leading, spacing: 8) {
            Text("Waiting on you").font(.headline)
            ForEach(tasks) { t in
                VStack(alignment: .leading, spacing: 2) {
                    Text(t.objective).font(.subheadline)
                    Text("\(t.role) · \(t.kind) · \(t.state.replacingOccurrences(of: "_", with: " "))")
                        .font(.caption).foregroundStyle(.secondary)
                }
                .padding(10).frame(maxWidth: .infinity, alignment: .leading)
                .background(.orange.opacity(0.12), in: RoundedRectangle(cornerRadius: 10))
            }
            Text("Approve these on Full workstation.").font(.caption).foregroundStyle(.secondary)
        }
    }
}

private struct Stat: View {
    let value: Int
    let label: String
    let color: Color
    var body: some View {
        VStack(spacing: 2) {
            Text("\(value)").font(.title.bold().monospacedDigit()).foregroundStyle(color)
            Text(label).font(.caption).foregroundStyle(.secondary)
        }
        .frame(maxWidth: .infinity).padding(.vertical, 10)
        .background(.white.opacity(0.06), in: RoundedRectangle(cornerRadius: 12))
    }
}

private struct WorkerCard: View {
    let worker: Worker
    let tasks: [WorkTask]

    var body: some View {
        VStack(alignment: .leading, spacing: 6) {
            HStack {
                Text(face).font(.title2)
                VStack(alignment: .leading) {
                    Text(worker.name).font(.subheadline.bold()).lineLimit(1)
                    Text(worker.role).font(.caption).foregroundStyle(.secondary).lineLimit(1)
                }
                Spacer(minLength: 0)
            }
            ProgressView(value: worker.healthFraction).tint(healthColor)
            Text(worker.suspended ? "suspended" : (worker.status.isEmpty ? "idle" : worker.status))
                .font(.caption2).foregroundStyle(worker.suspended ? .red : .secondary)
            Text("\(worker.pace.doneToday) done today · \(tasks.count) open")
                .font(.caption2).foregroundStyle(.secondary)
            if let t = tasks.first {
                Text(t.objective).font(.caption).lineLimit(2)
            }
        }
        .padding(10)
        .frame(maxWidth: .infinity, alignment: .leading)
        .background(.white.opacity(0.06), in: RoundedRectangle(cornerRadius: 12))
        .opacity(worker.suspended ? 0.55 : 1)
    }

    private var healthColor: Color {
        worker.healthFraction > 0.66 ? .green : worker.healthFraction > 0.33 ? .yellow : .red
    }

    private var face: String {
        switch worker.mood.lowercased() {
        case "thriving": return "😀"
        case "steady": return "🙂"
        case "strained": return "😟"
        case "critical": return "🤒"
        default: return "🤖"
        }
    }
}
#endif
