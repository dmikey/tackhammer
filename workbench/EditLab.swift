import AppKit
import SwiftUI

struct ChatPair: Encodable, Sendable {
    var user: String
    var assistant: String
    var outcome: String? = nil
}

struct EditRequest: Encodable, Sendable {
    var root: String
    var relative: String
    var instruction: String
    var mode: String
    var needle: String
    var replacement: String
    var operation: String? = nil
    var history: [ChatPair]? = nil
    var main_history: [ChatPair]? = nil
    var source_hash: String? = nil
    var reviewed_patch: String? = nil
    var handoffs: [String]? = nil
    var online_approved: Bool? = nil
    var network_allowed: Bool? = nil
    var session_id: String? = nil
    var pending_tool: String? = nil
    var steerable: Bool? = nil
    var permissions: String? = nil
    var excluded_roles: [String]? = nil
}

struct SourceReference: Codable, Sendable, Hashable {
    var path: String
    var start: Int
    var end: Int
}

struct AgentFinding: Codable, Sendable, Identifiable {
    var role: String
    var status: String
    var summary: String
    var id: String { role }
}

struct WebLink: Codable, Sendable, Hashable {
    var title: String
    var url: String
}

struct EditResult: Codable, Sendable {
    var activity: [String]?
    var patch: String?
    var answer: String?
    var route: String?
    var seconds: Double?
    var peak: Double?
    var tps: Double?
    var ttft_ms: Double?
    var validation: String?
    var error: String?
    var candidate: String?
    var source_hash: String?
    var source_path: String?
    var outputs: [String]?
    var preview_url: String?
    var truncated: Bool?
    var need_project: Bool?
    var created: [String]?
    var sources: [SourceReference]?
    var agents: [AgentFinding]?
    var links: [WebLink]?
    var pending_tool: String?
    var web_query: String?
    var suffix: String?
    var worktree: String?
}

struct StudioQuestion: Decodable, Sendable {
    let question: String
    let options: [String]
    let source: String
    let free: Bool
}

actor Worker {
    static let mcp = Worker()
    static let shared = Worker()
    private var process: Process?
    private var input: FileHandle?
    private var output: FileHandle?
    private var buffer = Data()
    private var directory: URL?

    private var current: UUID?

    func stop(_ id:UUID) {
        guard current == id, let running = process else { return }
        current = nil
        process = nil
        if running.isRunning { running.interrupt() }
        Task.detached {
            try? await Task.sleep(for:.milliseconds(800))
            if running.isRunning { running.terminate() }
        }
    }

    func run(_ request: EditRequest, id:UUID, runtime: URL, telemetry: URL, browser: Browser?, interaction: @escaping @MainActor @Sendable (StudioQuestion) async -> String?, progress: @escaping @MainActor @Sendable (String) -> Void) async throws -> EditResult {
        current = id
        defer { current = nil }
        if process?.isRunning != true || directory != runtime {
            if process?.isRunning == true { process?.terminate() }
            let process = Process()
            let writer = Pipe()
            let reader = Pipe()
            process.executableURL = runtime.appendingPathComponent(".venv/bin/python")
            process.currentDirectoryURL = runtime
            var environment = ProcessInfo.processInfo.environment
            environment["PYTHONNOUSERSITE"] = "1"
            environment["PYTHONDONTWRITEBYTECODE"] = "1"
            environment["HF_HUB_OFFLINE"] = "1"
            environment.removeValue(forKey: "PYTHONPATH")
            environment.removeValue(forKey: "PYTHONHOME")
            environment["TACKHAMMER_GUEST"] = Bundle.main.bundleURL.appendingPathComponent("Contents/MacOS/ImpulseGuest").path
            environment["IMPULSE_STUDIO_TELEMETRY"] = telemetry.path
            process.environment = environment
            process.arguments = request.operation == "mcp" ? ["workbench/mcp_bridge.py"] : ["workbench/engine.py", "--serve"]
            process.standardInput = writer
            process.standardOutput = reader
            process.standardError = FileHandle.nullDevice
            try process.run()
            self.process = process
            input = writer.fileHandleForWriting
            output = reader.fileHandleForReading
            buffer = Data()
            directory = runtime
        }
        var encoded = try JSONEncoder().encode(request)
        encoded.append(10)
        try input?.write(contentsOf: encoded)
        while true {
            while !buffer.contains(10) {
                guard let reader = output else { throw CocoaError(.executableLoad) }
                let chunk = await Task.detached { reader.availableData }.value
                guard current == id, !chunk.isEmpty else { throw CocoaError(.executableLoad) }
                buffer.append(chunk)
            }
            let end = buffer.firstIndex(of: 10)!
            let reply = Data(buffer[..<end])
            buffer.removeSubrange(...end)
            if let question = try? JSONDecoder().decode(StudioQuestion.self, from: reply) {
                let answer = await interaction(question)
                guard current == id else { throw CancellationError() }
                var data = try JSONEncoder().encode(["reply": answer])
                data.append(10)
                try input?.write(contentsOf: data)
                continue
            }
            if let update = try? JSONDecoder().decode([String:String].self, from: reply), let label = update["activity"] {
                await progress(label)
                continue
            }
            if let browser, let obj = try? JSONSerialization.jsonObject(with: reply) as? [String:Any], obj["jsonrpc"] != nil {
                if var packet = await browser.rpc(reply) {
                    packet.append(10)
                    try input?.write(contentsOf:packet)
                }
                continue
            }
            return try JSONDecoder().decode(EditResult.self, from: reply)
        }
    }
}

@main
struct EditLab: App {
    @Environment(\.openWindow) private var openWindow
    var body: some Scene {
        Window("Tackhammer", id: "studio") {
            Workbench()
                .frame(minWidth: 790, minHeight: 590)
        }
        .defaultSize(width: 1120, height: 760)
        .commands {
            CommandGroup(replacing: .appInfo) {
                Button("About Tackhammer") { openWindow(id: "about") }
            }
        }
        Window("About Tackhammer", id: "about") {
            VStack(spacing: 12) {
                Image(nsImage: NSApp.applicationIconImage).resizable().frame(width: 88, height: 88)
                Text("Tackhammer").font(.title.bold())
                Text("Powered by ImpulseAI").foregroundStyle(.secondary)
                Divider().padding(.vertical, 4)
                HStack(spacing: 20) {
                    Link(destination: URL(string: "https://github.com/dmikey/tackhammer")!) {
                        Label("GitHub", systemImage: "arrow.up.right.square")
                    }
                    Button("Licenses and notices") {
                        if let file = Bundle.main.url(forResource: "Licenses", withExtension: "txt") {
                            NSWorkspace.shared.open(file)
                        }
                    }.buttonStyle(.link)
                }
            }.padding(28).frame(width: 360)
        }.windowResizability(.contentSize).defaultLaunchBehavior(.suppressed)
    }
}

final class ComposerTextView: NSTextView {
    var send: (() -> Void)?

    override func keyDown(with event: NSEvent) {
        let modifiers = event.modifierFlags.intersection([.shift, .command, .control, .option])
        let isReturn = event.keyCode == 36 || event.keyCode == 76
        if isReturn && !hasMarkedText() {
            if modifiers.isEmpty {
                if !event.isARepeat { send?() }
                return
            }
            if modifiers == .shift {
                insertNewline(nil)
                return
            }
        }
        super.keyDown(with: event)
    }
}

struct ComposerEditor: NSViewRepresentable {
    @AppStorage("readingSize") var size = 15.0
    @AppStorage("readingHeavy") var heavy = false
    @Binding var text: String
    var send: () -> Void

    func makeCoordinator() -> Coordinator { Coordinator(text: $text) }

    func makeNSView(context: Context) -> NSScrollView {
        let scroll = NSScrollView()
        scroll.drawsBackground = false
        scroll.hasVerticalScroller = true
        scroll.autohidesScrollers = true

        let editor = ComposerTextView(frame: scroll.contentView.bounds)
        editor.delegate = context.coordinator
        editor.setAccessibilityLabel("Compose message or edit")
        editor.isRichText = false
        editor.importsGraphics = false
        editor.isVerticallyResizable = true
        editor.autoresizingMask = [.width]
        editor.textContainer?.widthTracksTextView = true
        editor.textContainerInset = NSSize(width: 0, height: 1)
        editor.drawsBackground = false
        editor.font = NSFont.systemFont(ofSize: size)
        editor.string = text
        scroll.documentView = editor
        return scroll
    }

    func updateNSView(_ scroll: NSScrollView, context: Context) {
        guard let editor = scroll.documentView as? ComposerTextView else { return }
        context.coordinator.text = $text
        let font = NSFont.systemFont(ofSize:size,weight:heavy ? .medium : .regular)
        if editor.font != font { editor.font = font }
        editor.send = send
        if editor.string != text { editor.string = text }
    }

    final class Coordinator: NSObject, NSTextViewDelegate {
        var text: Binding<String>

        init(text: Binding<String>) { self.text = text }

        func textDidChange(_ notification: Notification) {
            guard let editor = notification.object as? NSTextView else { return }
            text.wrappedValue = editor.string
        }
    }
}

struct InferenceSample: Codable {
    var stage: String
    var model: String?
    var tokens: Int?
    var tps: Double?
    var live: Double?
    var peak: Double?
    var partial: String?
    var reused: Int?
    var prompt_tokens: Int?
}

struct EditTurn: Codable, Identifiable {
    var id = UUID()
    var prompt: String
    var path: String
    var result: EditResult?
    var outcome: String?
}

enum FileEvent: String, Codable, CaseIterable {
    case created = "New", modified = "Changed", viewed = "Opened", exported = "Exported", saved = "Saved", missing = "Missing"
    var color: Color {
        switch self {
        case .created: return .green
        case .modified: return .blue
        case .missing: return .orange
        default: return .secondary
        }
    }
}

struct EditSession: Codable, Identifiable {
    var id = UUID()
    var root: String
    var group: UUID?
    var handoff: String?
    var customTitle: String?
    var pinned: Bool?
    var archived: Bool?
    var references: [UUID]?
    var outputs: [String]?
    var fileEvents: [String:FileEvent]?
    var turns: [EditTurn] = []

    func matches(_ query:String) -> Bool {
        let folder = root.isEmpty ? "" : URL(fileURLWithPath:root).lastPathComponent
        if title.localizedStandardContains(query) || folder.localizedStandardContains(query) { return true }
        func contains(_ turn:EditTurn) -> Bool {
            turn.prompt.localizedStandardContains(query) || turn.result?.answer?.localizedStandardContains(query) == true
        }
        return turns.contains(where:contains) || sideTurns?.contains(where:contains) == true
    }

    mutating func restoreFileEvents() {
        guard fileEvents == nil, let outputs, !outputs.isEmpty else { return }
        fileEvents = [:]
        let folder = URL(fileURLWithPath:root).standardizedFileURL.path
        for turn in turns {
            guard let result = turn.result, result.route == "Project agent" else { continue }
            for relative in result.outputs ?? [] {
                let path = URL(fileURLWithPath:folder).appendingPathComponent(relative).path
                guard outputs.contains(path) else { continue }
                if result.answer?.hasPrefix("Created") == true { fileEvents?[path] = .created }
                else if fileEvents?[path] == nil && result.answer?.hasPrefix("Opened") == true { fileEvents?[path] = .viewed }
            }
        }
    }
    var sideTurns: [EditTurn]?
    var sideMode: String?
    var shareMain: Bool?
    var sideTitle: String {
        guard let prompt = sideTurns?.first?.prompt else { return "Side chat" }
        return String(prompt.prefix(68)).replacingOccurrences(of:"\n",with:" ")
    }
    var pages: [WikiPage]?
    var hasMessages: Bool { pages?.isEmpty == false || !turns.isEmpty || sideTurns?.isEmpty == false }

    var family: UUID { group ?? id }

    var title: String {
        if let customTitle { return customTitle }
        return (turns.first ?? sideTurns?.first).map { String($0.prompt.split(separator: "\n").first?.prefix(60) ?? "New session") } ?? "New session"
    }
}

final class WorkbenchState: ObservableObject {
    @Published var collapsed: Set<String> = []
    @Published var relative = ""
    @Published var instruction = ""
    @Published var needle = ""
    @Published var replacement = ""
    @Published var mode = "Automatic"
    @Published var vmStatus: String?
    @Published var worktreeStatus: String?
    @Published var confirmGuest = false
    @Published var confirmApply = false
    @Published var reviewPath = ""
    @Published var gitStatus: String?
    @Published var handoffStatus: String?
    @Published var showArchive = false
    @Published var renameTarget: EditSession?
    @Published var renameText = ""
    @Published var deleteTarget: EditSession?
    @Published var confirmDelete = false
    @Published var webQuery: String?
    @Published var confirmWeb = false
    @Published var bashCommand: String?
    @Published var confirmBash = false
    @Published var tabs: [PaneTab] = [.launcher]
    @Published var tab: PaneTab = .launcher
    @Published var previewWiki = false
    @Published var branch = ""
    @Published var changesExpanded = true
    @Published var allSources = false

    func openTab(_ next:PaneTab) {
        if tab == .launcher && next != .launcher { tabs.removeAll { $0 == .launcher } }
        if !tabs.contains(next) { tabs.append(next) }
        tab = next
        previewWiki = false
    }

    func closeTab(_ target:PaneTab) {
        guard let i = tabs.firstIndex(of:target) else { return }
        tabs.remove(at:i)
        if tabs.isEmpty { tabs = [.launcher] }
        if tab == target { tab = tabs[min(i,tabs.count-1)] }
        previewWiki = false
    }

    func newPage() {
        guard let i = sessions.firstIndex(where:{ $0.id == session }) else { return }
        let page = WikiPage()
        sessions[i].pages = (sessions[i].pages ?? []) + [page]
        openTab(.page(page.id))
        persist()
    }

    @Published var terminalApproval = false
    @Published var approvalOpen = false
    @Published var hoveredApproval: String?
    struct FollowUp: Identifiable {
        let id = UUID()
        let session: UUID
        let text: String
    }
    @Published var queued: [FollowUp] = []
    @Published var steering: String?
    @Published var generating = false
    @Published var cancellableTurn: UUID?
    @Published var stopping = false
    @Published var liveAgents: [AgentFinding] = []
    @Published var pausedQueues: Set<UUID> = []
    var interrupt: URL { telemetry.appendingPathExtension("steer") }
    @Published var busy = false
    @Published var result: EditResult?
    @Published var error: String?
    @Published var sessions: [EditSession] = []
    @Published var session = UUID()
    @Published private(set) var backStack: [UUID] = []
    @Published private(set) var forwardStack: [UUID] = []
    private struct Draft {
        let message, side, file, find, replacement: String
    }
    private var drafts: [UUID: Draft] = [:]

    private func forget(_ id: UUID) {
        backStack.removeAll { $0 == id }
        forwardStack.removeAll { $0 == id }
        drafts[id] = nil
    }

    func navigate(back: Bool) {
        guard !busy else { return }
        while let id = back ? backStack.popLast() : forwardStack.popLast() {
            guard id != session, let target = sessions.first(where: { $0.id == id && $0.archived != true }) else { continue }
            if let active, active.archived != true {
                if back { forwardStack.append(session) } else { backStack.append(session) }
            }
            select(target, recording: false)
            return
        }
    }
    @Published var narrow = false
    @Published var narrowSidebar = false
    @Published var question: StudioQuestion?
    @Published var response = ""
    @Published var events: [String] = []
    var waiting: CheckedContinuation<String?, Never>?

    func record(_ text: String) {
        if events.last != text {
            events.append(String(text.prefix(180)))
            if events.count > 40 { events.removeFirst() }
        }
    }

