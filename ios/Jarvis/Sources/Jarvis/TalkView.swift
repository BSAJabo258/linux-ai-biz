// Talking to Jarvis around his core (CoreView.swift): type, or hold the microphone (speech is
// turned into text on the phone when the phone can, never by an outside service), and he
// answers out loud. One photo at a time, sent only on Send and only to a brain that can see.
// Decisions waiting on the laptop open My laptop, where the owner accepts or says not now.
#if canImport(UIKit)
import AVFoundation
import JarvisCore
import Speech
import SwiftUI

struct Line: Identifiable, Equatable {
    let id = UUID()
    let mine: Bool
    let text: String
    var note = ""
}

@MainActor final class Ears: ObservableObject {
    @Published var heard = ""
    @Published var listening = false
    @Published var problem = ""
    @Published var level = 0.0                  // the microphone's real level, 0...1, for the core
    private var engine = AVAudioEngine()
    private var request: SFSpeechAudioBufferRecognitionRequest?
    private var task: SFSpeechRecognitionTask?
    private let recognizer = SFSpeechRecognizer()
    private var held = false                    // the button is still held down
    private var done: ((String) -> Void)?       // who gets the words once they are final

    /// Found on the owner's iPhone, 2026-12-20: the app's microphone "didn't work". Two causes:
    /// iOS's permission questions popped up while the button was held, which ended the hold
    /// before listening began; and on release the words were read at once, before the phone
    /// had finished turning the speech into text, so a short sentence came back empty. Now the
    /// first press only asks (then "hold again"), and release waits for the final words.
    func start() {
        problem = ""
        held = true
        let speech = SFSpeechRecognizer.authorizationStatus()
        let mic = AVAudioApplication.shared.recordPermission
        if speech == .authorized && mic == .granted { begin(); return }
        if speech == .denied || speech == .restricted {
            problem = "Allow Speech Recognition for Jarvis in Settings, then hold the mic again."
            return
        }
        if mic == .denied {
            problem = "Allow the Microphone for Jarvis in Settings, then hold the mic again."
            return
        }
        held = false                            // a question is on screen: this press only asks
        SFSpeechRecognizer.requestAuthorization { status in
            AVAudioApplication.requestRecordPermission { granted in
                Task { @MainActor in
                    self.problem = status == .authorized && granted
                        ? "Thanks. Now hold the mic and talk."
                        : "Jarvis needs the Microphone and Speech Recognition: allow them in Settings."
                }
            }
        }
    }

    private func begin() {
        guard let recognizer, recognizer.isAvailable else {
            problem = "Speech recognition is not available right now."
            return
        }
        do {
            let session = AVAudioSession.sharedInstance()
            try session.setCategory(.playAndRecord, mode: .measurement,
                                    options: [.duckOthers, .defaultToSpeaker])
            try session.setActive(true, options: .notifyOthersOnDeactivation)
            engine = AVAudioEngine()            // a fresh engine reads the input as it is now
            let input = engine.inputNode
            let format = input.outputFormat(forBus: 0)
            guard format.sampleRate > 0, format.channelCount > 0 else {
                problem = "The microphone is busy (a call or another app?). Try again."
                return
            }
            let req = SFSpeechAudioBufferRecognitionRequest()
            req.shouldReportPartialResults = true
            if recognizer.supportsOnDeviceRecognition { req.requiresOnDeviceRecognition = true }
            request = req
            heard = ""
            input.installTap(onBus: 0, bufferSize: 1024, format: format) { buffer, _ in
                req.append(buffer)
                let lvl = Ears.rms(buffer)
                Task { @MainActor in self.level = lvl }
            }
            engine.prepare()
            try engine.start()
            listening = true
            task = recognizer.recognitionTask(with: req) { result, error in
                Task { @MainActor in
                    if let result { self.heard = result.bestTranscription.formattedString }
                    if result?.isFinal == true || error != nil { self.deliver() }
                }
            }
            if !held { stop { _ in } }          // let go while it was starting
        } catch {
            problem = "The microphone did not start: \(error.localizedDescription)"
            stop { _ in }
        }
    }

