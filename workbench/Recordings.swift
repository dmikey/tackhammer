import SwiftUI
import AVKit
import Vision
import UniformTypeIdentifiers

import IOKit.ps

enum MediaPower {
    static var conserve:Bool {
        let info = ProcessInfo.processInfo
        if info.isLowPowerModeEnabled || info.thermalState.rawValue >= ProcessInfo.ThermalState.serious.rawValue { return true }
        guard let sources = IOPSCopyPowerSourcesInfo()?.takeRetainedValue(),
              let supply = IOPSGetProvidingPowerSourceType(sources)?.takeUnretainedValue() else { return true }
        return supply as String != kIOPSACPowerValue
    }

    // A short clip predicts a small-model question. Hint to the OS without pinning weights.
    static func anticipate(resources:URL, count:Int, bytes:Int) {
        guard bytes > 0, count <= 4, !conserve, !Task.isCancelled else { return }
        let file = resources.appendingPathComponent("Runtime/model-q35/0.8B/model.safetensors")
        let fd = open(file.path,O_RDONLY | O_NOFOLLOW)
        guard fd >= 0 else { return }
        defer { close(fd) }
        var hint = radvisory(ra_offset:0,ra_count:Int32(min(bytes,16*1024*1024)))
        _ = fcntl(fd,F_RDADVISE,&hint)
    }
}

struct SceneSampler {
    private var last = [UInt8]()
    private var skipped = 0
    private(set) var periodicCheck = false

    mutating func changed(_ frame:CGImage) -> Bool {
        // Compare to the last inspected frame so slow transitions accumulate.
        guard let ctx = CGContext(data:nil,width:24,height:24,bitsPerComponent:8,bytesPerRow:96,
              space:CGColorSpaceCreateDeviceRGB(),bitmapInfo:CGImageAlphaInfo.noneSkipLast.rawValue),
              let data = ctx.data else { return true }
        ctx.interpolationQuality = .low
        ctx.draw(frame,in:CGRect(x:0,y:0,width:24,height:24))
        let pixels = data.bindMemory(to:UInt8.self,capacity:2304)
        var delta = 0, changed = 0
        periodicCheck = false
        if !last.isEmpty {
            for i in stride(from:0,to:2304,by:4) {
                var distance = 0
                for j in i..<(i+3) { distance += abs(Int(pixels[j])-Int(last[j])) }
                delta += distance
                if distance > 90 { changed += 1 }
            }
            if delta < 576*18 && changed < 12 {
                if skipped < 5 { skipped += 1; return false }
                periodicCheck = true
            }
        }
        last = Array(UnsafeBufferPointer(start:pixels,count:2304))
        skipped = 0
        return true
    }
}

struct MediaCue: Codable, Sendable, Hashable {
    let second: Double
    let text: String
    var frame: Int? = nil
    var stamp: String { Self.clock(second) }
    static func clock(_ time:Double) -> String {
        let n = max(0,Int(time))
        return n >= 3600 ? String(format:"%d:%02d:%02d",n/3600,n/60%60,n%60) : String(format:"%d:%02d",n/60,n%60)
    }
}

struct Recording: Codable, Identifiable, Sendable {
    let id: UUID
    let name: String
    let duration: Double
    let video: Bool
    let waveform: [Float]
    let count: Int