    @MainActor func ask(_ prompt: StudioQuestion) async -> String? {
        guard waiting == nil else { return nil }
        sample = InferenceSample(stage:"Waiting for your answer")
        record("Waiting for your answer")
        return await withCheckedContinuation { continuation in
            waiting = continuation
            response = ""
            question = prompt
        }
    }

    func reply(_ value: String?) {
        let pending = waiting
        waiting = nil
        question = nil
        response = ""
        record(value == nil ? "Skipped" : "Answer received")
        pending?.resume(returning: value)
    }

    @Published var sidebar = true
    @Published var searchingSessions = false
    @Published var sessionQuery = ""
    @Published var matches: [UUID] = []
    @Published var details = false
    @Published var settingsOpen = false
    @Published var settingsSection = "General"
    @Published var storageError = ""
    @Published var effortOpen = false
    @Published var hoverTool: String?
    @Published var projectsOpen = true
    @Published var pinsOpen = true
    @Published var hoveredSession: UUID?
    @Published var inspector = false

    @Published var sideDraft = ""
    @Published var sideBusy = false
    @Published var clearSide = false
    var sideMode: String {
        get { active?.sideMode ?? "Automatic" }
        set {
            guard let i = sessions.firstIndex(where: { $0.id == session }) else { return }
            sessions[i].sideMode = newValue
            persist()
        }
    }
    var shareMain: Bool {
        get { active?.shareMain ?? true }
        set {
            guard let i = sessions.firstIndex(where: { $0.id == session }) else { return }
            sessions[i].shareMain = newValue
            persist()
        }
    }
    func resetSide() {
        guard !busy, let i = sessions.firstIndex(where: { $0.id == session }) else { return }
        sessions[i].sideTurns = []
        sideDraft = ""
        persist()
    }
    @Published var showAdd = false
    @Published var fileSheet = false
    @Published var sample: InferenceSample?
    @Published var lastInference: InferenceSample?
    @Published var showMonitor = false
    @Published var pinMonitor = false

    let telemetry = FileManager.default.temporaryDirectory
        .appendingPathComponent("impulse-studio-\(UUID().uuidString).json")

    let history: URL

    init(history: URL? = nil) {
        self.history = history ?? FileManager.default.urls(for: .applicationSupportDirectory, in: .userDomainMask)[0]
            .appendingPathComponent("ImpulseAI Coding Studio/sessions.json")
    }

    deinit {
        try? FileManager.default.removeItem(at: telemetry)
    }

    var active: EditSession? { sessions.first { $0.id == session } }

    func restore(root: String) {
        if let data = try? Data(contentsOf: history),
           let saved = try? JSONDecoder().decode([EditSession].self, from: data) {
            sessions = saved.map { var item = $0; item.restoreFileEvents(); return item }
            if let first = saved.first(where: { $0.archived != true && $0.root == root }) { select(first) }
            else { start(root: root) }
        } else {
            start(root: root)
        }
    }

    func persist() {
        let saved = sessions.filter { $0.hasMessages || $0.customTitle != nil || $0.pinned == true || $0.archived == true }
        do {
            try FileManager.default.createDirectory(at: history.deletingLastPathComponent(), withIntermediateDirectories: true)
            try JSONEncoder().encode(saved).write(to: history, options: .atomic)
        } catch {
            self.error = "Could not save local session history. " + error.localizedDescription
        }
    }

    func start(root: String) {
        let empty = sessions.filter {
            !$0.hasMessages && $0.customTitle == nil && $0.pinned != true && $0.archived != true &&
            ($0.id == session ? instruction.isEmpty && sideDraft.isEmpty && relative.isEmpty : drafts[$0.id] == nil)
        }.map(\.id)
        for id in empty { forget(id) }
        sessions.removeAll { empty.contains($0.id) }
        let next = EditSession(root: root)
        sessions.insert(next, at: 0)
        select(next)
    }

    func select(_ item: EditSession, recording: Bool = true) {
        guard session != item.id else { return }
        if let current = active, current.archived != true {
            if recording {
                backStack.append(session)
                if backStack.count > 100 { backStack.removeFirst() }
            }
            if !instruction.isEmpty || !sideDraft.isEmpty || !relative.isEmpty || !needle.isEmpty || !replacement.isEmpty {
                drafts[session] = Draft(message: instruction, side: sideDraft, file: relative, find: needle, replacement: replacement)
            }
        }
        if recording { forwardStack.removeAll() }
        let saved = drafts.removeValue(forKey: item.id)
        terminalApproval = false
        tabs = [.launcher]
        tab = .launcher
        previewWiki = false
        branch = ""

        sideDraft = saved?.side ?? ""
        if item.pinned == true { pinsOpen = true }
        else { collapsed.remove(item.root) }
        session = item.id
        result = item.turns.last?.result
        reviewPath = result?.source_path ?? item.turns.last?.path ?? ""
        gitStatus = nil
        handoffStatus = nil
        relative = saved?.file ?? item.turns.last?.path ?? ""
        instruction = saved?.message ?? ""
        needle = saved?.find ?? ""
        replacement = saved?.replacement ?? ""
        vmStatus = nil
        error = nil
        inspector = false
    }

    var linked: [EditSession] {
        guard let active else { return [] }
        return sessions.filter { item in
            item.id != active.id && item.root == active.root &&
                (active.references?.contains(item.id) == true || item.references?.contains(active.id) == true ||
                 ((item.group != nil || active.group != nil) && item.family == active.family))
        }
    }

    func contextForMentions(in prompt: String) -> [String] {
        guard let at = sessions.firstIndex(where: { $0.id == session }) else { return [] }
        let choices = sessions.filter { $0.archived != true && $0.id != session && $0.root == sessions[at].root && $0.title != "New session" }
        let groups = Dictionary(grouping: choices, by: { $0.title.lowercased() })
        let lower = prompt.lowercased()
        let matches = groups.values.compactMap { group -> EditSession? in
            guard group.count == 1, let item = group.first else { return nil }
            let title = item.title.lowercased()
            if lower.contains("@\""+title+"\"") || lower.contains("“"+title+"”") { return item }
            let explicit = lower.contains("chat "+title) || lower.contains("session "+title) || lower.contains("\""+title+"\"")
            guard explicit || title.count >= 7 else { return nil }
            let quoted = NSRegularExpression.escapedPattern(for: title)
            return lower.range(of: "(?<![\\p{L}\\p{N}_])"+quoted+"(?![\\p{L}\\p{N}_])", options: .regularExpression) != nil ? item : nil
        }.sorted { $0.title.count > $1.title.count }
        var references = sessions[at].references ?? []
        for item in matches.prefix(3) where !references.contains(item.id) { references.append(item.id) }
        sessions[at].references = references
        var notes: [String] = []
        for item in matches.prefix(3) {
            let excerpt = item.handoff ?? item.turns.reversed().compactMap { $0.result?.answer }.first ??
                          item.turns.last?.prompt ?? ""
            if !excerpt.isEmpty { notes.append(item.title + " — " + String(excerpt.prefix(360))) }
        }
        return notes
    }

    var visibleSessions: [EditSession] {
        sessions.filter { $0.archived != true && $0.pinned == true } +
        sessions.filter { $0.archived != true && $0.pinned != true }
    }

    func rename(_ id: UUID, to title: String) {
        guard let index = sessions.firstIndex(where: { $0.id == id }) else { return }
        let label = title.trimmingCharacters(in: .whitespacesAndNewlines)
        sessions[index].customTitle = label.isEmpty ? nil : String(label.prefix(80))
        persist()
    }

    func pin(_ item: EditSession) {
        guard let index = sessions.firstIndex(where: { $0.id == item.id }) else { return }
        guard sessions[index].archived != true else { return }
        let pinning = sessions[index].pinned != true
        sessions[index].pinned = pinning
        if pinning { pinsOpen = true }
        else if !item.root.isEmpty {
            projectsOpen = true
            collapsed.remove(item.root)
        }
        persist()
    }

    func archive(_ item: EditSession) {
        guard let index = sessions.firstIndex(where: { $0.id == item.id }) else { return }
        sessions[index].archived = item.archived != true
        if item.archived != true { forget(item.id) }
        if session == item.id && item.archived != true { pickRemaining(root: item.root) }
        persist()
    }

    func delete(_ item: EditSession) {
        forget(item.id)
        sessions.removeAll { $0.id == item.id }
        for index in sessions.indices { sessions[index].references?.removeAll { $0 == item.id } }
        if session == item.id { pickRemaining(root: item.root) }
        persist()
    }

    private func pickRemaining(root: String) {
        if let next = visibleSessions.first(where: { $0.root == root }) ?? visibleSessions.first {
            select(next)
        } else { start(root: root) }
    }

    func mark(_ turn: UUID, outcome: String) {
        guard let index = sessions.firstIndex(where: { $0.id == session }),
              let item = sessions[index].turns.firstIndex(where: { $0.id == turn }) else { return }
        sessions[index].turns[item].outcome = outcome
        persist()
    }

    func recordOutput(_ file: URL, event: FileEvent) {
        guard let i = sessions.firstIndex(where: { $0.id == session }) else { return }
        let path = file.standardizedFileURL.resolvingSymlinksInPath().path
        var events = sessions[i].fileEvents ?? [:]
        if events[path] == nil || (event != .viewed && events[path] != .created) { events[path] = event }
        sessions[i].fileEvents = events
        sessions[i].outputs = [path] + (sessions[i].outputs ?? []).filter { $0 != path }
        inspector = true
        persist()
    }

    func add(_ turn: EditTurn) {
        guard let index = sessions.firstIndex(where: { $0.id == session }) else { return }
        sessions[index].turns.append(turn)
        if index > 0 { let recent = sessions.remove(at:index); sessions.insert(recent,at:0) }
    }

    func complete(_ turn: UUID, with response: EditResult) {
        guard let index = sessions.firstIndex(where: { $0.id == session }),
              let item = sessions[index].turns.firstIndex(where: { $0.id == turn }) else { return }
        sessions[index].turns[item].result = response
        result = response
        persist()
    }
}

@MainActor
struct Workbench: View {
    @AppStorage("preferredEngine") private var preferredEngine = "Automatic"
    @AppStorage("excludedRoles") private var excludedRoles = ""
    @AppStorage("approvals") private var approvals = "Ask first"
    @AppStorage("workOffline") private var offline = false
    private var online: Bool { !offline && (approvals == "Ask first" || approvals == "Auto") }
    private var vmLabel: String { online ? "Online VM" : "Offline VM" }
    @AppStorage("workspace") private var root = ""
    @AppStorage("worktreeFolder") private var worktreeFolder = ""
    private var bundledRuntime: URL {
        Bundle.main.bundleURL.appendingPathComponent("Contents/Resources/Runtime", isDirectory: true)
    }
    private var runtime: String {
        if FileManager.default.fileExists(atPath: bundledRuntime.appendingPathComponent("run.py").path) {
            return bundledRuntime.path
        }
        return ""
    }
    @Environment(\.colorScheme) private var scheme
    @StateObject private var shell = TerminalSession()
    @StateObject private var files = ProjectBrowser.BrowserState()
    @StateObject private var browser = Browser()
    @StateObject private var state = WorkbenchState()

    private var tint: Color { scheme == .dark ? Color(red: 0.57, green: 0.86, blue: 0.72) : Color(red: 0.10, green: 0.39, blue: 0.32) }
    private var canvas: Color { scheme == .dark ? Color(red: 0.09, green: 0.11, blue: 0.11) : Color(red: 0.98, green: 0.98, blue: 0.96) }
    private var rail: Color { scheme == .dark ? Color(red: 0.12, green: 0.15, blue: 0.14) : Color(red: 0.91, green: 0.94, blue: 0.91) }
    private var surface: Color { Color(nsColor: .controlBackgroundColor) }
    private var project: String { URL(fileURLWithPath: root).lastPathComponent }
    private var hasFile: Bool { !state.relative.trimmingCharacters(in: .whitespaces).isEmpty }
    private var isToolCommand: Bool { state.instruction.hasPrefix("/") && state.mode != "Literal" }
    private var ready: Bool {
        (!state.busy || (!hasFile && state.mode != "Literal" && !state.instruction.trimmingCharacters(in:.whitespacesAndNewlines).hasPrefix("/"))) && (!hasFile || !root.isEmpty) &&
        !runtime.isEmpty && (state.mode == "Literal" ? hasFile && !state.needle.isEmpty :
            !state.instruction.trimmingCharacters(in: .whitespacesAndNewlines).isEmpty)
    }

    var body: some View {
        HSplitView {
            if !browser.expanded {
            if (state.narrow ? state.narrowSidebar : state.sidebar) { sidebar.frame(minWidth: 195, idealWidth: 221, maxWidth: 285) }
            VStack(spacing: 0) {
                GeometryReader { bounds in
                    toolbar(compact: bounds.size.width < 560)
                        .frame(width: bounds.size.width)
                }.frame(height: headerHeight)
                Divider()
                transcript
                VStack(spacing: 8) {
                    if let prompt = state.question, !state.sideBusy {
                        questionCard(prompt)
                    } else if !pendingMessages.isEmpty {
                        queuePanel
                    }
                    composer
                }.frame(maxWidth:720).padding(.horizontal,26).padding(.bottom,20)
                    .frame(maxWidth:.infinity)
            }.frame(minWidth: 430).background(canvas)
            }
            if browser.shown { pane.frame(minWidth:330,idealWidth:530) }
        }
        .background(GeometryReader { proxy in
            let compact = proxy.size.width < ((browser.shown) ? 1210 : 960)
            Color.clear.onChange(of: compact, initial: true) { _, newValue in
                state.narrow = newValue
                state.narrowSidebar = false
            }
        })
        .background(Button("Attach"){ attachItem() }.keyboardShortcut("u",modifiers:.command).disabled(state.busy).hidden())
        .tint(tint)
        .onChange(of:state.session) { _,_ in
            if let active = state.active { root = active.root }
            shell.end()
            files.reset()
            browser.close()
        }
        .onChange(of:root) { _,_ in shell.end(); files.reset() }
        .onChange(of:state.confirmWeb) { _, open in if !open { drainQueue() } }
        .onChange(of:state.confirmBash) { _, open in if !open { drainQueue() } }
        .onChange(of:offline) { _, disabled in
            shell.end()
            if disabled {
                state.webQuery = nil
                state.confirmWeb = false
                closeWeb()
            }
        }
        .onChange(of:approvals) { _,new in
            shell.end()
            if new == "Preview only" {
                state.closeTab(.terminal)
                closeWeb()
            }
        }
        .sheet(isPresented:$state.inspector) {
            VStack {
                HStack {
                    Text("Changes").font(.headline)
                    Spacer()
                    Button("Done") { state.inspector = false }.keyboardShortcut(.cancelAction)
                }.padding()
                inspector
            }.frame(width:580,height:500)
        }
        .task {
            if approvals == "Allow offline checks" {
                offline = true
                approvals = "Ask first"
            }
            let documents = FileManager.default.homeDirectoryForCurrentUser.path + "/Documents"
            func inDocuments(_ path: String) -> Bool {
                path == documents || path.hasPrefix(documents + "/")
            }
            if state.sessions.isEmpty {
                state.restore(root: inDocuments(root) ? "" : root)
                state.mode = preferredEngine
                if let active = state.active { root = active.root }
            }
            while !Task.isCancelled {
                if state.busy, state.question == nil, let data = try? Data(contentsOf: state.telemetry),
                   let sample = try? JSONDecoder().decode(InferenceSample.self, from: data) {
                    state.sample = sample
                    if sample.stage != "Working" { state.record(sample.stage) }
                }
                try? await Task.sleep(for: .milliseconds(220))
            }
        }
        .sheet(isPresented: $state.settingsOpen) { storageSettings }
        .sheet(item: $state.renameTarget) { session in
            VStack(alignment: .leading, spacing: 14) {
                Text("Rename session").font(.headline)
                TextField("Session name", text: $state.renameText).textFieldStyle(.roundedBorder)
                HStack {
                    Spacer()
                    Button("Cancel") { state.renameTarget = nil }.keyboardShortcut(.cancelAction)
                    Button("Save") { state.rename(session.id, to: state.renameText); state.renameTarget = nil }
                        .keyboardShortcut(.defaultAction)
                }
            }.padding(18).frame(width: 390)
        }
        .confirmationDialog("Delete this session?", isPresented: $state.confirmDelete, presenting: state.deleteTarget) { item in
            Button("Delete session", role: .destructive) {
                state.delete(item)
                if let active = state.active { root = active.root }
            }
        } message: { item in
            Text("“\(item.title)” and its local history will be permanently deleted.")
        }
        .confirmationDialog("Send this query to Bing?", isPresented: $state.confirmWeb, presenting: state.webQuery) { query in
            Button("Search web") { searchWeb(query) }
            Button("Cancel", role: .cancel) { state.webQuery = nil }
        } message: { query in Text(query) }
        .confirmationDialog(state.terminalApproval ? "Start a " + vmLabel + " session?" : online ? "Run this command with internet access?" : "Run this command in the offline VM?", isPresented: $state.confirmBash, presenting: state.bashCommand) { command in
            Button(state.terminalApproval ? "Start session" : "Run Bash") {
                if state.terminalApproval { runTerminal(command) }
                else { runBash(command) }
            }
            Button("Cancel",role:.cancel) { state.bashCommand = nil }
        } message: { command in
            Text(state.terminalApproval ? terminalNotice + "\nFurther commands you type run without asking until this session ends.\n\n" + command : command)
        }
        .sheet(isPresented: $state.fileSheet) {
            VStack(alignment: .leading, spacing: 16) {
                Text("Attach a source file").font(.title2.weight(.semibold))
                TextField("Project-relative path", text: $state.relative).textFieldStyle(.roundedBorder)
                HStack {
                    Button("Browse…") { pickFile() }.disabled(root.isEmpty)
                    if state.relative.lowercased().hasSuffix(".ipynb") {
                        Button("Select first cell") { state.relative += "#cell=1" }
                    }
                    Spacer()
                    Button("Done") { state.fileSheet = false }.keyboardShortcut(.defaultAction)
                }
            }.padding(22).frame(width: 430)
        }
    }

