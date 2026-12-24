import SwiftUI
import AVFoundation
import Speech
import Vision
import WebKit
import UniformTypeIdentifiers
import CoreML

enum PictureTags {
    static var location: URL {
        FileManager.default.urls(for: .applicationSupportDirectory, in: .userDomainMask)[0]
            .appendingPathComponent("Tackhammer/PictureTags.mlmodelc")
    }
    static func predict(_ image: CGImage, at path: URL = location) throws -> [String] {
        guard FileManager.default.fileExists(atPath: path.path) else { return [] }
        let config = MLModelConfiguration()
        config.computeUnits = .all
        let model = try MLModel(contentsOf: path, configuration: config)
        guard let info = model.modelDescription.metadata[.creatorDefinedKey] as? [String:String],
              let json = info["generalTags"], let input = model.modelDescription.inputDescriptionsByName["picture"]?.imageConstraint,
              let ctx = CGContext(data:nil,width:384,height:384,bitsPerComponent:8,bytesPerRow:0,
                                  space:CGColorSpaceCreateDeviceRGB(),bitmapInfo:CGImageAlphaInfo.noneSkipLast.rawValue) else { return [] }
        let names = try JSONDecoder().decode([String].self, from: Data(json.utf8))
        ctx.setFillColor(gray:1,alpha:1)
        ctx.fill(CGRect(x:0,y:0,width:384,height:384))
        ctx.interpolationQuality = .high
        let scale = 384.0 / Double(max(image.width,image.height))
        let w = Double(image.width)*scale, h = Double(image.height)*scale
        ctx.draw(image,in:CGRect(x:(384-w)/2,y:(384-h)/2,width:w,height:h))
        guard let square = ctx.makeImage() else { return [] }
        let feature = try MLFeatureValue(cgImage:square,constraint:input,options:nil)
        let output = try model.prediction(from:MLDictionaryFeatureProvider(dictionary:["picture":feature]))
        guard let scores = output.featureValue(for:"scores")?.multiArrayValue, scores.count == names.count else { return [] }
        let candidates = names.indices.compactMap { i -> (String, Float)? in
            guard !names[i].isEmpty else { return nil }
            let score = scores[i].floatValue
            return score >= 0.40 ? (names[i].replacingOccurrences(of:"_",with:" "),score) : nil
        }.sorted { $0.1 > $1.1 }
        // Single-subject guesses are unreliable outside the training domain.
        guard candidates.count >= 5, let best = candidates.first, best.1 >= 0.8 else { return [] }
        return candidates.prefix(10).map(\.0)
    }
}

struct VoiceGate {
    private var floor: Float = -58
    private var voiced = 0
    private var quiet = 0
    private(set) var heard = false
    // 100 ms samples. Require sustained speech, then a natural pause.
    mutating func sample(_ power: Float) -> Bool {
        let threshold = max(-48, min(-26, floor + (heard ? 7 : 12)))
        if power > threshold {
            voiced += 1
            if voiced >= 3 { heard = true }
            if voiced >= 2 { quiet = 0 }
        } else {
            floor = floor * 0.9 + power * 0.1
            voiced = 0
            quiet += 1
        }
        return heard && quiet >= 10
    }
}


struct MediaFailure: LocalizedError {
    let errorDescription: String?
    init(_ message: String) { errorDescription = message }
}

struct VisualEvidence: Identifiable, Sendable {
    let id = UUID()
    let text: String
    let labels: [String]
    let thumbnail: CGImage
    let bytes: Data
    let original: URL?
    let format: String
    var pdfPages: [String]? = nil
    func contains(_ expected: String) -> Bool {
        func normalized(_ s: String) -> String {
            s.lowercased().split(whereSeparator: \.isWhitespace).joined(separator: " ")
        }
        let query = normalized(expected)
        return !query.isEmpty && normalized(text).contains(query)
    }
    static func inspect(_ data: Data, original: URL? = nil) throws -> Self {
        guard let source = CGImageSourceCreateWithData(data as CFData, nil),
              let image = CGImageSourceCreateThumbnailAtIndex(source, 0, [
                kCGImageSourceCreateThumbnailFromImageAlways: true,
                kCGImageSourceCreateThumbnailWithTransform: true,
                kCGImageSourceThumbnailMaxPixelSize: 1600
              ] as CFDictionary) else { throw MediaFailure("Couldn’t decode the selected image.") }
        let ocr = VNRecognizeTextRequest()
        ocr.recognitionLevel = .fast
        ocr.usesLanguageCorrection = false
        let classifier = VNClassifyImageRequest()
        let handler = VNImageRequestHandler(cgImage: image)
        try? handler.perform([ocr])
        let text = (ocr.results ?? []).compactMap { $0.topCandidates(1).first?.string }.joined(separator: "\n")
        try? handler.perform([classifier])
        var labels = (classifier.results ?? []).filter { $0.confidence >= 0.3 }.prefix(5).map(\.identifier)
        if text.count < 160, let tags = try? PictureTags.predict(image) {
            labels += tags.filter { !labels.contains($0) }
        }
        let preview = CGImageSourceCreateThumbnailAtIndex(source, 0, [
            kCGImageSourceCreateThumbnailFromImageAlways:true, kCGImageSourceCreateThumbnailWithTransform:true,
            kCGImageSourceThumbnailMaxPixelSize:512
        ] as CFDictionary)
        return Self(text: String(text.prefix(12000)), labels: labels, thumbnail:preview ?? image,
                    bytes:data, original:original,
                    format:CGImageSourceGetType(source).flatMap { UTType($0 as String)?.preferredFilenameExtension } ?? "img")
    }
}