    static func directory(_ id:UUID,_ history:URL) -> URL {
        history.deletingLastPathComponent().appendingPathComponent("Recordings").appendingPathComponent(id.uuidString)
    }
    func directory(_ history:URL) -> URL { Self.directory(id,history) }
    func file(_ history:URL) -> URL {
        directory(history).appendingPathComponent("media").appendingPathExtension((name as NSString).pathExtension)
    }
    func cues(_ history:URL) throws -> [MediaCue] {
        try JSONDecoder().decode([MediaCue].self,from:Data(contentsOf:directory(history).appendingPathComponent("timeline.json")))
    }
    func transcriptReceipt(_ history:URL) -> EditResult {
        guard let timeline = try? cues(history) else {
            return EditResult(error:"Couldn’t reopen the saved transcript.")
        }
        let speech = timeline.filter { $0.frame == nil && !$0.text.trimmingCharacters(in:.whitespacesAndNewlines).isEmpty }
        guard !speech.isEmpty else { return EditResult(error:"No searchable speech was detected.") }
        let commitments = speech.filter {
            $0.text.range(of:#"(?i)\b(action items?|next steps?|follow up|assigned to|(?:i|we|they)(?: will|['’]ll| need to)|please|due by)\b"#,options:.regularExpression) != nil
        }
        let details = commitments.isEmpty ? "No explicit commitments detected." :
            "Possible action items from the transcript\n" + commitments.prefix(8).map { "• [\($0.stamp)] \(String($0.text.prefix(240)))" }.joined(separator:"\n")
        return EditResult(answer:"The transcript is searchable and ready to export (\(speech.count) speech segments).\n\n"+details,route:"Whisper")
    }
    func remove(_ history:URL) {
        let folder = directory(history)
        let expected = history.deletingLastPathComponent().resolvingSymlinksInPath().appendingPathComponent("Recordings").appendingPathComponent(id.uuidString)
        if folder.resolvingSymlinksInPath().path == expected.path { try? FileManager.default.removeItem(at:folder) }
    }

    static let extensions = ["wav","aif","aiff","m4a","mp3","aac","caf","flac","mp4","mov","m4v"]
    static func read(_ source:URL, history:URL, resources:URL, threads:Int,
                     progress:@escaping @Sendable (String)->Void) async throws -> Recording {
        guard source.isFileURL, extensions.contains(source.pathExtension.lowercased()),
              try source.resourceValues(forKeys:[.isRegularFileKey]).isRegularFile == true else {
            throw MediaFailure("Choose a local audio or video file.")
        }
        let id = UUID(), dir = directory(id,history)
        let fm = FileManager.default
        let parent = history.deletingLastPathComponent().resolvingSymlinksInPath().appendingPathComponent("Recordings")
        guard dir.resolvingSymlinksInPath().path == parent.appendingPathComponent(id.uuidString).path else {
            throw MediaFailure("Recording folder is redirected.")
        }
        try fm.createDirectory(at:dir,withIntermediateDirectories:true,attributes:[.posixPermissions:0o700])
        var keep = false
        defer { if !keep { try? fm.removeItem(at:dir) } }
        let file = dir.appendingPathComponent("media").appendingPathExtension(source.pathExtension)
        progress("Saving a private copy…")
        try fm.copyItem(at:source.resolvingSymlinksInPath(),to:file)
        try Task.checkCancellation()
        let asset = AVURLAsset(url:file, options:["AVURLAssetReferenceRestrictionsKey":AVAssetReferenceRestrictions.forbidAll.rawValue])
        let seconds = try await asset.load(.duration).seconds
        guard seconds.isFinite, seconds > 0, seconds <= 86400 else { throw MediaFailure("Choose a playable recording under 24 hours.") }
        let video = try await !asset.loadTracks(withMediaType:.video).isEmpty
        var cues = [MediaCue](), wave = [Float](repeating:0,count:100)
        if let track = try await asset.loadTracks(withMediaType:.audio).first {
            let reader = try AVAssetReader(asset:asset)
            let output = AVAssetReaderTrackOutput(track:track,outputSettings:[
                AVFormatIDKey:kAudioFormatLinearPCM,AVSampleRateKey:16000,AVNumberOfChannelsKey:1,
                AVLinearPCMBitDepthKey:16,AVLinearPCMIsFloatKey:false,AVLinearPCMIsBigEndianKey:false,
                AVLinearPCMIsNonInterleaved:false])
            guard reader.canAdd(output) else { throw MediaFailure("Can’t decode the audio track.") }
            reader.add(output)
            guard reader.startReading() else { throw reader.error ?? MediaFailure("Audio unavailable.") }
            defer { reader.cancelReading() }
            var pcm = Data(), start = 0.0, elapsed = 0.0
            func flush() async throws {
                guard !pcm.isEmpty else { return }
                progress("Transcribing · \(MediaCue.clock(elapsed)) of \(MediaCue.clock(seconds))")
                let workers = MediaPower.conserve ? min(threads,2) : threads
                var rows = try await Whisper.run(pcm,base:start,dir:dir,resources:resources,threads:workers)
                if workers > 2, let quality = rows.confidence, quality < 0.55 {
                    progress("Listening again · unclear speech near " + MediaCue.clock(start))
                    let retry = try? await Whisper.run(pcm,base:start,dir:dir,resources:resources,threads:workers,beam:3)
                    try Task.checkCancellation()
                    if let retry, (retry.confidence ?? 0) > quality + 0.02, !retry.cues.isEmpty { rows = retry }
                }
                cues.append(contentsOf:rows.cues)
                pcm.removeAll(keepingCapacity:true)
            }
            while let sample = output.copyNextSampleBuffer() {
                try Task.checkCancellation()
                guard let block = CMSampleBufferGetDataBuffer(sample) else { throw MediaFailure("Missing audio samples.") }
                let timestamp = CMSampleBufferGetPresentationTimeStamp(sample).seconds
                if pcm.isEmpty { start = timestamp.isFinite ? max(0,timestamp) : elapsed }
                let size = CMBlockBufferGetDataLength(block)
                guard size > 0 else { continue }
                var bytes = Data(count:size)
                let status = bytes.withUnsafeMutableBytes { ptr in
                    CMBlockBufferCopyDataBytes(block,atOffset:0,dataLength:size,destination:ptr.baseAddress!)
                }
                guard status == noErr else { throw MediaFailure("Invalid audio samples.") }
                let slot = min(wave.count-1,Int(elapsed/seconds*Double(wave.count)))
                bytes.withUnsafeBytes { raw in
                    for value in raw.bindMemory(to:Int16.self) { wave[slot] = max(wave[slot],abs(Float(value))/32768) }
                }
                pcm.append(bytes)
                elapsed = start + Double(pcm.count)/32000
                if pcm.count >= 120*32000 { try await flush() }
            }
            guard reader.status == .completed else { throw reader.error ?? MediaFailure("Audio was interrupted.") }
            try await flush()
        }
        if video {
            let generator = AVAssetImageGenerator(asset:asset)
            generator.appliesPreferredTrackTransform = true
            generator.maximumSize = CGSize(width:960,height:960)
            generator.requestedTimeToleranceBefore = .zero
            generator.requestedTimeToleranceAfter = CMTime(seconds:0.3,preferredTimescale:600)
            let total = min(threads <= 2 ? 12 : 30,max(1,Int(ceil(seconds/4))))
            var previous = ""
            var sampler = SceneSampler()
            for i in 0..<total {
                try Task.checkCancellation()
                progress("Looking at video frame \(i+1) of \(total)")
                let time = (Double(i)+0.5)*seconds/Double(total)
                guard let (image,actual) = try? await generator.image(at:CMTime(seconds:time,preferredTimescale:600)) else { continue }
                guard sampler.changed(image) else { continue }
                try autoreleasepool {
                    let ocr = VNRecognizeTextRequest()
                    ocr.recognitionLevel = .fast
                    let classify = VNClassifyImageRequest()
                    try? VNImageRequestHandler(cgImage:image).perform([ocr,classify])
                    let text = (ocr.results ?? []).compactMap { $0.topCandidates(1).first?.string }.joined(separator:" ")
                    let labels = (classify.results ?? []).filter { $0.confidence > 0.35 }.prefix(5).map(\.identifier)
                    let note = String(("Screen: " + (text.isEmpty ? "No recognized text" : text) +
                        (labels.isEmpty ? "" : " · Possible objects: "+labels.joined(separator:", "))).prefix(800))
                    guard actual.seconds.isFinite, !sampler.periodicCheck || note != previous else { return }
                    previous = note
                    let path = dir.appendingPathComponent("frame-\(i).jpg")
                    try NSBitmapImageRep(cgImage:image).representation(using:.jpeg,properties:[.compressionFactor:0.8])?.write(to:path)
                    cues.append(MediaCue(second:actual.seconds,text:note,frame:i))
                }
            }
        }
        try Task.checkCancellation()
        guard !cues.isEmpty else { throw MediaFailure("No speech or readable video frames found.") }
        cues.sort { $0.second < $1.second }
        try JSONEncoder().encode(cues).write(to:dir.appendingPathComponent("timeline.json"),options:.atomic)
        keep = true
        return Recording(id:id,name:source.lastPathComponent,duration:seconds,video:video,waveform:wave,count:cues.count)
    }
}

enum Whisper {
    struct Result: Decodable {
        struct Segment: Decodable {
            struct Offsets: Decodable { let from:Int }
            struct Token:Decodable { let p:Double; let text:String }
            let tokens:[Token]
            let offsets:Offsets
            let text:String
        }
        let transcription:[Segment]
    }
    static func run(_ pcm:Data,base:Double,dir:URL,resources:URL,threads:Int,beam:Int = 1) async throws -> (cues:[MediaCue],confidence:Double?) {
        let wav = dir.appendingPathComponent("chunk.wav"), output = dir.appendingPathComponent("chunk")
        let json = output.appendingPathExtension("json")
        defer { for temp in [wav,json] { try? FileManager.default.removeItem(at:temp) } }
        var header = Data("RIFF".utf8)
        func number<T:FixedWidthInteger>(_ n:T) { withUnsafeBytes(of:n.littleEndian) { header.append(contentsOf:$0) } }
        number(UInt32(pcm.count+36))
        header.append(Data("WAVEfmt ".utf8))
        number(UInt32(16)); number(UInt16(1)); number(UInt16(1)); number(UInt32(16000))
        number(UInt32(32000)); number(UInt16(2)); number(UInt16(16))
        header.append(Data("data".utf8)); number(UInt32(pcm.count))
        try header.write(to:wav)
        let handle = try FileHandle(forWritingTo:wav)
        try handle.seekToEnd()
        try handle.write(contentsOf:pcm)
        try handle.close()
        let job = Process()
        job.executableURL = resources.deletingLastPathComponent().appendingPathComponent("MacOS/TackhammerWhisper")
        job.arguments = ["-ng","-m",resources.appendingPathComponent("Whisper/base.bin").path,
                         "-f",wav.path,"-t",String(threads),"-bs",String(beam),"-bo","1","-l","auto","-ml","48","-sow","-ojf","-of",output.path]
        job.standardOutput = FileHandle.nullDevice
        job.standardError = FileHandle.nullDevice
        try job.run()
        defer { if job.isRunning { job.terminate() } }
        while job.isRunning { try await Task.sleep(for:.milliseconds(80)) }
        guard job.terminationStatus == 0 else { throw MediaFailure("Whisper couldn’t transcribe this audio.") }
        let result = try JSONDecoder().decode(Result.self,from:Data(contentsOf:json))
        var total = 0.0, count = 0
        let cues:[MediaCue] = result.transcription.compactMap { item in
            let text = item.text.trimmingCharacters(in:.whitespacesAndNewlines)
            guard !text.isEmpty, text != "[BLANK_AUDIO]" else { return nil }
            for token in item.tokens where !token.text.hasPrefix("[") && token.text.contains(where: { $0.isLetter || $0.isNumber }) {
                total += token.p
                count += 1
            }
            return MediaCue(second:base+Double(item.offsets.from)/1000,text:text)
        }
        return (cues,count >= 3 ? total/Double(count) : nil)
    }
}

struct MediaMatch:Sendable {
    let recording:Recording
    let rows:[MediaCue]
    static func find(_ query:String, clips:[Recording], history:URL, recent:UUID?, explicit:Bool = false) -> Self? {
        let q = query.lowercased()
        if !explicit && q.contains("pdf") { return nil }
        let stamp: Double?
        if let match = q.firstMatch(of:#/\b(?:(\d{1,2}):)?(\d{1,3}):([0-5]\d)\b/#) {
            let hours = match.1.flatMap { Int($0) } ?? 0
            let minutes = Int(match.2) ?? 0
            let seconds = Int(match.3) ?? 0
            stamp = Double(hours * 3600 + minutes * 60 + seconds)
        } else {
            stamp = nil
        }
        let specific = explicit || stamp != nil || q.range(of:#"\b(audio|recording|video|transcript|clip|speaker|timestamp|whisper|footage)\b"#,options:.regularExpression) != nil
        let ask = specific || q.hasSuffix("?") || q.range(of:#"^(what|when|where|why|who|how|did|tell me|find|summarize|and|show me)\b"#,options:.regularExpression) != nil
        guard ask else { return nil }
        let follow = q.range(of:#"\b(it|those|that|this|they|speaker|them|he|she|there)\b|^(and |what about |summarize)"#,options:.regularExpression) != nil
        let terms = PDFMatch.terms(q).subtracting(["video","audio","recording","clip","transcript","speaker","said","did","was","were","say","summarize"])
        var best: (Int,Self)?
        for clip in clips {
            let named = q.contains(clip.name.lowercased())
            let active = recent == clip.id
            if let stamp, stamp > clip.duration { continue }
            guard let cues = try? clip.cues(history), !cues.isEmpty else { continue }
            var scored = [(Int,Int)]()
            for (i,cue) in cues.enumerated() {
                let score: Int
                if let stamp {
                    let distance = Int(abs(stamp - cue.second))
                    score = max(0, 10000 - distance)
                } else {
                    score = terms.intersection(PDFMatch.terms(cue.text)).count
                }
                if score > 0 { scored.append((i,score)) }
            }
            scored.sort { $0.1 == $1.1 ? $0.0 < $1.0 : $0.1 > $1.1 }
            let weight = scored.first?.1 ?? 0
            guard specific || named || (active && follow) || weight >= (terms.count > 2 ? 2 : 1) else { continue }
            let rank = weight*4 + (active ? 2 : 0) + (named ? 100000 : 0)
            if let best, best.0 >= rank { continue }
            var selected = Set(scored.prefix(6).map { $0.0 })
            if let i = scored.first?.0 {
                if i > 0 { selected.insert(i-1) }
                if i+1 < cues.count { selected.insert(i+1) }
            }
            if selected.isEmpty || q.contains("summar") || q.contains("overview") {
                let n = min(9,cues.count)
                selected = Set((0..<n).map { $0*(cues.count-1)/max(1,n-1) })
            }
            best = (rank,Self(recording:clip,rows:selected.sorted().map { cues[$0] }))
        }
        return best?.1
    }
}

struct Playback: Identifiable {
    let id = UUID()
    let clip: Recording
    let second: Double
}

@MainActor final class RecordingState: ObservableObject {
    @Published var pending: Recording?
    @Published var playback: Playback?
    @Published var status = ""
    @Published var error: String?
    @Published var library = false
    private var job:Task<Void,Never>?
    private var token = UUID()
    func clear(_ history:URL) {
        token = UUID()
        job?.cancel()
        job = nil
        pending?.remove(history)
        pending = nil
        playback = nil
        status = ""
        error = nil
        library = false
    }
    func prepare(_ file:URL, history:URL, threads:Int, prefetch:Int) {
        clear(history)
        let current = token
        status = "Preparing recording…"
        let resources = Bundle.main.resourceURL!
        job = Task {
            defer { if current == token { status = ""; job = nil } }
            do {
                let work = Task.detached(priority:.userInitiated) { [weak self] in
                    try await Recording.read(file,history:history,resources:resources,threads:threads) { [weak self] text in
                        Task { @MainActor in
                            if self?.token == current && self?.job != nil { self?.status = text }
                        }
                    }
                }
                let clip = try await withTaskCancellationHandler(operation:{ try await work.value },onCancel:{ work.cancel() })
                if current == token {
                    pending = clip
                    Task.detached(priority:.background) {
                        MediaPower.anticipate(resources:resources,count:clip.count,bytes:prefetch)
                    }
                } else { clip.remove(history) }
            } catch { if current == token { self.error = error.localizedDescription } }
        }
    }
}

struct ClipCard:View {
    let clip:Recording
    let open:(Double)->Void
    var body: some View {
        VStack(alignment:.leading,spacing:7) {
            HStack {
                Button { open(0) } label:{ Image(systemName:"play.circle.fill").font(.title) }
                    .buttonStyle(.plain).help("Play recording")
                VStack(alignment:.leading,spacing:3) {
                    Text(verbatim:clip.name).lineLimit(1).truncationMode(.middle).fontWeight(.medium)
                    Text("\(MediaCue.clock(clip.duration)) · \(clip.video ? "Video" : "Audio") · \(clip.count) segments")
                        .font(.caption).foregroundStyle(.secondary)
                }
                Spacer()
                Button("Transcript") { open(0) }.controlSize(.small)
            }
            GeometryReader { proxy in
                Canvas { ctx,size in
                    let step = size.width/CGFloat(max(1,clip.waveform.count))
                    for (i,v) in clip.waveform.enumerated() {
                        let h = max(2,size.height*sqrt(CGFloat(v)))
                        ctx.fill(Path(roundedRect:CGRect(x:CGFloat(i)*step,y:(size.height-h)/2,width:max(1,step*0.68),height:h),cornerRadius:2),with:.color(.accentColor))
                    }
                }.contentShape(Rectangle()).gesture(SpatialTapGesture().onEnded { tap in
                    open(clip.duration*Double(tap.location.x/max(1,proxy.size.width)))
                })
            }.frame(height:34)
        }.frame(maxWidth:385)
    }
}

@MainActor final class PlaybackState:ObservableObject {
    @Published var query = ""
    @Published var rows:[MediaCue] = []
    @Published var error:String?
    let player = AVPlayer()
    func seek(_ seconds: Double) {
        player.seek(to:CMTime(seconds:seconds,preferredTimescale:600),toleranceBefore:.zero,toleranceAfter:.zero)
        player.play()
    }
}

// Avoid the SwiftUI VideoPlayer bridge, which can abort when resolving
// its superclass on macOS before the first playback sheet appears.
struct RecordingPlayerView: NSViewRepresentable {
    let player: AVPlayer

    func makeNSView(context: Context) -> AVPlayerView {
        let view = AVPlayerView()
        view.controlsStyle = .inline
        view.player = player
        return view
    }

    func updateNSView(_ view: AVPlayerView, context: Context) {
        if view.player !== player { view.player = player }
    }

    static func dismantleNSView(_ view: AVPlayerView, coordinator: ()) {
        view.player = nil
    }
}

struct RecordingViewer:View {
    let source:Playback
    let history:URL
    @StateObject private var data = PlaybackState()
    @Environment(\.dismiss) private var dismiss
    var body: some View {
        VStack(spacing:12) {
            HStack {
                Text(verbatim:source.clip.name).font(.headline).lineLimit(1).truncationMode(.middle)
                Spacer()
                Button("Save transcript…") {
                    let panel = NSSavePanel()
                    panel.allowedContentTypes = [.plainText]
                    panel.nameFieldStringValue = (source.clip.name as NSString).deletingPathExtension + ".txt"
                    if panel.runModal() == .OK, let url = panel.url {
                        do { try data.rows.map { "[\($0.stamp)] \($0.text)" }.joined(separator:"\n").write(to:url,atomically:true,encoding:.utf8) }
                        catch { data.error = error.localizedDescription }
                    }
                }
                Button("Show in Finder") { NSWorkspace.shared.activateFileViewerSelecting([source.clip.file(history)]) }
                Button("Done") { dismiss() }.keyboardShortcut(.cancelAction)
            }
            RecordingPlayerView(player:data.player).frame(height:source.clip.video ? 245 : 78).clipShape(RoundedRectangle(cornerRadius:9))
            TextField("Find words or a timestamp…",text:$data.query).textFieldStyle(.roundedBorder)
            if let error = data.error { Text(error).foregroundStyle(.orange) }
            ScrollViewReader { proxy in
                ScrollView {
                    LazyVStack(alignment:.leading,spacing:12) {
                        ForEach(data.rows.indices,id:\.self) { i in
                            let row = data.rows[i]
                            if data.query.isEmpty || row.text.localizedCaseInsensitiveContains(data.query) || row.stamp.contains(data.query) {
                                HStack(alignment:.top) {
                                    Button(row.stamp) { data.seek(row.second) }.buttonStyle(.link).monospacedDigit()
                                    if let index = row.frame, let image = NSImage(contentsOf:source.clip.directory(history).appendingPathComponent("frame-\(index).jpg")) {
                                        Image(nsImage:image).resizable().scaledToFit().frame(width:108).onTapGesture { data.seek(row.second) }
                                    }
                                    Text(verbatim:row.text).textSelection(.enabled).fixedSize(horizontal:false,vertical:true)
                                }.id(i)
                            }
                        }
                    }
                }.onChange(of:data.rows.count) { _,_ in
                    if let i = data.rows.lastIndex(where:{ $0.second <= source.second }) { proxy.scrollTo(i,anchor:.top) }
                }
            }
        }.padding(18).frame(width:650,height:620)
        .task {
            let clip = source.clip, url = history
            do {
                data.rows = try await Task.detached { try clip.cues(url) }.value
                guard !Task.isCancelled else { return }
                data.player.replaceCurrentItem(with:AVPlayerItem(asset:AVURLAsset(url:clip.file(url),options:["AVURLAssetReferenceRestrictionsKey":AVAssetReferenceRestrictions.forbidAll.rawValue])))
                data.seek(source.second)
            } catch { data.error = error.localizedDescription }
        }.onDisappear { data.player.pause(); data.player.replaceCurrentItem(with:nil) }
    }
}

struct MemoryLink:Identifiable,Sendable {
    let id = UUID()
    let title:String
    let detail:String
    let picture:ChatPicture?
    let page:Int
    let recording:Recording?
    let second:Double
    static func find(_ query:String, items:[ChatPicture], clips:[Recording], history:URL) -> [MemoryLink] {
        let q = query.trimmingCharacters(in:.whitespacesAndNewlines)
        var results = [MemoryLink]()
        for clip in clips {
            if Task.isCancelled { break }
            if q.isEmpty || clip.name.localizedCaseInsensitiveContains(q) {
                results.append(Self(title:clip.name,detail:MediaCue.clock(clip.duration),picture:nil,page:0,recording:clip,second:0))
            } else if let rows = try? clip.cues(history) {
                for row in rows.lazy.filter({ $0.text.localizedCaseInsensitiveContains(q) || $0.stamp.contains(q) }).prefix(12) {
                    results.append(Self(title:clip.name+" · "+row.stamp,detail:String(row.text.prefix(250)),picture:nil,page:0,recording:clip,second:row.second))
                }
            }
        }
        for item in items {
            if Task.isCancelled { break }
            if q.isEmpty || item.title.localizedCaseInsensitiveContains(q) {
                results.append(Self(title:item.title,detail:item.isPDF ? "PDF" : "Image",picture:item,page:1,recording:nil,second:0))
            } else if item.isPDF, let pages = try? item.indexedPages(history) {
                for i in pages.indices where pages[i].localizedCaseInsensitiveContains(q) {
                    results.append(Self(title:item.title+" · Page \(i+1)",detail:String(pages[i].prefix(190)),picture:item,page:i+1,recording:nil,second:0))
                }
            } else if let notes = item.searchText, notes.localizedCaseInsensitiveContains(q) {
                results.append(Self(title:item.title,detail:String(notes.prefix(200)),picture:item,page:1,recording:nil,second:0))
            }
        }
        return results
    }
}

@MainActor final class LibrarySearch:ObservableObject {
    @Published var query = ""
    @Published var matches:[MemoryLink] = []
    @Published var searching = false
}
struct MediaLibrary:View {
    let items:[ChatPicture]
    let clips:[Recording]
    let history:URL
    let open:(MemoryLink)->Void
    @StateObject private var search = LibrarySearch()
    @Environment(\.dismiss) private var dismiss
    var body: some View {
        VStack(spacing:12) {
            HStack {
                Text("Chat attachments").font(.headline)
                Spacer()
                if search.searching { ProgressView().controlSize(.small) }
                Button("Done") { dismiss() }.keyboardShortcut(.cancelAction)
            }
            TextField("Search recordings, PDF pages and picture notes…",text:$search.query).textFieldStyle(.roundedBorder)
            if search.matches.isEmpty && !search.searching { Text("No matching attachments in this chat.").foregroundStyle(.secondary) }
            List(search.matches) { link in
                Button { dismiss(); open(link) } label:{
                    VStack(alignment:.leading,spacing:3) {
                        Text(verbatim:link.title).fontWeight(.medium)
                        Text(verbatim:link.detail).lineLimit(2).foregroundStyle(.secondary)
                    }.frame(maxWidth:.infinity,alignment:.leading).padding(.vertical,4).contentShape(Rectangle())
                }.buttonStyle(.plain)
            }
        }.padding().frame(width:530,height:450)
        .task(id:search.query) {
            search.searching = true
            let q = search.query
            if !q.isEmpty { try? await Task.sleep(for:.milliseconds(220)) }
            guard !Task.isCancelled else { return }
            let work = Task.detached(priority:.utility) { MemoryLink.find(q,items:items,clips:clips,history:history) }
            let matches = await withTaskCancellationHandler(operation:{ await work.value },onCancel:{ work.cancel() })
            if !Task.isCancelled { search.matches = matches; search.searching = false }
        }
    }
}