    @FocusState private var searchFocused: Bool

    private var sidebarPlus: some View {
        Image(systemName:"plus").font(.system(size:13,weight:.medium))
            .frame(width:26,height:26).contentShape(Rectangle())
    }

    private func closeSearch() {
        state.searchingSessions = false
        state.sessionQuery = ""
        state.matches = []
    }

    private var sessionSearch: some View {
        HStack(spacing:6) {
            Image(systemName:"magnifyingglass").foregroundStyle(.secondary)
            TextField("Search sessions",text:$state.sessionQuery)
                .textFieldStyle(.plain).focused($searchFocused)
                .onAppear { searchFocused = true }
                .onExitCommand { closeSearch() }
                .onSubmit {
                    if !state.busy, let first = state.matches.first, let item = state.sessions.first(where: { $0.id == first }) {
                        state.select(item)
                        root = item.root
                        closeSearch()
                    }
                }
            Button(action:closeSearch) { Image(systemName:"xmark.circle.fill").foregroundStyle(.secondary) }
                .buttonStyle(.plain).accessibilityLabel("Close search")
        }.padding(9).background(surface,in:RoundedRectangle(cornerRadius:8))
        .onChange(of:state.sessionQuery) { _,_ in state.matches = [] }
        .task(id:state.sessionQuery) {
            let query = state.sessionQuery.trimmingCharacters(in:.whitespacesAndNewlines)
            guard !query.isEmpty else { return }
            try? await Task.sleep(for:.milliseconds(130))
            guard !Task.isCancelled else { return }
            let sessions = state.sessions
            let ids = await Task.detached(priority:.userInitiated) {
                sessions.filter { $0.matches(query) }.map(\.id)
            }.value
            if !Task.isCancelled { state.matches = ids }
        }
    }

    private var sessionResults: some View {
        let ids = Set(state.matches)
        let found = state.sessions.filter { ids.contains($0.id) }
        return LazyVStack(alignment:.leading,spacing:8) {
            Text(found.isEmpty ? "No matching sessions" : "Sessions · \(found.count)").foregroundStyle(.secondary).padding(.leading,8)
            ForEach(found) { item in
                VStack(alignment:.leading,spacing:1) {
                    sessionRow(item)
                    let folder = item.root.isEmpty ? "Recents" : URL(fileURLWithPath:item.root).lastPathComponent
                    Text((item.archived == true ? "Archived · " : "") + folder)
                        .lineLimit(1).font(.caption).foregroundStyle(.secondary).padding(.leading,8)
                }
            }
        }
    }

    private var sidebar: some View {
        VStack(alignment:.leading,spacing:16) {
            if state.searchingSessions {
                sessionSearch
            } else {
                HStack(spacing:4) {
                    Button { root = ""; state.start(root:"") } label: {
                        Label("New session",systemImage:"plus.square")
                            .frame(maxWidth:.infinity,alignment:.leading).padding(9)
                            .background(surface.opacity(0.78),in:RoundedRectangle(cornerRadius:8))
                    }.buttonStyle(.plain).keyboardShortcut("n",modifiers:[.command,.shift]).disabled(state.busy)
                    Button { state.searchingSessions = true } label: {
                        Image(systemName:"magnifyingglass").frame(width:26,height:26).contentShape(Rectangle())
                    }.buttonStyle(.plain).foregroundStyle(.secondary).help("Search sessions (⇧⌘F)")
                        .accessibilityLabel("Search sessions").keyboardShortcut("f",modifiers:[.command,.shift])
                }
            }
            ScrollView {
                if state.searchingSessions && !state.sessionQuery.trimmingCharacters(in:.whitespacesAndNewlines).isEmpty {
                    sessionResults
                } else {
                    sessionGroups
                }
            }
            if let message = state.worktreeStatus {
                Text(message).font(.caption).lineLimit(2).textSelection(.enabled).help(message)
            }
            HStack {
                Button { state.storageError = ""; state.settingsOpen = true } label: {
                    Image(systemName: "gearshape").frame(width: 30, height: 30).contentShape(Rectangle())
                }.buttonStyle(.plain).help("Settings").accessibilityLabel("Settings")
                    .disabled(state.busy)
                Spacer()
            }
        }.padding(13).background(rail)
    }

    private var sessionGroups: some View {
        LazyVStack(alignment: .leading, spacing: 3) {
            let pins = state.visibleSessions.filter { $0.pinned == true }
            if !pins.isEmpty {
                sectionButton("Pinned", $state.pinsOpen)
                if state.pinsOpen { ForEach(pins) { sessionRow($0) } }
            }
            HStack {
                sectionButton("Projects", $state.projectsOpen)
                Spacer()
                Button { pickFolder { switchProject($0.path); state.projectsOpen = true } } label: {
                    sidebarPlus
                }.buttonStyle(.plain).accessibilityLabel("Open a project folder").help("Open a project folder").disabled(state.busy)
            }
            if state.projectsOpen { projectGroups }
            let recent = state.visibleSessions.filter { $0.root.isEmpty && $0.pinned != true }
            if !recent.isEmpty {
                Text("Recents").foregroundStyle(.secondary).padding(9)
                ForEach(recent) { sessionRow($0) }
            }
            let archived = state.sessions.filter { $0.archived == true }
            if !archived.isEmpty {
                DisclosureGroup("Archive (\(archived.count))", isExpanded: $state.showArchive) {
                    ForEach(archived) { sessionRow($0) }
                }.padding(.horizontal, 8).padding(.top, 9)
            }
        }
    }

    private var storageSettings: some View {
        VStack(alignment: .leading, spacing: 16) {
            Text("Settings").font(.title2.bold())
            Picker("Settings",selection:$state.settingsSection) {
                ForEach(["General","Accessibility","Skills","Specialists","Plugins"],id:\.self) { name in Text(name).tag(name) }
            }.pickerStyle(.segmented).labelsHidden()
            if state.settingsSection == "General" { generalSettings }
            else if state.settingsSection == "Accessibility" { ReadingSettings() }
            else {
                ExtensionSettings(section:state.settingsSection,canUseTools:online,runtime:bundledRuntime,
                    install:{
                        state.settingsOpen = false
                        DispatchQueue.main.async { installProfile() }
                    },connect:{ command in
                        state.settingsOpen = false
                        submitMCP(command)
                    },excluded:$excludedRoles)
            }
            Spacer(minLength:0)
            Button("Done") { state.settingsOpen = false }.keyboardShortcut(.defaultAction).frame(maxWidth:.infinity,alignment:.trailing)
        }.padding(22).frame(width:510,height:500).onExitCommand { state.settingsOpen = false }
    }

    private var generalSettings: some View {
        VStack(alignment:.leading,spacing:13) {
            storageRow("Worktrees", "folder", worktreeFolder, "Ask each time") {
                pickFolder(forWorktree: true) { folder in
                    guard FileManager.default.isWritableFile(atPath: folder.path) else {
                        state.storageError = "Choose a writable worktree folder."
                        return
                    }
                    worktreeFolder = folder.path
                    state.storageError = ""
                }
            }
            if !worktreeFolder.isEmpty {
                Button("Ask each time") { worktreeFolder = ""; state.storageError = "" }.buttonStyle(.link)
            }
            Divider()
            Label("Built-in runtime", systemImage: "cpu").font(.headline)
            if runtime.isEmpty {
                Text("Runtime missing. Install the portable build.").foregroundStyle(.secondary)
            } else {
                runtimeRow("Qwen3 · 0.6B", "bolt.horizontal", ["model-fast/model.safetensors"])
                runtimeRow("Qwen3 · 4B", "brain", ["model/model.safetensors"])
                runtimeRow("Semantic search", "magnifyingglass", ["workbench/embedding/model.safetensors"])
                let adapters = ["exact-edit"] + ["chat","code","code-v2","intent","line","repair","tools","tools-v2","web"].map { "workbench/lora-" + $0 }
                runtimeRow("LoRA specialists", "square.stack.3d.up", adapters.map { $0 + "/adapter/adapters.safetensors" }, count: true)
                runtimeRow("Python 3.12 and MLX", "terminal", [".venv/bin/python", ".venv/lib/python3.12/site-packages/mlx/lib/mlx.metallib"], check: true)
                runtimeRow("Linux VM", "desktopcomputer", ["workbench/guest/Image","workbench/guest/rootfs.tar.gz"], check: true)
            }
            if !state.storageError.isEmpty { Text(state.storageError).foregroundStyle(.red).fixedSize(horizontal: false, vertical: true) }
        }
    }

    private func storageRow(_ name: String, _ icon: String, _ path: String, _ placeholder: String,
                            choose: @escaping () -> Void) -> some View {
        HStack(spacing: 12) {
            Image(systemName: icon).foregroundStyle(.secondary).frame(width: 24)
            VStack(alignment: .leading, spacing: 4) {
                Text(name).font(.headline)
                Text(path.isEmpty ? placeholder : path).lineLimit(1).truncationMode(.middle)
                    .foregroundStyle(.secondary).help(path).textSelection(.enabled)
            }
            Spacer()
            Button("Choose…", action: choose).accessibilityLabel("Choose " + name)
        }
    }

    private func runtimeRow(_ name: String, _ icon: String, _ files: [String], count: Bool = false, check: Bool = false) -> some View {
        let sizes = files.compactMap { path in
            try? bundledRuntime.appendingPathComponent(path).resourceValues(forKeys: [.fileSizeKey]).fileSize
        }
        let size = ByteCountFormatter.string(fromByteCount: Int64(sizes.reduce(0,+)), countStyle: .file)
        return HStack {
            Image(systemName: icon).foregroundStyle(.secondary).frame(width: 24)
            Text(name)
            Spacer()
            if sizes.count < files.count { Text("Incomplete").foregroundStyle(.orange) }
            else { Text(check ? "Included" : (count ? "\(sizes.count) · " : "") + size).foregroundStyle(.secondary) }
        }
    }

    @ViewBuilder private var projectActions: some View {
        Button("Git status") { gitCommand("/status") }
        Button("Review staged and unstaged diff") { gitCommand("/diff") }
        Button("Recent commits") { gitCommand("/log") }
        Divider()
        Button("Create detached worktree…") {
            if !worktreeFolder.isEmpty && FileManager.default.isWritableFile(atPath: worktreeFolder) {
                createWorktree(in: URL(fileURLWithPath: worktreeFolder, isDirectory: true))
            } else {
                pickFolder(forWorktree: true) { createWorktree(in: $0) }
            }
        }.disabled(runtime.isEmpty || approvals == "Preview only")
    }

    private func sectionButton(_ title:String,_ open:Binding<Bool>) -> some View {
        Button { open.wrappedValue.toggle() } label: {
            HStack(spacing:5) {
                Text(title)
                Image(systemName: open.wrappedValue ? "chevron.down" : "chevron.right").font(.caption2)
            }.foregroundStyle(.secondary).padding(9)
        }.buttonStyle(.plain)
    }

    private var projectGroups: some View {
        let groups = Dictionary(grouping: state.visibleSessions, by: \.root)
        let paths = ([root] + groups.keys.filter { $0 != root }.sorted()).filter { !$0.isEmpty }
        return ForEach(paths, id: \.self) { path in
            VStack(alignment: .leading, spacing: 2) {
                let closed = state.collapsed.contains(path)
                let name = URL(fileURLWithPath:path).lastPathComponent
                HStack(spacing: 0) {
                    Button {
                        if !state.collapsed.insert(path).inserted { state.collapsed.remove(path) }
                    } label: {
                        HStack(spacing: 8) {
                            Image(systemName: closed ? "folder" : "folder.fill")
                                .foregroundStyle(.secondary).frame(width: 17)
                            Text(name).lineLimit(1).truncationMode(.middle)
                        }
                        .padding(.leading, 8).frame(maxWidth: .infinity, minHeight: 32, alignment: .leading)
                        .contentShape(Rectangle())
                    }
                    .accessibilityLabel((closed ? "Expand " : "Collapse ") + name)
                    .help(path)
                    .contextMenu {
                        if let item = groups[path]?.first {
                            Button("Open latest session") { root = path; state.select(item) }
                        }
                        if path == root { projectActions }
                    }
                    Button {
                        root = path
                        state.collapsed.remove(path)
                        state.start(root: path)
                    } label: { sidebarPlus }.help("New session in this project")
                }.buttonStyle(.plain).disabled(state.busy)
                if !state.collapsed.contains(path) {
                    ForEach((groups[path] ?? []).filter { $0.pinned != true }) { sessionRow($0, indent: 25) }
                }
            }
        }
    }

