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
    var browser_page: Bool? = nil
    var main_history: [ChatPair]? = nil
    var source_hash: String? = nil
    var reviewed_patch: String? = nil
    var handoffs: [String]? = nil
    var online_approved: Bool? = nil
    var network_allowed: Bool? = nil
    var shared_folder: String? = nil
    var live_workspace: Bool? = nil
    var lookup_id: String? = nil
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
    var browser_goal: String?
    var usage_input: Int?
    var usage_output: Int?
    var receivedAt: Date?
    var activity: [String]?
    var activitySeconds: Double?
    var verified: Bool?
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
    var lookup_id: String?
    var provider: String?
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
                .ignoresSafeArea(.container, edges: .top)
        }
        .windowStyle(.hiddenTitleBar)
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

struct PromptHistory {
    var turns: [EditTurn] = [] {
        didSet { if turns.last?.id != oldValue.last?.id { index = nil } }
    }
    var index: Int?

    mutating func move(older: Bool, draft: String) -> String? {
        guard !turns.isEmpty else { return nil }
        if let index {
            guard turns.indices.contains(index), turns[index].prompt == draft else {
                self.index = nil
                return nil
            }
        } else if !draft.isEmpty || !older { return nil }
        let next = max(0,(index ?? turns.count) + (older ? -1 : 1))
        index = next < turns.count ? next : nil
        return index.map { turns[$0].prompt } ?? ""
    }
}

final class ComposerTextView: NSTextView {
    var history = PromptHistory()
    var recalled: ((String) -> Void)?

    var send: (() -> Void)?

    override func keyDown(with event: NSEvent) {
        let modifiers = event.modifierFlags.intersection([.shift, .command, .control, .option])
        if modifiers.isEmpty, !hasMarkedText(), selectedRange().length == 0,
           event.keyCode == 126 || event.keyCode == 125,
           let value = history.move(older:event.keyCode == 126,draft:string) {
            string = value
            let cursor = NSRange(location:(value as NSString).length,length:0)
            setSelectedRange(cursor)
            scrollRangeToVisible(cursor)
            recalled?(value)
            return
        }
        history.index = nil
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
    var turns: [EditTurn]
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
        editor.history.turns = turns
        editor.recalled = { [binding = $text] in binding.wrappedValue = $0 }
        editor.send = send
        if editor.string != text { editor.history.index = nil; editor.string = text }
    }

    final class Coordinator: NSObject, NSTextViewDelegate {
        var text: Binding<String>

        init(text: Binding<String>) { self.text = text }

        func textDidChange(_ notification: Notification) {
            guard let editor = notification.object as? NSTextView else { return }
            (editor as? ComposerTextView)?.history.index = nil
            text.wrappedValue = editor.string
        }
    }
}

enum ActivitySummary {
    static func current(_ stage: String) -> String {
        switch stage {
        case "Starting · chat", "Starting · side", "Starting", "Working": return "Thinking"
        case "Reading conversation", "Reading main conversation", "Reading prompt": return "Reading context"
        case "Decoding": return "Writing"
        case "Response ready": return "Finishing"
        default:
            if stage.hasPrefix("Plan · ") { return "Planning" }
            if stage.hasPrefix("Running "), stage.contains("Apple VM") { return "Running commands in the local VM" }
            if stage.hasPrefix("Cached ") { return "Preparing tools · " + stage.dropFirst(7).prefix { $0 != " " } }
            return stage
        }
    }