@available(macOS 26, *)
enum OfflineSpeech {
    static func stream(locale:Locale, engine:AVAudioEngine,
                       ready:@MainActor (@escaping @Sendable ()->Void)->Void,
                       update:@escaping @MainActor (String)->Void) async throws -> String {
        let module = SpeechTranscriber(locale:locale,transcriptionOptions:[],reportingOptions:[.volatileResults],attributeOptions:[])
        let analyzer = SpeechAnalyzer(modules:[module])
        let node = engine.inputNode
        let native = node.outputFormat(forBus:0)
        guard native.sampleRate > 0, native.channelCount > 0,
              let format = await SpeechAnalyzer.bestAvailableAudioFormat(compatibleWith:[module]),
              let converter = AVAudioConverter(from:native,to:format) else { throw MediaFailure("No compatible microphone.") }
        let (input,sink) = AsyncStream<AnalyzerInput>.makeStream(bufferingPolicy:.bufferingNewest(40))
        let (levels,meter) = AsyncStream<Float>.makeStream(bufferingPolicy:.bufferingNewest(8))
        await ready({ meter.finish() })
        try await analyzer.start(inputSequence:input)
        let text = Task {
            var confirmed = "", last = ""
            for try await item in module.results {
                let part = String(item.text.characters)
                last = confirmed + part
                if item.isFinal { confirmed = last }
                await update(last)
            }
            return last.trimmingCharacters(in:.whitespacesAndNewlines)
        }
        let inputSize = AVAudioFrameCount(native.sampleRate/10)
        node.installTap(onBus:0,bufferSize:inputSize,format:native) { samples,_ in
            guard let channel = samples.floatChannelData?[0],samples.frameLength > 0 else { return }
            var energy:Float = 0
            for i in 0..<Int(samples.frameLength) { energy += channel[i]*channel[i] }
            meter.yield(10*log10(max(1e-10,energy/Float(samples.frameLength))))
            let capacity = AVAudioFrameCount(ceil(Double(samples.frameLength)*format.sampleRate/native.sampleRate))+32
            guard let converted = AVAudioPCMBuffer(pcmFormat:format,frameCapacity:capacity) else { return }
            var used = false
            var error:NSError?
            converter.convert(to:converted,error:&error) { _,status in
                if used { status.pointee = .noDataNow; return nil }
                used = true
                status.pointee = .haveData
                return samples
            }
            if error == nil && converted.frameLength > 0 { sink.yield(AnalyzerInput(buffer:converted)) }
        }
        let timeout = Task {
            try await Task.sleep(for:.seconds(60))
            meter.finish()
        }
        defer {
            timeout.cancel()
            engine.stop()
            node.removeTap(onBus:0)
            meter.finish()
            sink.finish()
            text.cancel()
        }
        try Task.checkCancellation()
        try engine.start()
        var gate = VoiceGate()
        for await power in levels {
            if !engine.isRunning || gate.sample(power) { break }
        }
        engine.stop()
        sink.finish()
        try Task.checkCancellation()
        try await analyzer.finalizeAndFinishThroughEndOfInput()
        let transcript = try await text.value
        guard !transcript.isEmpty, gate.heard else { throw MediaFailure("No speech detected. Try again.") }
        return transcript
    }

    static func locale() async throws -> Locale {
        let installed = await SpeechTranscriber.installedLocales
        guard let match = installed.first(where: { $0.identifier == Locale.current.identifier })
            ?? installed.first(where: { $0.language.languageCode == Locale.current.language.languageCode })
        else { throw MediaFailure("No local speech model for your language. Install it in macOS Dictation settings.") }
        return match
    }
    static func transcribe(_ url: URL, locale: Locale) async throws -> String {
        let module = SpeechTranscriber(locale: locale, transcriptionOptions: [], reportingOptions: [], attributeOptions: [])
        let analyzer = SpeechAnalyzer(modules: [module])
        let input = try AVAudioFile(forReading: url)
        let reader = Task {
            var result = ""
            for try await item in module.results { result += String(item.text.characters) }
            return result.trimmingCharacters(in: .whitespacesAndNewlines)
        }
        defer { reader.cancel() }
        try await analyzer.start(inputAudioFile: input, finishAfterFile: true)
        let transcript = try await reader.value
        guard !transcript.isEmpty else { throw MediaFailure("No speech detected. Try again.") }
        return transcript
    }
}

@MainActor
final class LocalMedia: ObservableObject {
    var sessionOwner: UUID?
    @Published var jump: PDFJump?
    @Published var evidence: VisualEvidence?
    @Published var conversation = false
    @Published var status = ""
    @Published var recording = false
    @Published var spokenReplies = false
    @Published var error: String?
    private var finishSpeech:(@Sendable ()->Void)?
    @Published var liveText = ""
    private var listening:AVAudioEngine?
    private var spokenPrefix = ""
    private var recorder: AVAudioRecorder?
    private var operation: Task<Void, Never>?
    private var token = UUID()
    private lazy var speaker = AVSpeechSynthesizer()
    private var voiceTurn: UUID?

    func reset() {
        token = UUID()
        operation?.cancel()
        finishSpeech?()
        finishSpeech = nil
        listening?.stop()
        listening = nil
        liveText = ""
        spokenPrefix = ""
        recorder?.stop()
        recorder?.deleteRecording()
        recorder = nil
        recording = false
        evidence = nil
        error = nil
        status = ""
        conversation = false
        spokenReplies = false
        voiceTurn = nil
        if speaker.isSpeaking { speaker.stopSpeaking(at: .immediate) }
    }

    func markTurn(_ id: UUID) {
        spokenPrefix = ""
        voiceTurn = spokenReplies ? id : nil
    }

