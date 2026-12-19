// Talking to Jarvis: type, or hold the microphone (speech is turned into text on the phone
// when the phone can, never by an outside service), and he answers out loud. One photo at a
// time, sent only on Send and only to Claude.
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
    private let engine = AVAudioEngine()
    private var request: SFSpeechAudioBufferRecognitionRequest?
    private var task: SFSpeechRecognitionTask?
    private let recognizer = SFSpeechRecognizer()

    func start() {
        problem = ""
        SFSpeechRecognizer.requestAuthorization { status in
            Task { @MainActor in
                guard status == .authorized else {
                    self.problem = "Allow speech recognition for Jarvis in Settings."
                    return
                }
                self.begin()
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
            let req = SFSpeechAudioBufferRecognitionRequest()
            req.shouldReportPartialResults = true
            if recognizer.supportsOnDeviceRecognition { req.requiresOnDeviceRecognition = true }
            request = req
            heard = ""
            let input = engine.inputNode
            input.installTap(onBus: 0, bufferSize: 1024,
                             format: input.outputFormat(forBus: 0)) { buffer, _ in
                req.append(buffer)
            }
            engine.prepare()
            try engine.start()
            listening = true
            task = recognizer.recognitionTask(with: req) { result, _ in
                if let result {
                    Task { @MainActor in self.heard = result.bestTranscription.formattedString }
                }
            }
        } catch {
            problem = "The microphone did not start: \(error.localizedDescription)"
            stop()
        }
    }

    func stop() {
        engine.stop()
        engine.inputNode.removeTap(onBus: 0)
        request?.endAudio()
        task?.finish()
        listening = false
        try? AVAudioSession.sharedInstance().setCategory(.playback)
    }
}

struct TalkView: View {
    @EnvironmentObject var store: Store
    @StateObject private var ears = Ears()
    @State private var lines: [Line] = []
    @State private var typed = ""
    @State private var busy = false
    @State private var photo: UIImage?
    @State private var camera = false
    private let voice = AVSpeechSynthesizer()

    var body: some View {
        NavigationStack {
            VStack(spacing: 0) {
                ScrollViewReader { scroll in
                    ScrollView {
                        LazyVStack(alignment: .leading, spacing: 12) {
                            if lines.isEmpty { welcome }
                            ForEach(lines) { bubble($0).id($0.id) }
                            if busy { ProgressView().padding(.leading, 8) }
                        }
                        .padding()
                    }
                    .onChange(of: lines) { _, _ in
                        if let last = lines.last { withAnimation { scroll.scrollTo(last.id) } }
                    }
                }
                if !ears.problem.isEmpty {
                    Text(ears.problem).font(.footnote).foregroundStyle(.orange).padding(.horizontal)
                }
                bar
            }
            .navigationTitle("Jarvis")
            .toolbar {
                Button { lines = []; store.jarvis.reset() } label: {
                    Image(systemName: "square.and.pencil")
                }
                .accessibilityLabel("New conversation")
            }
            .sheet(isPresented: $camera) { CameraPicker(image: $photo) }
        }
    }

    private var welcome: some View {
        VStack(alignment: .leading, spacing: 8) {
            Text("Hello, \(store.callMe).").font(.title2.bold())
            Text(store.hasModel
                 ? "Type, or hold the microphone and talk. I keep notes on this phone."
                 : "Add a Z.ai or Claude key in Settings, and I can answer.")
                .foregroundStyle(.secondary)
        }
        .padding(.vertical, 24)
    }

    private func bubble(_ l: Line) -> some View {
        VStack(alignment: l.mine ? .trailing : .leading, spacing: 4) {
            Text(l.text)
                .padding(12)
                .background(l.mine ? Color.cyan.opacity(0.25) : Color.white.opacity(0.08),
                            in: RoundedRectangle(cornerRadius: 14))
                .textSelection(.enabled)
            if !l.note.isEmpty {
                Text(l.note).font(.caption2).foregroundStyle(.secondary)
            }
        }
        .frame(maxWidth: .infinity, alignment: l.mine ? .trailing : .leading)
    }

    private var bar: some View {
        VStack(spacing: 6) {
            if let photo {
                HStack {
                    Image(uiImage: photo).resizable().scaledToFit().frame(height: 60)
                        .clipShape(RoundedRectangle(cornerRadius: 8))
                    Text("Sent only when you press Send, only to Claude.").font(.caption)
                        .foregroundStyle(.secondary)
                    Spacer()
                    Button { self.photo = nil } label: { Image(systemName: "xmark.circle.fill") }
                        .accessibilityLabel("Remove the photo")
                }
                .padding(.horizontal)
            }
            HStack(spacing: 10) {
                Button { camera = true } label: { Image(systemName: "camera") }
                    .disabled(!UIImagePickerController.isSourceTypeAvailable(.camera))
                    .accessibilityLabel("Take a photo")
                TextField(ears.listening ? "Listening…" : "Ask Jarvis", text: $typed, axis: .vertical)
                    .lineLimit(1...4)
                    .textFieldStyle(.roundedBorder)
                    .onSubmit(send)
                Image(systemName: ears.listening ? "mic.fill" : "mic")
                    .font(.title3)
                    .foregroundStyle(ears.listening ? .red : .cyan)
                    .accessibilityLabel("Hold to talk")
                    .gesture(DragGesture(minimumDistance: 0)
                        .onChanged { _ in if !ears.listening { voice.stopSpeaking(at: .immediate); ears.start() } }
                        .onEnded { _ in
                            ears.stop()
                            if !ears.heard.isEmpty { typed = ears.heard; send() }
                        })
                Button(action: send) { Image(systemName: "arrow.up.circle.fill").font(.title2) }
                    .disabled(busy || (typed.trimmingCharacters(in: .whitespaces).isEmpty && photo == nil))
                    .accessibilityLabel("Send")
            }
            .padding()
        }
        .background(.ultraThinMaterial)
    }

    private func send() {
        let text = typed.trimmingCharacters(in: .whitespacesAndNewlines)
        guard !busy, !text.isEmpty || photo != nil else { return }
        let ask = text.isEmpty ? "What is in this photo?" : text
        let jpeg = photo?.jpegData(compressionQuality: 0.7)
        typed = ""
        photo = nil
        lines.append(Line(mine: true, text: ask, note: jpeg == nil ? "" : "with a photo"))
        busy = true
        store.refresh()
        Task {
            do {
                let turn = try await store.jarvis.ask(ask, photo: jpeg)
                var note = turn.model
                if !turn.tools.isEmpty { note += " · used " + turn.tools.joined(separator: ", ") }
                lines.append(Line(mine: false, text: turn.said, note: note))
                if store.speak { say(turn.said) }
            } catch {
                lines.append(Line(mine: false, text: "\(error)", note: "not answered"))
            }
            busy = false
        }
    }

    private func say(_ text: String) {
        try? AVAudioSession.sharedInstance().setCategory(.playback)
        let u = AVSpeechUtterance(string: text)
        u.voice = AVSpeechSynthesisVoice(language: Locale.current.identifier)
        voice.speak(u)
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