    static func describe(_ events: [String], result: EditResult) -> (icon:String, title:String) {
        func has(_ prefix:String) -> Bool { events.contains { $0.hasPrefix(prefix) } }
        if result.route == "Stopped" { return ("stop.circle","Stopped") }
        if result.error != nil { return ("exclamationmark.circle","Action failed") }
        if result.need_project == true { return ("folder","Waiting for a folder") }
        if result.web_query != nil { return ("globe","Waiting for approval") }
        if result.pending_tool != nil { return ("questionmark.circle","Needs more information") }
        if has("Plan skipped") || has("Skipped") { return ("minus.circle","Skipped") }
        if has("Preview only") { return ("list.bullet","Prepared a plan") }
        var actions: [String] = []
        if has("Guidance · ") { actions.append("read instructions") }
        if has("Checked Git") || has("Git status · ") { actions.append("checked Git") }
        if has("Searched workspace") { actions.append("searched workspace") }
        if has("Listed files") { actions.append("listed files") }
        if has("Read file") || !(result.sources ?? []).isEmpty { actions.append("read files") }
        if has("Received results from System clock") { actions.append("checked the clock") }
        if has("Received results from Bing") || has("Searched the web") { actions.append("searched the web") }
        if let provider = events.first(where: { $0.hasPrefix("Received results from ") }),
           !provider.hasSuffix("System clock"), !provider.hasSuffix("Bing") {
            actions.append("checked " + provider.dropFirst("Received results from ".count))
        }
        if has("MCP · call") { actions.append("called a tool") }
        else if has("MCP · ") { actions.append("queried MCP") }
        if result.route?.hasPrefix("Bash · ") == true { actions.append("ran a command") }
        if has("Cached ") { actions.append("cached tools") }
        if has("Command exited") || events.contains(where:{ $0.range(of:#"^[A-Za-z+ ]+ · exit [0-9]+$"#,options:.regularExpression) != nil }) { actions.append("ran commands") }
        if has("Verified console output") { actions.append("verified output") }
        if let count = result.created?.count, count > 0 { actions.append("created \(count) " + (count == 1 ? "file" : "files")) }
        if result.patch != nil { actions.append("prepared a diff") }
        if result.preview_url != nil { actions.append("opened a preview") }
        if has("Subagent · ") { actions.append("consulted subagents") }
        let failed = has("Verification failed") || has("Lookup failed") ||
            (result.verified == false && has("Command exited"))
        if result.verified == false && !failed { actions.append("verification skipped") }
        if failed { actions.insert("check failed",at:0) }
        if actions.isEmpty {
            if result.verified == true { return ("checkmark.circle","Verified") }
            if has("Plan · ") { return ("list.bullet","Reviewed plan") }
            if result.route?.hasPrefix("Qwen") == true {
                return ("sparkles",(result.activitySeconds ?? 0) >= 1 ? "Thought for" : "Answered locally")
            }
            return ("list.bullet","Activity")
        }
        let text = actions.joined(separator:", ")
        return (failed ? "exclamationmark.circle" : "wrench",text.prefix(1).uppercased() + text.dropFirst())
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
    var scheduledAt: Date?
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

struct SideThread: Codable, Identifiable {
    var id: UUID
    var turns: [EditTurn] = []
    var mode = "Automatic"
    var share = true
    var title: String { String((turns.first?.prompt ?? "Side chat").prefix(68)).replacingOccurrences(of:"\n",with:" ") }
}

struct EditSession: Codable, Identifiable {
    var terminalWorkspace: Bool?
    var id = UUID()
    var root: String
    var group: UUID?
    var handoff: String?
    var schedules: [ScheduledTask]?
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
        return turns.contains(where:contains) || threads.contains { $0.turns.contains(where:contains) }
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
    var otherThreads: [SideThread]?
    var sideID: UUID?
    var threads: [SideThread] {
        let current = SideThread(id:sideID ?? id,turns:sideTurns ?? [],mode:sideMode ?? "Automatic",share:shareMain ?? true)
        return [current] + (otherThreads ?? [])
    }
    var sideTurns: [EditTurn]?
    var sideMode: String?
    var shareMain: Bool?
    var sideTitle: String {
        guard let prompt = sideTurns?.first?.prompt else { return "Side chat" }
        return String(prompt.prefix(68)).replacingOccurrences(of:"\n",with:" ")
    }
    var pages: [WikiPage]?
    var hasMessages: Bool { terminalWorkspace == true || schedules?.isEmpty == false || pages?.isEmpty == false || !turns.isEmpty || threads.contains { !$0.turns.isEmpty } }

    var family: UUID { group ?? id }

    var title: String {
        if let customTitle { return customTitle }
        return (turns.first ?? sideTurns?.first).map { String($0.prompt.split(separator: "\n").first?.prefix(60) ?? "New session") } ?? (terminalWorkspace == true ? "Session files" : "New session")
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
    @Published var removePath = ""
    @Published var confirmRemoval = false
    @Published var deleteTarget: EditSession?
    @Published var confirmDelete = false
    var webTurn: UUID?
    var webSide = false
    @Published var hoveredReply: UUID?
    @Published var lookupID: String?
    @Published var lookupProvider = "Bing"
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

    private var threadDrafts: [UUID:String] = [:]

    func openSide(_ id:UUID? = nil) {
        guard !sideBusy else { return }
        openTab(.side(id ?? UUID()))
    }

    func openTab(_ next:PaneTab) {
        if case let .side(id) = next, let i = sessions.firstIndex(where:{ $0.id == session }) {
            let threads = sessions[i].threads
            if let current = threads.first, current.id != id {
                guard !sideBusy else { return }
                threadDrafts[current.id] = sideDraft
                sideDraft = threadDrafts.removeValue(forKey:id) ?? ""
                let chosen = threads.first { $0.id == id } ?? SideThread(id:id)
                sessions[i].otherThreads = threads.filter { $0.id != id && (!$0.turns.isEmpty || tabs.contains(.side($0.id)) || threadDrafts[$0.id]?.isEmpty == false) }
                sessions[i].sideID = id
                sessions[i].sideTurns = chosen.turns
                sessions[i].shareMain = chosen.share
                sessions[i].sideMode = chosen.mode
                persist()
            }
        }
        if tab == .launcher && next != .launcher { tabs.removeAll { $0 == .launcher } }
        if !tabs.contains(next) { tabs.append(next) }
        tab = next
        previewWiki = false
    }

    func closeTab(_ target:PaneTab) {
        guard let i = tabs.firstIndex(of:target) else { return }
        tabs.remove(at:i)
        if tabs.isEmpty { tabs = [.launcher] }
        if tab == target { openTab(tabs[min(i,tabs.count-1)]) }
        previewWiki = false
    }

    @Published var pageToDelete: WikiPage?

    func deletePage(_ id:UUID) {
        guard let i = sessions.firstIndex(where:{ $0.id == session }),
              sessions[i].pages?.contains(where:{ $0.id == id }) == true else { return }
        sessions[i].pages?.removeAll { $0.id == id }
        closeTab(.page(id))
        persist()
    }

    func newPage() {
        guard let i = sessions.firstIndex(where:{ $0.id == session }) else { return }
        let page = WikiPage()
        sessions[i].pages = (sessions[i].pages ?? []) + [page]
        openTab(.page(page.id))
        persist()
    }

    @Published var sharedFolder: String?
    enum TerminalMode { case workspace, isolated, copy }
    @Published var terminalMode = TerminalMode.workspace
    var pendingBashScope = ""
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
    var activityStart = Date()
    var lastTelemetryStage = ""

    func recordStage(_ stage:String) {
        guard stage != lastTelemetryStage else { return }
        lastTelemetryStage = stage
        if stage != "Working" && stage != "Starting" && !stopping && question == nil { record(stage) }
    }
    var waiting: CheckedContinuation<String?, Never>?

    func record(_ text: String) {
        let label = String(text.prefix(240))
        if label.hasPrefix("Cached "), events.last?.hasPrefix("Cached ") == true {
            events[events.count - 1] = label
        } else if events.last != label {
            events.append(label)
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
    @Published var scheduledOpen = false
    @Published var scheduledOwner: UUID?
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
            sessions = saved.map { session in
                var item = session
                item.restoreFileEvents()
                if let last = item.turns.last, last.scheduledAt != nil, last.result == nil {
                    item.turns[item.turns.count - 1].result = EditResult(answer:"Scheduled follow-up interrupted. Check any changes before retrying.", route:"Scheduled tasks")
                }
                return item
            }
            if let first = sessions.first(where: { $0.archived != true && $0.root == root }) { select(first) }
            else { start(root: root) }
        } else {
            start(root: root)
        }
    }

    @discardableResult
    func persist() -> Bool {
        let saved = sessions.filter { $0.hasMessages || $0.customTitle != nil || $0.pinned == true || $0.archived == true }
        do {
            try FileManager.default.createDirectory(at: history.deletingLastPathComponent(), withIntermediateDirectories: true)
            try JSONEncoder().encode(saved).write(to: history, options: .atomic)
            return true
        } catch {
            self.error = "Could not save local session history. " + error.localizedDescription
            return false
        }
    }

    func removeProject(_ path: String) {
        guard !path.isEmpty, !busy else { return }
        let current = active?.root == path
        for index in sessions.indices where sessions[index].root == path {
            let id = sessions[index].id
            sessions[index].pauseTimers()
            sessions[index].root = ""
            sessions[index].outputs = nil
            sessions[index].fileEvents = nil
            for turn in sessions[index].turns.indices { sessions[index].turns[turn].path = "" }
            if let draft = drafts[id] {
                drafts[id] = Draft(message:draft.message, side:draft.side, file:"", find:"", replacement:"")
            }
        }
        collapsed.remove(path)
        if current {
            relative = ""
            reviewPath = ""
            needle = ""
            replacement = ""
            gitStatus = nil
            result = nil
            branch = ""
            inspector = false
            tabs = [.launcher]
            tab = .launcher
        }
        persist()
    }

    // Folder continuation resumes the blocked turn. Starting a project from
    // the sidebar remains a separate action.
    func resumeInFolder(_ path: String, turn: UUID) -> EditTurn? {
        guard !busy, !path.isEmpty,
              let i = sessions.firstIndex(where: { $0.id == session }),
              let last = sessions[i].turns.last, last.id == turn,
              last.result?.need_project == true else { return nil }
        if sessions[i].root != path {
            sessions[i].pauseTimers()
            sessions[i].root = path
            sessions[i].outputs = nil
            sessions[i].fileEvents = nil
            terminalApproval = false
            sharedFolder = nil
            terminalMode = .workspace
            relative = ""
            reviewPath = ""
            gitStatus = nil
            branch = ""
        }
        collapsed.remove(path)
        projectsOpen = true
        persist() // A restart during verification can still resume the prompt.
        let retry = EditTurn(id:last.id, prompt:last.prompt, path:"")
        let j = sessions[i].turns.count - 1
        sessions[i].turns[j] = retry
        result = nil
        return retry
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
        sharedFolder = nil
        terminalMode = .workspace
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
        if item.archived != true { sessions[index].pauseTimers(); forget(item.id) }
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

    func recordOutput(_ file: URL, event: FileEvent, owner: UUID? = nil) {
        guard let i = sessions.firstIndex(where: { $0.id == (owner ?? session) }) else { return }
        let path = file.standardizedFileURL.resolvingSymlinksInPath().path
        var events = sessions[i].fileEvents ?? [:]
        if events[path] == nil || (event != .viewed && events[path] != .created) { events[path] = event }
        sessions[i].fileEvents = events
        sessions[i].outputs = [path] + (sessions[i].outputs ?? []).filter { $0 != path }
        if sessions[i].id == session { inspector = true }
        persist()
    }

    func add(_ turn: EditTurn) {
        guard let index = sessions.firstIndex(where: { $0.id == session }) else { return }
        sessions[index].turns.append(turn)
        if index > 0 { let recent = sessions.remove(at:index); sessions.insert(recent,at:0) }
    }

    func complete(_ turn: UUID, with response: EditResult, owner: UUID? = nil) {
        guard let index = sessions.firstIndex(where: { $0.id == (owner ?? session) }),
              let item = sessions[index].turns.firstIndex(where: { $0.id == turn }) else { return }
        sessions[index].turns[item].result = response
        if sessions[index].id == session { result = response }
        persist()
    }
}

@MainActor
struct Workbench: View {
    @AppStorage("preferredEngine") private var preferredEngine = "Automatic"
    @AppStorage("excludedRoles") private var excludedRoles = ""
    @AppStorage("approvals") private var approvals = "Ask first"
    @AppStorage("workOffline") private var offline = false
    private var online: Bool { state.sharedFolder == nil && !offline && (approvals == "Ask first" || approvals == "Auto") }
    private var vmLabel: String { "Local VM" }
    @AppStorage("localTokenTotals") private var tokenTotals = Data()
    @AppStorage("estimatedAPIUSD") private var estimatedAPIUSD = 0.0
    @AppStorage("workspace") private var savedRoot = ""
    private var root: String {
        get {
            if !savedRoot.isEmpty { return savedRoot }
            return state.active?.workspacePath ?? ""
        }
        nonmutating set { savedRoot = newValue }
    }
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
    @StateObject private var browsers = SessionBrowsers()
    private var browser:Browser { browsers.page(state.session) }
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

    private var workspaceLayout: some View {
        HSplitView {
            if !browser.expanded {
            if (state.narrow ? state.narrowSidebar : state.sidebar) { sidebar.frame(minWidth: 195, idealWidth: 221, maxWidth: 285).ignoresSafeArea(.container,edges:.top) }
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
            }.frame(minWidth: 430).background(canvas).ignoresSafeArea(.container,edges:.top)
            }
            if browser.shown { pane.frame(minWidth:330,idealWidth:530).ignoresSafeArea(.container,edges:.top) }
        }
        .frame(maxWidth:.infinity, maxHeight:.infinity)
        .background(GeometryReader { proxy in
            let compact = proxy.size.width < ((browser.shown) ? 1210 : 960)
            Color.clear.onChange(of: compact, initial: true) { _, newValue in
                state.narrow = newValue
                state.narrowSidebar = false
            }
        })
        .background(Button("Attach"){ attachItem() }.keyboardShortcut("u",modifiers:.command).disabled(state.busy).hidden())
        .tint(tint)
    }

    private var workspace: some View {
        workspaceLayout
        .onChange(of:state.session) { _,_ in
            if let active = state.active { root = active.root }
            shell.end()
            files.reset()
            if browser.hasPage { state.openTab(.web) }
            browsers.prune(Set(state.sessions.filter { $0.archived != true }.map(\.id)),active:state.session)
        }
        .onChange(of:state.sessions.filter { $0.archived != true }.map { $0.id }) { _,ids in
            browsers.prune(Set(ids),active:state.session)
        }
        .onChange(of:root) { old,new in
            if !(old.isEmpty && new == EditSession.sandbox(for:state.session)) { endTerminal() }
            files.reset()
        }
        .onChange(of:shell.completed) { _,_ in
            if state.tab == .files && shell.workspace == root { files.revision = UUID() }
        }
        .onChange(of:state.confirmWeb) { _, open in if !open { drainQueue() } }
        .onChange(of:state.confirmBash) { _, open in if !open { drainQueue() } }
        .onChange(of:offline) { _, disabled in
            if disabled { shell.end() } else { endTerminal() }
            if disabled {
                cancelLookup()
                state.confirmWeb = false
                browsers.closeOthers(state.session)
                closeWeb()
            }
        }
        .onChange(of:approvals) { _,new in
            endTerminal()
            if new == "Preview only" {
                state.closeTab(.terminal)
                browsers.closeOthers(state.session)
                closeWeb()
            }
        }
        .onChange(of:state.inspector) { _,open in
            if open {
                state.inspector = false
                state.openTab(.changes)
                browser.shown = true
            }
        }
        .task { await observeWorkspace() }
    }

    private func observeWorkspace() async {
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
            var nextTimerCheck = Date.distantPast
            while !Task.isCancelled {
                if Date() >= nextTimerCheck {
                    nextTimerCheck = Date().addingTimeInterval(1)
                    browsers.refresh()
                    deliverScheduled()
                }
                if state.busy, state.question == nil, let data = try? Data(contentsOf: state.telemetry),
                   let sample = try? JSONDecoder().decode(InferenceSample.self, from: data) {
                    state.sample = sample
                    state.recordStage(sample.stage)
                }
                try? await Task.sleep(for: .milliseconds(220))
            }
    }

    var body: some View {
        workspace
        .sheet(isPresented: $state.scheduledOpen) { ScheduledTasksView(state:state) }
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
        .sheet(item:$state.pageToDelete) { page in
            ActionConfirmation(title:"Delete this page?",
                message:"“\(String(page.label.prefix(100)))” and its contents will be permanently deleted. Other pages and chats stay intact.",
                action:"Delete Page") { state.deletePage(page.id) }
        }
        .sheet(isPresented:$state.confirmRemoval) {
            ActionConfirmation(title:"Remove project from Tackhammer?",
                message:"Files on disk stay untouched. Chats move to Recents. Pinned and archived chats keep their status.\n\n" + state.removePath,
                action:"Remove Project", permanent:false) {
                let path = state.removePath
                guard !state.busy else { return }
                state.removeProject(path)
                if savedRoot == path { savedRoot = ""; browser.close() }
                state.removePath = ""
            }
        }
        .sheet(isPresented:$state.confirmDelete) {
            if let item = state.deleteTarget {
                ActionConfirmation(title:"Delete this session?",
                    message:"“\(item.title)” and its local history will be permanently deleted.",
                    action:"Delete Session") {
                    state.delete(item)
                    if let active = state.active { root = active.root }
                }
            }
        }
        .confirmationDialog("Send this query to " + state.lookupProvider + "?", isPresented: $state.confirmWeb, titleVisibility:.visible, presenting: state.webQuery) { query in
            Button("Look up") { searchWeb(query) }
            Button("Cancel", role: .cancel) { cancelLookup() }
        } message: { query in Text(query) }
        .confirmationDialog(state.terminalApproval ? "Start a local terminal session?" : liveTerminal ? "Run in the live offline workspace?" : online ? "Run this command with internet access?" : "Run this command in the offline VM?", isPresented: $state.confirmBash, presenting: state.bashCommand) { command in
            Button(state.terminalApproval ? "Start session" : "Run Bash") {
                guard state.pendingBashScope == bashScope else { state.error = "Workspace changed. Submit the command again."; return }
                if state.terminalApproval { runTerminal(command) }
                else { runBash(command) }
            }
            Button("Cancel",role:.cancel) { state.bashCommand = nil }
        } message: { command in
            Text(state.terminalApproval ? terminalNotice + "\nFurther commands you type run without asking until this session ends.\n\n" + command : (liveTerminal ? terminalNotice + "\n\n" : "") + command)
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
        VStack(spacing:0) {
            navigationControls.padding(.leading,86).padding(.trailing,12).frame(height:headerHeight)
            Divider()
            sidebarContent
        }.background(rail)
    }

    @ViewBuilder private var audioMenu: some View {
        let audible = state.sessions.filter { browsers.sounding($0.id) != nil }
        if !audible.isEmpty {
            Menu {
                ForEach(audible) { chat in
                    if let page = browsers.sounding(chat.id) {
                        Button { page.toggleMute() } label: {
                            Label((page.muted ? "Unmute " : "Mute ") + chat.title,
                                  systemImage:page.muted ? "speaker.slash" : "speaker.wave.2")
                        }
                    }
                }
            } label: {
                Image(systemName:audible.allSatisfy { browsers.sounding($0.id)?.muted == true } ? "speaker.slash.fill" : "speaker.wave.2.fill")
                    .foregroundStyle(tint).frame(width:24,height:26)
            }.menuStyle(.borderlessButton).menuIndicator(.hidden).fixedSize()
                .help("Browser audio by chat").accessibilityLabel("Browser audio by chat")
        }
    }

    private var sidebarContent: some View {
        VStack(alignment:.leading,spacing:5) {
            if state.searchingSessions {
                sessionSearch
            } else {
                HStack(spacing:4) {
                    Button { root = ""; state.start(root:"") } label: {
                        Label("New chat",systemImage:"square.and.pencil")
                            .frame(maxWidth:.infinity,alignment:.leading).padding(.horizontal,9)
                            .frame(height:32).contentShape(Rectangle())
                    }.buttonStyle(.plain).keyboardShortcut("n",modifiers:[.command,.shift]).disabled(state.busy)
                    audioMenu
                    Button { state.searchingSessions = true } label: {
                        Image(systemName:"magnifyingglass").frame(width:26,height:26).contentShape(Rectangle())
                    }.buttonStyle(.plain).foregroundStyle(.secondary).help("Search sessions (⇧⌘F)")
                        .accessibilityLabel("Search sessions").keyboardShortcut("f",modifiers:[.command,.shift])
                }
            }
            Button { state.scheduledOpen = true } label: {
                Label("Scheduled", systemImage:"calendar.badge.clock")
                    .frame(maxWidth:.infinity,alignment:.leading).padding(.horizontal,9)
                    .frame(height:28).contentShape(Rectangle())
            }.buttonStyle(.plain).help("Manage scheduled follow-ups")
                .keyboardShortcut("j",modifiers:[.command,.shift])
            Divider().padding(.vertical,6)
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
            SettingsTabs(selection:$state.settingsSection)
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
        }.frame(width:540,height:456,alignment:.topLeading).padding(24).onExitCommand { state.settingsOpen = false }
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
            HStack(spacing: 8) { Image(systemName:"cpu").frame(width:24); Text("Built-in runtime") }.font(.headline)
            if runtime.isEmpty {
                Text("Runtime missing. Install the portable build.").foregroundStyle(.secondary)
            } else {
                runtimeRow("Qwen3.5 · 0.8B · Medium", "bolt.horizontal", ["model-q35/0.8B/model.safetensors"])
                runtimeRow("Qwen3.5 · 4B · Medium & Heavy", "brain", ["model-q35/4B/model.safetensors"])
                runtimeRow("Qwen3 · 0.6B · Lite", "bolt.horizontal", ["model-fast/model.safetensors"])
                runtimeRow("Qwen3 · 4B · Specialists", "brain", ["model/model.safetensors"])
                runtimeRow("Semantic search", "magnifyingglass", ["workbench/embedding/model.safetensors"])
                let native = ["q35-collections", "q35-bounds"].filter {
                    FileManager.default.fileExists(atPath: bundledRuntime.appendingPathComponent("workbench/lora-" + $0 + "/adapter/adapters.safetensors").path)
                }
                let adapters = ["exact-edit"] + (["chat","code","code-v2","intent","line","repair","tools","tools-v2","web","4b-tools","4b-web"] + native).map { "workbench/lora-" + $0 }
                runtimeRow("LoRA specialists", "square.stack.3d.up", adapters.map { $0 + "/adapter/adapters.safetensors" }, count: true)
                runtimeRow("Python 3.12 and MLX", "terminal", [".venv/bin/python", ".venv/lib/python3.12/site-packages/mlx/lib/mlx.metallib"], check: true)
                runtimeRow("Linux VM", "desktopcomputer", ["workbench/guest/Image","workbench/guest/rootfs.tar.gz"], check: true)
            }
            if !state.storageError.isEmpty { Text(state.storageError).foregroundStyle(.red).fixedSize(horizontal: false, vertical: true) }
        }
    }

    private func storageRow(_ name: String, _ icon: String, _ path: String, _ placeholder: String,
                            choose: @escaping () -> Void) -> some View {
        HStack(spacing: 8) {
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
        return HStack(spacing:8) {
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
        let paths = ([savedRoot] + groups.keys.filter { $0 != savedRoot }.sorted()).filter { !$0.isEmpty }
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
                        Divider()
                        Button("Remove Project…", role: .destructive) {
                            state.removePath = path
                            state.confirmRemoval = true
                        }.disabled(state.busy)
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
            if let page = browsers.sounding(item.id) { page.audioButton }
            if item.id == (state.scheduledOwner ?? state.session) && state.busy {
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

    private let headerHeight: CGFloat = 32
    private let headerControl: CGFloat = 26

    private func headerIcon(_ name: String) -> some View {
        Image(systemName: name).font(.system(size: 14, weight: .regular))
            .frame(width: headerControl, height: headerControl).contentShape(Rectangle())
    }

    private var navigationControls: some View {
        HStack(spacing:4) {
            Button { if state.narrow { state.narrowSidebar.toggle() } else { state.sidebar.toggle() } } label: { headerIcon("sidebar.left") }
                .buttonStyle(.plain).foregroundStyle(.secondary).help("Toggle sessions")
            Spacer(minLength:0)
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
        }
    }

    private func toolbar(compact: Bool) -> some View {
        HStack(spacing:6) {
            if !(state.narrow ? state.narrowSidebar : state.sidebar) {
                navigationControls.frame(width:94).padding(.leading,70)
            }
            Menu {
                if let item = state.active { sessionActions(item) }
                if !root.isEmpty { Divider(); projectActions }
            } label: {
                HStack(spacing:6) {
                    Text(state.active?.title ?? "New session").font(.system(size:14,weight:.medium)).lineLimit(1)
                    Image(systemName:"chevron.down").font(.caption2)
                }
            }.menuStyle(.button).buttonStyle(.plain).menuIndicator(.hidden).foregroundStyle(.primary).disabled(state.busy)
                .help(root.isEmpty ? "Session actions" : project + " · Session and project actions")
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
                Text(state.busy ? ActivitySummary.current(state.events.last ?? "Working") : "Idle")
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
                monitorRow("Activity", state.busy ? ActivitySummary.current(state.events.last ?? "Starting") : "Idle")
                if let sample = state.busy ? state.sample : state.lastInference {
                    if let model = sample.model { monitorRow("Engine", model) }
                    if let prompt = sample.prompt_tokens { monitorRow("Prompt tokens", "\(prompt)") }
                    if let tokens = sample.tokens { monitorRow("Generated tokens", "\(tokens)") }
                    if let rate = sample.tps { monitorRow("Decode rate", String(format: "%.1f tok/s", rate)) }
                    if let live = sample.live { monitorRow(state.busy ? "Active MLX" : "Last active MLX", mb(live)) }
                    if let peak = sample.peak { monitorRow("Last MLX peak", mb(peak)) }
                    if let n = sample.reused, n > 0 { monitorRow("Cached prompt tokens", "\(n)") }
                }
                Divider()
                let counts = TokenTotals.read(tokenTotals).current()
                monitorRow("Lifetime tokens", counts.lifetime.formatted())
                monitorRow("Monthly tokens", counts.month.formatted())
                monitorRow("Weekly tokens", counts.week.formatted())
                monitorRow("Daily tokens", counts.day.formatted())
                monitorRow("Estimated saved",String(format:"$%.4f",estimatedAPIUSD))
                    .help("Estimated API cost since this update, using local token counts and average Gemini 3.1 Pro Preview and Claude Sonnet 4.6 standard rates. Excludes electricity.")
                if !state.busy { Text("The model releases after 90 seconds idle.").font(.caption).foregroundStyle(.secondary) }
                if state.pinMonitor { Button("Close monitor") { state.pinMonitor = false; state.showMonitor = false }.buttonStyle(.link) }
            }.padding(16).frame(width: 285)
        }
    }

    static func estimatedCost(input:Int,output:Int) -> Double {
        (Double(input) * 2.5 + Double(output) * 13.5) / 1_000_000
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
                    if let at = turn.scheduledAt {
                        Label("Scheduled · " + at.formatted(date:.abbreviated,time:.shortened),systemImage:"calendar.badge.clock")
                            .font(.caption).foregroundStyle(.secondary)
                    }
                    TranscriptText(text: turn.prompt, root: root, canSave: false)
                    if !turn.path.isEmpty { Label(turn.path, systemImage: "doc").font(.caption).foregroundStyle(.secondary) }
                }.padding(13).background(tint.opacity(0.10), in: RoundedRectangle(cornerRadius: 14))
            }
            if let result = turn.result {
                if result.hasDetails { activityTrail(result.activity ?? [],result:result) }
                if let error = result.error {
                    Label(error, systemImage: "exclamationmark.circle").foregroundStyle(.orange).textSelection(.enabled)
                } else if let answer = result.visibleAnswer {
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
                        if result.need_project == true && state.active?.turns.last?.id == turn.id {
                            Button("Choose folder and continue") {
                                pickFolder { folder in
                                    let path = folder.resolvingSymlinksInPath().path
                                    guard let retry = state.resumeInFolder(path,turn:turn.id) else { return }
                                    root = path
                                    submitChat(retry.prompt,edit:false,resuming:retry,folder:path)
                                }
                            }.disabled(state.busy)
                        }
                        if let links = result.links {
                            ForEach(links, id: \.self) { link in
                                if let url = URL(string: link.url), ["http","https"].contains(url.scheme ?? "") {
                                    Button(link.title) { showBrowser(); browser.address = url.absoluteString; browser.go() }.buttonStyle(.link).font(.caption).disabled(state.busy || !online)
                                }
                            }
                        }
                        if !result.hasDetails, let route = result.route {
                            Label(route,systemImage:"cpu").font(.caption).foregroundStyle(.secondary)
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
                replyActions(turn,result:result,side:false)
            } else if state.busy && !state.sideBusy && (state.scheduledOwner ?? state.session) == state.session && state.active?.turns.last?.id == turn.id {
                if turn.path.isEmpty, let partial = state.sample?.partial, !partial.isEmpty {
                    TranscriptText(text: partial, root: root, streaming: true)
                }
                activityTrail(state.events)
            }
        }
    }

    @ViewBuilder
    private func replyActions(_ turn:EditTurn,result:EditResult,side:Bool) -> some View {
        let text = [result.visibleAnswer,result.patch,result.error].compactMap { $0 }.joined(separator:"\n\n")
        if !text.isEmpty {
            HStack(spacing:6) {
                Button {
                    NSPasteboard.general.clearContents()
                    NSPasteboard.general.setString(text,forType:.string)
                } label: { Image(systemName:"doc.on.doc").frame(width:24,height:24) }
                    .help("Copy message").accessibilityLabel("Copy message")
                if !side && (result.patch != nil || result.route?.contains("Qwen") == true) {
                    Button { state.mark(turn.id,outcome:"helpful") } label: {
                        Image(systemName:turn.outcome == "helpful" ? "hand.thumbsup.fill" : "hand.thumbsup").frame(width:24,height:24)
                    }.help("Mark successful locally")
                    Button { state.mark(turn.id,outcome:"needs-work") } label: {
                        Image(systemName:turn.outcome == "needs-work" ? "hand.thumbsdown.fill" : "hand.thumbsdown").frame(width:24,height:24)
                    }.help("Mark needs work locally")
                }
                if let time = result.receivedAt {
                    Text(time,style:.time).monospacedDigit().opacity(state.hoveredReply == turn.id ? 1 : 0)
                }
            }.buttonStyle(.plain).font(.callout).foregroundStyle(.secondary)
                .frame(maxWidth:.infinity,alignment:.leading).contentShape(Rectangle())
                .onHover { inside in
                    if inside { state.hoveredReply = turn.id }
                    else if state.hoveredReply == turn.id { state.hoveredReply = nil }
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
                if let owner = state.scheduledOwner, let chat = state.sessions.first(where: { $0.id == owner }) {
                    Label("Scheduled · " + chat.title,systemImage:"calendar.badge.clock").lineLimit(1).help(chat.title)
                } else {
                    Label("Question", systemImage: "questionmark.bubble")
                }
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

    private func activityTrail(_ items: [String], result: EditResult? = nil) -> some View {
        let summary = result.map { ActivitySummary.describe(items,result:$0) }
        let current = ActivitySummary.current(items.last ?? "Starting")
        return DisclosureGroup {
            VStack(alignment:.leading,spacing:7) {
                ForEach(items.indices,id:\.self) { i in
                    HStack(alignment:.firstTextBaseline,spacing:9) {
                        Text(String(i+1)).font(.caption.monospacedDigit()).frame(width:19,alignment:.trailing)
                        Text(verbatim:items[i]).textSelection(.enabled).fixedSize(horizontal:false,vertical:true)
                    }
                }
                if let result {
                    if result.answer != result.visibleAnswer, let receipt = result.answer {
                        Divider()
                        Text(verbatim:receipt).textSelection(.enabled).fixedSize(horizontal:false,vertical:true)
                    }
                    ForEach(result.outputs ?? [], id: \.self) { path in
                        Button {
                            let file = URL(fileURLWithPath:root).appendingPathComponent(path)
                            if ProjectFiles.inside(file,root:root) {
                                NSWorkspace.shared.activateFileViewerSelecting([file])
                            }
                        } label: { Label(path,systemImage:"doc.text") }.buttonStyle(.link)
                    }
                    if let route = result.route { Label(route,systemImage:"cpu").font(.caption) }
                }
            }.frame(maxWidth:.infinity,alignment:.leading).padding(.vertical,7)
        } label: {
            HStack(spacing:8) {
                if let summary {
                    Image(systemName:summary.icon)
                    Text(summary.title).lineLimit(2).help(summary.title).fixedSize(horizontal:false,vertical:true)
                    if let seconds = result?.activitySeconds, seconds >= 1 {
                        Text(Duration.seconds(seconds.rounded()).formatted(.units(allowed:[.minutes,.seconds],width:.narrow)))
                            .font(.caption.monospacedDigit()).fixedSize()
                    }
                } else {
                    ProgressView().controlSize(.small).accessibilityHidden(true)
                    Text(current).lineLimit(1).help(current)
                    Text(state.activityStart,style:.timer).font(.caption.monospacedDigit()).fixedSize()
                }
            }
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
                    if state.sharedFolder != nil {
                        addItem("Stop sharing folder","folder.badge.minus","End the local session") { endTerminal() }
                    } else if !shell.running {
                        addItem("Share a folder…","folder.badge.plus","Read-only in Offline Mode") { chooseShare() }
                    }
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
            if let owner = state.scheduledOwner, owner != state.session,
               let chat = state.sessions.first(where: { $0.id == owner }) {
                Label("Scheduled · " + chat.title,systemImage:"calendar.badge.clock")
                    .font(.caption).foregroundStyle(.secondary).lineLimit(1)
            }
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
                    ComposerEditor(text: $state.instruction, turns:state.active?.turns ?? [], send: run)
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
        let title = state.mode == "Literal" ? "Replace" : ["Lite","Medium","Heavy"][level]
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
                    Text(state.mode == "Literal" ? "Find and replace text" : ["Qwen3 0.6B · Low memory","Qwen3.5 0.8B or 4B · Automatic","Qwen3.5 4B · Complex tasks"][level])
                        .font(.callout).foregroundStyle(.secondary)
                    Slider(value:Binding(get:{ Double(level) },set:{ value in
                        state.mode = ["0.6B local","Automatic","4B local"][Int(value.rounded())]; preferredEngine = state.mode
                    }),in:0...2,step:1).accessibilityLabel("Effort").accessibilityValue(title)
                    HStack { Text("Lite"); Spacer(); Text("Medium"); Spacer(); Text("Heavy") }.font(.caption).foregroundStyle(.secondary)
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
                    approvalRow("Auto","checkmark.shield","Allow offline Bash to read, edit and delete workspace files. Allow downloads and web lookups when online.")
                    approvalRow("Preview only","eye","See plans and diffs without running them.")
                    Divider().padding(.horizontal,8)
                    Toggle(isOn: $offline) {
                        Label("Offline Mode",systemImage:"wifi.slash")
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
                if state.active?.threads.contains(where:{ !$0.turns.isEmpty }) == true || !state.linked.isEmpty {
                    Divider()
                    Text("Side chats").foregroundStyle(.secondary)
                    ForEach((state.active?.threads ?? []).filter { !$0.turns.isEmpty }) { thread in
                        Button { state.details = false; openSideChat(thread.id) } label: {
                            Label(thread.title,systemImage:"bubble.left").lineLimit(1)
                        }.disabled(state.sideBusy)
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

    private func openSideChat(_ id:UUID? = nil) {
        state.openSide(id)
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
        if target == .terminal { endTerminal() }
        if target == .files { files.reset() }
        if target == .web { closeWeb() } else { state.closeTab(target) }
        if last { collapsePane() }
    }

    private func tabLabel(_ tab:PaneTab) -> (String,String) {
        switch tab {
        case .launcher: return ("New tab","plus")
        case .web: return (browser.title,"globe")
        case .side(let id): return (state.active?.threads.first { $0.id == id }?.title ?? "Side chat","bubble.left")
        case .changes: return ("Changes","plusminus.square")
        case .terminal: return (liveTerminal ? terminalName : "Terminal","terminal")
        case .files: return files.selected.isEmpty ? ("Files","folder") : ((files.selected as NSString).lastPathComponent,"doc")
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
                }.accessibilityLabel("Close " + title).disabled(state.sideBusy)
            }
        }.padding(.horizontal,9).frame(height:26)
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
            }.buttonStyle(.plain).padding(.horizontal,10).padding(.leading,browser.expanded ? 76 : 0).frame(height:headerHeight)
            Divider()
            switch state.tab {
            case .launcher: launcher
            case .side(let id): sideConversation.id(id)
            case .changes: inspector
            case .terminal: terminalPane
            case .web:
                WebPane(browser:browser,busy:state.busy) { browser.expanded = false; state.instruction = "/browser " }.id(state.session)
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
                    }),preview:$state.previewWiki,remove:{ state.pageToDelete = page }).id(id)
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

    private func endTerminal() {
        shell.end()
        state.sharedFolder = nil
        state.terminalMode = .workspace
    }

    private func chooseShare() {
        guard !state.busy, !shell.running, approvals != "Preview only" else { return }
        let panel = NSOpenPanel()
        panel.title = "Share a folder with local Bash"
        panel.prompt = "Share Read-Only"
        panel.message = "Terminal and /bash can read this folder live at /shared, including hidden files. This turns on Offline Mode. End the terminal session to stop sharing."
        panel.canChooseDirectories = true
        panel.canChooseFiles = false
        panel.allowsMultipleSelection = false
        guard panel.runModal() == .OK, let url = panel.url, let resolved = realpath(url.path,nil) else { return }
        defer { free(resolved) }
        let path = String(cString:resolved)
        guard path != "/", path != NSHomeDirectory(), (try? url.resourceValues(forKeys:[.volumeIsLocalKey]).volumeIsLocal) == true else {
            state.error = "Choose a specific folder on a local disk."
            return
        }
        state.terminalMode = .workspace
        offline = true
        state.sharedFolder = path
        openTerminal()
    }

    private var liveTerminal: Bool { state.sharedFolder == nil && state.terminalMode == .workspace }
    private var terminalName: String {
        root.isEmpty || root == EditSession.sandbox(for:state.session) ? "Session files" : project
    }
    private var bashScope: String {
        [state.session.uuidString,root,approvals,state.sharedFolder ?? "",String(describing:state.terminalMode),String(online)].joined(separator:"\0")
    }
    private var terminalNotice:String {
        if let folder = state.sharedFolder { return "Read-only at /shared · Offline VM\n" + folder }
        if liveTerminal {
            if !root.isEmpty && root != EditSession.sandbox(for:state.session) {
                return "Commands can read, change and delete files here, including hidden files. Changes are live in Files and agent search. The VM is offline.\n" + root
            }
            return "Saved in this chat · Shared with Files and agent search · Offline VM"
        }
        return (state.terminalMode == .copy ? "Temporary project copy." : "Temporary VM files.") +
            " Separate from Files and agent search." + (online ? " Internet on." : " Internet off.")
    }

    private func liveFolder() throws -> String {
        let sandbox = EditSession.sandbox(for:state.session)
        let path = root.isEmpty ? sandbox : root
        if path == sandbox {
            guard let i = state.sessions.firstIndex(where: { $0.id == state.session }) else { throw CocoaError(.fileNoSuchFile) }
            try FileManager.default.createDirectory(atPath:path,withIntermediateDirectories:true,
                attributes:[.posixPermissions:0o700])
            if state.sessions[i].terminalWorkspace != true {
                state.sessions[i].terminalWorkspace = true
                guard state.persist() else { throw CocoaError(.fileWriteUnknown) }
            }
        } else if state.active?.root != path {
            throw CocoaError(.fileReadNoPermission)
        }
        let url = URL(fileURLWithPath:path,isDirectory:true)
        guard path != "/", path != NSHomeDirectory(), url.resolvingSymlinksInPath().path == path,
              (try? url.resourceValues(forKeys:[.volumeIsLocalKey]).volumeIsLocal) == true else {
            throw CocoaError(.fileReadNoPermission)
        }
        return path
    }

    private var shellPrompt:String {
        let folder = shell.directory(liveTerminal ? terminalName : state.terminalMode == .copy ? "project" : state.sharedFolder == nil ? "tmp" : "shared")
        var text = "\u{1b}[1;34m" + folder + "\u{1b}[0m"
        if liveTerminal && !state.branch.isEmpty && (shell.location.isEmpty || shell.location == "/shared" || shell.location.hasPrefix("/shared/")) {
            text += " on \u{1b}[1;35m⑂ " + state.branch + "\u{1b}[0m"
            if !shell.gitStatus.isEmpty { text += " \u{1b}[31m[" + shell.gitStatus + "]\u{1b}[0m" }
        }
        return text
    }

    private var terminalPane: some View {
        ScrollViewReader { proxy in
            ScrollView {
                VStack(alignment:.leading,spacing:8) {
                    HStack {
                        Text(shell.shellName).foregroundStyle(.secondary).font(.caption)
                        Spacer()
                        Menu {
                            Text(terminalNotice)
                            Button("Clear output") { shell.transcript = "" }
                            if !shell.running && state.sharedFolder == nil {
                                Button("Share a folder read-only…") { chooseShare() }.disabled(state.busy)
                                Picker("Files",selection:$state.terminalMode) {
                                    Text("Live workspace · Offline").tag(WorkbenchState.TerminalMode.workspace)
                                    Text("Temporary sandbox").tag(WorkbenchState.TerminalMode.isolated)
                                    if !root.isEmpty { Text("Temporary project copy").tag(WorkbenchState.TerminalMode.copy) }
                                }
                            }
                            Button(state.sharedFolder == nil ? "End session" : "Stop sharing and end session") {
                                endTerminal()
                            }.disabled((!shell.running && state.sharedFolder == nil) || state.busy)
                        } label: { Label(liveTerminal ? "Offline VM" : vmLabel,systemImage:online && !liveTerminal ? "globe" : "lock") }
                            .menuStyle(.borderlessButton).fixedSize().font(.caption)
                    }
                    if !shell.running || state.sharedFolder != nil { Text(terminalNotice).font(.caption).foregroundStyle(.secondary) }
                    if !shell.transcript.isEmpty { Text(TerminalSession.styled(shell.transcript)).textSelection(.enabled) }
                    Text(TerminalSession.styled(shellPrompt)).lineLimit(1).truncationMode(.middle)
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
        }.task(id:[root,String(shell.completed),String(liveTerminal)]) {
            shell.gitStatus = ""
            guard liveTerminal, !root.isEmpty else { return }
            await loadBranch()
            guard !Task.isCancelled, !state.branch.isEmpty else { return }
            try? await Task.sleep(for:.milliseconds(250))
            guard !Task.isCancelled else { return }
            let path = root
            let flags = await Task.detached(priority:.utility) {
                let status = try? GitChanges.git(path,["status","--porcelain","--ignore-submodules=all","--","."])
                let rows = status?.split(separator:"\n") ?? []
                return (rows.contains { $0.hasPrefix("??") } ? "?" : "") + (rows.contains { !$0.hasPrefix("??") } ? "*" : "")
            }.value
            if !Task.isCancelled { shell.gitStatus = flags }
        }
    }

    private func requestTerminal() {
        let command = shell.draft
        guard approvals != "Preview only", !state.confirmBash else { return }
        if shell.running || approvals == "Auto" { runTerminal(command); return }
        guard !state.busy else { return }
        state.terminalApproval = true
        state.pendingBashScope = bashScope
        state.bashCommand = command
        state.confirmBash = true
    }

    private func runTerminal(_ command:String) {
        guard approvals != "Preview only", state.tab == .terminal else { return }
        do {
            let workspace = liveTerminal ? try liveFolder() : nil
            if workspace != nil { files.revision = UUID() }
            shell.send(command,runtime:bundledRuntime,project:state.terminalMode == .copy ? root : "",
                       online:online && !liveTerminal,shared:state.sharedFolder,workspace:workspace,
                       approval:approvals == "Auto" ? "Auto" : "confirmed",prompt:shellPrompt)
        } catch { state.error = error.localizedDescription }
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
                .sheet(isPresented:$state.clearSide) {
                    ActionConfirmation(title:"Clear this side chat?",message:"Its messages and draft will be deleted. The main chat stays intact.",action:"Clear side chat") { state.resetSide() }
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
                                if result.hasDetails { activityTrail(result.activity ?? [],result:result) }
                                if let error = result.error { Text(error).foregroundStyle(.orange) }
                                if let answer = result.visibleAnswer {
                                    TranscriptText(text: answer, root: root, canSave: false)
                                    ForEach(result.links ?? [],id:\.self) { link in
                                        Button(link.title) { showBrowser(); browser.address = link.url; browser.go() }
                                            .buttonStyle(.link).disabled(!online || state.busy)
                                    }
                                    if result.truncated == true && turns.last?.id == turn.id {
                                        Button("Continue reply") { continueReply(turn, side: true) }.disabled(state.busy)
                                    }
                                }
                                replyActions(turn,result:result,side:true)
                            } else if state.sideBusy && turns.last?.id == turn.id {
                                activityTrail(state.events)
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
        let title = state.sideMode == "4B local" ? "Heavy" : state.sideMode == "0.6B local" ? "Lite" : "Medium"
        return VStack(spacing:10) {
            ZStack(alignment:.topLeading) {
                if state.sideDraft.isEmpty {
                    Text("Ask a follow-up…").foregroundStyle(.secondary).padding(.leading,5).allowsHitTesting(false)
                }
                ComposerEditor(text:$state.sideDraft,turns:state.active?.sideTurns ?? [],send:sendSide)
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
                        Text("Lite").tag("0.6B local")
                        Text("Medium").tag("Automatic")
                        Text("Heavy").tag("4B local")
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
            session_id:side ? (state.active?.sideID ?? state.session).uuidString + "-side" : state.session.uuidString,steerable:false)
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
        let request = EditRequest(root:root,relative:"",instruction:text,
            mode:state.sideMode,needle:"",replacement:"",
            operation:"side",history:pairs(parent.sideTurns ?? []),main_history:state.shareMain ? pairs(parent.turns) : nil,
            session_id:(parent.sideID ?? parent.id).uuidString + "-side",pending_tool:parent.sideTurns?.last?.result?.pending_tool)
        state.sessions[index].sideTurns = (parent.sideTurns ?? []) + [turn]
        state.sideDraft = ""
        state.sideBusy = true
        perform(request) { response in
            state.sideBusy = false
            guard let i = state.sessions.firstIndex(where: { $0.id == parent.id }),
                  let j = state.sessions[i].sideTurns?.firstIndex(where: { $0.id == turn.id }) else { return }
            state.sessions[i].sideTurns?[j].result = response
            if let query = response.web_query { askLookup(query,response,turn.id,side:true) }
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
                        TextField("Search files or enter a URL",text:Binding(get:{ browser.query },set:{ browser.query = $0 })).textFieldStyle(.plain)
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
                            HStack {
                                Button { state.openTab(.page(page.id)) } label: {
                                    Label(page.label,systemImage:"doc.text").lineLimit(1)
                                        .frame(maxWidth:.infinity,alignment:.leading).contentShape(Rectangle())
                                }.buttonStyle(.plain)
                                PageMenu { state.pageToDelete = page }
                            }.contextMenu {
                                Button("Delete Page…",role:.destructive) { state.pageToDelete = page }
                            }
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
                DiffBody(patch:patch)
            } else {
                GitChanges(root:root, session:state.active).id(state.session)
            }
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
            state.pendingBashScope = bashScope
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

    private func deliverScheduled() {
        guard !runtime.isEmpty, !state.scheduledOpen,
              let delivery = state.claimScheduled(at: Date(), mode:preferredEngine,
                  roles:excludedRoles.split(separator:",").map(String.init)) else { return }
        state.scheduledOwner = delivery.chat
        perform(delivery.request) { response in
            state.scheduledOwner = nil
            let foreground = state.session == delivery.chat
            if foreground {
                finishTurn(response, request:delivery.request, turn:delivery.turn)
            } else {
                var result = response
                if result.web_query != nil {
                    result.answer = "This lookup needs your approval. Open this chat and resend the message to continue."
                    result.web_query = nil
                }
                state.complete(delivery.turn.id, with:result, owner:delivery.chat)
                recordOutputs(result, request:delivery.request, owner:delivery.chat)
            }
        }
    }

    private func submitChat(_ message: String, edit: Bool, resuming: EditTurn? = nil, folder: String? = nil) {
        if !edit, resuming == nil, let answer = state.timerTool(message) {
            let turn = EditTurn(prompt:message, path:"")
            state.add(turn)
            state.complete(turn.id,with:EditResult(receivedAt:Date(),answer:answer,route:"Scheduled tasks"))
            drainQueue()
            return
        }
        let history = state.active?.chatHistory ?? []
        let previous = state.active?.turns.last?.result
        let pending = edit ? nil : previous?.pending_tool
        let request = EditRequest(root: folder ?? root, relative: edit ? state.relative.trimmingCharacters(in: .whitespaces) : "",
                                  instruction: message, mode: edit && state.mode.hasPrefix("0.6B") ? "0.6B adapter" : state.mode,
                                  needle: state.needle, replacement: state.replacement,
                                  operation: edit ? nil : "chat", history: edit ? nil : history,
                                  browser_page: edit || resuming != nil ? nil : (browser.hasPage && browser.shown && state.tab == .web),
                                  handoffs: state.contextForMentions(in: message),
                                  session_id: state.session.uuidString,
                                  pending_tool: pending, steerable: edit ? nil : !message.trimmingCharacters(in:.whitespacesAndNewlines).hasPrefix("/"),
                                  permissions: edit ? nil : approvals,
                                  excluded_roles: edit ? nil : excludedRoles.split(separator:",").map(String.init))
        let prompt = request.mode == "Literal" ? "Replace “\(request.needle)” with “\(request.replacement)”" : request.instruction
        let turn = resuming ?? EditTurn(prompt: prompt, path: request.relative)
        if resuming == nil { state.add(turn) }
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
            finishTurn(response, request:request, turn:turn)
        }
    }

    private func finishTurn(_ response: EditResult, request: EditRequest, turn: EditTurn) {
        if let goal = response.browser_goal, request.browser_page != nil {
            guard online, request.session_id == state.session.uuidString else {
                state.complete(turn.id,with:EditResult(answer:"Browser session unavailable.",route:"Tackhammer"))
                return
            }
            showBrowser()
            perform(EditRequest(root:"",relative:"",instruction:goal,mode:"Automatic",needle:"",replacement:"",operation:"browser")) {
                state.complete(turn.id,with:$0)
            }
            return
        }
        if let query = response.web_query {
            if !online {
                state.complete(turn.id, with: EditResult(answer: "Internet access is off.", route: "Tackhammer"))
            } else {
                state.complete(turn.id, with: response)
                askLookup(query,response,turn.id,side:false)
            }
        } else {
            state.complete(turn.id, with: response)
        }
        state.reviewPath = response.source_path ?? turn.path
        state.gitStatus = nil
        recordOutputs(response, request:request, owner:state.session)
        if online, let address = response.preview_url,
           let url = URL(string:address), url.scheme == "http", url.host == "127.0.0.1" {
            state.inspector = false
            showBrowser()
            browser.address = address
            browser.go()
        }
        if response.patch != nil && response.answer != nil { state.inspector = true }
        if (approvals == "Allow offline checks" || approvals == "Auto") && response.candidate != nil && request.operation == nil {
            checkGuest()
        }
    }

    private func recordOutputs(_ response: EditResult, request: EditRequest, owner: UUID) {
        guard let outputs = response.outputs, !outputs.isEmpty else { return }
        let folder = request.root.isEmpty ? EditSession.sandbox(for:owner) : request.root
        for path in outputs {
            let file = URL(fileURLWithPath:folder).appendingPathComponent(path)
            if ProjectFiles.inside(file,root:folder) {
                state.recordOutput(file, event:response.created?.contains(path) == true ? .created : .viewed, owner:owner)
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
        let folder: String
        do { folder = liveTerminal ? try liveFolder() : "" }
        catch { state.error = error.localizedDescription; return }
        let turn = EditTurn(prompt: vmLabel + " · Bash · "+command, path: "")
        state.add(turn)
        state.instruction = ""
        state.error = nil
        perform(EditRequest(root: folder, relative: "", instruction: command, mode: "", needle: "", replacement: "",
                            operation: "bash", online_approved: true, shared_folder:state.sharedFolder,live_workspace:liveTerminal)) { reply in
            files.revision = UUID()
            state.complete(turn.id, with: reply)
        }
    }

    private func askLookup(_ query:String,_ response:EditResult,_ id:UUID,side:Bool) {
        state.webTurn = id
        state.webSide = side
        state.lookupID = response.lookup_id
        state.lookupProvider = response.provider ?? "Bing"
        state.webQuery = query
        state.confirmWeb = true
    }

    private func finishLookup(_ id:UUID,side:Bool,reply:EditResult) {
        if side {
            guard let i = state.sessions.firstIndex(where:{ $0.id == state.session }),
                  let j = state.sessions[i].sideTurns?.firstIndex(where:{ $0.id == id }) else { return }
            state.sessions[i].sideTurns?[j].result = reply
            state.persist()
        } else { state.complete(id,with:reply) }
    }

    private func cancelLookup() {
        if let id = state.webTurn {
            finishLookup(id,side:state.webSide,reply:EditResult(answer:"Lookup cancelled. Nothing was sent.",route:"Tackhammer"))
        }
        state.webQuery = nil
        state.webTurn = nil
    }

    private func searchWeb(_ query: String) {
        guard online, !state.busy, let id = state.webTurn else { cancelLookup(); return }
        let side = state.webSide
        state.webTurn = nil
        state.webQuery = nil
        state.error = nil
        state.sideBusy = side
        if let i = state.sessions.firstIndex(where:{ $0.id == state.session }) {
            if side, let j = state.sessions[i].sideTurns?.firstIndex(where:{ $0.id == id }) {
                state.sessions[i].sideTurns?[j].result = nil
            } else if let j = state.sessions[i].turns.firstIndex(where:{ $0.id == id }) {
                state.sessions[i].turns[j].result = nil
            }
        }
        perform(EditRequest(root:"",relative:"",instruction:query,mode:side ? state.sideMode : state.mode,needle:"",replacement:"",
                            operation:state.lookupID == nil ? "web" : "lookup",online_approved:true,lookup_id:state.lookupID)) { reply in
            state.sideBusy = false
            finishLookup(id,side:side,reply:reply)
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
        if request.operation != "bash" {
            request.live_workspace = !request.root.isEmpty && (shell.workspace == request.root || state.active?.terminalWorkspace == true)
        }
        if let op = request.operation, ["chat","bash","web","lookup","mcp","browser","side","revise"].contains(op) {
            request.network_allowed = request.operation == "bash" && request.live_workspace == true ? false : online
            request.permissions = approvals
        }
        try? FileManager.default.removeItem(at:state.interrupt)
        let id = UUID()
        state.cancellableTurn = ["chat","side","revise","preview"].contains(request.operation ?? "preview") ? id : nil
        state.stopping = false
        state.liveAgents = []
        state.busy = true
        try? FileManager.default.removeItem(at: state.telemetry)
        state.activityStart = Date()
        state.lastTelemetryStage = ""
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
            if let stage = state.sample?.stage { state.recordStage(stage) }
            if let paths = response.sources { for hit in paths { state.record("Read " + hit.path) } }
            if state.stopping && response.outputs == nil {
                let partial = state.sample?.partial ?? ""
                response = EditResult(answer:partial.isEmpty ? "Stopped." : partial + "\n\n_Stopped._",route:"Stopped")
                if !pendingMessages.isEmpty { state.pausedQueues.insert(state.session) }
            }
            state.cancellableTurn = nil
            state.stopping = false
            state.record(response.error == nil ? (response.route ?? "Completed") : "Failed")
            if request.operation != "mcp", let input = response.usage_input, let output = response.usage_output, input + output > 0 {
                let updated = TokenTotals.read(tokenTotals).current(adding: input + output)
                if let data = try? JSONEncoder().encode(updated) { tokenTotals = data }
                estimatedAPIUSD += Self.estimatedCost(input:input,output:output)
            }
            response.receivedAt = Date()
            response.activitySeconds = max(0,Date().timeIntervalSince(state.activityStart))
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

private struct ConfirmationStyle: ButtonStyle {
    let destructive: Bool

    func makeBody(configuration: Configuration) -> some View {
        configuration.label.font(.body.weight(.medium))
            .foregroundStyle(destructive ? Color.white : Color.primary)
            .padding(.horizontal,14).frame(minWidth:88,minHeight:30)
            .background(destructive ? Color(red:0.70,green:0.12,blue:0.15) : Color.primary.opacity(0.1),
                        in:RoundedRectangle(cornerRadius:7))
            .contentShape(Rectangle())
            .opacity(configuration.isPressed ? 0.75 : 1)
    }
}

struct ActionConfirmation: View {
    @Environment(\.dismiss) private var dismiss
    let title: String
    let message: String
    let action: String
    var permanent = true
    let confirm: () -> Void

    var body: some View {
        VStack(alignment:.leading,spacing:14) {
            Text(title).font(.title3.bold()).foregroundStyle(.primary)
            Text(message).font(.body).foregroundStyle(.primary).fixedSize(horizontal:false,vertical:true)
            HStack(spacing:8) {
                Spacer()
                Button("Cancel") { dismiss() }
                    .keyboardShortcut(.cancelAction)
                    .buttonStyle(ConfirmationStyle(destructive:false))
                Button(action, role:permanent ? .destructive : nil) { dismiss(); confirm() }
                    .buttonStyle(ConfirmationStyle(destructive:permanent))
            }.padding(.top,4)
        }.padding(24).frame(width:400)
    }
}

struct SettingsTabs: View {
    @Binding var selection: String
    var body: some View {
        HStack(spacing:2) {
            ForEach(["General","Accessibility","Skills","Specialists","Plugins"],id:\.self) { name in
                let selected = name == selection
                Button { selection = name } label: {
                    Text(name).lineLimit(1).frame(maxWidth:.infinity,minHeight:28)
                        .foregroundStyle(selected ? Color.white : Color.primary)
                        .background(selected ? Color(nsColor:.systemBlue) : Color.clear,in:RoundedRectangle(cornerRadius:6))
                        .contentShape(Rectangle())
                }.buttonStyle(.plain).accessibilityAddTraits(selected ? .isSelected : [])
            }
        }.padding(2).frame(width:540).background(Color.secondary.opacity(0.14),in:RoundedRectangle(cornerRadius:8))
    }
}

struct TokenTotals: Codable {
    var lifetime = 0, month = 0, week = 0, day = 0
    var date = Date()
    static func read(_ data: Data) -> Self {
        (try? JSONDecoder().decode(Self.self,from:data)) ?? Self()
    }

    func current(adding n: Int = 0, at now: Date = Date(), calendar: Calendar = .current) -> Self {
        func count(_ component: Calendar.Component, _ value: Int) -> Int {
            let same = calendar.dateInterval(of:component,for:date)?.start == calendar.dateInterval(of:component,for:now)?.start
            return (same ? value : 0) + n
        }
        return Self(lifetime:lifetime+n, month:count(.month,month), week:count(.weekOfYear,week),
                    day:count(.day,day), date:now)
    }
}

extension EditResult {
    var hasDetails: Bool {
        !(activity ?? []).isEmpty || !(outputs ?? []).isEmpty || route == "Project agent"
    }

    // Retain original receipts for saved sessions and the expandable activity log.
    var visibleAnswer: String? {
        guard route == "Project agent", let answer, error == nil,
              let created, !created.isEmpty else { return answer }
        let prefix = "Created " + created.joined(separator:", ") + " in "
        if answer.hasPrefix(prefix), let marker = answer.range(of:" in the offline VM. Output follows.\n\n    "),
           verified == true {
            let output = answer[marker.upperBound...].trimmingCharacters(in:.whitespacesAndNewlines)
            return "Created and verified the app." + (output.isEmpty ? "" : "\n\n```text\n" + output + "\n```")
        }
        if answer.hasPrefix(prefix), let warning = answer.range(of:" Unverified.") {
            return "Saved the project." + answer[warning.lowerBound...]
        }
        if answer.hasPrefix("Created a React and TanStack Query app."),
           let git = answer.range(of:"\n\n```text\n") { return String(answer[..<git.lowerBound]) }
        return answer
    }
}