    nonisolated static func rms(_ b: AVAudioPCMBuffer) -> Double {
        guard let ch = b.floatChannelData?[0], b.frameLength > 0 else { return 0 }
        var sum: Float = 0
        for i in 0..<Int(b.frameLength) { sum += ch[i] * ch[i] }
        return min(1, Double(sqrt(sum / Float(b.frameLength))) * 6)
    }

    /// The button is let go: no more sound, and `then` gets the final words (at most 2 s later).
    func stop(then: @escaping (String) -> Void) {
        held = false
        level = 0
        guard listening else { then(""); return }
        done = then
        engine.stop()
        engine.inputNode.removeTap(onBus: 0)
        request?.endAudio()
        listening = false
        try? AVAudioSession.sharedInstance().setCategory(.playback)
        Task { @MainActor in
            try? await Task.sleep(for: .seconds(2))
            self.deliver()
        }
    }

    private func deliver() {
        guard !listening, let then = done else { return }
        done = nil
        task?.cancel()
        task = nil
        request = nil
        then(heard)
    }
}

/// Jarvis's voice, word by word: the core's nucleus beats on each real word he says.
@MainActor final class Mouth: NSObject, ObservableObject, AVSpeechSynthesizerDelegate {
    @Published var speaking = false
    @Published var lastWord = Date.distantPast
    private let synth = AVSpeechSynthesizer()

    override init() {
        super.init()
        synth.delegate = self
    }

    func say(_ text: String) {
        try? AVAudioSession.sharedInstance().setCategory(.playback)
        let u = AVSpeechUtterance(string: text)
        u.voice = AVSpeechSynthesisVoice(language: Locale.current.identifier)
        synth.speak(u)
    }

    func stop() { synth.stopSpeaking(at: .immediate) }

    nonisolated func speechSynthesizer(_ s: AVSpeechSynthesizer, didStart u: AVSpeechUtterance) {
        Task { @MainActor in self.speaking = true }
    }
    nonisolated func speechSynthesizer(_ s: AVSpeechSynthesizer, didFinish u: AVSpeechUtterance) {
        Task { @MainActor in self.speaking = false }
    }
    nonisolated func speechSynthesizer(_ s: AVSpeechSynthesizer, didCancel u: AVSpeechUtterance) {
        Task { @MainActor in self.speaking = false }
    }
    nonisolated func speechSynthesizer(_ s: AVSpeechSynthesizer, willSpeakRangeOfSpeechString r: NSRange,
                                       utterance u: AVSpeechUtterance) {
        Task { @MainActor in self.lastWord = Date() }
    }
}

private let obsidian = Color(red: 0.02, green: 0.03, blue: 0.045)
private let glowCyan = Color(red: 0.13, green: 0.89, blue: 1)
private let glowViolet = Color(red: 0.56, green: 0.42, blue: 1)
private let amberGlow = Color(red: 1, green: 0.71, blue: 0.28)

struct TalkView: View {
    @EnvironmentObject var store: Store
    @StateObject private var ears = Ears()
    @StateObject private var mouth = Mouth()
    @StateObject private var core = CoreModel()
    @State private var lines: [Line] = []
    @State private var typed = ""
    @State private var busy = false
    @State private var photo: UIImage?
    @State private var camera = false
    @FocusState private var focused: Bool
    @Environment(\.accessibilityReduceMotion) private var reduce

    var body: some View {
        ZStack {
            RadialGradient(colors: [Color(red: 0.05, green: 0.09, blue: 0.15), obsidian],
                           center: .top, startRadius: 0, endRadius: 520).ignoresSafeArea()
            VStack(spacing: 0) {
                header
                ZStack(alignment: .bottom) {
                    CoreView(scene: core.scene, signals: liveSignals, inLevel: ears.level,
                             lastWord: mouth.lastWord, speaking: mouth.speaking)
                    readout
                }
                .frame(height: 290)
                if core.signals.pending > 0 { decisions }
                conversation
                if !ears.problem.isEmpty {
                    Text(ears.problem).font(.footnote).foregroundStyle(.orange).padding(.horizontal)
                }
                console
            }
        }
        .sheet(isPresented: $camera) { CameraPicker(image: $photo) }
        .onAppear { core.hook(store.jarvis) }
        .task(id: store.laptopAddress + store.laptopKey) {
            await core.follow(address: store.laptopAddress, key: store.laptopKey)
        }
    }