    func speakPartial(_ partial:String) {
        guard conversation, spokenReplies, voiceTurn != nil, !recording,
              partial.hasPrefix(spokenPrefix), !partial.contains("```") else { return }
        let rest = String(partial.dropFirst(spokenPrefix.count))
        guard let boundary = rest.range(of:#"[.!?]\s+"#,options:.regularExpression) else { return }
        let phrase = String(rest[..<boundary.upperBound])
        guard !phrase.trimmingCharacters(in:.whitespacesAndNewlines).isEmpty else { return }
        spokenPrefix += phrase
        speak(phrase)
    }

    private func speak(_ phrase:String) {
        let line = AVSpeechUtterance(string:String(phrase.prefix(600)))
        line.voice = AVSpeechSynthesisVoice(language:Locale.current.language.languageCode?.identifier ?? "en")
        line.rate = AVSpeechUtteranceDefaultSpeechRate * 1.03
        speaker.speak(line)
    }

    func interrupt() {
        speaker.stopSpeaking(at:.immediate)
        voiceTurn = nil
        spokenPrefix = ""
        operation?.cancel()
        token = UUID()
    }

    func reply(_ id: UUID, _ answer: String?, resume: (() -> Void)? = nil) {
        guard id == voiceTurn, spokenReplies, !recording, let answer else { return }
        voiceTurn = nil
        let summary = answer.components(separatedBy: "```")[0].trimmingCharacters(in: .whitespacesAndNewlines)
        guard !summary.isEmpty else { reset(); return }
        let remainder = summary.hasPrefix(spokenPrefix) ? String(summary.dropFirst(spokenPrefix.count)) : summary
        if !summary.hasPrefix(spokenPrefix) { speaker.stopSpeaking(at:.immediate) }
        spokenPrefix = ""
        if !remainder.isEmpty { speak(remainder) }
        guard conversation, let resume else { return }
        let current = token
        operation = Task {
            try? await Task.sleep(for:.milliseconds(300))
            while token == current && speaker.isSpeaking {
                try? await Task.sleep(for:.milliseconds(100))
            }
            try? await Task.sleep(for:.milliseconds(250))
            if current == token && conversation { resume() }
        }
    }

    func inspect(file: URL? = nil, page: WKWebView? = nil) {
        guard status.isEmpty else { return }
        let current = token
        evidence = nil
        status = file?.pathExtension.lowercased() == "pdf" ? "Reading PDF…" : (page == nil ? "Looking at your picture…" : "Looking at the page…")
        operation = Task { [self] in
            defer { if current == token { status = "" } }
            do {
                var snapshot: Data?
                if let page {
                    guard !page.isLoading, page.bounds.width > 0 else { throw MediaFailure("Wait for the page to finish loading.") }
                    let address = page.url
                    let config = WKSnapshotConfiguration()
                    config.afterScreenUpdates = true
                    config.snapshotWidth = NSNumber(value: min(page.bounds.width, 1600))
                    let image = try await page.takeSnapshot(configuration: config)
                    guard address == page.url, !page.isLoading else { throw MediaFailure("Page changed. Capture again.") }
                    if let cg = image.cgImage(forProposedRect:nil,context:nil,hints:nil) {
                        snapshot = NSBitmapImageRep(cgImage:cg).representation(using:.png,properties:[:])
                    }
                }
                let report: @Sendable (Int,Int) -> Void = { [weak self] i,n in
                    Task { @MainActor in
                        if let self, current == self.token, self.status.hasPrefix("Reading PDF") {
                            self.status = "Reading PDF · page \(i) of \(n)"
                        }
                    }
                }
                let work = Task.detached(priority: .userInitiated) { [snapshot] in
                    if let file {
                        let info = try file.resourceValues(forKeys: [.fileSizeKey,.isRegularFileKey,.isUbiquitousItemKey,.ubiquitousItemDownloadingStatusKey])
                        guard info.isRegularFile == true, (info.fileSize ?? Int.max) <= 24*1024*1024,
                              info.ubiquitousItemDownloadingStatus != .notDownloaded else {
                            throw MediaFailure("Choose a downloaded image or PDF up to 24 MB.")
                        }
                        let data = try Data(contentsOf:file)
                        if file.pathExtension.lowercased() == "pdf" {
                            return try VisualEvidence.pdf(data,file:file,progress:report)
                        }
                        return try VisualEvidence.inspect(data,original:file)
                    }
                    guard let snapshot else { throw MediaFailure("No image available.") }
                    return try VisualEvidence.inspect(snapshot)
                }
                let result = try await withTaskCancellationHandler(operation:{ try await work.value },onCancel:{ work.cancel() })
                if current == token {
                    guard !result.text.isEmpty || !result.labels.isEmpty else {
                        throw MediaFailure("Couldn’t recognize details in this picture.")
                    }
                    evidence = result
                }
            } catch { if current == token { if conversation { reset() }; self.error = error.localizedDescription } }
        }
    }

    func dictate(_ insert: @escaping (String) -> Void) {
        if recording { recorder?.stop(); finishSpeech?(); return }
        guard status.isEmpty else { return }
        guard #available(macOS 26, *) else { reset(); error = "Local dictation requires macOS 26 or later."; return }
        speaker.stopSpeaking(at: .immediate)
        let current = token
        status = "Getting ready to listen…"
        operation = Task {
            defer { if current == token { recorder = nil; recording = false; status = "" } }
            do {
                let language = try await OfflineSpeech.locale()
                try Task.checkCancellation()
                guard await AVCaptureDevice.requestAccess(for: .audio) else {
                    throw MediaFailure("Allow microphone access in System Settings to dictate.")
                }
                try Task.checkCancellation()
                if conversation {
                    let engine = AVAudioEngine()
                    listening = engine
                    recording = true
                    status = "Listening · pause to send"
                    let text = try await OfflineSpeech.stream(locale:language,engine:engine,ready:{ [weak self] end in
                        if self?.token == current { self?.finishSpeech = end } else { end() }
                    }) { [weak self] words in
                        if self?.token == current { self?.liveText = words }
                    }
                    if token == current {
                        listening = nil
                        liveText = ""
                        recording = false
                        insert(text)
                    }
                    return
                }
                let dir = FileManager.default.temporaryDirectory.appendingPathComponent(UUID().uuidString)
                try FileManager.default.createDirectory(at: dir, withIntermediateDirectories: false, attributes: [.posixPermissions: 0o700])
                defer { try? FileManager.default.removeItem(at: dir) }
                let url = dir.appendingPathComponent("voice.caf")
                let mic = try AVAudioRecorder(url: url, settings: [AVFormatIDKey:kAudioFormatLinearPCM,AVSampleRateKey:16000,AVNumberOfChannelsKey:1,AVLinearPCMBitDepthKey:16])
                mic.isMeteringEnabled = true
                guard mic.record(forDuration: 45) else { throw MediaFailure("Couldn’t start the microphone.") }
                recorder = mic
                recording = true
                status = conversation ? "Listening · pause to send" : "Dictating · pause to finish"
                var gate = VoiceGate()
                while mic.isRecording {
                    try await Task.sleep(for: .milliseconds(100))
                    mic.updateMeters()
                    if gate.sample(mic.averagePower(forChannel: 0)) { mic.stop() }
                }
                if !gate.heard { throw MediaFailure("No speech detected.") }
                try Task.checkCancellation()
                recording = false
                status = "Transcribing on this Mac…"
                let text = try await OfflineSpeech.transcribe(url, locale: language)
                if current == token {
                    status = ""
                    recorder = nil
                    insert(text)
                }
            } catch { if current == token { if conversation { reset() }; self.error = error.localizedDescription } }
        }
    }
}

// Keep binary data out of sessions.json and never delete the user's source file.
struct ChatPicture: Codable, Identifiable, Sendable {
    let id: UUID
    let original: URL?
    let format: String
    let size: Int
    var searchText:String? = nil
    var generatedName: String? = nil
    var pageCount: Int? = nil
    var isPDF: Bool { format == "pdf" }