    private func sessionRow(_ item: EditSession, indent: CGFloat = 0) -> some View {
        let hovered = state.hoveredSession == item.id
        let selected = item.id == state.session
        let pinned = item.pinned == true
        let pinLabel = pinned ? "Unpin session" : "Pin session"
        return HStack(spacing: 0) {
            Button {
                state.select(item)
                root = item.root
                if state.searchingSessions { closeSearch() }
            } label: {
                Text(item.title).lineLimit(1)
                    .padding(.leading, 8 + indent)
                    .frame(maxWidth: .infinity, minHeight: 32, alignment: .leading)
                    .contentShape(Rectangle())
            }.disabled(state.busy).help(item.title)
            if selected && state.busy {
                ProgressView().controlSize(.small).frame(width:26,height:28)
                    .accessibilityLabel(state.sideBusy ? "Side chat working" : "Chat working")
            } else if item.archived != true && (hovered || selected || pinned) {
                Button {
                    state.hoveredSession = nil
                    state.pin(item)
                } label: {
                    Image(systemName: pinned ? "pin.fill" : "pin")
                        .font(.system(size: 12)).foregroundStyle(pinned ? tint : Color.secondary)
                        .frame(width: 24, height: 28).contentShape(Rectangle())
                }.accessibilityLabel(pinLabel).help(pinLabel)
            }
            Menu {
                sessionActions(item)
            } label: {
                Image(systemName: "ellipsis").frame(width: 26, height: 26).contentShape(Rectangle())
            }.menuStyle(.borderlessButton).menuIndicator(.hidden).fixedSize()
                .accessibilityLabel("Session actions").help("Session actions").disabled(state.busy)
        }
        .buttonStyle(.plain)
        .background(selected ? tint.opacity(0.15) : Color.primary.opacity(hovered ? 0.055 : 0),
                    in: RoundedRectangle(cornerRadius: 8))
        .contentShape(Rectangle())
        .onHover { inside in
            if inside { state.hoveredSession = item.id }
            else if hovered { state.hoveredSession = nil }
        }
        .contextMenu { sessionActions(item).disabled(state.busy) }
        // Recreate the native menus when a row moves between sidebar sections.
        .id(item.id.uuidString + (pinned ? "-pinned" : "-normal") + (item.archived == true ? "-archive" : ""))
    }

    @ViewBuilder private func sessionActions(_ item: EditSession) -> some View {
        Button("Rename…") {
            state.renameText = item.title
            state.renameTarget = item
        }
        if item.archived != true {
            Button { state.pin(item) } label: {
                Label(item.pinned == true ? "Unpin session" : "Pin session",
                      systemImage: item.pinned == true ? "pin.slash" : "pin")
            }
        }
        Button(item.archived == true ? "Restore from archive" : "Archive") {
            state.archive(item)
            if let active = state.active { root = active.root }
        }
        Divider()
        Button("Delete…", role: .destructive) {
            state.deleteTarget = item
            state.confirmDelete = true
        }
    }

    private let headerHeight: CGFloat = 50
    private let headerControl: CGFloat = 28

    private func headerIcon(_ name: String) -> some View {
        Image(systemName: name).font(.system(size: 14, weight: .regular))
            .frame(width: headerControl, height: headerControl).contentShape(Rectangle())
    }

    private func toolbar(compact: Bool) -> some View {
        HStack(spacing: 6) {
            Button { if state.narrow { state.narrowSidebar.toggle() } else { state.sidebar.toggle() } } label: { headerIcon("sidebar.left") }
                .buttonStyle(.borderless).help("Toggle sessions")
            HStack(spacing: 0) {
                Button { state.navigate(back: true) } label: { headerIcon("chevron.left") }
                    .disabled(state.busy || state.backStack.isEmpty)
                    .keyboardShortcut("[", modifiers: .command)
                    .accessibilityLabel("Back to previous session").help("Back to previous session (⌘[)")
                Button { state.navigate(back: false) } label: { headerIcon("chevron.right") }
                    .disabled(state.busy || state.forwardStack.isEmpty)
                    .keyboardShortcut("]", modifiers: .command)
                    .accessibilityLabel("Forward to next session").help("Forward to next session (⌘])")
            }.buttonStyle(.plain).foregroundStyle(.secondary)
            VStack(alignment: .leading, spacing: 3) {
                Text(state.active?.title ?? "New session").font(.headline).lineLimit(1)
                if !root.isEmpty {
                    Menu { projectActions } label: { Text(project).font(.caption).lineLimit(1) }
                        .menuStyle(.borderlessButton).lineLimit(1).frame(maxWidth: 200, alignment: .leading).disabled(state.busy).help("Project actions")
                }
            }
            Spacer(minLength: 4)
            monitor(compact: compact).layoutPriority(1)
            Button { state.details.toggle() } label: { headerIcon("list.bullet") }
                .buttonStyle(.plain).help("Session details")
                .popover(isPresented:$state.details,arrowEdge:.bottom) { details }
            if !browser.shown && !state.inspector {
                Button { browser.shown = true } label: { headerIcon("sidebar.right") }
                    .buttonStyle(.plain).help("Open side pane")
            }
        }.padding(.horizontal, 16).frame(height: headerHeight)
    }

    private func monitor(compact: Bool) -> some View {
        Button {
            state.pinMonitor.toggle()
            state.showMonitor = state.pinMonitor
        } label: {
            HStack(spacing: 7) {
                Image(systemName: "waveform.path").foregroundStyle(tint)
                Text(state.busy ? state.sample?.stage ?? "Working" : "Idle")
                    .font(.caption.weight(.medium)).lineLimit(1)
                if !compact, let rate = state.sample?.tps, state.busy {
                    Text("\(Int(rate)) tok/s").font(.caption.monospacedDigit()).foregroundStyle(.secondary)
                }
            }.padding(.horizontal, 10).frame(maxWidth: compact ? 108 : 200).fixedSize(horizontal: true, vertical: false).frame(height: headerControl)
                .background(tint.opacity(0.10), in: Capsule())
        }
        .buttonStyle(.plain)
        .accessibilityLabel("Inference monitor")
        .onHover { hovering in if !state.pinMonitor { state.showMonitor = hovering } }
        .popover(isPresented: $state.showMonitor, arrowEdge: .bottom) {
            VStack(alignment: .leading, spacing: 10) {
                Label("Inference monitor", systemImage: "waveform.path").font(.headline)
                monitorRow("Activity", state.busy ? state.sample?.stage ?? "Starting" : "Idle")
                if let sample = state.busy ? state.sample : state.lastInference {
                    if let model = sample.model { monitorRow("Engine", model) }
                    if let prompt = sample.prompt_tokens { monitorRow("Prompt tokens", "\(prompt)") }
                    if let tokens = sample.tokens { monitorRow("Generated tokens", "\(tokens)") }
                    if let rate = sample.tps { monitorRow("Decode rate", String(format: "%.1f tok/s", rate)) }
                    if let live = sample.live { monitorRow(state.busy ? "Active MLX" : "Last active MLX", mb(live)) }
                    if let peak = sample.peak { monitorRow("Last MLX peak", mb(peak)) }
                    if let n = sample.reused, n > 0 { monitorRow("Cached prompt tokens", "\(n)") }
                }
                if !state.busy { Text("The model releases after 90 seconds idle.").font(.caption).foregroundStyle(.secondary) }
                if state.pinMonitor { Button("Close monitor") { state.pinMonitor = false; state.showMonitor = false }.buttonStyle(.link) }
            }.padding(16).frame(width: 285)
        }
    }

    private func mb(_ bytes: Double) -> String { String(format: "%.0f MB", bytes / 1_000_000) }

    private func monitorRow(_ name: String, _ value: String) -> some View {
        HStack {
            Text(name).foregroundStyle(.secondary)
            Spacer()
            Text(value).monospacedDigit()
        }.font(.callout)
    }

    private var transcript: some View {
        ScrollViewReader { proxy in
            ScrollView {
                VStack(alignment: .leading, spacing: 23) {
                    if state.active?.turns.isEmpty != false { welcome }
                    ForEach(state.active?.turns ?? []) { turn in
                        conversation(turn).id(turn.id)
                    }
                    if let error = state.error { Label(error, systemImage: "exclamationmark.circle").foregroundStyle(.orange) }
                    Color.clear.frame(height: 1).id("bottom")
                }.frame(maxWidth: 720).padding(.horizontal, 27).padding(.vertical, 26)
                    .frame(maxWidth: .infinity)
            }
            .onChange(of: state.active?.turns.count) { _, _ in proxy.scrollTo("bottom", anchor: .bottom) }
            .onChange(of: state.busy) { _, _ in proxy.scrollTo("bottom", anchor: .bottom) }
            .onChange(of: state.sample?.partial) { _, _ in proxy.scrollTo("bottom", anchor: .bottom) }
        }
    }

    private var welcome: some View {
        VStack(alignment: .leading, spacing: 13) {
            Image(systemName: "point.3.connected.trianglepath.dotted").font(.system(size: 34)).foregroundStyle(tint)
            Text("What are you working on?").font(.system(size: 29, weight: .semibold))
            Text("Ask about the workspace, use a Git tool, or attach a file to propose an edit.")
                .foregroundStyle(.secondary).font(.body)
            if root.isEmpty {
                Button("Choose project folder", systemImage: "folder") { pickFolder { switchProject($0.path) } }
                    .buttonStyle(.borderedProminent)
            }
        }.padding(.top, 62).padding(.bottom, 28)
    }

    private func conversation(_ turn: EditTurn) -> some View {
        VStack(alignment: .leading, spacing: 13) {
            HStack {
                Spacer(minLength: 36)
                VStack(alignment: .leading, spacing: 7) {
                    TranscriptText(text: turn.prompt, root: root, canSave: false)
                    if !turn.path.isEmpty { Label(turn.path, systemImage: "doc").font(.caption).foregroundStyle(.secondary) }
                }.padding(13).background(tint.opacity(0.10), in: RoundedRectangle(cornerRadius: 14))
            }
            if let result = turn.result {
                if let events = result.activity, !events.isEmpty { activityTrail(events,live:false) }
                if let error = result.error {
                    Label(error, systemImage: "exclamationmark.circle").foregroundStyle(.orange).textSelection(.enabled)
                } else if let answer = result.answer {
                    VStack(alignment: .leading, spacing: 8) {
                        if result.route == "Browser · MCP" {
                            Text(verbatim:answer).textSelection(.enabled).fixedSize(horizontal:false,vertical:true)
                        } else if result.route == "Local workspace tool" || result.route?.hasPrefix("Tool LoRA") == true || result.route?.contains("Bash") == true {
                            CodePanel(language: String(turn.prompt.prefix(42)), code: answer, root: root, complete: false)
                        } else {
                            TranscriptText(text: answer, root: root, canSave: approvals != "Preview only" && !state.busy, saved: { state.recordOutput($0,event:.created) })
                        }
                        if result.truncated == true {
                            Label("Reply reached the local context limit",systemImage:"text.append").font(.caption).foregroundStyle(.secondary)
                            Button("Continue reply") { continueReply(turn, side: false) }
                                .disabled(state.busy || state.active?.turns.last?.id != turn.id)
                        }
                        if result.need_project == true {
                            Button("Choose folder and continue") {
                                pickFolder { folder in
                                    switchProject(folder.path)
                                    submitChat(turn.prompt,edit:false)
                                }
                            }.disabled(state.busy)
                        }
                        ForEach(result.outputs ?? [], id: \.self) { path in
                            Button {
                                let file = URL(fileURLWithPath:root).appendingPathComponent(path)
                                if ProjectFiles.inside(file,root:root) {
                                    NSWorkspace.shared.activateFileViewerSelecting([file])
                                }
                            } label: { Label(path,systemImage:"doc.text") }.buttonStyle(.link)
                        }
                        if let links = result.links {
                            ForEach(links, id: \.self) { link in
                                if let url = URL(string: link.url), ["http","https"].contains(url.scheme ?? "") {
                                    Button(link.title) { showBrowser(); browser.address = url.absoluteString; browser.go() }.buttonStyle(.link).font(.caption).disabled(state.busy || !online)
                                }
                            }
                        }
                        HStack {
                            if let route = result.route { Label(route.replacingOccurrences(of: "Studio", with: "Tackhammer").replacingOccurrences(of: "ImpulseAI", with: "Tackhammer"), systemImage: "cpu").font(.caption).foregroundStyle(.secondary) }
                        }
                    }
                }
                if let patch = result.patch {
                    let lines = patch.split(separator: "\n")
                    let added = lines.filter { $0.hasPrefix("+") && !$0.hasPrefix("+++") }.count
                    let removed = lines.filter { $0.hasPrefix("-") && !$0.hasPrefix("---") }.count
                    HStack(spacing: 12) {
                        Image(systemName: "doc.text.magnifyingglass").foregroundStyle(tint)
                            .frame(width: 34, height: 34).background(tint.opacity(0.10), in: RoundedRectangle(cornerRadius: 8))
                        VStack(alignment: .leading, spacing: 5) {
                            Text(result.source_path ?? turn.path).font(.callout.weight(.semibold)).lineLimit(1)
                            HStack(spacing: 7) {
                                Text("+\(added)").foregroundStyle(tint)
                                Text("−\(removed)").foregroundStyle(.red)
                                Text(result.validation ?? "Patch ready").foregroundStyle(.secondary)
                            }.font(.caption)
                        }
                        Spacer()
                        Button("Review patch") {
                            state.result = result
                            state.reviewPath = result.source_path ?? turn.path
                            state.gitStatus = nil
                            state.vmStatus = nil
                            state.inspector = true
                        }.buttonStyle(.bordered).disabled(state.busy)
                    }.padding(12).background(surface, in: RoundedRectangle(cornerRadius: 12))
                        .overlay(RoundedRectangle(cornerRadius: 12).strokeBorder(.primary.opacity(0.09)))
                }
                if result.patch != nil || (result.answer != nil && result.route?.contains("Qwen") == true) {
                    HStack(spacing: 10) {
                        Button { state.mark(turn.id, outcome: "helpful") } label: {
                            Image(systemName: turn.outcome == "helpful" ? "hand.thumbsup.fill" : "hand.thumbsup")
                        }.help("Mark successful locally")
                        Button { state.mark(turn.id, outcome: "needs-work") } label: {
                            Image(systemName: turn.outcome == "needs-work" ? "hand.thumbsdown.fill" : "hand.thumbsdown")
                        }.help("Mark needs work locally")
                    }.buttonStyle(.plain).font(.caption).foregroundStyle(.secondary)
                }
            } else if state.busy {
                if turn.path.isEmpty, let partial = state.sample?.partial, !partial.isEmpty {
                    TranscriptText(text: partial, root: root, streaming: true)
                }
                activityTrail(state.events,live:true)
            }
        }
    }

    private func showBrowser() {
        guard online else { return }
        state.inspector = false
        state.openTab(.web)
        browser.pageOpen = true
        browser.shown = true
    }

    private func addItem(_ name:String,_ icon:String,_ detail:String = "", action:@escaping ()->Void) -> some View {
        Button {
            state.showAdd = false
            DispatchQueue.main.async { action() }
        } label: {
            HStack(spacing:10) {
                Image(systemName:icon).foregroundStyle(.secondary).frame(width:17)
                Text(name).lineLimit(1).layoutPriority(1)
                if detail == "⌘U" {
                    Spacer()
                    Text(detail).font(.caption).padding(.horizontal,7).padding(.vertical,2).background(.quaternary,in:Capsule())
                } else {
                    Text(detail).foregroundStyle(.tertiary).lineLimit(1)
                    Spacer(minLength:0)
                }
            }.padding(.horizontal,10).frame(height:31).contentShape(Rectangle())
                .background(Color.primary.opacity(state.hoverTool == name ? 0.06 : 0),in:RoundedRectangle(cornerRadius:11))
        }.buttonStyle(.plain).onHover { over in
            if over { state.hoverTool = name } else if state.hoverTool == name { state.hoverTool = nil }
        }
    }