    /// The real signals, with the microphone, the voice and a pending answer added in.
    private var liveSignals: CoreSignals {
        var s = core.signals
        s.listening = ears.listening
        s.speaking = mouth.speaking
        s.thinking = s.thinking || (busy && s.phoneTools.isEmpty && s.flash == nil)
        return s
    }

    private var header: some View {
        HStack(spacing: 10) {
            VStack(alignment: .leading, spacing: 2) {
                Text("JARVIS").font(.system(size: 15, weight: .semibold)).tracking(6)
                Text("ULTRON CORE").font(.system(size: 8)).tracking(3).foregroundStyle(.secondary)
            }
            Spacer()
            linkPill
            Button {
                mouth.stop()
                withAnimation { lines = [] }
                store.jarvis.reset()
            } label: { Image(systemName: "square.and.pencil").font(.body) }
                .accessibilityLabel("New conversation")
        }
        .padding(.horizontal, 18).padding(.top, 6)
    }

    private var linkPill: some View {
        let (text, color): (String, Color) = switch core.linked {
        case .none: ("Phone only", .secondary)
        case .some(true): ("Laptop linked", glowCyan)
        case .some(false): ("Laptop offline", .red)
        }
        return HStack(spacing: 6) {
            Circle().fill(color).frame(width: 7, height: 7).shadow(color: color, radius: 4)
            Text(text.uppercased()).font(.system(size: 10, weight: .medium)).tracking(1.2)
                .foregroundStyle(.secondary)
        }
        .padding(.horizontal, 10).padding(.vertical, 6)
        .background(.white.opacity(0.05), in: Capsule())
        .overlay(Capsule().stroke(.white.opacity(0.1)))
    }

    private var readout: some View {
        let s = liveSignals, m = s.mood()
        return VStack(spacing: 4) {
            Text(m.words.uppercased()).font(.system(size: 11, weight: .medium)).tracking(5)
                .foregroundStyle(Color(red: 0.73, green: 0.95, blue: 1))
                .shadow(color: glowCyan.opacity(0.7), radius: 6)
            let d = s.detail()
            if !d.isEmpty {
                Text(d).font(.caption2).foregroundStyle(.secondary).lineLimit(1).padding(.horizontal, 24)
            }
        }
        .padding(.bottom, 4)
        .animation(reduce ? nil : .easeInOut(duration: 0.3), value: m)
    }

    private var decisions: some View {
        Button { store.tab = 2 } label: {
            HStack {
                Image(systemName: "exclamationmark.shield")
                Text(core.signals.pending == 1 ? "1 decision waits for you"
                     : "\(core.signals.pending) decisions wait for you")
                Spacer()
                Text("Open").fontWeight(.semibold)
                Image(systemName: "chevron.right")
            }
            .font(.subheadline).foregroundStyle(amberGlow)
            .padding(12)
            .background(amberGlow.opacity(0.1), in: RoundedRectangle(cornerRadius: 14))
            .overlay(RoundedRectangle(cornerRadius: 14).stroke(amberGlow.opacity(0.45)))
        }
        .padding(.horizontal, 14).padding(.bottom, 6)
        .accessibilityHint("Opens My laptop, where you accept or say not now")
    }

    private var conversation: some View {
        ScrollViewReader { scroll in
            ScrollView {
                LazyVStack(alignment: .leading, spacing: 18) {
                    if lines.isEmpty { welcome }
                    ForEach(lines) { panel($0).id($0.id)
                        .transition(reduce ? .opacity : .move(edge: .bottom).combined(with: .opacity)) }
                }
                .padding(.horizontal, 14).padding(.vertical, 10)
            }
            .scrollDismissesKeyboard(.interactively)
            .onChange(of: lines) { _, _ in
                if let last = lines.last { withAnimation { scroll.scrollTo(last.id, anchor: .bottom) } }
            }
        }
    }