    private func directory(_ history: URL) -> URL {
        history.deletingLastPathComponent().appendingPathComponent("Pictures").appendingPathComponent(id.uuidString)
    }

    func file(_ history: URL) -> URL {
        let ext = format.allSatisfy { $0.isLetter || $0.isNumber } ? format : "img"
        return directory(history).appendingPathComponent("Picture." + ext)
    }

    static func generated(_ bytes:Data,seed:UInt32,history:URL) throws -> ChatPicture {
        guard let source = CGImageSourceCreateWithData(bytes as CFData,nil),
              let image = CGImageSourceCreateImageAtIndex(source,0,nil),
              image.width == 512, image.height == 512 else { throw MediaFailure("Invalid image output.") }
        let evidence = VisualEvidence(text:"",labels:[],thumbnail:image,bytes:bytes,original:nil,format:"png")
        var picture = try save(evidence,beside:history)
        picture.generatedName = "Tackhammer-\(seed).png"
        return picture
    }

    var title: String { generatedName ?? original?.lastPathComponent ?? "Browser capture." + format }

    func locate(_ history: URL) -> URL? {
        if let original, original.isFileURL, FileManager.default.fileExists(atPath:original.path) { return original }
        return FileManager.default.fileExists(atPath:file(history).path) ? file(history) : nil
    }

    static func save(_ evidence: VisualEvidence, beside history: URL) throws -> ChatPicture {
        var item = ChatPicture(id:UUID(), original:evidence.original, format:evidence.format, size:evidence.bytes.count, pageCount:evidence.pdfPages?.count)
        try FileManager.default.createDirectory(at:item.directory(history),withIntermediateDirectories:true,
                                                attributes:[.posixPermissions:0o700])
        do {
            try evidence.bytes.write(to:item.file(history),options:.atomic)
            let preview = NSBitmapImageRep(cgImage:evidence.thumbnail)
            try preview.representation(using:.png,properties:[:])?.write(to:item.directory(history).appendingPathComponent("preview.png"))
            if let pages = evidence.pdfPages { try JSONEncoder().encode(pages).write(to:item.indexURL(history),options:.atomic) }
            if evidence.pdfPages == nil { item.searchText = String((evidence.labels.joined(separator:" ") + " " + evidence.text).prefix(1800)) }
            return item
        } catch {
            try? item.remove(from:history)
            throw error
        }
    }

    func remove(from history: URL) throws {
        let folder = directory(history)
        guard FileManager.default.fileExists(atPath:folder.path) else { return }
        let parent = history.deletingLastPathComponent().resolvingSymlinksInPath()
        guard folder.resolvingSymlinksInPath().path == parent.appendingPathComponent("Pictures").appendingPathComponent(id.uuidString).path else {
            throw MediaFailure("Unexpected attachment location.")
        }
        try FileManager.default.removeItem(at:folder)
    }

    func export(_ history: URL, to destination: URL) throws {
        let bytes = try Data(contentsOf:file(history))
        try bytes.write(to:destination,options:.atomic)
    }