    private func questionCard(_ prompt: StudioQuestion) -> some View {
        VStack(alignment: .leading, spacing: 14) {
            HStack {
                Label("Question", systemImage: "questionmark.bubble")
                Text("· " + prompt.source).lineLimit(1)
                Spacer()
                Button { state.reply(nil) } label: { headerIcon("xmark") }.buttonStyle(.plain).help("Dismiss")
            }.foregroundStyle(.secondary)
            ScrollView {
                VStack(alignment: .leading, spacing: 12) {
                    Text(verbatim: prompt.question).font(.body.weight(.medium)).textSelection(.enabled)
                        .frame(maxWidth:.infinity,alignment:.leading).fixedSize(horizontal:false,vertical:true)
                    ForEach(prompt.options.indices, id: \.self) { i in
                        let option = prompt.options[i]
                        Button { state.response = option } label: {
                            HStack {
                                Text(String(i+1)).font(.caption).frame(width:22,height:22)
                                    .background(.primary.opacity(0.06),in:RoundedRectangle(cornerRadius:5))
                                Text(verbatim: option).multilineTextAlignment(.leading)
                                Spacer()
                                if state.response == option { Image(systemName:"checkmark").foregroundStyle(tint) }
                            }.padding(7).contentShape(Rectangle())
                                .background(tint.opacity(state.response == option ? 0.12 : 0),in:RoundedRectangle(cornerRadius:9))
                        }.buttonStyle(.plain)
                    }
                }
            }.frame(maxHeight: 176).fixedSize(horizontal:false,vertical:true).scrollBounceBehavior(.basedOnSize)
            HStack {
                if prompt.free {
                    Image(systemName:"pencil").foregroundStyle(.secondary)
                    TextField("Or write your own response",text:$state.response).textFieldStyle(.plain)
                }
                Spacer()
                Button("Skip") { state.reply(nil) }.keyboardShortcut(.cancelAction)
                Button("Send") { state.reply(state.response) }.keyboardShortcut(.defaultAction)
                    .disabled(state.response.trimmingCharacters(in:.whitespacesAndNewlines).isEmpty)
            }
        }.padding(16).frame(maxWidth:.infinity).background(.regularMaterial,in:RoundedRectangle(cornerRadius:20))
            .overlay(RoundedRectangle(cornerRadius:20).strokeBorder(.primary.opacity(0.12)))
            .shadow(color:.black.opacity(0.09),radius:8,y:3)
    }

    private func activityTrail(_ items: [String], live: Bool) -> some View {
        DisclosureGroup {
            VStack(alignment:.leading,spacing:6) {
                ForEach(items.indices,id:\.self) { i in
                    Text(verbatim:items[i]).textSelection(.enabled)
                }
            }.frame(maxWidth:.infinity,alignment:.leading).padding(.vertical,5)
        } label: {
            Label(live ? items.last ?? "Starting" : "Activity · \(items.count) steps", systemImage:"list.bullet.rectangle")
                .lineLimit(1)
        }.font(.callout).foregroundStyle(.secondary)
    }

    private func installProfile() {
        guard !state.busy, approvals != "Preview only" else { return }
        let panel = NSOpenPanel()
        panel.canChooseDirectories = true
        panel.canChooseFiles = true
        panel.message = "Choose a skill folder, SKILL.md or an agent TOML file. Only instructions are imported for all projects."
        panel.prompt = "Install"
        guard panel.runModal() == .OK, let url = panel.url else { return }
        let turn = EditTurn(prompt:"Install " + url.lastPathComponent,path:"")
        state.add(turn)
        perform(EditRequest(root:"",relative:"",instruction:url.path,mode:"",needle:"",replacement:"",
                            operation:"install_profile",permissions:approvals)) { state.complete(turn.id,with:$0) }
    }

    private var addMenu: some View {
        ScrollView {
            VStack(alignment:.leading,spacing:1) {
                Text("Add").foregroundStyle(.secondary).padding(7)
                addItem("Files and folders","paperclip","⌘U") { attachItem() }
                if approvals != "Preview only" {
                    addItem("Install a skill or agent…","square.and.arrow.down","Use across projects") { installProfile() }
                    if online {
                    addItem("Search the web","magnifyingglass",approvals == "Auto" ? "Send to Bing" : "Review before sending") { state.instruction = "/web " }
                    addItem("Open a website","globe","Beside this chat") { showBrowser() }
                    if browser.hasPage {
                        addItem("Ask about this page","cursorarrow") { showBrowser(); state.instruction = "/browser " }
                    }
                    }
                    addItem("Plugins", "puzzlepiece.extension", "Manage MCP servers") { state.settingsSection = "Plugins"; state.settingsOpen = true }
                    addItem("Terminal","terminal",vmLabel) { openTerminal() }
                }
                addItem("Skills","wand.and.stars") { submitChat("/skills",edit:false) }
                addItem("Agents","person.2") { submitChat("/agents",edit:false) }
                addItem("Build tools","wrench.and.screwdriver","Check VM setup") { submitChat("/tools",edit:false) }
                if root.isEmpty {
                    addItem("Open a project","folder","Use files and Git") { pickFolder { switchProject($0.path) } }
                } else {
                    Text("Project").foregroundStyle(.secondary).padding(7)
                    addItem("Build project","hammer",vmLabel) { submitChat("/build",edit:false) }
                    addItem("Run tests","checkmark.circle",vmLabel) { submitChat("/test",edit:false) }
                    addItem("Edit code or a notebook","doc.text") { state.fileSheet = true }
                    addItem("Preview media","photo") { pickMedia() }
                    addItem("List files","folder") { gitCommand("/files") }
                    addItem("Find code","text.magnifyingglass","Describe what it does") { state.instruction = "/search " }
                    addItem("Read a file","doc.plaintext","Enter its path") { state.instruction = "/read " }
                    addItem("Pick a tool for me","sparkles","Describe the task") { state.instruction = "/assist " }
                    Text("Git").foregroundStyle(.secondary).padding(7)
                    addItem("Show changed files","arrow.triangle.branch") { gitCommand("/status") }
                    addItem("Compare changes","plusminus") { gitCommand("/diff") }
                    addItem("Recent commits","clock") { gitCommand("/log") }
                }
            }.padding(8)
        }.frame(width:410).frame(maxHeight:360).fixedSize(horizontal:false,vertical:true)
            .background(surface).onDisappear { state.hoverTool = nil }
    }

    private func attachItem() {
        let panel = NSOpenPanel()
        panel.canChooseDirectories = true
        panel.canCreateDirectories = true
        if !root.isEmpty { panel.directoryURL = URL(fileURLWithPath:root) }
        guard panel.runModal() == .OK, let file = panel.url else { return }
        if file.hasDirectoryPath { switchProject(file.path); return }
        let folder = root.isEmpty ? file.deletingLastPathComponent().path : root
        guard ProjectFiles.inside(file,root:folder) else { state.error = "Choose a file inside this project."; return }
        if root.isEmpty { switchProject(folder) }
        let relative = String(file.resolvingSymlinksInPath().path.dropFirst(URL(fileURLWithPath:folder).resolvingSymlinksInPath().path.count+1))
        if ProjectFiles.media(relative,root:folder) != nil { previewMedia(relative); return }
        state.relative = relative + (file.pathExtension == "ipynb" ? "#cell=1" : "")
    }

    private var composer: some View {
        VStack(alignment: .leading, spacing: 10) {
            if !state.relative.isEmpty {
                HStack(spacing: 7) {
                    Button { state.fileSheet = true } label: { Label(state.relative, systemImage: "doc").lineLimit(1) }
                    Button { state.relative = ""; if state.mode == "Literal" || state.mode == "0.6B adapter" { state.mode = "Automatic" } } label: { Image(systemName: "xmark.circle.fill").foregroundStyle(.secondary) }
                        .help("Detach file")
                }.buttonStyle(.plain).font(.caption).padding(6)
                    .background(tint.opacity(0.10), in: RoundedRectangle(cornerRadius: 6))
                    .disabled(state.busy)
            }
            if state.mode == "Literal" {
                TextField("Find exact text", text: $state.needle, axis: .vertical).lineLimit(1...4)
                TextField("Replacement text", text: $state.replacement, axis: .vertical).lineLimit(1...4)
            } else {
                ZStack(alignment: .topLeading) {
                    if state.instruction.isEmpty {
                        Text(hasFile ? "Describe an edit…" : state.busy ? "Queue a follow-up…" : "Message the local model…").foregroundStyle(.secondary).padding(.leading, 5).padding(.top, 1)
                            .allowsHitTesting(false)
                    }
                    ComposerEditor(text: $state.instruction, send: run)
                        .accessibilityHint("Press Enter to send or Shift and Enter for a new line")
                }.modifier(ReadingStyle()).frame(height: 65)
            }
            HStack(spacing: 12) {
                Button { state.showAdd.toggle() } label: {
                    Image(systemName:"plus").font(.system(size:16,weight:.medium)).frame(width:28,height:28)
                        .background(Color.secondary.opacity(0.11),in:Circle())
                }.buttonStyle(.plain).help("Add files, tools or context").disabled(state.busy)
                    .popover(isPresented:$state.showAdd,arrowEdge:.bottom) { addMenu }
                approvalPicker
                Spacer()
                effortPicker
                if state.cancellableTurn != nil && !state.sideBusy {
                    stopButton
                } else {
                    Button(action: run) {
                        Image(systemName: state.busy ? "text.append" : "arrow.up").font(.system(size: 15, weight: .bold))
                            .foregroundStyle(.white).frame(width: 32, height: 32)
                            .background(ready ? tint : Color.gray.opacity(0.44), in: Circle())
                    }.buttonStyle(.plain).disabled(!ready)
                        .keyboardShortcut(.return, modifiers: .command)
                        .help(state.busy ? "Queue for the next turn · Enter" : hasFile ? "Submit edit for patch preview · Enter" : "Send message · Enter")
                }
            }
        }.padding(13).frame(maxWidth: 720)
            .background(surface, in: RoundedRectangle(cornerRadius: 16))
            .overlay(RoundedRectangle(cornerRadius: 16).strokeBorder(.primary.opacity(0.12)))
            .frame(maxWidth: .infinity)
    }

    private var effortPicker: some View {
        let level = state.mode == "4B local" ? 2 : state.mode.hasPrefix("0.6B") ? 0 : 1
        let title = state.mode == "Literal" ? "Replace" : ["Low","Medium","High"][level]
        return Button { state.effortOpen.toggle() } label: {
            HStack(spacing:5) { Text(title); Image(systemName:"chevron.down").font(.caption2) }
        }.buttonStyle(.plain).disabled(state.busy).help("Effort")
            .popover(isPresented:$state.effortOpen,arrowEdge:.bottom) {
                VStack(spacing:10) {
                    Text(title).font(.headline)
                        .frame(maxWidth: .infinity)
                        .overlay(alignment: .trailing) {
                            Button {
                                state.mode = "Automatic"
                                preferredEngine = state.mode
                            } label: {
                                Image(systemName: "arrow.counterclockwise").frame(width: 24, height: 24)
                            }
                            .buttonStyle(.plain)
                            .help("Reset to Medium")
                            .accessibilityLabel("Reset to Medium")
                        }
                    Text(state.mode == "Literal" ? "Find and replace text" : ["Fastest replies","Automatic for each task","More depth for harder tasks"][level])
                        .font(.callout).foregroundStyle(.secondary)
                    Slider(value:Binding(get:{ Double(level) },set:{ value in
                        state.mode = ["0.6B local","Automatic","4B local"][Int(value.rounded())]; preferredEngine = state.mode
                    }),in:0...2,step:1).accessibilityLabel("Effort").accessibilityValue(title)
                    HStack { Text("Low"); Spacer(); Text("Medium"); Spacer(); Text("High") }.font(.caption).foregroundStyle(.secondary)
                    if hasFile {
                        Divider()
                        Button(state.mode == "Literal" ? "Describe an edit" : "Find and replace…") {
                            state.mode = state.mode == "Literal" ? "Automatic" : "Literal"
                            state.effortOpen = false
                        }.buttonStyle(.plain)
                    }
                }.padding(16).frame(width:260)
            }
    }

    private func permissionTitle(_ key:String) -> String {
        key
    }

    private var approvalPicker: some View {
        let symbol = approvals == "Preview only" ? "eye" : approvals == "Ask first" ? "shield" : "checkmark.shield"
        return Button { state.approvalOpen.toggle() } label: {
            HStack(spacing: 5) {
                Image(systemName: symbol)
                Text(offline && approvals != "Preview only" ? "Offline · " + approvals : approvals).lineLimit(1)
                Image(systemName: "chevron.down").font(.caption2)
            }.font(.callout).foregroundStyle(tint).contentShape(Rectangle())
        }.buttonStyle(.plain).disabled(state.busy).help("Permissions")
            .popover(isPresented:$state.approvalOpen,arrowEdge:.bottom) {
                VStack(alignment:.leading,spacing:3) {
                    Text("How should Tackhammer approve actions?").font(.callout).foregroundStyle(.secondary).padding(8)
                    approvalRow("Ask first","hand.raised","Review each plan, shell command and web search.")
                    approvalRow("Auto","checkmark.shield","Run VM commands and create starter files. When online, allow tool downloads and explicit Bing searches.")
                    approvalRow("Preview only","eye","See plans and diffs without running them.")
                    Divider().padding(.horizontal,8)
                    Toggle(isOn: $offline) {
                        Label("Offline",systemImage:"wifi.slash")
                    }.toggleStyle(.switch).controlSize(.small).padding(.horizontal,10).padding(.top,6)
                        .disabled(approvals == "Preview only")
                    Text(online ? "Shell and build VMs can reach the internet and local network. Project code can send files. Existing edits require review." : "No VM network, downloads, browsing, web search or MCP. Cached tools and local models remain available.")
                        .font(.caption).foregroundStyle(.secondary).fixedSize(horizontal:false,vertical:true).padding(8)
                }.padding(8).frame(width:410)
                .onDisappear { state.hoveredApproval = nil }
            }
    }

    private func approvalRow(_ name:String, _ icon:String, _ detail:String) -> some View {
        let current = name == approvals
        return Button {
            approvals = name
            state.approvalOpen = false
        } label: {
            HStack(alignment:.top,spacing:10) {
                Image(systemName:icon).frame(width:18,height:18).foregroundStyle(current ? tint : Color.secondary)
                VStack(alignment:.leading,spacing:3) {
                    Text(name == "Auto" ? "Approve for me" : permissionTitle(name)).fontWeight(current ? .semibold : .regular)
                    Text(detail).foregroundStyle(.secondary).font(.callout).fixedSize(horizontal:false,vertical:true)
                }
                Spacer(minLength:0)
                if current { Image(systemName:"checkmark").fontWeight(.medium).foregroundStyle(tint) }
            }.padding(10).contentShape(Rectangle())
                .background(current ? tint.opacity(0.11) : Color.primary.opacity(state.hoveredApproval == name ? 0.055 : 0),in:RoundedRectangle(cornerRadius:10))
        }.buttonStyle(.plain).onHover { state.hoveredApproval = $0 ? name : nil }
            .accessibilityAddTraits(current ? .isSelected : [])
    }