    private var welcome: some View {
        VStack(spacing: 6) {
            Text("Online, \(store.callMe).").font(.headline)
            Text(store.hasModel ? "Speak, type, or show me a photo."
                 : "Add a free Gemini key in Settings, and I can answer.")
                .font(.subheadline).foregroundStyle(.secondary)
        }
        .frame(maxWidth: .infinity).padding(.top, 12)
    }

    private func panel(_ l: Line) -> some View {
        let tint = l.mine ? glowViolet : glowCyan
        return VStack(alignment: .leading, spacing: 6) {
            Text(l.text).font(.body).textSelection(.enabled)
            if !l.note.isEmpty {
                Text(l.note).font(.caption2).foregroundStyle(.secondary)
            }
        }
        .padding(14)
        .frame(maxWidth: .infinity, alignment: .leading)
        .background {
            RoundedRectangle(cornerRadius: 16)
                .fill(l.mine ? AnyShapeStyle(LinearGradient(colors: [glowViolet.opacity(0.18), glowCyan.opacity(0.05)],
                                                            startPoint: .topLeading, endPoint: .bottomTrailing))
                      : AnyShapeStyle(Color(red: 0.09, green: 0.13, blue: 0.19).opacity(0.85)))
        }
        .overlay(RoundedRectangle(cornerRadius: 16).stroke(tint.opacity(l.mine ? 0.35 : 0.25)))
        .overlay(alignment: .leading) {
            if !l.mine {
                Capsule().fill(LinearGradient(colors: [glowCyan, .clear], startPoint: .top, endPoint: .bottom))
                    .frame(width: 2).padding(.vertical, 14)
            }
        }
        .overlay(alignment: l.mine ? .topTrailing : .topLeading) {
            Text(l.mine ? "YOU" : "JARVIS").font(.system(size: 8, weight: .semibold)).tracking(3)
                .foregroundStyle(tint).padding(.horizontal, 6).background(obsidian)
                .offset(x: l.mine ? -14 : 14, y: -6)
        }
        .shadow(color: l.mine ? .clear : glowCyan.opacity(0.12), radius: 12)
        .padding(l.mine ? .leading : .trailing, 36)
    }

    private var console: some View {
        VStack(spacing: 8) {
            if let photo {
                HStack {
                    Image(uiImage: photo).resizable().scaledToFill().frame(width: 48, height: 48)
                        .clipShape(RoundedRectangle(cornerRadius: 8))
                    Text("Sent only when you press Send, only to a brain that can see.").font(.caption)
                        .foregroundStyle(.secondary)
                    Spacer()
                    Button { self.photo = nil } label: { Image(systemName: "xmark.circle.fill") }
                        .accessibilityLabel("Remove the photo")
                }
            }
            HStack(alignment: .bottom, spacing: 8) {
                mic
                TextField(ears.listening ? "Listening…" : "Command Jarvis…", text: $typed, axis: .vertical)
                    .lineLimit(1...5)
                    .focused($focused)
                    .padding(.vertical, 12).padding(.horizontal, 4)
                    .submitLabel(.send)
                    .onSubmit(send)
                iconButton("camera", "Take a photo") { camera = true }
                    .disabled(!UIImagePickerController.isSourceTypeAvailable(.camera))
                iconButton("arrow.right", "Send", strong: true, action: send)
                    .disabled(busy || (typed.trimmingCharacters(in: .whitespaces).isEmpty && photo == nil))
            }
        }
        .padding(10)
        .background(Color(red: 0.09, green: 0.13, blue: 0.19).opacity(0.9), in: RoundedRectangle(cornerRadius: 22))
        .overlay {
            TimelineView(.animation(paused: !focused || reduce)) { tl in
                RoundedRectangle(cornerRadius: 22).stroke(
                    focused ? AnyShapeStyle(AngularGradient(
                        colors: [.clear, .clear, glowCyan, .clear],
                        center: .center,
                        angle: .degrees(tl.date.timeIntervalSinceReferenceDate * 110)))
                    : AnyShapeStyle(glowCyan.opacity(0.25)),
                    lineWidth: focused ? 1.6 : 1)
            }
        }
        .shadow(color: glowCyan.opacity(focused ? 0.25 : 0.08), radius: 18)
        .padding(.horizontal, 12).padding(.bottom, 8)
    }