    func load(_ history: URL, large: Bool) -> CGImage? {
        let preview = directory(history).appendingPathComponent("preview.png")
        if !large, let source = CGImageSourceCreateWithURL(preview as CFURL,nil),
           let image = CGImageSourceCreateImageAtIndex(source,0,nil) { return image }
        guard let source = CGImageSourceCreateWithURL(file(history) as CFURL,nil) else { return nil }
        return CGImageSourceCreateThumbnailAtIndex(source,0,[
            kCGImageSourceCreateThumbnailFromImageAlways:true,
            kCGImageSourceCreateThumbnailWithTransform:true,
            kCGImageSourceThumbnailMaxPixelSize:large ? 4096 : 512
        ] as CFDictionary)
    }
}

@MainActor private final class PictureDisplay: ObservableObject {
    @Published var preview: CGImage?
    @Published var showing = false
    @Published var unavailable = false
    @Published var zoom = 1.0
    @Published var problem: String?
}

struct ChatPictureCard: View {
    let picture: ChatPicture
    let history: URL
    let showPicture: () -> Void
    private func open() {
        if picture.isPDF { display.showing = true }
        else { showPicture() }
    }
    @StateObject private var display = PictureDisplay()

    private func save() {
        let panel = NSSavePanel()
        panel.nameFieldStringValue = picture.title
        panel.directoryURL = FileManager.default.urls(for:.downloadsDirectory,in:.userDomainMask).first
        if let type = UTType(filenameExtension:picture.format) { panel.allowedContentTypes = [type] }
        guard panel.runModal() == .OK, let destination = panel.url else { return }
        do { try picture.export(history,to:destination) }
        catch { display.problem = error.localizedDescription }
    }

    private func reveal() {
        guard let url = picture.locate(history) else { display.problem = "The picture is no longer available."; return }
        NSWorkspace.shared.activateFileViewerSelecting([url])
    }

    private func copyImage() {
        if picture.isPDF {
            NSPasteboard.general.clearContents()
            NSPasteboard.general.writeObjects([picture.file(history) as NSURL])
            return
        }
        guard let image = NSImage(contentsOf:picture.file(history)) else { display.problem = "Couldn’t copy this picture."; return }
        NSPasteboard.general.clearContents()
        NSPasteboard.general.writeObjects([image])
    }

    private var actions: some View {
        HStack(spacing:10) {
            Button(action:copyImage) { Image(systemName:"doc.on.doc") }.help(picture.isPDF ? "Copy PDF" : "Copy image").accessibilityLabel(picture.isPDF ? "Copy PDF" : "Copy image")
            Button(action:save) { Image(systemName:"arrow.down.circle") }.help(picture.isPDF ? "Save PDF as…" : "Save image as…").accessibilityLabel(picture.isPDF ? "Save PDF as" : "Save image as")
            Button(action:reveal) { Image(systemName:"folder") }.help("Show in Finder").accessibilityLabel("Show in Finder")
        }.buttonStyle(.plain)
    }

    private func loadThumbnail() async {
        let item = picture, url = history
        let image = await Task.detached(priority:.userInitiated) { item.load(url,large:false) }.value
        guard !Task.isCancelled else { return }
        display.preview = image
        display.unavailable = image == nil
    }

    var body: some View {
        VStack(alignment:.leading,spacing:7) {
            Button(action:open) {
                if let image = display.preview {
                    Image(decorative:image,scale:2).resizable().scaledToFit()
                        .frame(maxWidth:picture.generatedName == nil ? 264 : 360,maxHeight:picture.generatedName == nil ? 200 : 360).clipShape(RoundedRectangle(cornerRadius:10))
                } else if display.unavailable {
                    Label(picture.isPDF ? "Attachment unavailable" : "Picture unavailable",systemImage:"photo").foregroundStyle(.secondary)
                } else { ProgressView().frame(height:92) }
            }.buttonStyle(.plain).accessibilityLabel("Open " + picture.title)
                .help(picture.isPDF ? "Open PDF" : "Open image viewer")
            HStack(spacing:8) {
                Button(action:open) { Image(systemName:"arrow.up.left.and.arrow.down.right") }
                    .buttonStyle(.plain).help("Enlarge").accessibilityLabel(picture.isPDF ? "Open PDF" : "Enlarge picture")
                if let pages = picture.pageCount {
                    Text("PDF · \(pages)p").font(.caption2.bold()).foregroundStyle(.red)
                }
                Text(verbatim:picture.title).font(.caption).lineLimit(1).truncationMode(.middle)
                Spacer(minLength:0)
                actions
            }.foregroundStyle(.secondary)
        }.frame(maxWidth:picture.generatedName == nil ? 264 : 360,alignment:.leading)
        .contextMenu {
            Button("Enlarge",action:open)
            Button("Open in Preview") { NSWorkspace.shared.open([picture.file(history)],withApplicationAt:URL(fileURLWithPath:"/System/Applications/Preview.app"),configuration:.init()) }
            Divider()
            Button(picture.isPDF ? "Copy PDF" : "Copy image",action:copyImage)
            Button(picture.isPDF ? "Save PDF as…" : "Save image as…",action:save)
            Button("Show in Finder",action:reveal)
        }
        .task(id:picture.id) { await loadThumbnail() }
        .sheet(isPresented:$display.showing,onDismiss:{ display.zoom = 1 }) {
            viewer
        }
        .alert("Attachment",isPresented:Binding(get:{ display.problem != nil },set:{ if !$0 { display.problem = nil } })) {
            Button("OK") { display.problem = nil }
        } message: { Text(display.problem ?? "") }
    }