    private var details: some View {
        ScrollView {
            VStack(alignment:.leading,spacing:12) {
                DisclosureGroup(isExpanded:$state.changesExpanded) {
                    Button {
                        state.details = false
                        DispatchQueue.main.async { state.inspector = true }
                    } label: {
                        Label(root.isEmpty ? "Review changes" : project + (state.branch.isEmpty ? "" : " · " + state.branch),
                              systemImage:"arrow.triangle.branch").lineLimit(1)
                            .padding(9).frame(maxWidth:.infinity,alignment:.leading)
                            .background(Color.primary.opacity(0.065),in:RoundedRectangle(cornerRadius:8))
                    }
                } label: { Text("Changes").foregroundStyle(.secondary) }
                if state.active?.sideTurns?.isEmpty == false || !state.linked.isEmpty {
                    Divider()
                    Text("Side chats").foregroundStyle(.secondary)
                    if let active = state.active, active.sideTurns?.isEmpty == false {
                        Button { state.details = false; openSideChat() } label: {
                            Label(active.sideTitle,systemImage:"bubble.left").lineLimit(1)
                        }
                    }
                    ForEach(state.linked.prefix(4)) { item in
                        Button { state.select(item); state.details = false } label: {
                            Label(item.title,systemImage:"bubble.left").lineLimit(1)
                        }.disabled(state.busy)
                    }
                }
                if let status = state.handoffStatus { Text(status).font(.caption).foregroundStyle(.secondary) }
                let notes = state.busy ? state.liveAgents : (state.active?.turns.last?.result?.agents ?? [])
                if !notes.isEmpty {
                    Divider()
                    Text("Subagents").foregroundStyle(.secondary)
                    DisclosureGroup {
                        ForEach(notes) { note in
                            Text(note.role + " · " + (note.summary.isEmpty ? note.status : note.summary))
                                .font(.callout).textSelection(.enabled).frame(maxWidth:.infinity,alignment:.leading)
                        }
                    } label: {
                        HStack(spacing:5) {
                            ForEach(notes) { note in
                                Image(systemName:note.role == "Tests" ? "checkmark.seal.fill" : note.role == "Review" ? "eye.fill" : "hammer.fill")
                                    .foregroundStyle(note.role == "Tests" ? Color.teal : note.role == "Review" ? Color.orange : Color.purple)
                                    .accessibilityLabel(note.role)
                            }
                            Text(agentSummary(notes)).foregroundStyle(.secondary)
                        }
                    }
                }
                Divider()
                HStack {
                    Text("Sources").foregroundStyle(.secondary)
                    Spacer()
                    Button { state.details = false; attachItem() } label: { Image(systemName:"plus") }
                        .disabled(state.busy).accessibilityLabel("Add source")
                }
                let paths = state.active?.turns.reversed().flatMap { turn in
                    (turn.path.isEmpty ? [] : [turn.path]) + (turn.result?.sources ?? []).map { $0.path }
                } ?? []
                let sources = NSOrderedSet(array:paths).array.compactMap { $0 as? String }
                ForEach(sources.prefix(state.allSources ? sources.count : 3),id:\.self) { path in
                    Button { state.relative = path; state.details = false } label: {
                        Label(URL(fileURLWithPath:path).lastPathComponent,systemImage:"doc").lineLimit(1).truncationMode(.middle)
                    }.disabled(state.busy).help(path)
                }
                if sources.count > 3 {
                    Button(state.allSources ? "Show less" : "View all (\(sources.count))") { state.allSources.toggle() }
                        .foregroundStyle(.secondary)
                }
            }.buttonStyle(.plain).padding(18)
        }.frame(width:315).frame(maxHeight:420).fixedSize(horizontal:false,vertical:true)
            .task(id:root) { state.allSources = false; await loadBranch() }
    }

    private func collapsePane() {
        browser.expanded = false; browser.shown = false; state.inspector = false
    }

    private func openSideChat() {
        state.openTab(.side)
        browser.shown = true
    }

    private func closeWeb() {
        let shown = browser.shown, expanded = browser.expanded
        browser.close()
        browser.shown = shown
        browser.expanded = expanded
        state.closeTab(.web)
    }

    private func closeTab(_ target:PaneTab) {
        let last = state.tabs.count == 1
        if target == .terminal { shell.end() }
        if target == .files { files.reset() }
        if target == .web { closeWeb() } else { state.closeTab(target) }
        if last { collapsePane() }
    }

    private func tabLabel(_ tab:PaneTab) -> (String,String) {
        switch tab {
        case .launcher: return ("New tab","plus")
        case .web: return (browser.title,"globe")
        case .side: return (state.active?.sideTitle ?? "Side chat","bubble.left")
        case .terminal: return (root.isEmpty ? "Terminal" : project,"terminal")
        case .files: return ("Files","folder")
        case .page(let id): return (state.active?.pages?.first { $0.id == id }?.label ?? "Page","doc.text")
        }
    }

    private func tabButton(_ tab:PaneTab) -> some View {
        let (title,icon) = tabLabel(tab)
        let selected = state.tab == tab
        return HStack(spacing:4) {
            Button { state.openTab(tab) } label: {
                Label(title,systemImage:icon).lineLimit(1).frame(maxWidth:135,alignment:.leading).contentShape(Rectangle())
            }.help(title).accessibilityAddTraits(selected ? .isSelected : [])
            if selected {
                Button { closeTab(tab) } label: {
                    Image(systemName:"xmark").font(.caption).frame(width:22,height:24).contentShape(Rectangle())
                }.accessibilityLabel("Close " + title)
            }
        }.padding(.horizontal,9).frame(height:32)
            .foregroundStyle(selected ? Color.primary : Color.secondary)
            .background(Color.primary.opacity(selected ? 0.075 : 0),in:RoundedRectangle(cornerRadius:10))
    }

    private var pane: some View {
        VStack(spacing:0) {
            HStack(spacing:6) {
                ScrollViewReader { proxy in
                    ScrollView(.horizontal,showsIndicators:false) {
                        HStack(spacing:3) {
                            ForEach(state.tabs,id:\.self) { tab in tabButton(tab).id(tab) }
                        }
                    }.onChange(of:state.tab,initial:true) { _,tab in proxy.scrollTo(tab) }
                }
                Button { state.openTab(.launcher) } label: { headerIcon("plus") }.help("New tab")
                Button { browser.expanded.toggle() } label: {
                    headerIcon(browser.expanded ? "arrow.down.right.and.arrow.up.left" : "arrow.up.left.and.arrow.down.right")
                }.help(browser.expanded ? "Restore chat" : "Expand pane")
                Button(action:collapsePane) { headerIcon("sidebar.right") }.help("Hide side pane")
            }.buttonStyle(.plain).padding(.horizontal,10).frame(height:headerHeight)
            Divider()
            switch state.tab {
            case .launcher: launcher
            case .side: sideConversation
            case .terminal: terminalPane
            case .web:
                WebPane(browser:browser,busy:state.busy) { browser.expanded = false; state.instruction = "/browser " }
            case .files:
                if root.isEmpty {
                    Button("Open a project…") { pickFolder { folder in
                        switchProject(folder.path)
                        DispatchQueue.main.async { state.openTab(.files); browser.shown = true }
                    } }.disabled(state.busy).frame(maxWidth:.infinity,maxHeight:.infinity)
                } else {
                    ProjectBrowser(root:root,outputs:state.active?.outputs ?? [],attach:{ name in
                        state.relative = name
                        browser.expanded = false
                    },view:files)
                }
            case .page(let id):
                if let page = state.active?.pages?.first(where:{ $0.id == id }) {
                    WikiEditor(page:Binding(get:{ state.active?.pages?.first { $0.id == id } ?? page },set:{ value in
                        guard let i = state.sessions.firstIndex(where:{ $0.id == state.session }),
                              let j = state.sessions[i].pages?.firstIndex(where:{ $0.id == id }) else { return }
                        state.sessions[i].pages?[j] = value
                    }),preview:$state.previewWiki).id(id)
                        .task(id:page.body + "\0" + page.title) {
                            try? await Task.sleep(for:.milliseconds(350))
                            if !Task.isCancelled { state.persist() }
                        }.onDisappear { state.persist() }
                }
            }
        }.background(surface)
    }

    @FocusState private var terminalFocused: Bool

    private func openTerminal() {
        guard approvals != "Preview only" else { return }
        state.openTab(.terminal)
        browser.shown = true
    }

    private var terminalNotice:String {
        (root.isEmpty ? "Empty VM." : "Temporary project copy. Edits stay in the VM.") +
        (online ? " Commands can send data online." : " No internet access.")
    }

    private var terminalPane: some View {
        ScrollViewReader { proxy in
            ScrollView {
                VStack(alignment:.leading,spacing:8) {
                    HStack {
                        Text(root.isEmpty ? "Bash" : project).foregroundStyle(.blue).bold().lineLimit(1)
                        if !state.branch.isEmpty { Text("on"); Text(state.branch).foregroundStyle(.purple).lineLimit(1) }
                        Spacer()
                        Menu {
                            Text(terminalNotice)
                            Button("Clear output") { shell.transcript = "" }
                            Button("End session") { shell.end() }.disabled(!shell.running)
                        } label: { Label(vmLabel,systemImage:online ? "globe" : "lock") }
                            .menuStyle(.borderlessButton).fixedSize().font(.caption)
                    }
                    if !shell.running { Text(terminalNotice).font(.caption).foregroundStyle(.secondary) }
                    if !shell.transcript.isEmpty { Text(verbatim:shell.transcript).textSelection(.enabled) }
                    HStack {
                        Text("➜").foregroundStyle(tint)
                        if shell.running && !shell.ready { ProgressView().controlSize(.small); Text("Starting VM…") }
                        else {
                            TextField("",text:$shell.draft).textFieldStyle(.plain).focused($terminalFocused)
                                .accessibilityLabel("Terminal command").onSubmit { requestTerminal() }
                                .onAppear { terminalFocused = true }
                        }
                    }.id("prompt")
                }.font(.system(size:14,design:.monospaced)).padding(16).frame(maxWidth:.infinity,alignment:.leading)
            }.onChange(of:shell.transcript,initial:true) { _,_ in proxy.scrollTo("prompt") }
        }.task(id:root) { await loadBranch() }
    }

    private func requestTerminal() {
        let command = shell.draft
        guard approvals != "Preview only", !state.confirmBash else { return }
        if shell.running || approvals == "Auto" { runTerminal(command); return }
        guard !state.busy else { return }
        state.terminalApproval = true
        state.bashCommand = command
        state.confirmBash = true
    }

    private func runTerminal(_ command:String) {
        guard approvals != "Preview only", state.tab == .terminal else { return }
        shell.send(command,runtime:bundledRuntime,project:root,online:online)
    }

    private func loadBranch() async {
        let path = root
        let name = await Task.detached(priority:.utility) { ProjectIndex.branchName(path) }.value
        if !Task.isCancelled && root == path { state.branch = name }
    }

    private var sideConversation: some View {
        let turns = state.active?.sideTurns ?? []
        return VStack(spacing: 0) {
            HStack(spacing:8) {
                Image(systemName:state.shareMain ? "link" : "link.badge.plus")
                Text(state.shareMain ? state.active?.title ?? "Main chat" : "Main chat paused").lineLimit(1)
                Spacer(minLength:4)
                Menu {
                    Toggle("Include main chat in new prompts",isOn:$state.shareMain)
                    Divider()
                    Button("Copy conversation") {
                        let text = turns.map { $0.prompt + "\n\n" + ($0.result?.answer ?? "") }.joined(separator:"\n\n")
                        NSPasteboard.general.clearContents()
                        NSPasteboard.general.setString(text,forType:.string)
                    }.disabled(turns.isEmpty)
                    Button("Clear side chat…",role:.destructive) { state.clearSide = true }
                        .disabled(turns.isEmpty && state.sideDraft.isEmpty)
                } label: { Image(systemName:"ellipsis").frame(width:26,height:24).contentShape(Rectangle()) }
                .menuStyle(.borderlessButton).menuIndicator(.hidden).fixedSize()
                .help("Side chat options").accessibilityLabel("Side chat options").disabled(state.busy)
                .confirmationDialog("Clear side chat and its draft? The main chat stays intact.",isPresented:$state.clearSide) {
                    Button("Clear side chat",role:.destructive) { state.resetSide() }
                }
            }.font(.callout).foregroundStyle(.secondary).padding(.horizontal,16).padding(.vertical,6)
            ScrollViewReader { proxy in
                ScrollView {
                    LazyVStack(alignment: .leading, spacing: 16) {
                        if turns.isEmpty {
                            Text(state.shareMain ? "Ask about the main chat" : "Start a side chat").font(.title3.weight(.semibold))
                                .padding(.top, 32)
                            Text(state.shareMain ? "Follow up here without interrupting the conversation." : "New prompts omit the main conversation. Existing side messages and project context still apply.")
                                .foregroundStyle(.secondary)
                        }
                        ForEach(turns) { turn in
                            HStack {
                                Spacer(minLength: 16)
                                Text(verbatim: turn.prompt).modifier(ReadingStyle()).textSelection(.enabled)
                                    .padding(11).background(tint.opacity(0.10), in: RoundedRectangle(cornerRadius: 14))
                            }
                            if let result = turn.result {
                                if let error = result.error { Text(error).foregroundStyle(.orange) }
                                if let answer = result.answer {
                                    TranscriptText(text: answer, root: root, canSave: false)
                                    if result.truncated == true && turns.last?.id == turn.id {
                                        Button("Continue reply") { continueReply(turn, side: true) }.disabled(state.busy)
                                    }
                                }
                            } else if state.sideBusy {
                                activityTrail(state.events, live: true)
                                if let partial = state.sample?.partial {
                                    TranscriptText(text: partial, root: root, streaming: true)
                                }
                            }
                        }
                        Color.clear.frame(height: 1).id("side-end")
                    }.frame(maxWidth: .infinity, alignment: .leading).padding(16)
                }
                .onAppear { proxy.scrollTo("side-end",anchor:.bottom) }
                .onChange(of: turns.count) { _,_ in proxy.scrollTo("side-end", anchor:.bottom) }
                .onChange(of: state.sideBusy) { _,_ in proxy.scrollTo("side-end", anchor:.bottom) }
            }
            if let prompt = state.question, state.sideBusy {
                questionCard(prompt).padding(.horizontal,14)
            }
            sideComposer
        }
    }

    private var sideComposer: some View {
        let last = state.active?.sideTurns?.last?.result?.answer ?? ""
        let main = state.active?.turns.last?.result?.answer ?? ""
        let title = state.sideMode == "4B local" ? "High" : state.sideMode == "0.6B local" ? "Low" : "Medium"
        return VStack(spacing:10) {
            ZStack(alignment:.topLeading) {
                if state.sideDraft.isEmpty {
                    Text("Ask a follow-up…").foregroundStyle(.secondary).padding(.leading,5).allowsHitTesting(false)
                }
                ComposerEditor(text:$state.sideDraft,send:sendSide)
            }.modifier(ReadingStyle()).frame(height:46)
            HStack(spacing:10) {
                Menu {
                    Button("Add latest main reply to draft") {
                        state.sideDraft += (state.sideDraft.isEmpty ? "" : "\n\n") + main
                    }.disabled(main.isEmpty)
                    Button("Add side reply to main draft") {
                        state.instruction += (state.instruction.isEmpty ? "" : "\n\n") + last
                    }.disabled(last.isEmpty || state.mode == "Literal")
                } label: { Image(systemName:"plus").font(.title3).frame(width:28,height:28).background(Color.primary.opacity(0.06),in:Circle()) }
                .menuStyle(.borderlessButton).menuIndicator(.hidden).fixedSize()
                .accessibilityLabel("Add to draft").help("Add to draft").disabled(state.busy)
                Spacer(minLength:0)
                Menu {
                    Picker("Side chat effort",selection:$state.sideMode) {
                        Text("Low").tag("0.6B local")
                        Text("Medium").tag("Automatic")
                        Text("High").tag("4B local")
                    }.pickerStyle(.inline)
                } label: {
                    HStack(spacing:5) { Text(title); Image(systemName:"chevron.down").font(.caption2) }
                }.menuStyle(.borderlessButton).menuIndicator(.hidden).fixedSize()
                    .help("Side chat effort").disabled(state.busy)
                if state.sideBusy { stopButton } else {
                    Button(action:sendSide) {
                        Image(systemName:"arrow.up").font(.system(size:16,weight:.semibold))
                            .foregroundStyle(canvas).frame(width:32,height:32).background(tint,in:Circle())
                    }.buttonStyle(.plain).accessibilityLabel("Send to side chat")
                    .disabled(state.busy || runtime.isEmpty || state.sideDraft.trimmingCharacters(in:.whitespacesAndNewlines).isEmpty)
                }
            }
        }.padding(12).background(canvas,in:RoundedRectangle(cornerRadius:18))
            .overlay(RoundedRectangle(cornerRadius:18).strokeBorder(.primary.opacity(0.10))).padding(12)
    }