    private var mic: some View {
        ZStack {
            Circle().stroke(Color.red.opacity(ears.listening ? 0.6 : 0), lineWidth: 2)
                .scaleEffect(1 + ears.level * 0.6)
            Image(systemName: ears.listening ? "mic.fill" : "mic").font(.title3)
                .foregroundStyle(ears.listening ? .red : Color(red: 0.73, green: 0.95, blue: 1))
        }
        .frame(width: 48, height: 48)
        .background(.black.opacity(0.25), in: RoundedRectangle(cornerRadius: 14))
        .overlay(RoundedRectangle(cornerRadius: 14).stroke(ears.listening ? Color.red : .white.opacity(0.12)))
        .accessibilityLabel("Hold to talk")
        .gesture(DragGesture(minimumDistance: 0)
            .onChanged { _ in
                if !ears.listening {
                    mouth.stop()
                    UIImpactFeedbackGenerator(style: .medium).impactOccurred()
                    ears.start()
                }
            }
            .onEnded { _ in
                ears.stop { words in
                    if !words.isEmpty { typed = words; send() }
                }
            })
    }

    private func iconButton(_ name: String, _ label: String, strong: Bool = false,
                            action: @escaping () -> Void) -> some View {
        Button(action: action) {
            Image(systemName: name).font(.title3)
                .frame(width: 48, height: 48)
                .background(strong ? glowCyan.opacity(0.18) : .black.opacity(0.25),
                            in: RoundedRectangle(cornerRadius: 14))
                .overlay(RoundedRectangle(cornerRadius: 14)
                    .stroke(strong ? glowCyan.opacity(0.6) : .white.opacity(0.12)))
        }
        .accessibilityLabel(label)
    }

    private func send() {
        let text = typed.trimmingCharacters(in: .whitespacesAndNewlines)
        guard !busy, !text.isEmpty || photo != nil else { return }
        let ask = text.isEmpty ? "What is in this photo?" : text
        let jpeg = photo?.jpegData(compressionQuality: 0.7)
        typed = ""
        photo = nil
        UIImpactFeedbackGenerator(style: .light).impactOccurred()
        core.scene.spark(nil, "start")                 // the command travels into the core
        withAnimation(reduce ? nil : .spring(duration: 0.45)) {
            lines.append(Line(mine: true, text: ask, note: jpeg == nil ? "" : "with a photo"))
        }
        busy = true
        store.refresh()
        Task {
            do {
                let turn = try await store.jarvis.ask(ask, photo: jpeg)
                var note = turn.model
                if !turn.tools.isEmpty { note += " · used " + turn.tools.joined(separator: ", ") }
                withAnimation(reduce ? nil : .spring(duration: 0.5)) {
                    lines.append(Line(mine: false, text: turn.said, note: note))
                }
                if store.speak { mouth.say(turn.said) }
            } catch {
                core.failed("\(error)")
                lines.append(Line(mine: false, text: "\(error)", note: "not answered"))
            }
            busy = false
        }
    }
}

/// The phone's own camera, one photo; nothing is saved to the photo library.
struct CameraPicker: UIViewControllerRepresentable {
    @Binding var image: UIImage?
    @Environment(\.dismiss) private var dismiss

    func makeUIViewController(context: Context) -> UIImagePickerController {
        let p = UIImagePickerController()
        p.sourceType = .camera
        p.delegate = context.coordinator
        return p
    }

    func updateUIViewController(_ controller: UIImagePickerController, context: Context) {}

    func makeCoordinator() -> Coordinator { Coordinator(self) }

    final class Coordinator: NSObject, UINavigationControllerDelegate,
                             UIImagePickerControllerDelegate {
        let parent: CameraPicker
        init(_ parent: CameraPicker) { self.parent = parent }

        func imagePickerController(_ picker: UIImagePickerController,
                                   didFinishPickingMediaWithInfo info: [UIImagePickerController.InfoKey: Any]) {
            parent.image = info[.originalImage] as? UIImage
            parent.dismiss()
        }

        func imagePickerControllerDidCancel(_ picker: UIImagePickerController) {
            parent.dismiss()
        }
    }
}
#endif