    private var viewer: some View {
        VStack(spacing:12) {
            HStack {
                Text(verbatim:picture.title).font(.headline).lineLimit(1).truncationMode(.middle)
                Text(ByteCountFormatter.string(fromByteCount:Int64(picture.size),countStyle:.file)).foregroundStyle(.secondary)
                Spacer()
                Button { display.zoom /= 1.5 } label: { Image(systemName:"minus.magnifyingglass") }.disabled(display.zoom <= 1)
                Button("Fit") { display.zoom = 1 }
                Button { display.zoom *= 1.5 } label: { Image(systemName:"plus.magnifyingglass") }.disabled(display.zoom >= 6)
                Divider().frame(height:18)
                actions
                Button("Done") { display.showing = false }.keyboardShortcut(.cancelAction)
            }
            ChatPDFView(url:picture.file(history),zoom:display.zoom)
        }.padding(16).frame(width:min(940,(NSScreen.main?.visibleFrame.width ?? 1000)*0.85),
                             height:min(750,(NSScreen.main?.visibleFrame.height ?? 800)*0.8))
    }
}
import PDFKit

// Inspect image XObjects that are actually painted, including those inside Form XObjects.
private final class PDFPictures {
    var tags: [String] = []
    var visited = Set<CGPDFStreamRef>()
    var depth = 0
    var hasImages = false
    var count = 0

    func scan(_ content: CGPDFContentStreamRef) {
        guard depth < 8, let ops = CGPDFOperatorTableCreate() else { return }
        defer { CGPDFOperatorTableRelease(ops) }
        CGPDFOperatorTableSetCallback(ops, "Do") { scanner, info in
            guard let info else { return }
            let collector = Unmanaged<PDFPictures>.fromOpaque(info).takeUnretainedValue()
            var name: UnsafePointer<CChar>?
            var stream: CGPDFStreamRef?
            var kind: UnsafePointer<CChar>?
            let parent = CGPDFScannerGetContentStream(scanner)
            guard CGPDFScannerPopName(scanner, &name), let name,
                  let obj = CGPDFContentStreamGetResource(parent, "XObject", name),
                  CGPDFObjectGetValue(obj, .stream, &stream), let stream,
                  collector.visited.insert(stream).inserted,
                  let dict = CGPDFStreamGetDictionary(stream),
                  CGPDFDictionaryGetName(dict,"Subtype",&kind), let kind else { return }
            switch String(cString:kind) {
            case "Form":
                var resources: CGPDFDictionaryRef?
                CGPDFDictionaryGetDictionary(dict,"Resources",&resources)
                if let resources {
                    let child = CGPDFContentStreamCreateWithStream(stream,resources,parent)
                    defer { CGPDFContentStreamRelease(child) }
                    collector.scan(child)
                }
            case "Image":
                collector.hasImages = true
                autoreleasepool { collector.read(stream,dict) }
            default: break
            }
        }
        let scanner = CGPDFScannerCreate(content,ops,Unmanaged.passUnretained(self).toOpaque())
        defer { CGPDFScannerRelease(scanner) }
        depth += 1
        defer { depth -= 1 }
        CGPDFScannerScan(scanner)
    }

    private func read(_ stream: CGPDFStreamRef, _ dict: CGPDFDictionaryRef) {
        var w = 0, h = 0, bits = 0
        guard CGPDFDictionaryGetInteger(dict,"Width",&w), CGPDFDictionaryGetInteger(dict,"Height",&h),
              w >= 80, h >= 80, w <= 16000, h <= 16000, w*h <= 24000000 else { return }
        var format = CGPDFDataFormat.raw
        guard let data = CGPDFStreamCopyData(stream,&format) else { return }
        let image: CGImage?
        if format == .raw {
            var space: UnsafePointer<CChar>?
            guard CGPDFDictionaryGetInteger(dict,"BitsPerComponent",&bits), bits == 8,
                  CGPDFDictionaryGetName(dict,"ColorSpace",&space), let space,
                  let provider = CGDataProvider(data:data) else { return }
            let colors: CGColorSpace
            switch String(cString:space) {
            case "DeviceRGB": colors = CGColorSpaceCreateDeviceRGB()
            case "DeviceGray": colors = CGColorSpaceCreateDeviceGray()
            default: return
            }
            let stride = w * colors.numberOfComponents
            guard CFDataGetLength(data) == h * stride else { return }
            image = CGImage(width:w,height:h,bitsPerComponent:8,bitsPerPixel:8*colors.numberOfComponents,
                            bytesPerRow:stride,space:colors,bitmapInfo:[],provider:provider,decode:nil,
                            shouldInterpolate:true,intent:.defaultIntent)
        } else {
            guard let source = CGImageSourceCreateWithData(data,nil) else { return }
            image = CGImageSourceCreateThumbnailAtIndex(source,0,[
                kCGImageSourceCreateThumbnailFromImageAlways:true,kCGImageSourceThumbnailMaxPixelSize:768
            ] as CFDictionary)
        }
        if let image { classify(image) }
    }