    private func continueReply(_ previous: EditTurn, side: Bool) {
        guard !state.busy, let text = previous.result?.answer else { return }
        let prompt = "Continue from the last sentence without repeating earlier text."
        let turn = EditTurn(prompt: "Continue reply",path:"")
        let request = EditRequest(root: "",relative:"",instruction:prompt,mode:side ? state.sideMode : (state.mode == "Literal" ? "Automatic" : state.mode),
            needle:"",replacement:"",operation:"side",
            history:[ChatPair(user:String(previous.prompt.prefix(400)),assistant:String(text.suffix(1400)))],
            session_id:state.session.uuidString + (side ? "-side" : ""),steerable:false)
        if side {
            guard let index = state.sessions.firstIndex(where: { $0.id == state.session }) else { return }
            state.sessions[index].sideTurns?.append(turn)
            state.sideBusy = true
            perform(request) { response in
                state.sideBusy = false
                guard let i = state.sessions.firstIndex(where: { $0.id == state.session }),
                      let j = state.sessions[i].sideTurns?.firstIndex(where: { $0.id == turn.id }) else { return }
                state.sessions[i].sideTurns?[j].result = response
                state.persist()
            }
        } else {
            state.add(turn)
            perform(request) { state.complete(turn.id,with:$0) }
        }
    }

    private func sendSide() {
        let text = state.sideDraft.trimmingCharacters(in:.whitespacesAndNewlines)
        guard !text.isEmpty, !state.busy, !runtime.isEmpty, let parent = state.active,
              let index = state.sessions.firstIndex(where: { $0.id == parent.id }) else { return }
        func pairs(_ items: [EditTurn]) -> [ChatPair] {
            items.suffix(32).compactMap { turn in
                guard let result = turn.result, let answer = result.answer ?? result.patch ?? result.validation else { return nil }
                return ChatPair(user:String(turn.prompt.prefix(1200)),assistant:String(answer.prefix(2400)),outcome:turn.outcome)
            }
        }
        let turn = EditTurn(prompt:text,path:"")
        let request = EditRequest(root:parent.root,relative:"",instruction:text,
            mode:state.sideMode,needle:"",replacement:"",
            operation:"side",history:pairs(parent.sideTurns ?? []),main_history:state.shareMain ? pairs(parent.turns) : nil,
            session_id:parent.id.uuidString + "-side")
        state.sessions[index].sideTurns = (parent.sideTurns ?? []) + [turn]
        state.sideDraft = ""
        state.sideBusy = true
        perform(request) { response in
            state.sideBusy = false
            guard let i = state.sessions.firstIndex(where: { $0.id == parent.id }),
                  let j = state.sessions[i].sideTurns?.firstIndex(where: { $0.id == turn.id }) else { return }
            state.sessions[i].sideTurns?[j].result = response
            state.persist()
        }
    }

    private func tile(_ title:String,_ icon:String,_ action:@escaping ()->Void) -> some View {
        Button(action:action) {
            VStack(alignment:.leading,spacing:14) {
                Image(systemName:icon)
                Text(title).lineLimit(1)
            }.padding(.leading,16).frame(maxWidth:.infinity,minHeight:82,alignment:.leading)
                .background(Color.primary.opacity(0.045),in:RoundedRectangle(cornerRadius:15))
        }.buttonStyle(.plain).disabled(state.busy)
    }

    private var launcher: some View {
        GeometryReader { geo in
            ScrollView {
                VStack(alignment:.leading,spacing:16) {
                    HStack(spacing:10) {
                        Image(systemName:"magnifyingglass").foregroundStyle(.secondary)
                        TextField("Search files or enter a URL",text:$browser.query).textFieldStyle(.plain)
                            .onSubmit { openQuery() }.disabled(state.busy)
                    }.padding(17).background(surface,in:Capsule())
                        .overlay(Capsule().stroke(Color.secondary.opacity(0.15))).shadow(color:.black.opacity(0.06),radius:10,y:3)
                    if !browser.status.isEmpty { Text(browser.status).foregroundStyle(.secondary) }
                    ForEach(browser.matches,id: \.self) { name in
                        Button { state.relative = name; collapsePane() } label: { Label(name,systemImage:"doc").lineLimit(1) }.disabled(state.busy)
                    }
                    Text("Open").foregroundStyle(.secondary).padding(.top,18)
                    LazyVGrid(columns:Array(repeating:GridItem(.flexible(),spacing:9),count:2),spacing:9) {
                        tile("Side chat","bubble.left") { openSideChat() }
                        tile("Terminal","terminal") { openTerminal() }.disabled(approvals == "Preview only")
                        tile("Page","doc.text") { state.newPage() }
                        tile("Files","folder") { state.openTab(.files) }
                    }
                    if let pages = state.active?.pages, !pages.isEmpty {
                        Text("Pages").foregroundStyle(.secondary)
                        ForEach(pages) { page in
                            Button { state.openTab(.page(page.id)) } label: {
                                Label(page.label,systemImage:"doc.text").lineLimit(1)
                            }.buttonStyle(.plain)
                        }
                    }
                    if let outputs = state.active?.outputs, !outputs.isEmpty {
                        Text("Suggested").foregroundStyle(.secondary).padding(.top,18)
                        ForEach(outputs.prefix(4),id: \.self) { path in ProjectPreview(url:URL(fileURLWithPath:path)) }
                    }
                }.padding(21).padding(.top,max(0,geo.size.height * 0.25 - 18))
            }
        }
    }

    private func openQuery() {
        let query = browser.query.trimmingCharacters(in:.whitespacesAndNewlines)
        guard !state.busy, !query.isEmpty else { return }
        browser.matches = []; browser.status = ""
        let local = query.hasPrefix("localhost:") || query.hasPrefix("127.0.0.1:")
        let domain = query.range(of:#"(?i)^(?:[a-z0-9-]+\.)+(?:com|org|net|io|dev|app|ai|edu|gov|co|us|uk)(?:[/?].*)?$"#,options:.regularExpression) != nil
        if query.contains("://") || local || domain {
            guard online else { browser.status = "Web access is off."; return }
            showBrowser()
            browser.address = local ? "http://" + query : query
            browser.go()
        } else if !root.isEmpty {
            perform(EditRequest(root:root,relative:"",instruction:"/findfile " + query,mode:"Automatic",needle:"",replacement:"",operation:"chat")) { result in
                browser.matches = (result.answer ?? "").split(separator:"\n").map(String.init)
                if browser.matches.isEmpty { browser.status = "No matching files. For a website, include https://." }
            }
        } else { browser.status = "Choose a project to search files or enter a URL with https://." }
    }

    private func outputList(_ session:EditSession) -> some View {
        let paths = session.outputs ?? []
        let events = paths.map { path -> FileEvent in
            guard FileManager.default.fileExists(atPath:path),
                  URL(fileURLWithPath:path).resolvingSymlinksInPath().path == path else { return .missing }
            return session.fileEvents?[path] ?? .saved
        }
        let summary = FileEvent.allCases.compactMap { event -> String? in
            let count = events.filter { $0 == event }.count
            return count == 0 ? nil : "\(count) " + event.rawValue.lowercased()
        }.joined(separator:"  ·  ")
        return VStack(alignment:.leading,spacing:10) {
            Text("Session files · \(paths.count)").font(.headline)
            Text(summary).font(.callout).foregroundStyle(.secondary)
            ScrollView {
                LazyVStack(alignment:.leading,spacing:8) {
                    ForEach(Array(paths.enumerated()),id:\.element) { index,path in
                        let file = URL(fileURLWithPath:path)
                        let event = events[index]
                        HStack(spacing:8) {
                            VStack(alignment:.leading,spacing:2) {
                                if event == .missing { Text(file.lastPathComponent).lineLimit(1).foregroundStyle(.secondary) }
                                else { ProjectPreview(url:file).id(file).lineLimit(1).truncationMode(.middle) }
                                let parent = file.deletingLastPathComponent().path
                                if parent != session.root && parent.hasPrefix(session.root + "/") {
                                    Text(String(parent.dropFirst(session.root.count+1))).font(.caption).foregroundStyle(.secondary).lineLimit(1).truncationMode(.middle)
                                }
                            }
                            Spacer(minLength:0)
                            Text(event.rawValue).font(.caption.weight(.medium)).fixedSize()
                                .foregroundStyle(event.color).padding(.horizontal,7).padding(.vertical,3)
                                .background(event.color.opacity(0.12),in:Capsule())
                            Button { NSWorkspace.shared.activateFileViewerSelecting([file]) } label: {
                                Image(systemName:"folder").frame(width:24,height:26).contentShape(Rectangle())
                            }.buttonStyle(.plain).foregroundStyle(.secondary).help("Reveal in Finder").disabled(event == .missing)
                        }.help(path)
                    }
                }
            }.frame(maxHeight:min(220,CGFloat(paths.count)*44))
        }
    }

    private var inspector: some View {
        VStack(alignment: .leading, spacing: 13) {
            if state.result?.patch != nil {
                HStack {
                    VStack(alignment:.leading,spacing:3) {
                        Text(state.gitStatus?.hasPrefix("Applied ") == true ? "Applied" : "Proposed edit").font(.caption).foregroundStyle(.secondary)
                        Text(state.reviewPath).lineLimit(1).truncationMode(.middle)
                    }
                    Spacer()
                    Button("Export", systemImage:"square.and.arrow.up",action:export).disabled(state.busy)
                }
                Divider()
            }
            if let session = state.active, session.outputs?.isEmpty == false {
                outputList(session)
                if state.result?.patch != nil { Divider() }
            }
            if let result = state.result, let patch = result.patch {
                Button("Apply reviewed patch", systemImage: "checkmark.circle") { state.confirmApply = true }
                    .disabled(state.busy || approvals == "Preview only" || result.source_hash == nil ||
                              state.reviewPath.isEmpty || state.gitStatus?.hasPrefix("Applied ") == true)
                    .confirmationDialog("Apply this patch to \(state.reviewPath)?", isPresented: $state.confirmApply) {
                        Button("Apply patch") { applyPatch() }
                    } message: {
                        Text("This writes to the working tree. The patch stays unstaged.")
                    }
                if let status = state.gitStatus { Text(status).font(.caption).textSelection(.enabled) }
                if let engine = result.route { monitorRow("Engine", engine) }
                if let elapsed = result.seconds { monitorRow("Elapsed", String(format: "%.2f s", elapsed)) }
                if let peak = result.peak, peak > 0 { monitorRow("MLX peak", mb(peak)) }
                Button("Check in Apple VM", systemImage: "shield.checkered") {
                    if approvals == "Ask first" { state.confirmGuest = true } else { checkGuest() }
                }.disabled(state.busy || approvals == "Preview only" || result.candidate == nil)
                    .confirmationDialog("Send this candidate to the offline Apple VM?", isPresented: $state.confirmGuest) {
                        Button("Run offline check") { checkGuest() }
                    } message: {
                        Text("The VM receives only this candidate file and has no shared folders or network.")
                    }
                if let status = state.vmStatus { Text(status).font(.caption).foregroundStyle(.secondary) }
                ScrollView([.horizontal, .vertical]) {
                    LazyVStack(alignment: .leading, spacing: 0) {
                        ForEach(Array(patch.split(separator: "\n", omittingEmptySubsequences: false).enumerated()), id: \.offset) { _, line in
                            Text(line.isEmpty ? " " : String(line))
                                .foregroundStyle(line.hasPrefix("+") ? tint : line.hasPrefix("-") ? .red : .secondary)
                                .padding(.horizontal, 9).padding(.vertical, 2)
                        }
                    }.font(.system(.caption, design: .monospaced)).textSelection(.enabled)
                }.background(surface, in: RoundedRectangle(cornerRadius: 8))
            } else if state.active?.outputs?.isEmpty != false {
                Text("New files and proposed edits will appear here.").foregroundStyle(.secondary)
            }
            Spacer(minLength: 0)
        }.padding(16).background(surface)
    }

    private func switchProject(_ path: String) {
        state.collapsed.remove(path)
        if root == path { return }
        root = path
        state.start(root: path)
    }

    private func pickMedia() {
        let panel = NSOpenPanel()
        let folder = URL(fileURLWithPath: root).resolvingSymlinksInPath()
        panel.directoryURL = folder
        guard panel.runModal() == .OK, let file = panel.url else { return }
        let path = String(file.resolvingSymlinksInPath().path.dropFirst(folder.path.count + 1))
        guard ProjectFiles.inside(file, root: root), ProjectFiles.media(path, root: root) != nil else {
            state.error = "Choose an image, movie, audio file or PDF in this project."
            return
        }
        previewMedia(path)
    }

    private func previewMedia(_ path:String) {
        let turn = EditTurn(prompt: "![Preview](" + path + ")", path: "")
        state.add(turn)
        state.complete(turn.id, with: EditResult(answer: "Local preview only. The model has no access to the media contents.", route: "Tackhammer"))
    }

    private func pickFile() {
        let folder = URL(fileURLWithPath: root, isDirectory: true).resolvingSymlinksInPath()
        let picker = NSOpenPanel()
        picker.directoryURL = folder
        if picker.runModal() == .OK, let file = picker.url {
            let path = file.resolvingSymlinksInPath().path
            let prefix = folder.path.hasSuffix("/") ? folder.path : folder.path + "/"
            if path.hasPrefix(prefix) {
                state.relative = String(path.dropFirst(prefix.count)) + (file.pathExtension.lowercased() == "ipynb" ? "#cell=1" : "")
                state.fileSheet = false
            }
            else { state.error = "Choose a source file inside the current workspace."; state.fileSheet = false }
        }
    }
    func pickFolder(forWorktree: Bool = false, _ apply: (URL) -> Void) {
        let panel = NSOpenPanel()
        panel.canCreateDirectories = true
        panel.canChooseFiles = false
        panel.canChooseDirectories = true
        if forWorktree {
            panel.title = "Choose worktree destination"
            panel.message = "Choose a folder on this Mac or an external drive. Available space is checked before checkout."
            let keys: Set<URLResourceKey> = [.volumeIsInternalKey, .volumeIsLocalKey]
            let volumes = FileManager.default.mountedVolumeURLs(includingResourceValuesForKeys: Array(keys), options: [.skipHiddenVolumes]) ?? []
            let hasExternal = volumes.contains { url in
                guard let values = try? url.resourceValues(forKeys: keys) else { return false }
                return values.volumeIsInternal == false && values.volumeIsLocal == true
            }
            if hasExternal { panel.directoryURL = URL(fileURLWithPath: "/Volumes", isDirectory: true) }
        }
        if panel.runModal() == .OK, let url = panel.url { apply(url) }
    }

    private func agentSummary(_ notes:[AgentFinding]) -> String {
        let done = notes.filter { $0.status == "Done" }.count
        let running = notes.filter { $0.status == "Running" }.count
        if running > 0 { return "\(done) done · \(running) running" }
        return done == notes.count ? "\(done) done" : "\(done) done · \(notes.count - done) skipped"
    }

    private var stopButton: some View {
        Button(action:stopTurn) {
            Image(systemName:"stop.fill").font(.system(size:13))
                .foregroundStyle(canvas).frame(width:32,height:32).background(Color.primary,in:Circle())
        }.buttonStyle(.plain).disabled(state.stopping)
            .keyboardShortcut(".",modifiers:.command)
            .accessibilityLabel("Stop response").help("Stop response · ⌘.   Enter queues a follow-up")
    }

    private func stopTurn() {
        guard let id = state.cancellableTurn, !state.stopping else { return }
        state.stopping = true
        if !pendingMessages.isEmpty { state.pausedQueues.insert(state.session) }
        state.steering = nil
        if state.question != nil { state.reply(nil) }
        state.record("Stopping")
        Task { await Worker.shared.stop(id) }
    }

    private var pendingMessages: [WorkbenchState.FollowUp] {
        state.queued.filter { $0.session == state.session }
    }

    private var queuePanel: some View {
        ScrollView {
            VStack(spacing: 4) {
                if state.pausedQueues.contains(state.session) && !state.busy {
                    Button("Resume queue") { state.pausedQueues.remove(state.session); drainQueue() }
                }
                ForEach(pendingMessages) { item in
                    HStack(spacing: 10) {
                        Image(systemName:"text.append").foregroundStyle(.secondary)
                        Text(verbatim:item.text).lineLimit(2).help(item.text)
                        Spacer()
                        Button { steer(item) } label: { Label("Steer",systemImage:"arrow.turn.down.right") }
                            .disabled(!state.generating || state.steering != nil || state.sample?.stage != "Decoding")
                            .help("Restart this reply with your follow-up")
                        Button { state.queued.removeAll { $0.id == item.id } } label: { Image(systemName:"trash") }
                            .help("Remove from queue").accessibilityLabel("Remove from queue")
                    }.padding(.horizontal,14).padding(.vertical,9)
                }
            }.buttonStyle(.plain)
        }.frame(maxHeight:102).fixedSize(horizontal:false,vertical:true).scrollBounceBehavior(.basedOnSize)
            .background(.primary.opacity(0.055),in:RoundedRectangle(cornerRadius:14))
    }

    private func steer(_ item: WorkbenchState.FollowUp) {
        guard state.generating, state.steering == nil, state.question == nil,
              state.sample?.stage == "Decoding", item.session == state.session,
              let index = state.queued.firstIndex(where: { $0.id == item.id }) else { return }
        do {
            try Data().write(to:state.interrupt,options:.atomic)
            state.steering = state.queued.remove(at:index).text
            state.sample = InferenceSample(stage:"Updating reply")
        } catch { state.error = error.localizedDescription }
    }

    private func drainQueue() {
        guard !state.pausedQueues.contains(state.session), !state.busy, !state.confirmWeb, !state.confirmBash, state.question == nil,
              let i = state.queued.firstIndex(where: { $0.session == state.session }) else { return }
        let message = state.queued.remove(at:i)
        submitChat(message.text, edit:false)
    }

    func run() {
        guard ready else { return }
        if state.busy {
            if pendingMessages.isEmpty { state.pausedQueues.remove(state.session) }
            state.queued.append(.init(session:state.session,text:state.instruction))
            state.instruction = ""
            return
        }
        let draft = state.instruction.trimmingCharacters(in: .whitespacesAndNewlines)
        let lower = draft.lowercased()
        let directURL = lower.range(of: #"^(?:(?:could|can|would) you )?(?:please )?(?:open|visit|go to) (?:https?://|(?:[a-z0-9-]+\.)+[a-z]{2,}(?:[/? ]|$))"#,options:.regularExpression) != nil
        let browserIntent = browser.shown && browser.hasPage && state.tab == .web && !state.inspector && !hasFile && lower.range(of: #"^(click |hover |scroll |type |summarize this page|what.s on this page)"#,options:.regularExpression) != nil
        if lower == "/browser" || lower.hasPrefix("/browser ") || directURL || browserIntent || lower == "open browser" {
            guard online else { state.error = "Browser is disabled while internet access is off."; return }
            showBrowser()
            var goal = lower.hasPrefix("/browser") ? String(draft.dropFirst(8)).trimmingCharacters(in:.whitespaces) : draft
            if directURL {
                let address = draft.replacingOccurrences(of:#"(?i)^(?:(?:could|can|would) you )?(?:please )?(?:open|visit|go to) "#,with:"",options:.regularExpression)
                goal = address.contains("://") ? address : "https://" + address
            }
            state.instruction = ""
            if goal.isEmpty || lower == "open browser" { return }
            let turn = EditTurn(prompt:draft,path:"")
            state.add(turn)
            perform(EditRequest(root:"",relative:"",instruction:goal,mode:"Automatic",needle:"",replacement:"",operation:"browser")) {
                state.complete(turn.id,with:$0)
            }
            return
        }
        if draft == "/mcp" || draft.hasPrefix("/mcp ") {
            guard online else { state.error = "MCP is disabled while internet access is off."; return }
            state.instruction = ""
            submitMCP(draft)
            return
        }
        if draft == "/studio" || draft.hasPrefix("/studio ") {
            configureStudio(draft)
            return
        }
        if draft == "/bash" || draft.hasPrefix("/bash ") {
            let cmd = String(draft.dropFirst(5)).trimmingCharacters(in: .whitespacesAndNewlines)
            guard approvals != "Preview only" else { state.error = "Bash is disabled in Preview only."; return }
            guard !cmd.isEmpty else { state.error = "Enter a command after /bash."; return }
            if approvals == "Auto" { runBash(cmd); return }
            state.terminalApproval = false
            state.bashCommand = cmd
            state.confirmBash = true
            return
        }
        let message = state.instruction
        let edit = hasFile && !isToolCommand
        state.instruction = ""
        submitChat(message, edit:edit)
    }

    private func submitMCP(_ draft:String) {
        guard !state.busy, online else { return }
        let turn = EditTurn(prompt: "/mcp " + String(draft.split(separator:" ").dropFirst(2).first ?? "help"),path:"")
        state.add(turn)
        perform(EditRequest(root:root,relative:"",instruction:draft,mode:"",needle:"",replacement:"",operation:"mcp")) {
            state.complete(turn.id,with:$0)
        }
    }

    private func submitChat(_ message: String, edit: Bool) {
        let history: [ChatPair] = (state.active?.turns ?? []).suffix(32).compactMap { turn in
            guard let answer = turn.result?.answer else { return nil }
            guard !turn.prompt.hasPrefix("![Preview](") else { return nil }
            return ChatPair(user: String(turn.prompt.prefix(1200)), assistant: String(answer.prefix(2400)), outcome: turn.outcome)
        }
        let previous = state.active?.turns.last?.result
        let pending = edit ? nil : previous?.pending_tool
        let request = EditRequest(root: root, relative: edit ? state.relative.trimmingCharacters(in: .whitespaces) : "",
                                  instruction: message, mode: edit && state.mode.hasPrefix("0.6B") ? "0.6B adapter" : state.mode,
                                  needle: state.needle, replacement: state.replacement,
                                  operation: edit ? nil : "chat", history: edit ? nil : history,
                                  handoffs: state.contextForMentions(in: message),
                                  session_id: state.session.uuidString,
                                  pending_tool: pending, steerable: edit ? nil : !message.trimmingCharacters(in:.whitespacesAndNewlines).hasPrefix("/"),
                                  permissions: edit ? nil : approvals,
                                  excluded_roles: edit ? nil : excludedRoles.split(separator:",").map(String.init))
        let prompt = request.mode == "Literal" ? "Replace “\(request.needle)” with “\(request.replacement)”" : request.instruction
        let turn = EditTurn(prompt: prompt, path: request.relative)
        state.add(turn)
        state.error = nil
        state.vmStatus = nil
        state.needle = ""
        state.replacement = ""
        answerTurn(request, turn:turn)
    }

    private func answerTurn(_ request: EditRequest, turn: EditTurn) {
        state.generating = request.steerable == true
        perform(request) { response in
            state.generating = false
            if let correction = state.steering {
                state.steering = nil
                var revised = request
                revised.operation = "revise"
                revised.instruction += "\n\nFollow-up from the user: " + correction
                if let i = state.sessions.firstIndex(where: { $0.id == state.session }),
                   let j = state.sessions[i].turns.firstIndex(where: { $0.id == turn.id }) {
                    state.sessions[i].turns[j].prompt = revised.instruction
                }
                answerTurn(revised,turn:turn)
                return
            }
            if let query = response.web_query {
                if !online {
                    state.complete(turn.id, with: EditResult(answer: "Internet access is off.", route: "Tackhammer"))
                } else {
                    state.complete(turn.id, with: response)
                    state.webQuery = query
                    state.confirmWeb = true
                }
            } else {
                state.complete(turn.id, with: response)
            }
            state.reviewPath = response.source_path ?? turn.path
            state.gitStatus = nil
            for path in response.outputs ?? [] {
                let file = URL(fileURLWithPath:request.root).appendingPathComponent(path)
                if ProjectFiles.inside(file,root:request.root) { state.recordOutput(file,event:response.created?.contains(path) == true ? .created : .viewed) }
            }
            if online, let address = response.preview_url,
               let url = URL(string:address), url.scheme == "http", url.host == "127.0.0.1" {
                showBrowser()
                browser.address = address
                browser.go()
            }
            if response.patch != nil && response.answer != nil { state.inspector = true }
            if (approvals == "Allow offline checks" || approvals == "Auto") && response.candidate != nil && request.operation == nil {
                checkGuest()
            }
        }
    }

    private func configureStudio(_ input: String) {
        let args = input.split(separator: " ")
        let message: String
        if args.count == 3 && args[1] == "engine",
                  let mode = ["auto":"Automatic","small":"0.6B local","large":"4B local"][String(args[2])] {
            state.mode = mode
            preferredEngine = mode
            message = "Engine set to \(mode)."
        } else {
            message = "Tackhammer settings\nEngine · \(state.mode)\nResearch agents · Automatic\nApprovals · \(permissionTitle(approvals))\n\nUse /studio engine auto, small, or large."
        }
        let turn = EditTurn(prompt: input, path: "")
        state.add(turn)
        state.instruction = ""
        state.complete(turn.id, with: EditResult(answer: message, route: "Tackhammer settings"))
    }

    private func runBash(_ command: String) {
        guard approvals != "Preview only", !state.busy else { return }
        let turn = EditTurn(prompt: vmLabel + " · Bash · "+command, path: "")
        state.add(turn)
        state.instruction = ""
        state.error = nil
        perform(EditRequest(root: "", relative: "", instruction: command, mode: "", needle: "", replacement: "",
                            operation: "bash", online_approved: true)) { reply in
            state.complete(turn.id, with: reply)
        }
    }

    private func searchWeb(_ query: String) {
        guard online, !state.busy else { return }
        let turn = EditTurn(prompt: "Web search · "+query, path: "")
        state.add(turn)
        state.error = nil
        perform(EditRequest(root: "", relative: "", instruction: query, mode: "", needle: "", replacement: "",
                            operation: "web", online_approved: true)) { reply in
            state.complete(turn.id, with: reply)
        }
    }

    func gitCommand(_ command: String) {
        guard !root.isEmpty && !state.busy else { return }
        let turn = EditTurn(prompt: command, path: "")
        state.add(turn)
        perform(EditRequest(root: root, relative: "", instruction: command, mode: "Automatic",
                            needle: "", replacement: "", operation: "chat")) { reply in
            state.complete(turn.id, with: reply)
        }
    }

    func applyPatch() {
        guard approvals != "Preview only", let result = state.result, let patch = result.patch,
              let digest = result.source_hash, let candidate = result.candidate else { return }
        let request = EditRequest(root: root, relative: result.source_path ?? state.reviewPath, instruction: candidate, mode: "",
                                  needle: "", replacement: "", operation: "apply", source_hash: digest,
                                  reviewed_patch: patch)
        perform(request) { response in
            state.gitStatus = response.error ?? response.answer
            if response.error == nil, response.route == "Git apply" {
                state.recordOutput(URL(fileURLWithPath: request.root).appendingPathComponent(request.relative),event:.modified)
            }
        }
    }

    func perform(_ request: EditRequest, receive: @escaping (EditResult) -> Void) {
        var request = request
        if let op = request.operation, ["chat","bash","web","mcp","browser","side","revise"].contains(op) {
            request.network_allowed = online
            request.permissions = approvals
        }
        try? FileManager.default.removeItem(at:state.interrupt)
        let id = UUID()
        state.cancellableTurn = ["chat","side","revise","preview"].contains(request.operation ?? "preview") ? id : nil
        state.stopping = false
        state.liveAgents = []
        state.busy = true
        try? FileManager.default.removeItem(at: state.telemetry)
        state.events = [request.operation == "mcp" ? "Preparing MCP request" : "Starting · " + (request.operation ?? "edit")]
        state.sample = InferenceSample(stage: "Starting")
        let runtimeURL = URL(fileURLWithPath: runtime, isDirectory: true)
        Task {
            var response: EditResult
            let worker = request.operation == "mcp" ? Worker.mcp : Worker.shared
            do {
                if state.stopping { throw CancellationError() }
                response = try await worker.run(request, id:id, runtime: runtimeURL, telemetry: state.telemetry, browser: request.operation == "browser" ? browser : nil,
                interaction: { prompt in
                    if state.stopping { return nil }
                    return await state.ask(prompt)
                }, progress: { label in
                    state.record(label)
                    if label.hasPrefix("Subagent · ") {
                        let parts = label.components(separatedBy:" · ")
                        if parts.count == 3 {
                            state.liveAgents.removeAll { $0.role == parts[1] }
                            state.liveAgents.append(AgentFinding(role:parts[1],status:parts[2],summary:""))
                        }
                    }
                })
            }
            catch { response = EditResult(error: error.localizedDescription) }
            if let data = try? Data(contentsOf: state.telemetry),
               let sample = try? JSONDecoder().decode(InferenceSample.self, from: data) {
                state.sample = sample
                if sample.model != nil { state.lastInference = sample }
            }
            if let stage = state.sample?.stage, stage != "Starting" { state.record(stage) }
            if let paths = response.sources { for hit in paths { state.record("Read " + hit.path) } }
            if state.stopping && response.outputs == nil {
                let partial = state.sample?.partial ?? ""
                response = EditResult(answer:partial.isEmpty ? "Stopped." : partial + "\n\n_Stopped._",route:"Stopped")
                if !pendingMessages.isEmpty { state.pausedQueues.insert(state.session) }
            }
            state.cancellableTurn = nil
            state.stopping = false
            state.record(response.error == nil ? (response.route ?? "Completed") : "Failed")
            response.activity = state.events
            state.busy = false
            receive(response)
            drainQueue()
        }
    }

    func checkGuest() {
        guard approvals != "Preview only", let result = state.result, let candidate = result.candidate else { return }
        state.vmStatus = "Booting offline guest…"
        perform(EditRequest(root: "", relative: result.suffix ?? "", instruction: candidate,
                            mode: "", needle: "", replacement: "", operation: "verify")) { response in
            state.vmStatus = response.error ?? response.validation
        }
    }

    func createWorktree(in folder: URL) {
        guard approvals != "Preview only" else { return }
        perform(EditRequest(root: root, relative: folder.path, instruction: "",
                            mode: "", needle: "", replacement: "", operation: "worktree")) { response in
            state.worktreeStatus = response.error ?? response.worktree
            if let worktree = response.worktree { switchProject(worktree) }
        }
    }

    func export() {
        guard let patch = state.result?.patch else { return }
        let panel = NSSavePanel()
        panel.nameFieldStringValue = "edit.patch"
        if panel.runModal() == .OK, let url = panel.url {
            do { try patch.write(to: url, atomically: true, encoding: .utf8); state.recordOutput(url,event:.exported) }
            catch { state.error = error.localizedDescription }
        }
    }
}