    func classify(_ image:CGImage) {
        count += 1
        let general = VNClassifyImageRequest()
        try? VNImageRequestHandler(cgImage:image).perform([general])
        let labels = (general.results ?? []).filter { $0.confidence >= 0.45 }.prefix(3).map(\.identifier)
        let booru = (try? PictureTags.predict(image)) ?? []
        // A monochrome text scan can otherwise trigger unrelated illustration tags.
        if (labels + booru).contains(where: { ["document","text","monochrome","greyscale","english text"].contains($0) }) {
            let text = VNRecognizeTextRequest()
            text.recognitionLevel = .fast
            try? VNImageRequestHandler(cgImage:image).perform([text])
            if (text.results ?? []).contains(where:{ ($0.topCandidates(1).first?.string.count ?? 0) >= 12 }) { return }
        }
        for label in labels + booru where !tags.contains(label) && tags.count < 24 { tags.append(label) }
    }
}

extension VisualEvidence {
    static func pdf(_ data: Data, file: URL, progress: (Int,Int) -> Void) throws -> VisualEvidence {
        guard let document = PDFDocument(data:data), !document.isLocked, document.pageCount > 0 else {
            throw MediaFailure("This PDF is locked, empty or unreadable.")
        }
        var pages = [String]()
        var first: CGImage?
        var total = 0
        var images = 0
        var scans = 0
        for i in 0..<document.pageCount {
            try Task.checkCancellation()
            progress(i+1,document.pageCount)
            try autoreleasepool {
                guard let page = document.page(at:i), let ref = page.pageRef else {
                    throw MediaFailure("Couldn’t open page \(i+1).")
                }
                let pictures = PDFPictures()
                let content = CGPDFContentStreamCreateWithPage(ref)
                defer { CGPDFContentStreamRelease(content) }
                pictures.scan(content)
                var text = (page.string ?? "").trimmingCharacters(in:.whitespacesAndNewlines)
                let scan = text.count < 48 || pictures.hasImages
                if i == 0 || scan {
                    let bounds = page.bounds(for:.cropBox)
                    let side = max(bounds.width,bounds.height)
                    guard side.isFinite, side > 0 else { throw MediaFailure("Invalid PDF page size.") }
                    func render(_ edge: CGFloat) -> CGImage? {
                        let size = CGSize(width:max(1,bounds.width/side*edge),height:max(1,bounds.height/side*edge))
                        return page.thumbnail(of:size,for:.cropBox).cgImage(forProposedRect:nil,context:nil,hints:nil)
                    }
                    if i == 0 { first = render(512) }
                    if scan, let bitmap = render(1600) {
                        let ocr = VNRecognizeTextRequest()
                        ocr.recognitionLevel = .fast
                        ocr.usesLanguageCorrection = false
                        try? VNImageRequestHandler(cgImage:bitmap).perform([ocr])
                        let existing = text.lowercased()
                        let extra = (ocr.results ?? []).compactMap { $0.topCandidates(1).first?.string }
                            .filter { !$0.isEmpty && !existing.contains($0.lowercased()) }
                        if !extra.isEmpty { scans += 1; text += "\n" + extra.joined(separator:"\n") }
                        if pictures.count == 0 && (pictures.hasImages || text.isEmpty) { pictures.classify(bitmap) }
                    }
                }
                images += pictures.count
                if !pictures.tags.isEmpty { text += "\nPossible image tags: " + pictures.tags.joined(separator:", ") }
                total += text.utf8.count
                guard total <= 1_500_000 else { throw MediaFailure("Too much text for one attachment. Split the PDF into smaller documents.") }
                pages.append(text.trimmingCharacters(in:.whitespacesAndNewlines))
            }
        }
        guard let first else { throw MediaFailure("Couldn’t render the PDF cover.") }
        var details = ["\(pages.count) " + (pages.count == 1 ? "page" : "pages")]
        if scans > 0 { details.append("OCR on \(scans)") }
        if images > 0 { details.append("\(images) " + (images == 1 ? "image" : "images")) }
        return Self(text:String(pages.joined(separator:"\n").prefix(12000)),labels:details,
                    thumbnail:first,bytes:data,original:file,format:"pdf",pdfPages:pages)
    }
}

struct ChatPDFView: NSViewRepresentable {
    var page: Int = 1
    let url: URL
    let zoom: CGFloat
    func makeNSView(context: Context) -> PDFView {
        let view = PDFView()
        view.displayMode = .singlePageContinuous
        view.document = PDFDocument(url:url)
        view.autoScales = true
        let destination = page
        DispatchQueue.main.async { Self.navigate(view,to:destination) }
        return view
    }
    static func navigate(_ view: PDFView,to page:Int) {
        guard page > 0, let target = view.document?.page(at:page-1) else { return }
        view.layoutSubtreeIfNeeded()
        view.go(to:target)
    }
    func updateNSView(_ view:PDFView,context:Context) {
        if zoom == 1 { view.autoScales = true }
        else { view.autoScales = false; view.scaleFactor = view.scaleFactorForSizeToFit * zoom }
    }
}

extension ChatPicture {
    private func indexURL(_ history: URL) -> URL {
        directory(history).appendingPathComponent("pages-v1.json")
    }

    func indexedPages(_ history: URL) throws -> [String] {
        guard isPDF, FileManager.default.fileExists(atPath:file(history).path) else {
            throw MediaFailure("This PDF is unavailable.")
        }
        if let data = try? Data(contentsOf:indexURL(history)),
           let pages = try? JSONDecoder().decode([String].self,from:data), pages.count == pageCount {
            return pages
        }
        let url = file(history)
        let evidence = try VisualEvidence.pdf(Data(contentsOf:url),file:url) { _,_ in }
        guard let pages = evidence.pdfPages else { throw MediaFailure("Couldn’t read the saved PDF.") }
        try? JSONEncoder().encode(pages).write(to:indexURL(history),options:.atomic)
        return pages
    }
}

struct PDFMatch: Sendable {
    let document: UUID
    let pages: [String]
    let selected: [Int]

    static func terms(_ text:String) -> Set<String> {
        let stop = Set("what when where who how which why can could would should did does doing the this that with there these those from and about for are any was you your have has pdf document please tell find search show give more much many page pages file does say says will".split(separator:" ").map(String.init))
        return Set(text.lowercased().split { !$0.isLetter && !$0.isNumber }.map(String.init).filter { $0.count >= 3 || Int($0) != nil }).subtracting(stop)
    }

    static func search(_ question:String, documents:[ChatPicture], history:URL, recent:UUID?, prior:[Int]) throws -> PDFMatch? {
        let q = question.lowercased()
        let explicit = q.range(of:#"\b(pdf|document|attachment|page[s]? \d+)\b"#,options:.regularExpression) != nil
        let named = documents.filter { q.contains($0.title.lowercased()) }
        let terms = terms(q)
        let requested = q.firstMatch(of:#/\b(?:page|p\.)\s*(\d+)\b/#).flatMap { Int($0.1) }
        let follow = recent != nil && ((terms.isEmpty && q.range(of:#"^(what|which|who|where|when|how|why|more|and)\b"#,options:.regularExpression) != nil) || q.range(of:#"\b(it|they|that|those|this|them|its|he|she|their|then)\b|^(and |what about |how about )"#,options:.regularExpression) != nil)
        var best: (Int,PDFMatch)?
        var failed = false
        for doc in named.isEmpty ? documents : named {
            guard let pages = try? doc.indexedPages(history) else { failed = true; continue }
            if let n = requested, n <= 0 || n > pages.count { continue }
            let active = recent == doc.id
            let hits = pages.indices.compactMap { i -> (Int,Int)? in
                guard !pages[i].isEmpty, requested == nil || requested == i+1 else { return nil }
                let count = terms.intersection(Self.terms(pages[i])).count
                let score = count * 10 + (active && follow && prior.contains(i+1) ? 3 : 0)
                return score > 0 || requested != nil ? (i,score) : nil
            }.sorted { $0.1 == $1.1 ? $0.0 < $1.0 : $0.1 > $1.1 }
            let score = (hits.first?.1 ?? 0) + (active ? 1 : 0)
            guard explicit || !named.isEmpty || (active && follow) || score >= (terms.count > 2 ? 20 : 10) else { continue }
            if let best, best.0 >= score { continue }
            var selected = hits.prefix(5).map { $0.0+1 }
            if requested == nil && q.range(of:#"summar|overview|every page|page.by.page|exhaustive|comprehensive|in depth|deep review|full review|all sections|entire text"#,options:.regularExpression) != nil { selected = [] }
            if requested != nil && hits.isEmpty { continue }
            let subset = pages.enumerated().map { selected.isEmpty || selected.contains($0.offset+1) ? $0.element : "" }
            best = (score,PDFMatch(document:doc.id,pages:subset,selected:selected))
        }
        if best == nil && (explicit || !named.isEmpty || follow) {
            throw MediaFailure(failed ? "Couldn’t read the saved PDF." : "That page isn’t available in the attached PDFs.")
        }
        return best?.1
    }
}

struct PDFLinks {
    let picture: ChatPicture
    let selected: [Int]
    func allows(_ page:Int) -> Bool {
        page > 0 && page <= (picture.pageCount ?? 0) && (selected.isEmpty || selected.contains(page))
    }
    func linked(_ text:String) -> String {
        text.replacing(#/(?i)\b(?:pages?|pp?\.)\s*(\d+)\b/#) { match in
            guard let page = Int(match.1), allows(page) else { return String(match.0) }
            return "[\(match.0)](tackhammer-pdf://page/\(page))"
        }
    }
}

struct PDFJump: Identifiable {
    let id = UUID()
    let picture: ChatPicture
    let page: Int
}

struct PDFReader: View {
    let jump: PDFJump
    let history: URL
    @Environment(\.dismiss) var dismiss
    var body: some View {
        VStack {
            HStack {
                Text(verbatim:jump.picture.title).lineLimit(1).truncationMode(.middle)
                Spacer()
                Button("Done") { dismiss() }.keyboardShortcut(.cancelAction)
            }
            ChatPDFView(page:jump.page,url:jump.picture.file(history),zoom:1)
        }.padding().frame(minWidth:540,idealWidth:750,minHeight:450,idealHeight:720)
    }
}

enum Palette {
    // Reduce to a tiny sRGB buffer. Exclude transparent pixels from the mean.
    static func summary(_ image:CGImage,side:Int = 64) -> [Int] {
        guard (1...256).contains(side),let space = CGColorSpace(name:CGColorSpace.sRGB),
              let ctx = CGContext(data:nil,width:side,height:side,bitsPerComponent:8,bytesPerRow:side*4,
                space:space,bitmapInfo:CGImageAlphaInfo.premultipliedLast.rawValue | CGBitmapInfo.byteOrder32Big.rawValue),
              let buffer = ctx.data else { return [] }
        ctx.interpolationQuality = .medium
        ctx.draw(image,in:CGRect(x:0,y:0,width:side,height:side))
        let bytes = buffer.assumingMemoryBound(to:UInt8.self)
        var r=0,g=0,b=0,n=0,sum=0,squares=0
        for i in stride(from:0,to:side*side*4,by:4) {
            guard bytes[i+3] >= 245 else { continue }
            let x=Int(bytes[i]),y=Int(bytes[i+1]),z=Int(bytes[i+2])
            let light = (54*x+183*y+19*z)/256
            r+=x; g+=y; b+=z; n+=1
            sum+=light; squares+=light*light
        }
        guard n>0 else { return [] }
        let mean=Double(sum)/Double(n)
        return [r/n,g/n,b/n,Int(sqrt(max(0,Double(squares)/Double(n)-mean*mean)))]
    }

    static func note(_ image:CGImage) -> String {
        let p=summary(image)
        guard p.count==4 else { return "" }
        return String(format:"Measured mean sRGB #%02X%02X%02X, luma standard deviation %d/255.",p[0],p[1],p[2],p[3])
    }
}
