import UserNotifications
import UniformTypeIdentifiers
import AppKit
import WebKit
import SwiftUI
import Charts

enum TackPalette {
    static let action = Color.blue
    // AppKit's dark text and window fills can resolve to the same gray.
    // Keep the hierarchy even with a neutral system accent.
    static func chatCanvas(_ scheme: ColorScheme) -> Color {
        scheme == .dark ? Color(.sRGB, white: 24.0/255, opacity: 1) : Color(nsColor: .textBackgroundColor)
    }
    static func sidebar(_ scheme: ColorScheme) -> Color {
        scheme == .dark ? Color(.sRGB, white: 33.0/255, opacity: 1) : Color(nsColor: .windowBackgroundColor)
    }
    static func composer(_ scheme: ColorScheme) -> Color {
        scheme == .dark ? Color(.sRGB, white: 53.0/255, opacity: 1) : Color(nsColor: .controlBackgroundColor)
    }
    static let success = Color(nsColor: NSColor(name:nil) { appearance in
        appearance.bestMatch(from:[.darkAqua,.aqua]) == .darkAqua
            ? NSColor(srgbRed:0.57,green:0.86,blue:0.72,alpha:1)
            : NSColor(srgbRed:0.10,green:0.39,blue:0.32,alpha:1)
    })
}

private struct ChatComposerFrame: ViewModifier {
    @Environment(\.colorScheme) private var scheme
    let side: Bool
    @MainActor static var measured: [Bool: CGRect] = [:]
    static let editorHeight: CGFloat = 48
    private static let bottomInset: CGFloat = 20
    func body(content: Content) -> some View {
        let shape = RoundedRectangle(cornerRadius: 22)
        let box = content.padding(13)
            .background(TackPalette.composer(scheme), in: shape)
            .overlay(shape.strokeBorder(.primary.opacity(0.12)))
        if CommandLine.arguments.contains("--verify-alignment") {
            box.onGeometryChange(for: CGRect.self) { $0.frame(in: .global) } action: { frame in
                Self.measured[side] = frame
            }.padding(.bottom, Self.bottomInset)
        } else {
            box.padding(.bottom, Self.bottomInset)
        }
    }
}

struct ChatPair: Encodable, Sendable {
    var timer_setup: Bool? = nil
    var image_prompt: String? = nil
    var origin_chat: UUID? = nil
    var user: String
    var assistant: String
    var outcome: String? = nil
    var source_paths: [String]? = nil
    var observation: String? = nil
    var retry_paths: [String]? = nil
    var response_state: String? = nil
    var public_query: String? = nil
}

struct EditRequest: Encodable, Sendable {
    var root: String
    var relative: String
    var instruction: String
    var mode: String
    var needle: String
    var replacement: String
    var operation: String? = nil
    var mcp_settings: Bool? = nil
    var mcp_servers: [String]? = nil
    var mcp_keys: [String]? = nil
    var mcp_context: String? = nil
    var recover_job: Bool? = nil
    var mcp_refs: [[String:String]]? = nil
    var mcp_agent: String? = nil
    var mcp_saved: Bool? = nil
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
    var search_evidence: [[String:String]]? = nil
    var session_id: String? = nil
    var pending_tool: String? = nil
    var timer_candidate: String? = nil
    var scheduled_delivery: Bool? = nil
    var steerable: Bool? = nil
    var permissions: String? = nil
    var excluded_roles: [String]? = nil
    var snapshot_bridge: Bool? = nil
    var preview_bridge: Bool? = nil
    var user_memory: String? = nil
    var profile_name: String? = nil
    var learn_memory: Bool? = nil
    var saved_facts: [LocalFact]? = nil
    var project_memory: [[ChatPair]]? = nil
    var pdf_pages: [String]? = nil
    var creative_enabled: Bool? = nil
    var image_notes: String? = nil
    var spoken_style: Bool? = nil
    var media_notes:[String]? = nil
    var artifact:ArtifactDraft? = nil
    var artifact_format:String? = nil
    var review_notes:[String]?
    var artifact_copy:[String]?
    var artifact_style:[String:String]?
    var artifact_resume: [String:String]? = nil
    var bot_web_query:String? = nil
    var bot_internet:Bool? = nil
    var bot_adaptive:Bool? = nil
    var bot_inputs:[String:String]? = nil
    var bot_bindings:[BotBinding]? = nil
    var bot_plan:BotPlan? = nil
    var bot_schedule:String? = nil
    var bot_board:String? = nil
    var bot_report:String? = nil
    var bot_run_id:UUID? = nil
    var bot_grants:[String:String]? = nil
    var conserve_energy:Bool? = nil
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
    var snippet: String? = nil
}

struct ChartPoint: Codable, Sendable {
    let label:String
    let value:Double
}
struct TablePlot: View {
    let points:[ChartPoint]
    var body: some View {
        Chart(points, id:\.label) { point in
            BarMark(x:.value("Value",point.value),y:.value("Row",point.label))
                .foregroundStyle(point.value < 0 ? Color.orange : TackPalette.success)
                .cornerRadius(3)
        }
        .frame(height:CGFloat(55 + points.count * 30))
        .padding(12).background(.quaternary.opacity(0.4),in:RoundedRectangle(cornerRadius:12))
    }
}

struct EditResult: Codable, Sendable {
    var response_state: String? = nil
    var response_focus: String? = nil
    var mcp_context: String? = nil
    var mcp_card: MCPResult? = nil
    var interruptedJob: Bool? = nil
    var mcp_receipt: [String:String]? = nil
    var bot_plan:BotPlan?
    var bot_catalog:[BotSkill]?
    var bot_receipt:[String]?
    var chart:[ChartPoint]?
    var email_draft:Data?
    var email_html:String?
    var timer_reviewed:Bool?
    var email_preview:Bool?
    var artifact:ArtifactDraft?
    var artifactID:UUID?
    var diagramVersion:UUID?
    var artifact_pdf:Bool?
    var generated_png: Data?
    var image_prompt: String?
    var image_seed: UInt32?
    var image_settings: String?
    var image_tags: [String]?
    var media_threads:Int?
    var media_prefetch:Int?
    var memory_sources: [UUID]?
    var learned_facts: [LocalFact]?
    var observation: String?
    var retry_paths: [String]?
    var browser_goal: String?
    var background_research: Bool?
    var review_model: String?
    var review_generated: Bool?
    var public_query: String? = nil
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
    var options: [String]
    let source: String
    let free: Bool
    var mcp_scope: String? = nil
    var mcp_review: MCPReview? = nil
    var reviewID: UUID? = nil
    var workflow:String? = nil
}

actor Worker {
    static let mcp = Worker()
    static let shared = Worker()
    static let parallel = Worker()
    private var process: Process?
    private var input: FileHandle?
    private var output: FileHandle?
    private var buffer = Data()
    private var directory: URL?

    private var current: UUID?
    private var digesting = false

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

    func run(_ request: EditRequest, id:UUID, runtime: URL, telemetry: URL, browser: Browser?, connections: [ServerBookmark] = [], mcpAllowed: @escaping @MainActor @Sendable () -> Bool = { false }, snapshot: @escaping @MainActor @Sendable (String) async -> String? = { _ in nil }, checkpoint: @escaping @MainActor @Sendable ([String:String]) -> Bool = { _ in false }, interaction: @escaping @MainActor @Sendable (StudioQuestion) async -> String?, progress: @escaping @MainActor @Sendable (String) -> Void) async throws -> EditResult {
        let taskEnabled=["chat","side"].contains(request.operation ?? "") && request.permissions=="Auto"
        // The engine pipe has one reader. Never interleave a foreground request
        // with an idle batch, or wake a released worker for background work.
        if request.operation == "digestMemory" {
            guard current == nil, process?.isRunning == true, directory == runtime else { throw CancellationError() }
            digesting = true
        } else {
            while digesting { try await Task.sleep(for:.milliseconds(10)) }
        }
        guard current == nil else { throw CancellationError() }
        current = id
        defer { if current == id { current = nil }; digesting = false }
        var request = request
        let interactive = ["chat","side"].contains(request.operation ?? "") &&
            request.scheduled_delivery != true && request.timer_candidate == nil && request.pending_tool == nil
        let taskReads=TaskReads(thread:interactive && taskEnabled ? request.session_id : nil,
                                restore:request.recover_job==true ? request.mcp_refs?.last : nil)
        let permit=FindingsPermit(thread:request.session_id ?? "",restore:interactive && taskEnabled && request.recover_job==true ? request.mcp_refs?.last : nil)
        let botCalls = request.operation == "botRun" && request.bot_internet == true && request.permissions == "Bot read only" ? request.bot_bindings ?? [] : []
        var usedBotCalls = Set<Int>()
        var pageAuthorized=false, pageUsed=false
        request.mcp_servers = interactive ? connections.map { $0.name } : nil
        request.mcp_keys = interactive ? connections.map { $0.contextKey } : nil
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
            environment["TACKHAMMER_IMAGE_WORKER"] = Bundle.main.bundleURL.appendingPathComponent("Contents/MacOS/TackhammerImage").path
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
        let bookmark = request.operation == "mcp" ? connections.first(where:{ $0.matchesCommand(request.instruction) }) : nil
        if request.operation == "mcp" { request.mcp_saved = bookmark != nil }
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
            if let packet = try? JSONDecoder().decode([String:String].self, from:reply), let step=packet["bot_step"] {
                var granted=false
                if step=="page" {
                    if !pageUsed, request.operation=="botRun", request.permissions=="Bot read only",
                       request.bot_internet==true, request.bot_plan?.tools.contains("page")==true,
                       request.bot_inputs?["page"]==packet["url"], packet["url"] != nil,
                       await mcpAllowed(), current==id {
                        pageUsed=true; pageAuthorized=true; granted=true
                    }
                } else if request.operation=="botRun", request.bot_adaptive==true, current==id,
                   request.bot_plan?.tools.contains(step)==true, await mcpAllowed() { granted=true }
                var data=try JSONEncoder().encode(["bot_allowed":granted])
                data.append(10)
                try input?.write(contentsOf:data)
                continue
            }
            if let packet = try? JSONDecoder().decode([String:String].self, from:reply),
               let index = packet["mcp_index"].flatMap(Int.init), let plan = packet["mcp_agent"] {
                var result = "MCP access is unavailable or permissions changed."
                if botCalls.indices.contains(index), !usedBotCalls.contains(index),
                   (request.bot_adaptive == true || index == usedBotCalls.count), await mcpAllowed(), current == id {
                    let binding = botCalls[index]
                    usedBotCalls.insert(index)
                    let matches = connections.filter { $0.contextKey == binding.server }
                    if matches.count == 1, let server=matches.first {
                        // The model supplies no URL, tool name, arguments or permission.
                        let exact = try binding.call()
                        var call = EditRequest(root:"",relative:"",instruction:try server.command(),mode:"",needle:"",replacement:"",operation:"mcp",mcp_settings:true,mcp_agent:exact)
                        call.network_allowed = true
                        call.permissions = "Ask first"
                        let response = try await Worker.mcp.run(call,id:id,runtime:runtime,telemetry:telemetry,
                            browser:nil,connections:[server],mcpAllowed:mcpAllowed,interaction:{ question in
                                guard mcpAllowed(), question.mcp_scope != nil,
                                      question.mcp_review?.tool == binding.name else { return nil }
                                return "Allow once"
                            },progress:progress)
                        result = response.answer ?? "Check the connection and sign-in."
                    }
                } else if interactive, connections.indices.contains(index), request.network_allowed == true,
                   ["Auto","Ask first"].contains(request.permissions ?? ""), await mcpAllowed(), current == id {
                    do {
                        // Only the native bookmark can choose a transport or launch a process.
                        var call = EditRequest(root:"",relative:"",instruction:try connections[index].command(),
                            mode:"",needle:"",replacement:"",operation:"mcp",mcp_settings:true,mcp_agent:plan)
                        if request.operation=="chat" { call.session_id=request.session_id }
                        call.network_allowed = true
                        call.permissions = request.permissions
                        let response = try await Worker.mcp.run(call,id:id,runtime:runtime,telemetry:telemetry,
                            browser:nil,connections:[connections[index]],mcpAllowed:mcpAllowed,interaction:{ question in
                                guard mcpAllowed() else { return nil }
                                if question.source=="MCP sign-in" { await taskReads.reset();await permit.clear() }
                                if taskEnabled, let review=question.mcp_review,question.reviewID != nil {
                                    if await permit.allows(plan,server:connections[index].contextKey,tool:review.tool) {return "Allow once"}
                                    if let call=try? JSONDecoder().decode(FindingsPermit.Call.self,from:Data(plan.utf8)),
                                       let scope=call.findingsPlan,call.name==review.tool,scope.digests["submit"]==call.digest,
                                       let dest=connections.first(where:{$0.contextKey==scope.destination}),dest.id != connections[index].id {
                                        var prompt=question
                                        prompt.workflow="Monitor and verify this run for up to 15 minutes, including one restart. Then create and check one ticket in "+dest.name+" · "+scope.team+" with the verified result summary.\n"+scope.title+(scope.timing.isEmpty ? "" : "\nIf asked, share this timing information. "+scope.timing)
                                        prompt.options.append("Approve task")
                                        let choice=await interaction(prompt)
                                        guard mcpAllowed() else {return nil}
                                        if choice=="Approve task" {
                                            if let checks=review.task {await taskReads.approve(checks)}
                                            await permit.approve(scope)
                                            return "Allow once"
                                        }
                                        return choice
                                    }
                                }
                                if taskEnabled, let review=question.mcp_review, let scope=review.task,
                                   question.reviewID != nil {
                                    if await taskReads.covers(connections[index].contextKey,review) { return "Allow once" }
                                    var prompt=question
                                    prompt.options.append("Allow and monitor")
                                    let choice=await interaction(prompt)
                                    guard mcpAllowed() else { return nil }
                                    if choice=="Allow and monitor" {
                                        await taskReads.approve(scope)
                                        return "Allow once"
                                    }
                                    return choice
                                }
                                let reply = await interaction(question)
                                return mcpAllowed() ? reply : nil
                            },progress:progress)
                        result = response.error ?? response.answer ?? "No MCP response."
                        await taskReads.bind(connections[index].contextKey,result)
                    } catch { await taskReads.reset(); result = "MCP request interrupted. Check the server before retrying." }
                }
                guard current == id else { throw CancellationError() }
                var data = try JSONEncoder().encode(["mcp_result":result])
                data.append(10)
                try input?.write(contentsOf:data)
                continue
            }
            if let packet = try? JSONDecoder().decode([String:String].self, from:reply),
               let tool = packet["observe"] {
                let value = await snapshot(tool)
                guard current == id else { throw CancellationError() }
                var data = try JSONEncoder().encode(["snapshot":value ?? ""])
                data.append(10)
                try input?.write(contentsOf:data)
                continue
            }
            if let question = try? JSONDecoder().decode(StudioQuestion.self, from: reply) {
                var answer:String?
                if question.source=="MCP sign-in" { bookmark?.resetChatGrants() }
                if let bookmark, let scope = question.mcp_scope {
                    // Only typed bridge requests may reuse a grant. External elicitation never can.
                    let eligible = scope == "discovery" || scope.hasPrefix("read:") || scope.hasPrefix("review:")
                    let chatKey=ServerBookmark.sessionKey(request,scope:scope,repeatable:question.mcp_review?.repeatLabel != nil)
                    if request.network_allowed == true, ["Auto","Ask first"].contains(request.permissions ?? ""),
                       await mcpAllowed(), current == id {
                        if (eligible && ((request.permissions == "Auto" && !scope.hasPrefix("review:")) || bookmark.grant(scope))) ||
                           chatKey.map({ bookmark.chatGrant($0) }) == true {
                            answer = "Allow once"
                        } else {
                            var prompt = question
                            prompt.reviewID=UUID()
                            if eligible || chatKey != nil {
                                prompt.options=["Allow once"]
                                if chatKey != nil { prompt.options.append(ServerBookmark.sessionOption) }
                                if eligible { prompt.options.append("Always allow") }
                            }
                            let choice = await interaction(prompt)
                            if await mcpAllowed(), current == id {
                                if let chatKey, choice==ServerBookmark.sessionOption {
                                    answer=bookmark.chatGrant(chatKey,remember:true) ? "Allow once" : nil
                                } else if eligible && choice == "Always allow" {
                                    answer = bookmark.grant(scope,remember:true) ? "Allow once" : nil
                                } else if choice == "Allow once" { answer = choice }
                            }
                        }
                    }
                } else {
                    answer = await interaction(question)
                }
                guard current == id else { throw CancellationError() }
                var data = try JSONEncoder().encode(["reply": answer])
                data.append(10)
                try input?.write(contentsOf: data)
                continue
            }
            if let packet = try? JSONDecoder().decode([String:[String:String]].self,from:reply),
               let record = packet["job_checkpoint"] {
                var saved = false
                if interactive, current == id, let server = record["server"],
                   request.mcp_keys?.filter({ $0 == server }).count == 1, await mcpAllowed() {
                    saved = await checkpoint(record)
                    if saved { await permit.bind(record);await taskReads.checkpoint(record) }
                }
                var data = try JSONEncoder().encode(["saved":saved])
                data.append(10)
                try input?.write(contentsOf:data)
                continue
            }
            if let update = try? JSONDecoder().decode([String:String].self, from: reply), let label = update["activity"] {
                await progress(label)
                continue
            }
            if let packet = try? JSONDecoder().decode([String:String].self, from:reply), let html = packet["bot_page"] {
                var text = ""
                if pageAuthorized, html.utf8.count<=600000, current==id, await mcpAllowed() {
                    pageAuthorized=false
                    let rendered = await BotPageReader().read(html)
                    if current==id, await mcpAllowed() { text=rendered }
                }
                var data=try JSONEncoder().encode(["text":text])
                data.append(10)
                try input?.write(contentsOf:data)
                continue
            }
            if let browser, let obj = try? JSONSerialization.jsonObject(with: reply) as? [String:Any], obj["jsonrpc"] != nil {
                guard await mcpAllowed(), current==id else { stop(id); throw CancellationError() }
                if var packet = await browser.rpc(reply, allowed:mcpAllowed) {
                    packet.append(10)
                    try input?.write(contentsOf:packet)
                }
                continue
            }
            await permit.clear()
            await taskReads.reset()
            return try JSONDecoder().decode(EditResult.self, from: reply)
        }
    }
}

// The native split view owns the divider. Size the rail from the space
// assigned to the chat, independent of the window or the other pane's contents.
struct ChatLayout {
    static let minimumChat: CGFloat = 430
    static let minimumPane: CGFloat = 330
    let width: CGFloat
    let rail: CGFloat
    let compact: Bool
    let docked: Bool
    let overlay: Bool
    var chat: CGFloat { width - (docked ? rail : 0) }

    init(width: CGFloat, preferred: CGFloat, sidebar: Bool, drawer: Bool) {
        self.width = max(0, width)
        rail = min(self.width, min(285, max(195, preferred)))
        compact = self.width < Self.minimumChat + rail
        docked = !compact && sidebar
        overlay = compact && drawer
    }

    func resizedRail(_ requested: CGFloat) -> CGFloat {
        min(285, max(195, min(requested, width - Self.minimumChat)))
    }
}

@main
enum TackhammerEntry {
    @MainActor private static var windowLease: BotLease?
    // Only the interactive window owns this lock. Isolated test windows
    // and scheduled workers must never steal focus from the regular app.
    @MainActor private static func reuseWindow() -> Bool {
        let dir = FileManager.default.urls(for:.applicationSupportDirectory,in:.userDomainMask)[0]
            .appendingPathComponent("ImpulseAI Coding Studio")
        let file = dir.appendingPathComponent("sessions.json")
        if let lease = BotLease(file,suffix:"window") {
            windowLease = lease
            let pid = String(ProcessInfo.processInfo.processIdentifier)
            if ftruncate(lease.fd,0) == 0 {
                _ = pid.withCString { write(lease.fd,$0,pid.utf8.count) }
            }
            return false
        }
        guard let value = try? String(contentsOf:file.appendingPathExtension("window"),encoding:.utf8),
              let pid = Int32(value), let peer = NSRunningApplication(processIdentifier:pid),
              peer.bundleURL?.standardizedFileURL == Bundle.main.bundleURL.standardizedFileURL else { return false }
        _ = peer.activate(options:[.activateAllWindows])
        return true
    }

    @MainActor static func main() {
        switch CommandLine.arguments.dropFirst().first {
        case "--verify-specialist-signature":
            exit(SpecialistRelease.validSignature() ? 0 : 1)
        case "--preflight-launch":
            // Let macOS finish its first executable launch during local installation.
            // No windows, history, notifications, model loads or scheduled jobs.
            print("Tackhammer ready")
            return
        case "--background-schedules":
            Task { @MainActor in
                await BackgroundSchedules.tick()
                exit(0)
            }
            dispatchMain()
        case "--enable-background-schedules", "--disable-background-schedules":
            do { try BackgroundSchedules.job.configure(CommandLine.arguments[1] == "--enable-background-schedules"); exit(0) }
            catch { print(error.localizedDescription); exit(1) }
        case "--background-bots":
            Task { @MainActor in
                await BackgroundBots.tick()
                await BotNotice.drain()
                exit(0)
            }
            dispatchMain()
        case "--enable-background-bots":
            do { try BackgroundBots.configure(true); exit(0) }
            catch { print(error.localizedDescription); exit(1) }
        case "--bot-notification-status":
            Task {
                let center = UNUserNotificationCenter.current()
                let settings = await center.notificationSettings()
                let notices = await center.deliveredNotifications()
                print("authorization",settings.authorizationStatus.rawValue,"bot notices",notices.filter{BotNotice.target($0.request) != nil}.count)
                exit(0)
            }
            dispatchMain()
        default:
            if !CommandLine.arguments.contains(where: { $0.hasPrefix("--verify-") }), reuseWindow() { return }
            UNUserNotificationCenter.current().delegate = BotNotificationDelegate.shared
            if CommandLine.arguments.contains("--verify-project-chat") && CommandLine.arguments.contains("--verify-turns") {
                ConversationCheck.start()
            }
            EditLab.main()
        }
    }
}

// Isolated verification launches can start without a foreground window. Keep
// the readiness deadline separate from generation and never replay a turn.
@MainActor private enum ConversationCheck {
    static var mounted = false
    static var started = false
    static func start() {
        print("Waiting for workspace"); fflush(stdout)
        Task { @MainActor in
            for tick in 0..<120 {
                if started { return }
                if !mounted && (tick == 4 || tick == 20) {
                    NSApp.activate(ignoringOtherApps: true)
                    NSApp.windows.first(where: { $0.canBecomeMain })?.makeKeyAndOrderFront(nil)
                }
                try? await Task.sleep(for: .milliseconds(250))
            }
            if !started {
                print(mounted ? "Workspace setup stalled" : "No workspace window appeared")
                exit(7)
            }
        }
    }
}

struct EditLab: App {
    @Environment(\.openWindow) private var openWindow
    var body: some Scene {
        Window("Tackhammer", id: "studio") {
            Workbench()
                .onAppear {
                    BotNotificationDelegate.shared.showWindow = { openWindow(id:"studio") }
                }
                .task {
                    if CommandLine.arguments.contains("--enable-bot-notifications") {
                        _ = await BotNotice.enable("all")
                    }
                    if CommandLine.arguments.contains("--verify-node-creation") { await verifyNodeCreation() } else if CommandLine.arguments.contains("--verify-turn-planning") { await verifyTurnPlanning() } else if CommandLine.arguments.contains("--verify-chat-start") {
                        await verifyChatStart()
                    } else if CommandLine.arguments.contains("--verify-language-repairs") {
                        await verifyLanguageRepairs()
                    } else if CommandLine.arguments.contains("--verify-swe-repair") {
                        await verifySWERepair()
                    } else if CommandLine.arguments.contains("--verify-live-workspace") {
                        await verifyLiveWorkspace()
                    } else if let name = ProcessInfo.processInfo.environment["TACKHAMMER_VERIFY_MCP"],
                              CommandLine.arguments.contains("--verify-mcp-followup") {
                        await verifyMCPFollowup(name)
                    }
                }
                .frame(minWidth: 790, minHeight: 590)
                .ignoresSafeArea(.container, edges: .top)
        }
        .windowStyle(.hiddenTitleBar)
        .defaultSize(width: 1120, height: 760)
        .defaultLaunchBehavior(CommandLine.arguments.contains("--verify-new-chat") || CommandLine.arguments.contains("--verify-specialists") || CommandLine.arguments.contains("--verify-background-search") || CommandLine.arguments.contains("--verify-project-chat") || CommandLine.arguments.contains("--verify-design-review") ? .presented : .automatic)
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

// Each completion runs offline in a disposable low-priority process. It cannot
// occupy the chat worker, inherit a tool connection or write to the composer.
private struct IdleBrief: Sendable {
    let turn:UUID
    var suggestion:String?
    struct Input: Encodable, Sendable {
        let turns:[[String]]
        let failed:Bool
    }
    static func generate(_ input:Input, runtime:URL) async -> String? {
        let process = Process()
        let writer = Pipe(), reader = Pipe()
        process.executableURL = runtime.appendingPathComponent(".venv/bin/python")
        process.arguments = ["-I","-B","workbench/idle_prompt.py"]
        process.currentDirectoryURL = runtime
        process.environment = ["HOME":NSHomeDirectory(),"HF_HUB_OFFLINE":"1","PATH":"/usr/bin:/bin","TMPDIR":NSTemporaryDirectory()]
        process.qualityOfService = .utility
        process.standardInput = writer
        process.standardOutput = reader
        process.standardError = FileHandle.nullDevice
        guard !Task.isCancelled, let payload = try? JSONEncoder().encode(input) else { return nil }
        return await withTaskCancellationHandler {
            do {
                try process.run()
                defer { if process.isRunning { process.terminate() } }
                guard !Task.isCancelled else { return nil }
                let timeout = Task {
                    do { try await Task.sleep(for:.seconds(18)) } catch { return }
                    if process.isRunning { process.terminate() }
                }
                defer { timeout.cancel() }
                let text = await Task.detached(priority:.utility) { () -> String? in
                    do {
                        try writer.fileHandleForWriting.write(contentsOf:payload)
                        try writer.fileHandleForWriting.close()
                        let data = reader.fileHandleForReading.readDataToEndOfFile()
                        process.waitUntilExit()
                        guard process.terminationStatus == 0, data.count < 1024 else { return nil }
                        return String(data:data,encoding:.utf8)?.trimmingCharacters(in:.whitespacesAndNewlines)
                    } catch { return nil }
                }.value
                return text?.isEmpty == false ? text : nil
            } catch { return nil }
        } onCancel: {
            if process.isRunning { process.terminate() }
        }
    }
}

final class ComposerTextView: NSTextView {
    var ghost:String?
    var dismissGhost:(() -> Void)?
    var history = PromptHistory()
    private var undoFollowUp: (() -> String?)?

    func bindQueue(_ queueOwner: WorkbenchState?) {
        queueOwner?.mainComposer = self
        undoFollowUp = nil
        if let queueOwner {
            let owner = queueOwner.session
            undoFollowUp = { [weak queueOwner] in
                guard let queueOwner, queueOwner.session == owner,
                      queueOwner.undoFollowUp() else { return nil }
                return queueOwner.instruction
            }
        }
    }
    var recalled: ((String) -> Void)?

    var send: (() -> Void)?

    override func keyDown(with event: NSEvent) {
        let modifiers = event.modifierFlags.intersection([.shift, .command, .control, .option])
        if modifiers == .control, (event.charactersIgnoringModifiers?.lowercased() == "z" || event.characters == "\u{1a}"),
           !hasMarkedText(), let undoFollowUp {
            guard !event.isARepeat else { return }
            if let draft = undoFollowUp() {
                history.index = nil
                if string != draft {
                    string = draft
                    let end = NSRange(location:(draft as NSString).length,length:0)
                    setSelectedRange(end)
                    scrollRangeToVisible(end)
                }
                return
            }
        }
        if modifiers.isEmpty, !hasMarkedText(), string.isEmpty, let ghost, event.keyCode == 48 || event.keyCode == 53 {
            if event.keyCode == 48 { insertText(ghost,replacementRange:NSRange(location:0,length:0)) }
            dismissGhost?()
            return
        }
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
    var ghost:String? = nil
    var dismissGhost:(() -> Void)? = nil

    var queueOwner: WorkbenchState? = nil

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
        editor.ghost = ghost
        editor.dismissGhost = dismissGhost
        editor.history.turns = turns
        editor.recalled = { [binding = $text] in binding.wrappedValue = $0 }
        editor.send = send
        editor.bindQueue(queueOwner)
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
    // Keep exact worker messages in the disclosure and telemetry. Only translate the headline.
    static func current(_ stage: String) -> String {
        // A worker may append a model, path, tool arguments or free-form text.
        // Only display known labels here. The disclosure retains the original event.
        let event = stage.trimmingCharacters(in: .whitespacesAndNewlines)
        let name = event.components(separatedBy: " · ").first ?? ""
        func starts(_ prefixes: String...) -> Bool { prefixes.contains { name.hasPrefix($0) } }

        switch event {
        case "Starting · prepareRecording", "Starting · recording": return "Preparing audio"
        case "Starting · artifact": return "Preparing your file"
        case "Starting · web", "Starting · searchReview": return "Researching"
        case "Starting · browser": return "Opening the browser"
        case "Starting · verify", "Checking in offline VM": return "Checking changes offline"
        case "Starting · bash": return "Preparing a command"
        case "Starting · worktree", "Creating worktree": return "Preparing a working copy"
        case "Starting · preview", "Preparing edit": return "Planning changes"
        case "Starting · mcp", "Preparing MCP request": return "Preparing a tool"
        case "Context automatically compacted": return "Thinking"
        case "Executing in online VM": return "Running a command · Internet on"
        case "Executing in offline VM": return "Running a command offline"
        default: break
        }
        if event.hasPrefix("Running "), event.contains("Apple VM") {
            return event.contains("online Apple VM") ? "Running commands · Internet on" : "Running commands offline"
        }
        switch name {
        case "Tests skipped", "Stopped", "Stopping", "Waiting for approval", "Waiting for your answer",
             "Waiting for a folder", "Waiting for memory", "Verification failed", "Lookup failed",
             "Needs input", "Paused", "Skipped", "Preview only": return name
        case "Sharing compute": return "Waiting for a handoff"
        case "Compute handoff": return "Continuing"
        case "Waiting for another local task to release the model", "Rechecking memory for this reply",
             "Starting", "Working", "Loading model", "Understanding follow-up",
             "Context routing", "Applied conversation guidance": return "Thinking"
        case "Reading conversation", "Reading main conversation", "Context",
             "Included related local memories", "Restored conversation values": return "Reviewing context"
        case "Reading prompt": return "Reading your request"
        case "Decoding": return "Writing a reply"
        case "Refining the reply", "Reviewing repeated reply", "Retrying repeated answer",
             "Retrying after repetition": return "Revising the reply"
        case "Response ready": return "Finishing up"
        case "No verified result" where event.contains("waiting for clarification"): return "Waiting for your answer"
        case "Transcribing": return "Transcribing audio"
        case "Listening again": return "Checking the audio"
        case "Saving a private copy…": return "Saving a copy"
        case "Reading local table": return "Reading the table"
        case "Guidance": return "Reading instructions"
        case "Impulse", "Checking source context": return "Reviewing code"
        case "Snapshot": return "Reviewing files"
        case "Checking the local HTTP response": return "Checking the preview"
        case "Validating patch", "Checking focused edit": return "Checking changes"
        case "Choosing a live tool", "Choosing a workspace tool", "Finding relevant tools": return "Choosing a tool"
        case "MCP", "Cached": return "Working with tools"
        case "Searching approved web query", "Searching Bing", "Searching the web": return "Searching the web"
        case "Searching offline Wikipedia": return "Searching offline"
        case "Searched the web", "Received results from Bing": return "Reviewing results"
        case "Comparing results and tradeoffs": return "Comparing results"
        case "Preparing local image", "Encoding prompt": return "Preparing the image"
        case "Drawing", "Rendering": return "Creating the image"
        case "Checking image": return "Checking the image"
        case "Summarizing the finished image": return "Describing the image"
        case "Design LoRA", "Selected a layout reference": return "Planning the layout"
        case "Game LoRA", "Game art LoRA", "Game": return "Working on the game"
        case "Writing HTML": return "Writing the page"
        default: break
        }
        if starts("Verification failed", "Lookup failed") { return "Check failed" }
        if starts("Waiting for guest HTTP") { return "Waiting for the preview" }
        if starts("Waiting for ") { return "Waiting" }
        if starts("Loading RE5") { return "Preparing the image" }
        if starts("Rendering ") { return "Rendering" }
        if starts("Reading PDF", "Answering from PDF", "Answering from selected PDF") { return "Reading the PDF" }
        if starts("Inspecting project", "Inspecting workspace", "Searching workspace", "Ranking project") { return "Looking through files" }
        if starts("Reading file", "Read file") { return "Reading files" }
        if starts("Looking at video frame") { return "Reviewing the video" }
        if starts("Following the existing session") { return "Monitoring progress" }
        if starts("Discovering ", "Check whether ") { return "Checking tools" }
        if starts("Checking Git", "Git status", "Reading Git", "Checked Git") { return "Checking Git" }
        if starts("Researching", "Searching", "Looking up") { return "Researching" }
        if starts("Reading page", "Reading the page", "Inspecting page") { return "Reading the page" }
        if starts("Reading ", "Read ", "Reviewing ", "Received results") { return "Reviewing results" }
        if starts("Checking the reply", "Checking for a repeated", "Checking whether the explanation") { return "Checking the reply" }
        if starts("Checking", "Rechecking", "Verifying", "Validating") { return "Checking" }
        if starts("Plan", "Replanning", "Mapping ", "Designing ") { return "Planning" }
        if starts("Preparing related edit", "Reproducing ") { return "Reviewing code" }
        if starts("Drafting ") { return "Drafting" }
        if starts("Writing email") { return "Drafting an email" }
        if starts("Writing ", "Developing ", "Continuing ", "Finishing ") { return "Writing" }
        if starts("Repairing ", "Retrying with ", "Revising ") { return "Revising" }
        if starts("Running test") { return "Running tests" }
        if starts("Loading ", "Activated ", "Memory is limited") { return "Thinking" }
        return "Working"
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
        if result.route == "Verification" { return ("exclamationmark.circle","Needs verification") }
        if result.chart?.isEmpty == false { return ("chart.bar","Chart and source values") }
        if result.image_seed != nil { return ("paintbrush",result.verified == false ? "Image contents unconfirmed" : "Created your picture") }
        var actions: [String] = []
        if has("Reading PDF section ") || has("Answering from PDF") || has("Answering from selected PDF") { actions.append("reviewed the PDF") }
        if has("Read offline Wikipedia · ") { actions.append("checked offline Wikipedia") }
        if has("Reading local table") { actions.append("read the table") }
        if has("Guidance · ") { actions.append("read instructions") }
        if has("Checked Git") || has("Git status · ") { actions.append("checked Git") }
        if has("Searched workspace") { actions.append("searched workspace") }
        if has("Listed files") { actions.append("listed files") }
        if has("Read file") || !(result.sources ?? []).isEmpty { actions.append("read files") }
        if has("Received results from System clock") { actions.append("checked the clock") }
        if has("Received results from Bing") || has("Searched the web") { actions.append("searched the web") }
        if let provider = events.first(where: { $0.hasPrefix("Received results from ") }),
           !provider.hasSuffix("System clock"), !provider.hasSuffix("Bing") {
            actions.append("checked a source")
        }
        if has("MCP · call") { actions.append("called a tool") }
        else if has("MCP · ") { actions.append("checked connected tools") }
        if result.route?.hasPrefix("Bash · ") == true { actions.append("ran a command") }
        if has("Cached ") { actions.append("prepared tools") }
        if has("Command exited") || events.contains(where:{ $0.range(of:#"^[A-Za-z+ ]+ · exit [0-9]+$"#,options:.regularExpression) != nil }) { actions.append("ran commands") }
        if has("Verified console output") { actions.append("verified output") }
        if let count = result.created?.count, count > 0 { actions.append("created \(count) " + (count == 1 ? "file" : "files")) }
        if result.patch != nil { actions.append("prepared a diff") }
        if result.preview_url != nil { actions.append("opened a preview") }
        if actions.isEmpty && has("Subagent · ") { actions.append("consulted specialists") }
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
        // Keep the most useful outcome visible, with the full history inside.
        let text = failed ? "Check failed" : actions.last ?? "Activity"
        return (failed ? "exclamationmark.circle" : "wrench",text.prefix(1).uppercased() + text.dropFirst())
    }
}

struct InferenceSample: Codable {
    var liveRate: String? {
        guard stage == "Decoding", let tps, tps.isFinite, tps > 0 else { return nil }
        return String(format:"%.1f tok/s",tps)
    }

    var stage: String
    var model: String?
    var tokens: Int?
    var tps: Double?
    var live: Double?
    var peak: Double?
    var partial: String?
    var reused: Int?
    var prompt_tokens: Int?
    var usage_input: Int?
    var usage_output: Int?
}

struct RequestTokens: Equatable {
    let input: Int
    let output: Int
    var total: Int { input + output }

    init(sample: InferenceSample?, response: EditResult? = nil) {
        // A final receipt replaces the live snapshot. Never add both.
        if let i = response?.usage_input, let o = response?.usage_output {
            input = i
            output = o
        } else {
            input = sample?.usage_input ?? 0
            output = sample?.usage_output ?? 0
        }
    }
}

// Public action summaries only. Never present raw diagnostic payloads as assistant prose.
enum TurnPlan {
    static func steps(_ events: [String]) -> [String] {
        var steps = [String]()
        for event in events where event.hasPrefix("Plan · ") {
            let body = event.dropFirst("Plan · ".count)
            guard body.count < 230, !body.contains(where: { "{}[]\n\r=\u{0060}".contains($0) }),
                  !body.contains("://"), !body.contains("/"), !body.contains("@") else { continue }
            for part in body.components(separatedBy:" → ") {
                let label = part.trimmingCharacters(in:.whitespacesAndNewlines)
                guard !label.isEmpty, !steps.contains(label) else { continue }
                steps.append(label)
            }
        }
        return steps
    }

    static func introduction(_ steps: [String]) -> String? {
        guard let first = steps.first else { return nil }
        func phrase(_ text: String) -> String {
            let verb = text.prefix { !$0.isWhitespace }
            return verb.lowercased() + text.dropFirst(verb.count).trimmingCharacters(in:CharacterSet(charactersIn:"."))
        }
        let intro = "I’ll " + phrase(first)
        if steps.count == 2 && intro.count + steps[1].count < 150 {
            return intro + ", then " + phrase(steps[1]) + "."
        }
        return intro + "."
    }
}

// A continuation is a local generation checkpoint, never a tool grant or write receipt.
struct ArtifactContinuation: Codable {
    let goal, folder, format: String
    var draft: [String:String]?

    static func requested(_ message:String) -> Bool {
        message.trimmingCharacters(in:.whitespacesAndNewlines).range(
            of:#"(?i)^(?:please\s+)?(?:continue(?:\s+(?:it|that|the (?:game|page|draft)|where (?:we|you) left off))?|resume(?: (?:it|that|the (?:game|page|draft)))?|keep going|pick up where (?:we|you) left off|finish (?:it|that|the (?:game|page|draft)))(?: please)?[.! ]*$"#,
            options:.regularExpression) != nil
    }

    static func read(_ directory:URL) -> [String:String]? {
        func data(_ name:String,limit:Int) -> Data? {
            let file=directory.appendingPathComponent(name)
            guard let info=try? file.resourceValues(forKeys:[.isRegularFileKey,.isSymbolicLinkKey,.fileSizeKey]),
                  info.isRegularFile == true, info.isSymbolicLink == false, (info.fileSize ?? Int.max)<=limit,
                  let bytes=try? Data(contentsOf:file), bytes.count<=limit else { return nil }
            return bytes
        }
        guard (try? directory.resourceValues(forKeys:[.isSymbolicLinkKey]).isSymbolicLink)==false,
              let index=data("current.json",limit:16384),
              let snapshot=try? JSONDecoder().decode(ProjectBrowser.DraftIndex.self,from:index),
              ["game.js","design.json","index.html"].contains(snapshot.name),
              ProjectBrowser.DraftIndex.safe(snapshot.name,snapshot.key),
              let bytes=data(snapshot.key,limit:65536), let text=String(data:bytes,encoding:.utf8),
              !text.isEmpty else { return nil }
        return ["name":snapshot.name,"text":text]
    }
}

struct EditTurn: Codable, Identifiable {
    var continuation: ArtifactContinuation?
    func resumable(in folder:String) -> ArtifactContinuation? {
        guard let continuation, continuation.folder==folder, scheduledAt==nil,
              result?.route=="Stopped" || result?.route=="Interrupted",
              result?.artifactID==nil, result?.outputs==nil, result?.interruptedJob==nil,
              result?.pending_tool==nil else { return nil }
        return continuation
    }
    var planID: UUID?
    var planSteps: [String]?
    struct SteeringNote: Identifiable, Codable {
        let id: UUID
        let instruction: String
        let events: [String]
    }
    var originalPrompt: String?
    var steeringNotes: [SteeringNote]?
    var inFlight: Bool?
    var artifactDraftID: UUID?

    var interruptedDrafts: URL? {
        guard result?.route == "Interrupted", let artifactDraftID else { return nil }
        let fm = FileManager.default
        let dir = fm.temporaryDirectory.appendingPathComponent("impulse-studio-\(artifactDraftID.uuidString).drafts")
        guard let info = try? dir.resourceValues(forKeys: [.isDirectoryKey, .isSymbolicLinkKey]),
              info.isDirectory == true, info.isSymbolicLink == false,
              fm.fileExists(atPath: dir.appendingPathComponent("current.json").path) else { return nil }
        return dir
    }
    var id = UUID()
    var prompt: String
    var path: String
    var result: EditResult?
    var outcome: String?
    var scheduledAt: Date?
    var picture: ChatPicture?
    var pdfID: UUID?
    var pdfHits: [Int]?
    var recording:Recording?
    var recordingID:UUID?
    var cueTimes:[Double]?
}

enum FileEvent: String, Codable, CaseIterable {
    case created = "New", modified = "Changed", viewed = "Opened", exported = "Exported", saved = "Saved", missing = "Missing"
    var color: Color {
        switch self {
        case .created: return TackPalette.success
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
    var pendingPlan: [WorkbenchState.FollowUp]?
    var projectTasks:[ProjectTask]?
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
    var artifacts:[StudioArtifact]?
    var pages: [WikiPage]?
    var hasMessages: Bool { projectTasks?.isEmpty == false || artifacts?.isEmpty == false || terminalWorkspace == true || schedules?.isEmpty == false || pages?.isEmpty == false || !turns.isEmpty || threads.contains { !$0.turns.isEmpty } }

    var family: UUID { group ?? id }

    var title: String {
        if let customTitle { return customTitle }
        return (turns.first ?? sideTurns?.first).map { String($0.prompt.split(separator: "\n").first?.prefix(60) ?? "New session") } ?? (terminalWorkspace == true ? "Session files" : "New session")
    }
}

final class WorkbenchState: ObservableObject {
    @Published fileprivate var briefs:[UUID:IdleBrief] = [:]
    @Published var collapsed: Set<String> = []
    @Published var relative = ""
    @Published var instruction = ""
    @Published var needle = ""
    @Published var replacement = ""
    @Published var mode = "Automatic"
    @Published var vmStatus: String?
    var boardTarget:(String,String)?
    var boardWorkers=Set<String>()
    @Published var showingCodingTasks=false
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
    var searchGrants=[UUID:Set<String>]()
    var searchScope:String { (lookupID ?? "web")+" · "+lookupProvider }
    var searchOwner:UUID?
    @Published var confirmWeb = false
    @Published var bashCommand: String?
    @Published var confirmBash = false
    @Published var tabs: [PaneTab] = [.launcher]
    @Published var artifactID:UUID?
    @Published var artifactPDF:UUID?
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
    struct FollowUp: Identifiable, Codable {
        var id = UUID()
        let session: UUID
        let text: String
        let planID: UUID
    }
    private var dispatched: [UUID:FollowUp] = [:]
    weak var mainComposer: ComposerTextView?
    private enum QueueChange {
        case added(UUID)
        case removed(FollowUp, before: UUID?, paused: Bool)
    }
    private var queueHistory: [UUID:[QueueChange]] = [:]

    private func rememberQueueChange(_ change: QueueChange, owner: UUID) {
        var history = queueHistory[owner] ?? []
        history.append(change)
        queueHistory[owner] = Array(history.suffix(32))
    }

    func removeFollowUp(_ item: FollowUp) {
        guard item.session == session, let index = queued.firstIndex(where: { $0.id == item.id }) else { return }
        let removed = queued.remove(at:index)
        let next = queued.dropFirst(index).first { $0.session == session }
        rememberQueueChange(.removed(removed, before:next?.id, paused:pausedQueues.contains(session)), owner:session)
        persist()
    }

    func undoFollowUp() -> Bool {
        while let change = queueHistory[session]?.popLast() {
            switch change {
            case .added(let id):
                // A dispatched message or an accepted steer is no longer editable.
                guard let i = queued.firstIndex(where: { $0.id == id && $0.session == session }) else { continue }
                let text = queued.remove(at:i).text
                instruction = instruction.isEmpty ? text : text + "\n" + instruction
                briefs[session]?.suggestion = nil
            case .removed(let item, let next, let paused):
                guard !queued.contains(where: { $0.id == item.id }),
                      steering?.id != item.id, dispatched[session]?.id != item.id else { continue }
                let index = queued.firstIndex { $0.id == next } ?? queued.endIndex
                queued.insert(item, at:index)
                // An idle queue drains immediately. Give the user a chance to review it.
                if paused || !busy { pausedQueues.insert(session) }
            }
            persist()
            return true
        }
        return false
    }

    func enqueue(_ text:String, owner:UUID, fromComposer:Bool = false) {
        guard let i = sessions.firstIndex(where: { $0.id == owner }) else { return }
        let current = sessions[i].turns.last
        let running = current != nil && current?.result == nil && current?.scheduledAt == nil && owner == workOwner && !sideBusy
        let group = queued.last(where: { $0.session == owner })?.planID
            ?? (running ? current?.planID ?? current?.id : nil) ?? UUID()
        if running, let j = sessions[i].turns.indices.last {
            sessions[i].turns[j].planID = group
        }
        let item = FollowUp(session:owner,text:text,planID:group)
        queued.append(item)
        if fromComposer { rememberQueueChange(.added(item.id), owner:owner) }
        persist()
    }

    func dequeue(_ index:Int) -> FollowUp {
        let item = queued.remove(at:index)
        dispatched[item.session] = item
        return item
    }
    // Only ordinary chat turns can detach. UI-bound operations keep their existing locks.
    @Published var runningChat: UUID?
    var workOwner: UUID { scheduledOwner ?? runningChat ?? session }
    var canBrowseChats: Bool { !busy || (runningChat != nil && !sideBusy && !stopping) }
    var rotation: [UUID] = []
    func nextMessage() -> Int? {
        let available = Set(sessions.filter { $0.archived != true }.map(\.id)).subtracting(pausedQueues)
        let pending = Set(queued.map(\.session)).intersection(available).filter { $0 != parallelOwner }
        rotation.removeAll { !pending.contains($0) }
        for item in queued where pending.contains(item.session) && !rotation.contains(item.session) {
            rotation.append(item.session)
        }
        guard let next = pending.contains(session) ? session : rotation.first else { return nil }
        rotation.removeAll { $0 == next }
        rotation.append(next)
        return queued.firstIndex { $0.session == next }
    }
    @Published var queued: [FollowUp] = []
    @Published var parallelOwner: UUID?
    @Published var parallelTurn: UUID?
    @Published var parallelStage = "Preparing reply"
    var parallelStart = Date()
    var phaseStart = Date()
    var phaseTotals: [String:Double] = [:]
    func finishPhase() {
        let now=Date()
        defer {phaseStart=now}
        guard let stage=events.last else {return}
        let label:String
        if stage.hasPrefix("Waiting for memory") { label="Memory" }
        else if stage.hasPrefix("Sharing compute") || stage.hasPrefix("Waiting for another local task") {label="Handoff"}
        else if stage.hasPrefix("Decoding") || stage.hasPrefix("Writing a reply") {label="Writing"}
        else if stage.hasPrefix("Loading model") || stage.hasPrefix("Reading prompt") {label="Loading"}
        else {label="Other work"}
        phaseTotals[label,default:0] += max(0,now.timeIntervalSince(phaseStart))
    }
    var timingSummary:String {
        phaseTotals.sorted{$0.value>$1.value}.filter{$0.value>=0.1}
            .map{$0.key+" "+String(format:"%.1fs",$0.value)}.joined(separator:" · ")
    }
    @Published var steering: FollowUp?
    func prioritize(_ item: FollowUp) {
        guard let index = queued.firstIndex(where: { $0.id == item.id }),
              let first = queued.firstIndex(where: { $0.session == item.session }), index > first else { return }
        queued.insert(queued.remove(at:index),at:first)
        persist()
    }

    func applySteering(to id: UUID, owner: UUID, response: EditResult) -> String? {
        guard let item = steering, item.session == owner else { return nil }
        steering = nil
        // A natural finish can race the interrupt. Keep the receipt and send the new message separately.
        guard response.route == "Redirected", response.error == nil, response.pending_tool == nil,
              response.outputs == nil, response.verified != true,
              let i = sessions.firstIndex(where: { $0.id == owner }),
              let j = sessions[i].turns.indices.last, sessions[i].turns[j].id == id,
              sessions[i].turns[j].result == nil else {
            queued.insert(item,at:0)
            if response.error != nil || response.pending_tool != nil || response.route == "Stopped"
                || response.need_project == true || response.web_query != nil || response.response_state == "waiting" {
                pausedQueues.insert(owner)
            }
            return nil
        }
        var turn = sessions[i].turns[j]
        turn.originalPrompt = turn.originalPrompt ?? turn.prompt
        turn.steeringNotes = (turn.steeringNotes ?? []) + [.init(id:item.id,instruction:item.text,events:response.activity ?? [])]
        turn.prompt += "\n\nFollow-up from the user: " + item.text
        sessions[i].turns[j] = turn
        persist()
        return turn.prompt
    }
    @Published var generating = false
    @Published var cancellableTurn: UUID?
    @Published var stopping = false
    @Published var liveAgents: [AgentFinding] = []
    @Published var pausedQueues: Set<UUID> = []
    var interrupt: URL { telemetry.appendingPathExtension("steer") }
    @Published var writingFile = false
    var draftDirectory: URL { telemetry.deletingPathExtension().appendingPathExtension("drafts") }
    @Published var liveDraft = false
    var memoryQueue: [(UUID,String)] = []
    var digestAfter = Date.distantFuture
    var memoryGeneration = 0
    func invalidateDigest() {
        memoryGeneration += 1
        memoryQueue.removeAll()
    }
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
    var checkingReview = false
    var reviewRepainted = false
    var directRepainted = false
    var reviewDrafts: [UUID:(artifact:UUID,review:DesignReview,heading:String)] = [:]

    private func forget(_ id: UUID) {
        queued.removeAll { $0.session == id }
        queueHistory[id] = nil
        pausedQueues.remove(id)
        backStack.removeAll { $0 == id }
        forwardStack.removeAll { $0 == id }
        drafts[id] = nil
        reviewDrafts[id] = nil
        dispatched[id] = nil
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
    @Published var narrowSidebar = false
    @Published var question: StudioQuestion?
    var packageCheckStarted = false

    var visibleInputBadges: Set<UUID> = []
    func needsInput(_ item: EditSession) -> Bool {
        if item.id == workOwner, question != nil { return true }
        if item.id == session, confirmWeb || confirmBash { return true }
        // Only the latest turn in each pane can still accept a reply. Transient
        // confirmations live above, since a saved request may already be dismissed.
        func pending(_ result: EditResult?) -> Bool {
            guard let result, result.route != "Interrupted", result.error == nil, result.verified != false else { return false }
            if result.need_project == true || result.pending_tool != nil { return true }
            return result.response_state == "waiting" && result.web_query == nil
                && result.browser_goal == nil && result.timer_reviewed != true
        }
        return pending(item.turns.last?.result) || pending(item.sideTurns?.last?.result)
            || item.otherThreads?.contains { pending($0.turns.last?.result) } == true
    }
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
            finishPhase()
            events.append(label)
            if CommandLine.arguments.contains("--verify-turns"),
               label.hasPrefix("Waiting for memory") || label.hasPrefix("Memory available") {
                print("memory", label)
                fflush(stdout)
            }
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
    @Published var gallery:ChatGallery?
    @Published var settingsOpen = false
    @Published var composingMail = false
    let botEditor = BotEditor()
    @Published var bots:[LocalBot] = []
    @Published var botError:String?
    var runningBot: UUID?
    var botsLocked = false
    var botSnapshot:Data?
    var botLease:BotLease?
    @Published var backgroundRun = false
    enum Panel { case scheduled,work }
    @Published var panel:Panel?
    var pendingWorkFile:(owner:UUID,id:UUID)?
    var pendingCodingFile:(owner:UUID,id:UUID)?
    @Published var openingDraft = ""
    @Published var waitingForSchedule = false
    var backgroundHistory = false
    var windowDetached = false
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
    var streamsReply = false
    private(set) var revisingText = false
    @Published var sample: InferenceSample? {
        didSet {
            if sample == nil || sample?.stage == "Starting" { revisingText = false }
        }
    }

    // A second decode may start from scratch. Keep the last readable version
    // on screen until its replacement is accepted, without replaying the prefix.
    func receiveSample(_ incoming: InferenceSample) {
        var next = incoming
        if streamsReply {
            let old = sample?.partial ?? ""
            let proposed = next.partial ?? ""
            if !old.isEmpty {
                if proposed.hasPrefix(old) && proposed != old {
                    revisingText = false
                } else {
                    if (!proposed.isEmpty && proposed != old) || incoming.stage.hasPrefix("Retrying") ||
                        incoming.stage.hasPrefix("Rechecking") { revisingText = true }
                    next.partial = old
                }
            }
        } else {
            next.partial = nil
        }
        sample = next
    }
    @Published var metering = false
    @Published var lastInference: InferenceSample?
    @Published var showMonitor = false
    @Published var pinMonitor = false

    let telemetry = FileManager.default.temporaryDirectory
        .appendingPathComponent("impulse-studio-\(UUID().uuidString).json")

    let history: URL

    let sessionFolders:URL
    init(history: URL? = nil) {
        sessionFolders = history.map { $0.deletingLastPathComponent().resolvingSymlinksInPath().appendingPathComponent("Sandboxes") }
            ?? URL(fileURLWithPath:EditSession.sandbox(for:UUID())).deletingLastPathComponent()
        self.history = history ?? FileManager.default.urls(for: .applicationSupportDirectory, in: .userDomainMask)[0]
            .appendingPathComponent("ImpulseAI Coding Studio/sessions.json")
    }

    deinit {
        try? FileManager.default.removeItem(at: telemetry)
    }

    var active: EditSession? { sessions.first { $0.id == session } }

    func restore(root: String) {
        loadBots()
        if let data = try? Data(contentsOf: history),
           let saved = try? JSONDecoder().decode([EditSession].self, from: data) {
            queued.removeAll()
            queueHistory.removeAll()
            sessions = saved.map { session in
                var item = session
                item.restoreFileEvents()
                if let pending = item.pendingPlan {
                    // Never automatically replay a write or carry an approval across launch.
                    pausedQueues.insert(item.id)
                    queued += pending.filter { $0.session == item.id }
                    item.pendingPlan = nil
                }
                let interrupted=EditResult(response_state:"blocked",answer:"The session ended before verification. Check for saved changes before retrying.",route:"Interrupted")
                if let j=item.turns.indices.last, item.turns[j].result==nil, item.turns[j].scheduledAt==nil, item.turns[j].inFlight==true {
                    item.turns[j].result=interrupted
                    if var checkpoint=item.turns[j].continuation, let dir=item.turns[j].interruptedDrafts {
                        checkpoint.draft=ArtifactContinuation.read(dir) ?? checkpoint.draft
                        item.turns[j].continuation=checkpoint
                    }
                    item.turns[j].inFlight=nil
                }
                if let j=item.sideTurns?.indices.last, item.sideTurns?[j].result==nil, item.sideTurns?[j].inFlight==true {
                    item.sideTurns?[j].result=interrupted
                    item.sideTurns?[j].inFlight=nil
                }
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
        guard !windowDetached else { return false }
        if backgroundHistory {
            // Do not reserialize away pending plans or empty sessions from the GUI.
            do { try JSONEncoder().encode(sessions).write(to:history,options:.atomic); return true }
            catch { self.error = error.localizedDescription; return false }
        }
        let pending = Dictionary(grouping:(steering.map { [$0] } ?? []) + queued,by: \.session)
        let saved = sessions.compactMap { chat -> EditSession? in
            var copy = chat
            copy.pendingPlan = pending[chat.id]
            return copy.pendingPlan != nil || chat.hasMessages || chat.customTitle != nil || chat.pinned == true || chat.archived == true ? copy : nil
        }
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

    // Reopen only a pending new-chat draft, never an existing conversation.
    func openProjectDraft(_ path: String, carryText: Bool) {
        if let pending = sessions.first(where: { item in
            item.root == path && !item.hasMessages && item.archived != true &&
            drafts[item.id] != nil && !queued.contains(where: { $0.session == item.id })
        }) {
            select(pending)
            return
        }
        let message = carryText ? instruction : ""
        if carryText { instruction = "" }
        start(root: path)
        instruction = message
    }

    func start(root: String) {
        let empty = sessions.filter {
            ($0.root.isEmpty || $0.root==root) && !$0.hasMessages && !queued.map(\.session).contains($0.id) && $0.customTitle == nil && $0.pinned != true && $0.archived != true &&
            ($0.id == session ? instruction.isEmpty && sideDraft.isEmpty && relative.isEmpty : drafts[$0.id] == nil)
        }.map(\.id)
        for id in empty { forget(id) }
        sessions.removeAll { empty.contains($0.id) }
        let next = EditSession(root: root)
        sessions.insert(next, at: 0)
        select(next)
    }

    func select(_ item: EditSession, recording: Bool = true) {
        panel = nil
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

    func memoryLinks(sources:[UUID]? = nil) -> [EditSession] {
        guard let active, active.archived != true, !active.root.isEmpty else { return [] }
        let ids = Set(sources ?? active.turns.flatMap { $0.result?.memory_sources ?? [] })
        return sessions.filter { other in
            guard other.id != active.id, other.archived != true, other.root == active.root else { return false }
            return ids.contains(other.id) || (sources == nil && other.turns.contains {
                $0.result?.memory_sources?.contains(active.id) == true
            })
        }
    }

    var linked: [EditSession] {
        guard let active else { return [] }
        return sessions.filter { item in
            item.id != active.id && item.archived != true && item.root == active.root &&
                (active.references?.contains(item.id) == true || item.references?.contains(active.id) == true ||
                 ((item.group != nil || active.group != nil) && item.family == active.family))
        }
    }

    func contextForMentions(in prompt: String, owner: UUID? = nil) -> [String] {
        let session = owner ?? self.session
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

    func delete(_ item: EditSession, protected:[String] = []) {
        guard !busy, !sideBusy, let item = sessions.first(where:{ $0.id == item.id }) else { return }
        let protectedPaths = protected + [item.root,sharedFolder ?? ""]
        let removedClips = item.turns.compactMap(\.recording)
        let attachments = sessions.first { $0.id == item.id }?.turns.compactMap(\.picture) ?? []
        forget(item.id)
        sessions.removeAll { $0.id == item.id }
        for index in sessions.indices {
            sessions[index].references?.removeAll { $0 == item.id }
            for t in sessions[index].turns.indices where sessions[index].turns[t].result?.memory_sources?.contains(item.id) == true {
                sessions[index].turns[t].result?.memory_sources?.removeAll { $0 == item.id }
            }
        }
        if session == item.id { pickRemaining(root: item.root) }
        if persist() {
            do {
                if let folder = try unusedFolders(extra:protectedPaths,only:item.id).first {
                    try trashFolder(folder,extra:protectedPaths)
                }
            } catch {
                self.error = "Session deleted. Couldn’t move its folder to Trash. " + error.localizedDescription
            }
            let keptVersions = Set(sessions.flatMap { ($0.artifacts ?? []).flatMap { $0.versions.map(\.id) } })
            for version in (item.artifacts ?? []).flatMap({ $0.versions }) where !keptVersions.contains(version.id) {
                try? FileManager.default.removeItem(at:version.url(history))
            }
            for review in (item.artifacts ?? []).flatMap({ $0.reviews ?? [] }) {
                removeUnusedReview(review)
            }
            let keptClips = Set(sessions.flatMap { $0.turns.compactMap { $0.recording?.id } })
            for clip in removedClips where !keptClips.contains(clip.id) { clip.remove(history) }
            let kept = Set(sessions.flatMap { $0.turns.compactMap { $0.picture?.id } })
            for picture in attachments where !kept.contains(picture.id) {
                do { try picture.remove(from:history) }
                catch { self.error = "Couldn’t remove the local picture copy. " + error.localizedDescription }
            }
        }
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
        if sessions[i].id == session && tab != .files { inspector = true }
        persist()
    }

    var recoveryAttempts=Set<UUID>()
    func checkpointJob(_ record:[String:String], owner:UUID, turn:UUID, side:Bool) -> Bool {
        guard workOwner == owner, !stopping, let i=sessions.firstIndex(where:{$0.id==owner}),
              let server=record["server"], !server.isEmpty else { return false }
        let pending = record["workflow"] == "submitting"
        let batch = record["workflow"] == "batch"
        let done = record["done"] ?? "0"
        let total = record["total"] ?? "?"
        let batchMessage = "Saved progress ("+done+" of "+total+"). I’ll check the last result before continuing."
        let message = pending ? "Submission interrupted. Check the service before trying again. I won’t resubmit automatically." : "Monitoring interrupted. I saved the run for a status check."
        let saved=EditResult(response_state:"waiting",mcp_context:server,interruptedJob:!pending,
                             mcp_receipt:pending ? nil : record,answer:batch ? batchMessage : message,route:"MCP")
        if side {
            guard let j=sessions[i].sideTurns?.indices.last, sessions[i].sideTurns?[j].id==turn else { return false }
            sessions[i].sideTurns?[j].result=saved
        } else {
            guard let j=sessions[i].turns.indices.last, sessions[i].turns[j].id==turn else { return false }
            sessions[i].turns[j].result=saved
        }
        return persist()
    }

    func add(_ turn: EditTurn, owner: UUID? = nil) {
        let session = owner ?? self.session
        guard let index = sessions.firstIndex(where: { $0.id == session }) else { return }
        var next = turn
        if let pending = dispatched.removeValue(forKey:session), pending.text == turn.prompt {
            next.planID = pending.planID
        }
        sessions[index].turns.append(next)
        if index > 0 { let recent = sessions.remove(at:index); sessions.insert(recent,at:0) }
    }

    func complete(_ turn: UUID, with response: EditResult, owner: UUID? = nil) {
        guard let index = sessions.firstIndex(where: { $0.id == (owner ?? session) }),
              let item = sessions[index].turns.firstIndex(where: { $0.id == turn }) else { return }
        var response = response
        if let image = response.generated_png, let seed = response.image_seed {
            response.generated_png = nil
            do {
                sessions[index].turns[item].picture = try ChatPicture.generated(image,seed:seed,history:history)
                sessions[index].turns[item].picture?.searchText = response.image_tags?.joined(separator:" ")
            } catch {
                response.error = "Couldn’t save the generated image. " + error.localizedDescription
            }
        }
        // Native-only results and final persistence failures also need a truthful outcome.
        if response.error != nil || response.verified == false { response.response_state = "failed" }
        else if response.need_project == true || response.pending_tool != nil { response.response_state = "waiting" }
        else if response.response_state == nil {
            response.response_state = response.verified == true ? "verified" : "unconfirmed"
        }
        let steps = TurnPlan.steps(response.activity ?? [])
        sessions[index].turns[item].planSteps = steps.isEmpty ? nil : steps
        if response.route != "Stopped" && response.route != "Interrupted" {
            sessions[index].turns[item].continuation=nil
        }
        sessions[index].turns[item].inFlight=nil
        sessions[index].turns[item].result = response
        if sessions[index].id == session { result = response }
        persist()
    }
}

@MainActor
struct Workbench: View {
    @Environment(\.accessibilityReduceMotion) private var reduceChatMotion
    @AppStorage("creativeLayersEnabled") private var creativeEnabled = true
    @AppStorage("memoryEnabled") private var memoryEnabled = true
    @AppStorage("idleSuggestions") private var idleSuggestions = true
    @AppStorage("profileName") private var profileName = ""
    @AppStorage("localFacts") private var localFacts = Data()
    @AppStorage("projectRecall") private var projectRecall = true
    @AppStorage("personalNotes") private var personalNotes = ""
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
        nonmutating set { if !CommandLine.arguments.contains("--verify-draft-stream") && !CommandLine.arguments.contains("--verify-design-review") { savedRoot = newValue } }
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
    @StateObject private var downloads=ModelDownloads()
    @StateObject private var media = LocalMedia()
    @StateObject private var clips = RecordingState()
    @StateObject private var browsers = SessionBrowsers()
    @StateObject private var research = Browser()
    private var hasResearch: Bool { research.researchOwner==state.session && research.livePage && research.shown }
    private var browser:Browser { browsers.page(state.session) }
    @StateObject private var state = WorkbenchState(history: CommandLine.arguments.contains("--verify-design-review") || CommandLine.arguments.contains("--verify-project-chat") || CommandLine.arguments.contains("--verify-draft-stream") || CommandLine.arguments.contains("--verify-node-lifecycle") || CommandLine.arguments.contains("--verify-background-search") || (CommandLine.arguments.contains("--verify-sidebar-input") || CommandLine.arguments.contains("--verify-idle-prompt"))
        ? FileManager.default.temporaryDirectory.appendingPathComponent(UUID().uuidString).appendingPathComponent("history.json") : nil)

    private var tint: Color { TackPalette.action }
    private var canvas: Color { TackPalette.chatCanvas(scheme) }
    private var rail: Color { TackPalette.sidebar(scheme) }
    private var surface: Color { Color(nsColor: .controlBackgroundColor) }
    private var project: String { URL(fileURLWithPath: root).lastPathComponent }
    private var hasTable: Bool {
        state.mode != "Literal" && ["csv","tsv","xlsx"].contains((state.relative as NSString).pathExtension.lowercased())
    }
    private var hasFile: Bool { !state.relative.trimmingCharacters(in: .whitespaces).isEmpty }
    private var isToolCommand: Bool { state.instruction.hasPrefix("/") && state.mode != "Literal" }
    private var ready: Bool {
        clips.status.isEmpty && (clips.pending == nil || !state.busy) && !media.conversation && media.status.isEmpty && (media.evidence == nil || !state.busy) &&
        (!(state.busy || state.parallelOwner==state.session) || (!hasFile && state.mode != "Literal" && !state.instruction.trimmingCharacters(in:.whitespacesAndNewlines).hasPrefix("/"))) && (!hasFile || !root.isEmpty) &&
        !runtime.isEmpty && (state.mode == "Literal" ? hasFile && !state.needle.isEmpty :
            clips.pending != nil || media.evidence != nil || !state.instruction.trimmingCharacters(in: .whitespacesAndNewlines).isEmpty)
    }

    @AppStorage("chatSidebarWidth") private var railWidth = 221.0
    private var chatSurface: some View {
        GeometryReader { proxy in
            let layout = ChatLayout(width:proxy.size.width,preferred:railWidth,
                                    sidebar:state.sidebar,drawer:state.narrowSidebar)
            let radius: CGFloat = layout.docked ? 15 : 0
            ZStack(alignment:.leading) {
                chatColumn(layout)
                    .frame(width:layout.chat,height:proxy.size.height)
                    .opacity(state.panel != nil ? 0 : 1)
                    .disabled(state.panel != nil)
                    .accessibilityHidden(state.panel != nil)
                    .overlay {
                        if state.panel != nil {
                            VStack(spacing:0) {
                                if !layout.docked && !layout.overlay {
                                    navigationControls(compact:layout.compact)
                                        .frame(width:94,height:headerHeight).padding(.leading,70)
                                        .frame(maxWidth:.infinity,alignment:.leading)
                                }
                                if state.panel == .work {
                                    ProjectWork(state:state,openTask:openBoardTask) { chat,file in
                                        guard state.canBrowseChats else { return }
                                        let same=chat.id==state.session
                                        if !same,let file { state.pendingWorkFile=(chat.id,file) }
                                        state.select(chat)
                                        if same,let file { showArtifact(file) }
                                    }
                                } else {
                                    ScheduledTasksView(state:state) { bot in
                                        state.botEditor.requested = bot.id
                                        openBots()
                                    }
                                }
                            }
                        }
                    }
                    .background(canvas)
                    .clipShape(UnevenRoundedRectangle(topLeadingRadius:radius,bottomLeadingRadius:radius,style:.continuous))
                    .padding(.leading,layout.docked ? layout.rail : 0)
                    .accessibilityHidden(layout.overlay)
                if layout.overlay {
                    Color.black.opacity(0.16).contentShape(Rectangle())
                        .onTapGesture { state.narrowSidebar = false }
                }
                if layout.docked || layout.overlay {
                    sidebar(compact:layout.compact)
                        .frame(width:layout.rail,height:proxy.size.height)
                        .background(rail)
                        .overlay(alignment:.trailing) {
                            if layout.docked {
                                Color.clear.frame(width:6).contentShape(Rectangle())
                                    .onHover { inside in
                                        if inside { NSCursor.resizeLeftRight.push() } else { NSCursor.pop() }
                                    }
                                    .gesture(DragGesture(coordinateSpace:.named("chatSurface"))
                                        .onChanged { event in railWidth = layout.resizedRail(event.location.x) })
                                    .accessibilityLabel("Sidebar width")
                                    .accessibilityAdjustableAction { direction in
                                        railWidth = layout.resizedRail(layout.rail + (direction == .increment ? 10 : -10))
                                    }
                            }
                        }
                }
            }
            .coordinateSpace(name:"chatSurface")
            .onChange(of:layout.compact) { _,_ in state.narrowSidebar = false }
            .onChange(of:state.session) { _,_ in state.narrowSidebar = false }
        }
        .frame(minWidth:ChatLayout.minimumChat,idealWidth:700,maxWidth:.infinity)
        .background(rail)
        .ignoresSafeArea(.container,edges:.top)
    }

    private func chatColumn(_ layout: ChatLayout) -> some View {
        let landing = isNewChat
        return VStack(spacing: 0) {
            toolbar(layout).frame(height:headerHeight)
            if landing {
                Spacer(minLength: 0)
                Text("What should we work on?")
                    .font(.system(size: layout.chat < 540 ? 25 : 30, weight: .medium))
                    .tracking(-0.6).multilineTextAlignment(.center)
                    .accessibilityAddTraits(.isHeader)
                    .padding(.horizontal, 20).padding(.bottom, 23)
            } else {
                Divider()
                transcript
            }
            VStack(spacing: 8) {
                revisionStatus(side: false)
                if let prompt = state.question, !state.sideBusy, state.runningChat == nil || state.workOwner == state.session {
                    questionCard(prompt)
                }
                VStack(spacing:0) {
                    if !pendingMessages.isEmpty {
                        queuePanel.padding(.horizontal,12).padding(.bottom,-15)
                    }
                    composer
                }
            }.frame(maxWidth: landing ? 710 : 810).padding(.horizontal,26)
                .frame(maxWidth:.infinity)
            if landing {
                Spacer(minLength: 0)
                Color.clear.frame(height: headerHeight + 36).accessibilityHidden(true)
            }
        }
        // Animate sending the first message only. Resizing the split in
        // either direction must not move the editor through the transcript.
        .animation(reduceChatMotion || browser.shown || state.inspector ? nil : .easeInOut(duration: 0.24),
                   value: state.active?.turns.isEmpty == false)
    }

    private var workspaceLayout: some View {
        HSplitView {
            if !browser.expanded { chatSurface }
            if research.needsInput && research.researchOwner==state.session {
                VStack(spacing:8) {
                    HStack {
                        Text("Website needs your attention").font(.headline)
                        Spacer()
                        Button("Done") { research.needsInput=false }
                        Button("Close") { research.close(); research.researchOwner=nil }
                    }.padding(.horizontal)
                    WebPane(browser:research,busy:state.busy) { state.instruction="Summarize this page" }
                }.frame(minWidth:ChatLayout.minimumPane,idealWidth:530)
            } else if browser.shown {
                GeometryReader { proxy in
                    pane.frame(width:proxy.size.width,height:proxy.size.height).clipped()
                }
                .frame(minWidth:ChatLayout.minimumPane,idealWidth:530,maxWidth:.infinity)
                .ignoresSafeArea(.container,edges:.top)
            }
        }
        .frame(maxWidth:.infinity, maxHeight:.infinity)
        .onChange(of:memoryEnabled) { _,_ in state.invalidateDigest() }
        .background(Button("Attach"){ attachItem() }.keyboardShortcut("u",modifiers:.command).disabled(state.busy).hidden())
        .tint(tint)
    }

    @ViewBuilder private var openingLayout: some View {
            if state.waitingForSchedule {
                VStack(spacing:12) {
                    Spacer()
                    TextField("Ask Tackhammer…",text:$state.openingDraft,axis:.vertical)
                        .lineLimit(2...6).textFieldStyle(.plain).padding(16)
                        .background(.quaternary,in:RoundedRectangle(cornerRadius:18))
                    Text("Opening chats…").font(.caption).foregroundStyle(.secondary)
                    Spacer()
                }.frame(maxWidth:720).padding(24).frame(maxWidth:.infinity,maxHeight:.infinity)
            } else {
                workspaceLayout
            }
    }

    private var workspaceSheets: some View {
        openingLayout
        .onChange(of:media.error) { _,value in
            if let value { state.error = value; media.error = nil }
        }
        .onReceive(NotificationCenter.default.publisher(for:NSApplication.didResignActiveNotification)) { _ in
            if media.conversation || media.recording { media.reset() }
        }
        .onDisappear { media.reset(); clips.clear(state.history) }
        .onChange(of:clips.error) { _,error in if let error { state.error = error } }
        .sheet(isPresented:$state.showingCodingTasks,onDismiss:{state.boardTarget=nil}) {
            CodingTasks(repository:state.boardTarget?.0 ?? root,initialID:state.boardTarget?.1,smoke:CommandLine.arguments.contains("--verify-project-chat") && CommandLine.arguments.contains("--studio-smoke"))
                .overlay(alignment:.bottomLeading) {
                    if CommandLine.arguments.contains("--verify-project-chat") && CommandLine.arguments.contains("--studio-smoke") {
                        VStack(alignment:.leading) {
                            ForEach(["Refining the reply · Qwen3.5 2B", "Searching Bing", "Checking the reply against your request"], id:\.self) { event in
                                activityTrail([event]).onAppear { print("Status",ActivitySummary.current(event)) }
                            }
                        }.padding().background(.regularMaterial).allowsHitTesting(false)
                    }
                }
        }
        .sheet(item:$clips.playback) { RecordingViewer(source:$0,history:state.history) }
        .sheet(isPresented:$clips.library) {
            MediaLibrary(items:state.active?.turns.compactMap(\.picture) ?? [], clips:recordings,history:state.history,open:openMemory)
        }
    }

    private var sessionWorkspace: some View {
        workspaceSheets
        .onChange(of:state.session) { _,_ in
            research.close(); research.researchOwner=nil
            clips.clear(state.history); clips.library = false; clips.playback = nil
            state.gallery = nil
            media.reset()
            media.sessionOwner = state.session
            if let active = state.active { root = active.root }
            shell.end()
            files.reset()
            state.liveDraft = false
            if browser.hasPage || browser.emailPreview != nil { state.openTab(.web) }
            if let pending=state.pendingWorkFile {
                state.pendingWorkFile=nil
                if pending.owner==state.session { showArtifact(pending.id) }
            }
            if let pending=state.pendingCodingFile {
                state.pendingCodingFile=nil
                if pending.owner==state.session { openCodingFile(pending.id) }
            }
            browsers.prune(Set(state.sessions.filter { $0.archived != true }.map(\.id)),active:state.session)
        }
        .onChange(of:state.sessions.filter { $0.archived != true }.map { $0.id }) { _,ids in
            browsers.prune(Set(ids),active:state.session)
        }
        .onChange(of:root) { old,new in
            if old.isEmpty && new == EditSession.sandbox(for:state.session) {
                files.revision = UUID()
            } else { endTerminal(); files.reset() }
        }
        .onChange(of:shell.completed) { _,_ in
            if state.tab == .files && shell.workspace == root { files.revision = UUID() }
        }
        .onChange(of:state.confirmWeb) { _, open in if !open { drainQueue() } }
        .onChange(of:state.confirmBash) { _, open in if !open { drainQueue() } }
    }

    private var permissionWorkspace: some View {
        sessionWorkspace
        .onChange(of:offline) { _, disabled in
            if disabled { downloads.pause() } else { downloads.start(offline:false) }
            if disabled { shell.end() } else { endTerminal() }
            if disabled {
                cancelLookup()
                state.confirmWeb = false
                browsers.closeOthers(state.session)
                research.close()
                closeWeb()
            }
        }
        .onChange(of:approvals) { _,new in
            endTerminal()
            if new == "Preview only" {
                state.closeTab(.terminal)
                browsers.closeOthers(state.session)
                research.close()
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
    }

    private var workspace: some View {
        permissionWorkspace
        .task {
            if !CommandLine.arguments.contains(where:{$0.hasPrefix("--verify-")}) { downloads.start(offline:offline) }
            await observeWorkspace()
        }
        .task(id:state.cancellableTurn) {
            guard let id = state.cancellableTurn, state.streamsReply else { return }
            var previous: Data?
            while !Task.isCancelled && state.cancellableTurn == id {
                if state.question == nil, !state.stopping,
                   let data = try? Data(contentsOf:state.telemetry), data != previous,
                   let sample = try? JSONDecoder().decode(InferenceSample.self,from:data) {
                    previous = data
                    state.receiveSample(sample)
                    state.recordStage(sample.stage)
                }
                do { try await Task.sleep(for:.milliseconds(48)) } catch { return }
            }
        }
        .task(id:offline) {
            guard !offline, !CommandLine.arguments.contains(where:{$0.hasPrefix("--verify-")}) else { return }
            await refreshSpecialists(bundledRuntime)
        }
        .task {
            if !CommandLine.arguments.contains(where:{$0.hasPrefix("--verify-")}) {
                while !Task.isCancelled {
                    if !state.windowDetached && !state.waitingForSchedule && !state.busy && approvals != "Preview only" {
                        await state.advanceBoard()
                    }
                    try? await Task.sleep(for:.seconds(4))
                }
            }
        }
    }

    private func refreshSpecialists(_ location: URL) async {
        while !Task.isCancelled {
            let refresh = Task<Void, Never>.detached(priority: .background) {
                _ = try? SpecialistRelease.read(location, "auto")
            }
            await refresh.value
            do { try await Task.sleep(for: .seconds(21600)) } catch { return }
        }
    }

    // Exercise the actual window and native composer without starting the agent.
    private func verifyWindowResize() async {
        func find<T:NSView>(_ type:T.Type, in view:NSView) -> T? {
            if let match = view as? T { return match }
            for child in view.subviews {
                if let match = find(type,in:child) { return match }
            }
            return nil
        }
        func settle() async { try? await Task.sleep(for:.milliseconds(180)) }
        await settle()
        guard let window = NSApp.windows.first(where: { window in
            guard let view = window.contentView else { return false }
            return find(ComposerTextView.self,in:view) != nil
        }), let host = window.contentView else { print("Missing workspace"); exit(1) }
        let original = window.frame
        let page = browser
        state.instruction = "Resize test draft"
        state.sessions = [EditSession(id:state.session,root:"",turns:[
            EditTurn(prompt:String(repeating:"Long message that should wrap. ",count:8),path:"")
        ])]
        var checks = 0
        for tab:PaneTab? in [nil,.launcher,.web,.files,.terminal,nil] {
            if let tab { state.openTab(tab) }
            page.shown = tab != nil
            await settle()
            for width:CGFloat in [1150,950,790,860,1150] {
                window.setContentSize(NSSize(width:width,height:620))
                await settle()
                host.layoutSubtreeIfNeeded()
                guard let split = find(NSSplitView.self,in:host),
                      split.arrangedSubviews.count == (tab == nil ? 1 : 2) else {
                    print("Missing split",checks); exit(1)
                }
                if tab != nil {
                    split.setPosition(width <= 860 ? 430 : width-331,ofDividerAt:0)
                    await settle()
                }
                let left = split.arrangedSubviews[0]
                guard let editor = find(ComposerTextView.self,in:left),let scroll = editor.enclosingScrollView else {
                    print("Missing editor",checks); exit(1)
                }
                let frame = scroll.convert(scroll.bounds,to:host)
                let bounds = left.convert(left.bounds,to:host)
                print("Resize",checks,width,host.bounds.width,bounds,frame)
                guard abs(host.bounds.width-width)<1, abs(split.bounds.width-width)<1,
                      abs(bounds.minX)<1, bounds.width >= ChatLayout.minimumChat-1,
                      frame.width>200, frame.minX>=bounds.minX+20, frame.maxX<=bounds.maxX-20,
                      frame.minY>=0, frame.maxY<=host.bounds.maxY,
                      editor.string == state.instruction, state.instruction == "Resize test draft",
                      tab == nil || (state.tab == tab && split.arrangedSubviews[1].frame.width >= ChatLayout.minimumPane-1)
                else { print("Resize failed",checks); exit(1) }
                checks += 1
            }
        }
        window.setFrame(original,display:true)
        print("Verified resize checks",checks)
        exit(0)
    }

    // Drive real session rows without loading saved conversations or running scheduled work.
    private var idleKey:UUID? {
        guard memoryEnabled, idleSuggestions, !state.busy, !state.sideBusy,
              state.instruction.isEmpty, !hasFile, !hasTable, media.evidence == nil, !media.recording,
              !media.conversation, clips.pending == nil, !state.confirmApply, state.question == nil,
              let item = state.active, item.archived != true, !state.needsInput(item),
              let turn = item.turns.last, turn.result != nil else { return nil }
        return turn.id
    }
    private var currentBrief:IdleBrief? {
        guard let key = idleKey, let brief = state.briefs[state.session], brief.turn == key else { return nil }
        return brief
    }
    @MainActor private func prepareBrief() async {
        guard let key = idleKey, currentBrief == nil else { return }
        let owner = state.session
        do { try await Task.sleep(for:.seconds(3)) } catch { return }
        guard idleKey == key, owner == state.session, let item = state.active, let result = item.turns.last?.result else { return }
        guard !ProcessInfo.processInfo.isLowPowerModeEnabled,
              ProcessInfo.processInfo.thermalState.rawValue < ProcessInfo.ThermalState.serious.rawValue,
              !runtime.isEmpty else { return }
        let turns = item.turns
        let failed = result.error != nil || result.verified == false || result.response_state == "failed"
        let snapshot = await Task.detached(priority:.utility) {
            turns.map { [String($0.prompt.prefix(320)),String(($0.result?.answer ?? "").prefix(300))] }
        }.value
        guard !Task.isCancelled, owner == state.session, key == idleKey else { return }
        let suggestion = await IdleBrief.generate(.init(turns:snapshot,failed:failed),runtime:URL(fileURLWithPath:runtime))
        let brief = IdleBrief(turn:key,suggestion:suggestion)
        guard !Task.isCancelled, owner == state.session, key == idleKey else { return }
        if state.briefs.count >= 32, let oldest = state.briefs.keys.first { state.briefs[oldest] = nil }
        state.briefs[owner] = brief
    }

    @MainActor private func verifyIdle() async {
        func editor(_ v:NSView) -> ComposerTextView? {
            if let match = v as? ComposerTextView { return match }
            for child in v.subviews { if let found = editor(child) { return found } }
            return nil
        }
        func check(_ ok:Bool,_ stage:String) {
            print(ok ? "PASS" : "FAIL",stage)
            if !ok { exit(1) }
        }
        func session(_ name:String,_ id:UUID) -> EditSession {
            let rows=[("Build a server called "+name,"Created the files"),("Use Node.js","Implemented"),("Add a health endpoint","Added"),("Use port 8021","Updated"),("Can you check it?","Source checks passed. Runtime remains unverified.")]
            return EditSession(id:id,root:"",turns:rows.map { EditTurn(prompt:$0.0,path:"",result:EditResult(answer:$0.1)) })
        }
        let a = session("Juniper",state.session)
        let b = session("Marigold",UUID())
        func waitForPrompt() async {
            let begin = ProcessInfo.processInfo.systemUptime
            for _ in 0..<115 {
                try? await Task.sleep(for:.milliseconds(200))
                if let brief = currentBrief {
                    print("Suggestion",brief.suggestion ?? "(none)",ProcessInfo.processInfo.systemUptime-begin)
                    try? await Task.sleep(for:.milliseconds(200))
                    return
                }
            }
        }
        state.sessions = [a,b]
        state.busy = true
        try? await Task.sleep(for:.milliseconds(400))
        check(currentBrief == nil,"busy")
        state.busy = false
        await waitForPrompt()
        guard let view = NSApp.windows.compactMap({ $0.contentView.flatMap(editor) }).first else { print("FAIL no editor"); exit(1) }
        check(view.ghost?.contains("Juniper") == true,"idle summary and suggestion")
        func press(_ key:UInt16) {
            view.keyDown(with:NSEvent.keyEvent(with:.keyDown,location:.zero,modifierFlags:[],timestamp:0,windowNumber:view.window!.windowNumber,context:nil,characters:key == 48 ? "\t" : "\u{1b}",charactersIgnoringModifiers:"",isARepeat:false,keyCode:key)!)
        }
        let prompt = view.ghost!
        press(48)
        try? await Task.sleep(for:.milliseconds(260))
        check(state.instruction == prompt && !state.busy && state.active?.turns.count == 5,"Tab fills only")
        state.select(b)
        await waitForPrompt()
        check(view.ghost?.contains("Juniper") == false && view.ghost?.contains("Marigold") == true,"separate chats")
        press(53)
        try? await Task.sleep(for:.milliseconds(220))
        check(view.ghost == nil && state.instruction.isEmpty,"Escape")
        state.select(a)
        check(state.instruction == prompt,"draft restored")
        state.select(session("Orchid",UUID()))
        state.sessions.append(session("Orchid",state.session))
        try? await Task.sleep(for:.milliseconds(3300))
        state.instruction = "Keep my draft"
        try? await Task.sleep(for:.seconds(1))
        check(currentBrief == nil && state.instruction == "Keep my draft" && state.briefs[state.session] == nil,"typing cancels")
        exit(0)
    }

    @MainActor private func verifySidebarInput() async {
        let test = EditSession(id:state.session,root:"",turns:[EditTurn(prompt:"Review the launch plan",path:"")])
        let second = EditSession(root:"",turns:[EditTurn(prompt:"Weekly report",path:"")])
        state.sessions = [test,second]
        state.sidebar = true
        func check(_ id:UUID?, _ stage:String) async {
            try? await Task.sleep(for:.milliseconds(420))
            guard state.visibleInputBadges == Set([id].compactMap { $0 }) else {
                print("FAIL sidebar",stage,state.visibleInputBadges)
                exit(1)
            }
            print("PASS sidebar",stage)
        }
        await check(nil,"idle")
        state.sessions[0].turns[0].result = EditResult(response_state:"waiting",route:"Interrupted")
        await check(nil,"interrupted without a question")
        state.sessions[0].turns[0].result = nil
        state.busy = true
        let prompt = StudioQuestion(question:"Which release?",options:["Beta","Stable"],source:"Chat",free:false)
        let response = Task { @MainActor in await state.ask(prompt) }
        await check(test.id,"question")
        state.reply("Beta")
        guard await response.value == "Beta" else { exit(1) }
        await check(nil,"answered")
        state.scheduledOwner = second.id
        let scheduled = Task { @MainActor in await state.ask(prompt) }
        await check(second.id,"scheduled question")
        state.reply(nil)
        guard await scheduled.value == nil else { exit(1) }
        state.scheduledOwner = nil
        state.busy = false
        await check(nil,"skipped")
        state.sessions[1].turns[0].result = EditResult(need_project:true)
        await check(second.id,"folder")
        state.sessions[1].turns.append(EditTurn(prompt:"Continue",path:""))
        await check(nil,"continued")
        state.sessions[0].sideTurns = [EditTurn(prompt:"Look it up",path:"",result:EditResult(pending_tool:"search"))]
        await check(test.id,"side chat")
        state.sessions[0].sideTurns = nil
        await check(nil,"side chat resolved")
        exit(0)
    }


    private func recoverInterruptedJob() {
        guard online, approvals=="Auto", !state.busy, state.scheduledOwner==nil,
              let session=state.active, session.archived != true else { return }
        for side in [false,true] {
            guard let turn=(side ? session.sideTurns : session.turns)?.last,
                  !state.recoveryAttempts.contains(turn.id), let last=turn.result, last.interruptedJob==true, last.response_state=="waiting",
                  let ref=last.mcp_receipt, let server=ref["server"], server==last.mcp_context,
                  ServerBookmark.decode(UserDefaults.standard.data(forKey:"tackhammer.servers.v1")).filter({$0.contextKey==server}).count==1 else { continue }
            state.recoveryAttempts.insert(turn.id)
            let request=EditRequest(root:"",relative:"",instruction:"Check status",mode:state.mode,needle:"",replacement:"",
                operation:side ? "side":"chat",recover_job:true,history:[ChatPair(user:"",assistant:"",response_state:"waiting")],
                session_id:side ? (session.sideID ?? session.id).uuidString+"-side" : session.id.uuidString)
            perform(request) { response in
                guard state.session==session.id else { return }
                var final=response
                if final.mcp_receipt==nil && final.route != "Stopped" {
                    final.mcp_receipt=ref
                    final.mcp_context=server
                    final.response_state="waiting"
                }
                finishLookup(turn.id,side:side,reply:final)
            }
            return
        }
    }

    // Isolated offline smoke test. Use the real composer pipeline and no
    // project folder so a wrong route, question or empty receipt fails visibly.
    @MainActor private func refreshLiveReply() {
        guard !state.streamsReply, state.busy, state.question == nil, !state.stopping,
              let data = try? Data(contentsOf:state.telemetry),
              let sample = try? JSONDecoder().decode(InferenceSample.self,from:data) else { return }
        state.receiveSample(sample)
        state.recordStage(sample.stage)
    }

    @MainActor private func verifyProjectChat() async {
        guard offline, approvals == "Auto", savedRoot.isEmpty,
              let goal = ProcessInfo.processInfo.environment["TACKHAMMER_TEST_PROJECT_GOAL"],
              !goal.isEmpty, !goal.hasPrefix("/"), goal.utf8.count <= 24000 else { exit(2) }
        state.start(root:"")
        state.mode = "Automatic"
        if CommandLine.arguments.contains("--verify-turns") {
            if ProcessInfo.processInfo.environment["TACKHAMMER_VERIFY_MODE"]=="heavy" { state.mode="4B local" }
            guard let messages = try? JSONDecoder().decode([String].self, from: Data(goal.utf8)),
                  (1...8).contains(messages.count),
                  messages.allSatisfy({ text in
                      guard !text.isEmpty, text.count <= 2000 else { return false }
                      if !text.trimmingCharacters(in:.whitespacesAndNewlines).hasPrefix("/") { return true }
                      return CommandLine.arguments.contains("--verify-skills") &&
                          (text == "/skills" || text.range(of:#"^/(?:quick-summary|polish-copy|review-code|draft-email|make-plan|debug-code) [^\r\n]+$"#,options:.regularExpression) != nil)
                  }) else { exit(2) }
            var fixture: URL?
            // Never attach automated verification to an existing project.
            if let seed = ProcessInfo.processInfo.environment["TACKHAMMER_VERIFY_FILES"] {
                guard seed.utf8.count <= 32000,
                      let files = try? JSONDecoder().decode([String:String].self, from: Data(seed.utf8)),
                      (1...16).contains(files.count),
                      files.keys.allSatisfy({ $0.range(of: #"^[A-Za-z0-9_-]+\.(?:js|ts|py|txt|css|html|json)\z"#, options:.regularExpression) != nil })
                else { exit(2) }
                let folder = FileManager.default.temporaryDirectory.resolvingSymlinksInPath()
                    .appendingPathComponent("TackhammerTest-" + UUID().uuidString)
                do {
                    try FileManager.default.createDirectory(at: folder, withIntermediateDirectories: false)
                    for (name, value) in files {
                        try Data(value.utf8).write(to: folder.appendingPathComponent(name), options: .withoutOverwriting)
                    }
                } catch { print("Fixture error", error); exit(3) }
                state.start(root:folder.path)
                fixture = folder
                print("Test workspace", folder.path)
            }
            let lanes = ProcessInfo.processInfo.environment["TACKHAMMER_VERIFY_LANES"] ?? String(repeating:"m",count:messages.count)
            guard lanes.count == messages.count, lanes.allSatisfy({ $0 == "m" || $0 == "s" }) else { exit(2) }
            if ProcessInfo.processInfo.environment["TACKHAMMER_VERIFY_PARALLEL"]=="1", messages.count==3 {
                print("Starting independent conversations"); fflush(stdout)
                let first=state.session
                submitChat(messages[0],edit:false)
                print("Submitted foreground"); fflush(stdout)
                guard state.runningChat==first else {exit(81)}
                state.start(root:"")
                let second=state.session
                print("Switched sessions"); fflush(stdout)
                state.instruction=messages[1]
                run()
                guard let queued=pendingMessages.first,second != first else {exit(82)}
                print("Starting local answer"); fflush(stdout)
                answerAlongside(queued)
                guard state.parallelOwner==second && state.runningChat==first else {exit(83)}
                state.instruction=messages[2]
                run()
                guard pendingMessages.count==1 else {exit(84)}
                print("Two active sessions, dependent follow-up queued");fflush(stdout)
                for _ in 0..<3600 {
                    refreshLiveReply()
                    if !state.busy && state.parallelOwner==nil && state.queued.isEmpty {break}
                    try? await Task.sleep(for:.milliseconds(150))
                }
                for (owner,prompts) in [(first,[messages[0]]),(second,Array(messages.dropFirst()))] {
                    guard let chat=state.sessions.first(where:{$0.id==owner}),chat.turns.map({$0.prompt})==prompts else {exit(85)}
                    for turn in chat.turns {
                        guard let result=turn.result,result.error==nil,let answer=result.answer else {exit(86)}
                        print(result.route ?? "",result.activitySeconds ?? 0,answer.prefix(600),result.activity?.last ?? "")
                    }
                }
                exit(0)
            }
            print("Conversation ready",lanes); fflush(stdout)
            var mainCount = 0, sideCount = 0
            for (offset, message) in messages.enumerated() {
                let side = Array(lanes)[offset] == "s"
                if side { sideCount += 1 } else { mainCount += 1 }
                func latest() -> EditResult? {
                    guard let chat = state.active, chat.turns.count == mainCount,
                          (chat.sideTurns?.count ?? 0) == sideCount else { return nil }
                    return side ? chat.sideTurns?.last?.result : chat.turns.last?.result
                }
                if side {
                    if sideCount == 1 {
                        openSideChat()
                        // Let the new session and side composer finish binding before submission.
                        try? await Task.sleep(for:.milliseconds(400))
                    }
                    state.sideDraft = message
                    sendSide()
                } else if offset == 0, let path = ProcessInfo.processInfo.environment["TACKHAMMER_VERIFY_ATTACHMENT"] {
                    let file = URL(fileURLWithPath:path)
                    guard ["pdf","png","jpg","jpeg"].contains(file.pathExtension.lowercased()) else { exit(2) }
                    // Wait for the session change handler to clear previous media.
                    for _ in 0..<100 where media.sessionOwner != state.session {
                        try? await Task.sleep(for:.milliseconds(50))
                    }
                    guard media.sessionOwner == state.session else { print("Attachment session not ready"); exit(5) }
                    media.inspect(file:file)
                    for _ in 0..<600 where !media.status.isEmpty {
                        try? await Task.sleep(for:.milliseconds(100))
                    }
                    guard media.evidence != nil else { print("Attachment unreadable",media.error); exit(5) }
                    state.instruction = message
                    run()
                } else {
                    submitChat(message,edit:false)
                }
                for tick in 0..<4800 {
                    if !state.busy && !state.generating && !state.sideBusy && latest() == nil && tick >= 20 {
                        print("Turn ended without a result",offset+1,state.error ?? "No error reported")
                        exit(4)
                    }
                    if tick % 100 == 0 {
                        print("Turn progress",offset+1,state.busy,state.generating,state.sideBusy,state.active?.turns.count ?? -1,state.active?.sideTurns?.count ?? 0,state.error ?? "-")
                        fflush(stdout)
                    }
                    refreshLiveReply()
                    if state.question != nil { print("Unexpected question");exit(3) }
                    if !state.busy && !state.generating && !state.sideBusy && latest() != nil { break }
                    try? await Task.sleep(for:.milliseconds(150))
                }
                guard !state.busy, !state.sideBusy, let result=latest() else {
                    print("Incomplete turn",offset+1,state.busy,state.generating,state.active?.turns.count ?? 0,state.error ?? "No error")
                    exit(4)
                }
                if CommandLine.arguments.contains("--verify-diagrams") {
                    guard let id=result.artifactID, let entry=state.active?.artifacts?.first(where:{$0.id==id}),
                          let version=entry.versions.last, version.id == result.diagramVersion, let draft=try? version.load(state.history),
                          ArtifactDraft.inlineFormats.contains(draft.format) else {
                        print("Missing diagram",result.error ?? result.answer ?? "-"); exit(66)
                    }
                    let viewer=ArtifactPreview()
                    await viewer.render(draft)
                    guard viewer.ready, viewer.error == nil else {print("Preview error",viewer.error ?? "-");exit(67)}
                    for _ in 0..<100 where !DiagramThumbnails.shared.contains(version.id) {
                        try? await Task.sleep(for:.milliseconds(80))
                    }
                    guard DiagramThumbnails.shared.contains(version.id), side || sideCount > 0 || !browser.shown else {
                        print("Missing inline preview or unexpected sidebar",offset+1); exit(68)
                    }
                    print("Diagram",offset+1,side ? "side":"main",id,entry.versions.count,draft.format,Data(draft.source.utf8).base64EncodedString())
                    fflush(stdout)
                }
                if lanes.contains("s") {
                    print("lane",side ? "side" : "main",mainCount,sideCount)
                    guard result.error == nil, result.visibleAnswer?.isEmpty == false else { print(result.error ?? "Empty answer"); exit(5) }
                    try? await Task.sleep(for:.milliseconds(450))
                }
                if side && CommandLine.arguments.contains("--verify-alignment") {
                    let frames = ChatComposerFrame.measured
                    guard let main = frames[false], let other = frames[true],
                          main.height > 0, other.height > 0, main.maxX <= other.minX,
                          abs(main.maxY-other.maxY) <= 0.5 else {
                        print("Composer alignment failed",frames); exit(6)
                    }
                    print("Aligned composer bottoms",main.maxY,other.maxY)
                }
                if let fixture, let raw = ProcessInfo.processInfo.environment["TACKHAMMER_VERIFY_EXPECTED"] {
                    // Only apply exact predeclared single-file edits inside our fresh temporary directory.
                    guard root == fixture.path, raw.utf8.count <= 32000,
                          let expected = try? JSONDecoder().decode([[String:String]].self, from: Data(raw.utf8)),
                          expected.count == messages.count, expected[offset].count == 1,
                          let file = result.source_path, file == URL(fileURLWithPath:file).lastPathComponent,
                          let candidate = result.candidate, candidate == expected[offset][file],
                          result.source_hash != nil, result.patch != nil else {
                        print("Unexpected preview", result.answer ?? result.error ?? "-", result.patch ?? "-"); exit(7)
                    }
                    reviewPatch(result, path:file)
                    applyPatch()
                    for _ in 0..<400 where state.gitStatus == nil {
                        try? await Task.sleep(for:.milliseconds(100))
                    }
                    guard state.gitStatus?.hasPrefix("Applied ") == true,
                          (try? Data(contentsOf:fixture.appendingPathComponent(file))) == Data(candidate.utf8)
                    else { print("Apply failed", state.gitStatus ?? "-"); exit(8) }
                    print("Verified on disk", file)
                }
                print("turn",offset+1,result.route ?? "-",result.response_state ?? "-",result.answer ?? result.error ?? "-")
                fflush(stdout)
            }
            exit(0)
        }
        guard goal.count <= 400 else { exit(2) }
        submitChat(goal,edit:false)
        var last = ""
        for _ in 0..<4800 {
            refreshLiveReply()
            if let event = state.events.last, event != last {
                print(event); fflush(stdout); last = event
            }
            if state.question != nil { print("Unexpected question"); exit(3) }
            if !state.busy && !state.generating && state.active?.turns.last?.result != nil { break }
            try? await Task.sleep(for:.milliseconds(150))
        }
        guard !state.busy, state.active?.turns.count == 1,
              let result = state.active?.turns.last?.result else {
            print(state.error ?? "Missing project receipt"); exit(4)
        }
        print(result.route ?? "-", result.response_state ?? "-", result.answer ?? result.error ?? "-")
        fflush(stdout)
        exit(result.route == "Project agent" && !(result.created ?? []).isEmpty ? 0 : 5)
    }

    @MainActor private func verifyNodeLifecycle() async {
        let fm = FileManager.default
        let project = fm.temporaryDirectory.resolvingSymlinksInPath().appendingPathComponent(UUID().uuidString)
        func fail(_ reason:String) -> Never {
            print("FAIL",reason)
            fflush(stdout)
            exit(2)
        }
        do {
            guard online, approvals == "Auto", savedRoot.isEmpty else { fail("Use isolated defaults") }
            try fm.createDirectory(at:project,withIntermediateDirectories:false)
            state.start(root:project.path)
            state.mode="Automatic"
            // Exercise a disposable board project through the ordinary chat and
            // sidebar pipeline. Copy only top-level JS into the fresh test root.
            if let folder=ProcessInfo.processInfo.environment["TACKHAMMER_TEST_NODE_BOARD"],
               let port=Int(ProcessInfo.processInfo.environment["TACKHAMMER_TEST_NODE_PORT"] ?? ""),
               (1024...65535).contains(port) {
                let source=URL(fileURLWithPath:folder).resolvingSymlinksInPath()
                let board=source.deletingLastPathComponent()
                guard board.deletingLastPathComponent().path==fm.temporaryDirectory.resolvingSymlinksInPath().path,
                      board.lastPathComponent.hasPrefix("TackhammerBoard-") else {fail("Invalid fixture")}
                for item in try fm.contentsOfDirectory(at:source,includingPropertiesForKeys:nil) where item.pathExtension=="js" {
                    let attributes=try item.resourceValues(forKeys:[.isRegularFileKey,.isSymbolicLinkKey])
                    guard attributes.isRegularFile==true, attributes.isSymbolicLink==false,
                          item.resolvingSymlinksInPath().deletingLastPathComponent().path==source.path else {fail("Expected a regular JS file")}
                    try fm.copyItem(at:item,to:project.appendingPathComponent(item.lastPathComponent))
                }
                submitChat("Start the server on port "+String(port),edit:false)
                var initial:URL?
                var changed=false
                for _ in 0..<1200 {
                    if state.question != nil {fail("Unexpected approval")}
                    if !state.busy && !state.generating, let result=state.active?.turns.last?.result {
                        guard result.verified==true else {fail(result.answer ?? result.error ?? "Unverified launch")}
                        if state.tab == .web, browser.shown, browser.web.window?.isVisible==true,
                           !browser.web.isLoading, let url=browser.web.url, url.host=="127.0.0.1",
                           let text=try? await browser.web.evaluateJavaScript("document.body.innerText") as? String,
                           !text.isEmpty {
                            if initial==nil {
                                guard let preview=result.preview_url,URL(string:preview)==url else {fail("Wrong preview")}
                                print("Sidebar loaded",text.prefix(180));fflush(stdout)
                                initial=url
                                _=try await browser.web.evaluateJavaScript("document.querySelector('form button[value]').click()")
                            } else if !changed && url != initial {
                                guard url.port==initial?.port,text.contains("1"),text.contains("0") else {fail("Unexpected totals")}
                                print("After form submission",text.prefix(180));fflush(stdout)
                                changed=true
                                _=try await browser.web.evaluateJavaScript("document.querySelector('a[href]').click()")
                            } else if changed && url==initial {
                                print("PASS visible sidebar form, redirect and return")
                                try fm.removeItem(at:project)
                                fflush(stdout)
                                exit(0)
                            }
                        }
                    }
                    try await Task.sleep(for:.milliseconds(150))
                }
                fail("Timed out waiting for preview navigation")
            }
            let goal="Create a NodeJS app that says Hello World. Start the server and open it in the sidebar browser. Check that it is still running, then stop it."
            submitChat(goal,edit:false)
            var observed: URL?
            var firstSeen: Date?
            var last=""
            for _ in 0..<1800 {
                if state.question != nil { fail("Unexpected question") }
                if let event=state.events.last, event != last {
                    print(event); fflush(stdout); last=event
                }
                if state.tab == .web, browser.shown, browser.web.window?.isVisible==true,
                   !browser.web.isLoading, let url=browser.web.url, url.host=="127.0.0.1",
                   let text=try? await browser.web.evaluateJavaScript("document.body.innerText") as? String,
                   text.trimmingCharacters(in:.whitespacesAndNewlines)=="Hello World" {
                    if let observed, observed != url { fail("Preview replaced") }
                    if observed==nil {
                        firstSeen=Date()
                        observed=url
                        print("PASS visible sidebar WebKit Hello World",url.port ?? 0)
                    }
                }
                if !state.busy && !state.generating { break }
                try await Task.sleep(for:.milliseconds(150))
            }
            guard !state.busy, state.active?.turns.count==1,
                  let result=state.active?.turns.last?.result else { fail(state.error ?? "Missing single turn") }
            print(result.route ?? "-",result.response_state ?? "-",result.answer ?? result.error ?? "-")
            guard result.verified==true, result.preview_url==nil,
                  let url=observed, let firstSeen, Date().timeIntervalSince(firstSeen)>1,
                  fm.fileExists(atPath:project.appendingPathComponent("index.js").path)
            else { fail("Incomplete lifecycle") }
            do {
                _=try await URLSession.shared.data(from:url)
                fail("Server still reachable")
            } catch let e as URLError where e.code == .cannotConnectToHost {
                print("PASS stopped, connection refused")
            }
            try fm.removeItem(at:project)
            fflush(stdout)
            exit(0)
        } catch { fail(String(describing:error)) }
    }

    @MainActor private func verifyBackgroundSearch() async {
        guard online, approvals=="Auto" else { print("Requires online Auto mode"); exit(2) }
        state.start(root:"")
        state.mode="Automatic"
        // Keep the test independent of model loading and wait for the final
        // native callback, including the gap between the worker and WebKit.
        let review = CommandLine.arguments.contains("--comparison-smoke")
        let cases=review ? [
            ["Search online for public gardens in Tucson Arizona", "Which would you pick?"],
            ["Search the web for pottery classes in Durham North Carolina", "What are the pros and cons?"],
            ["Search online for passenger ferries in Seattle Washington", "Compare them"]
        ] : [
            ["Can you search the internet to see what trucks are available in Yankton SD?", "Only used ones.", "Under $35,000?"],
            ["Search online for bicycles available in Portland Oregon", "Only new ones.", "Under $800?"],
            ["Look up cameras available in Denver Colorado online", "Only used ones.", "Under $600?"]
        ]
        for group in cases {
            state.start(root:"")
            state.mode=review ? "4B local" : "Automatic"
            var prior=""
            for (index,message) in group.enumerated() {
                print("Submitting",message); fflush(stdout)
                submitChat(message,edit:false)
                for _ in 0..<(review ? 900 : 450) {
                    if state.question != nil || state.confirmWeb { print("Unexpected confirmation");exit(3) }
                    if !state.busy && !state.generating && state.active?.turns.count == index+1,
                       let r=state.active?.turns.last?.result, r.web_query == nil { break }
                    try? await Task.sleep(for:.milliseconds(100))
                }
                guard let r=state.active?.turns.last?.result else { print("No reply",state.events.suffix(3));exit(4) }
                print(r.route ?? "-",r.response_state ?? "-",r.answer ?? r.error ?? "-",r.links?.map{$0.title} ?? [],browser.shown)
                fflush(stdout)
                if review {
                    print("Review", r.review_model ?? "none", r.review_generated == true ? "generated" : "evidence", r.visibleAnswer ?? "")
                    fflush(stdout)
                    guard r.review_model=="4B", !browser.shown, r.response_state=="observed", let q=r.public_query,
                          let visible=r.visibleAnswer, !visible.isEmpty,
                          visible.range(of:#"\[\d+\]"#,options:.regularExpression)==nil,
                          (r.links?.count ?? 0)>1,
                          (index==0 || (q==prior && r.route=="Search review")) else {exit(6)}
                    prior=q
                    continue
                }
                guard !browser.shown, r.response_state=="observed", let q=r.public_query,
                      let links=r.links,links.count>1,let url=links.last?.url,
                      URLComponents(string:url)?.queryItems?.first(where:{$0.name=="q"})?.value==q,
                      (prior.isEmpty || (q.contains(prior) && q != prior)),
                      index==0 || q.lowercased().contains(message.lowercased().split(separator:" ").dropFirst().first.map{String($0).trimmingCharacters(in:.punctuationCharacters)} ?? "") else { exit(5) }
                prior=q
            }
        }
        exit(0)
    }

    @MainActor private func revealDraftIfAvailable() {
        guard state.busy, state.workOwner == state.session,
              let data = try? Data(contentsOf:state.draftDirectory.appendingPathComponent("current.json")),
              let snapshot = try? JSONDecoder().decode(ProjectBrowser.DraftIndex.self,from:data),
              files.accept(snapshot) else { return }
        if !state.liveDraft {
            state.liveDraft = true
            if !browser.shown || state.tab == .launcher {
                state.openTab(.files)
                browser.shown = true
            }
        }
    }


    // Exercise the ordinary composer, including the real approval card. Never answer it here.
    @MainActor private func verifyPrivatePackage() {
        guard !state.packageCheckStarted, !state.busy, !offline, approvals == "Auto" else { return }
        state.packageCheckStarted = true
        root = ""
        state.start(root:"")
        state.mode = "4B local"
        let session = state.session
        let listing=CommandLine.arguments.contains("--verify-mcp-cards")
        submitChat(listing ? "Show my existing Kody packages" : "Build, save and verify a private Kody package that counts failed CI tests by name. Input is a tests array of name and status objects. Return the failure counts as an object. Use synthetic examples.",edit:false)
        Task { @MainActor in
            var reviews = Set<UUID>()
            for _ in 0..<2400 {
                guard state.session == session else { return }
                if let id = state.question?.reviewID, reviews.insert(id).inserted {
                    print("Package review",reviews.count)
                    fflush(stdout)
                }
                if !state.busy, let result = state.active?.turns.last?.result {
                    print("Package check",result.route ?? "-", result.response_state ?? "-", reviews.count)
                    if listing {
                        let text=result.visibleAnswer ?? ""
                        print("MCP items",result.mcp_card?.items.count ?? 0,"clean",!text.isEmpty && !text.contains("{") && !text.contains("["))
                    }
                    fflush(stdout)
                    return
                }
                try? await Task.sleep(for:.milliseconds(250))
            }
        }
    }

    // UI smoke test. Use the regular composer and actual SwiftUI controls in a private session.
    @MainActor private func verifyNodeFiles() async {
        let folder = FileManager.default.temporaryDirectory.resolvingSymlinksInPath()
            .appendingPathComponent(UUID().uuidString)
        guard (try? FileManager.default.createDirectory(at:folder,withIntermediateDirectories:false)) != nil else { exit(42) }
        print("Node Files project",folder.path); fflush(stdout)
        NSApp.activate(ignoringOtherApps:true)
        state.start(root:folder.path)
        state.mode = "Automatic"
        try? await Task.sleep(for:.milliseconds(450))
        submitChat("Create a NodeJS app that converts temperatures between Celsius and Fahrenheit. Use separate CommonJS modules for conversion functions and command line input. Accept a number and C or F and print the converted temperature. Show usage with no arguments.",edit:false)
        let start = ProcessInfo.processInfo.systemUptime
        var last=start, poll=start, peak=0.0, intervals=[Double]()
        var phase=0, seen=Set<String>(), held="", before=0, resumed=0, changed=0
        var clickTime=start, lastEvent="", lastKey="", lastCount=0
        while !Task.isCancelled {
            try? await Task.sleep(for:.milliseconds(40))
            let now=ProcessInfo.processInfo.systemUptime
            if state.liveDraft {
                intervals.append(now-last)
                peak=max(peak,now-last)
            }
            last=now
            if now-poll >= 0.18 {
                poll=now
                revealDraftIfAvailable()
                if let data=try? Data(contentsOf:state.telemetry) {
                    state.sample=try? JSONDecoder().decode(InferenceSample.self,from:data)
                }
            }
            if let event=state.events.last, event != lastEvent {
                lastEvent=event; print("Activity",event.prefix(130)); fflush(stdout)
            }
            if state.busy, state.tab == .files, browser.shown, state.liveDraft {
                let active=files.writing
                let displayed=LiveSource.displayed
                if displayed>0, LiveSource.shownKey == files.drafts[files.selected],
                   lastKey != LiveSource.shownKey || lastCount != displayed {
                    lastKey=LiveSource.shownKey; lastCount=displayed
                    changed+=1
                    if seen.insert(files.selected).inserted { print("Rendered",files.selected); fflush(stdout) }
                    if phase==3 && files.following && active==files.selected { resumed+=1 }
                }
                if phase==0, seen.contains(active), let earlier=seen.sorted().first(where:{$0 != active}),
                   FileProbe.click(earlier) {
                    held=earlier; clickTime=now; phase=1
                } else if phase==1, now-clickTime>2 && files.following {
                    print("No selection change",files.selected); phase=0
                } else if phase==1, !files.following, files.selected==held, LiveSource.shownKey==files.drafts[held] {
                    print("Selected previous source in ms",Int((now-clickTime)*1000))
                    before=state.sample?.tokens ?? 0
                    phase=2
                } else if phase==2, files.selected==held, now-clickTime>1,
                          (state.sample?.tokens ?? 0)>before, FileProbe.click(":follow") {
                    print("Generation continued while browsing",before,state.sample?.tokens ?? 0)
                    phase=3
                } else if phase==3 && resumed>=2 {
                    print("Follow resumed",files.selected); phase=4
                }
                fflush(stdout)
            }
            if now-start>420 || (!state.busy && !state.generating && state.active?.turns.last?.result != nil) {
                let result=state.active?.turns.last?.result
                let names=(try? FileManager.default.contentsOfDirectory(atPath:folder.path)) ?? []
                let clean = files.drafts.isEmpty && !FileManager.default.fileExists(atPath:state.draftDirectory.path)
                let p95=intervals.isEmpty ? 0 : intervals.sorted()[intervals.count*95/100]
                print("Files",names.sorted(),"phase",phase,"updates",changed,"cleanup",clean,"p95 ms",Int(p95*1000),"max ms",Int(peak*1000))
                print("Result",result?.route ?? "-",result?.error ?? result?.answer?.prefix(240).description ?? "-")
                fflush(stdout)
                exit(phase==4 && clean && names.filter{$0.hasSuffix(".js")}.count>=2 && result?.error==nil && peak<0.5 ? 0 : 3)
            }
        }
    }

    @MainActor private func verifySteering() async {
        guard offline, savedRoot.isEmpty else { exit(72) }
        root = ""
        state.mode = "Automatic"
        state.start(root:"")
        let original = "Write six short stanzas about the changing seasons."
        let extra = "Make the poem about winter only and give it a title."
        state.instruction = original
        run()
        state.instruction = extra
        run()
        guard let item = pendingMessages.first else { exit(73) }
        state.instruction = "unsent draft"
        var sent = false
        let deadline = Date().addingTimeInterval(200)
        while Date() < deadline && state.busy {
            if let data = try? Data(contentsOf:state.telemetry),
               let sample = try? JSONDecoder().decode(InferenceSample.self,from:data) {
                state.sample = sample
                state.recordStage(sample.stage)
                if sample.stage == "Decoding" && !sent {
                    steer(item)
                    steer(item)
                    sent = true
                }
            }
            try? await Task.sleep(for:.milliseconds(50))
        }
        guard sent, !state.busy, state.instruction == "unsent draft",
              pendingMessages.isEmpty, state.active?.turns.count == 1,
              let turn = state.active?.turns.first, turn.originalPrompt == original,
              turn.steeringNotes?.count == 1, turn.steeringNotes?.first?.id == item.id,
              let answer = turn.result?.answer, !answer.isEmpty, turn.result?.error == nil else {
            print("Steering failed",sent,state.events,state.active?.turns.count ?? 0)
            exit(74)
        }
        print("Steering delivered once, draft preserved",answer.prefix(240))
        exit(0)
    }

    @MainActor private func verifyChatRotation() async {
        root = ""
        state.mode = "Automatic"
        state.start(root:"")
        let a = state.session
        func send(_ prompt:String) {
            state.instruction = prompt
            guard ready else { print("Composer blocked"); exit(61) }
            run()
        }
        send("Write a short poem about a pine forest.")
        guard state.runningChat == a, state.canBrowseChats else { exit(62) }
        send("Give the poem a short title.")
        send("Suggest another title for the poem.")
        guard let parent = state.active?.turns.first?.planID, pendingMessages.count == 2,
              pendingMessages.allSatisfy({ $0.planID == parent }),
              let data = try? Data(contentsOf:state.history),
              let saved = try? JSONDecoder().decode([EditSession].self,from:data),
              saved.first(where:{ $0.id == a })?.pendingPlan?.count == 2,
              TurnPlan.steps(["Plan · inspect → test","Plan · test → verify","Plan · {}"]) == ["inspect","test","verify"]
              else { exit(67) }
        let reopened = WorkbenchState(history:state.history)
        reopened.restore(root:"")
        guard reopened.queued.map(\.id) == pendingMessages.map(\.id), reopened.nextMessage() == nil,
              let first = reopened.queued.first, let last = reopened.queued.last else { exit(69) }
        reopened.prioritize(last)
        guard reopened.queued.first?.id == last.id else { exit(70) }
        reopened.steering = reopened.queued.removeFirst()
        guard reopened.applySteering(to:parent,owner:a,response:EditResult(route:"Qwen")) == nil,
              reopened.queued.map(\.id) == [last.id,first.id] else { exit(71) }
        print("Plan additions persisted, restored paused and survived a steering race")
        state.start(root:"")
        let b = state.session
        send("Describe a coral reef in one sentence.")
        send("Give that description a title.")
        state.start(root:"")
        let c = state.session
        send("What is the capital of Japan?")
        state.instruction = "unsent draft"
        var order = [UUID]()
        let deadline = Date().addingTimeInterval(300)
        while Date() < deadline {
            guard state.session == c, state.instruction == "unsent draft", state.question == nil else { exit(63) }
            if let owner = state.runningChat, order.last != owner {
                order.append(owner)
                print("Running",owner == a ? "A" : owner == b ? "B" : "C","queued",state.queued.count)
                fflush(stdout)
            }
            if !state.busy && state.queued.isEmpty { break }
            try? await Task.sleep(for:.milliseconds(40))
        }
        for id in [a,b,c] {
            guard let chat = state.sessions.first(where: { $0.id == id }),
                  chat.turns.count == (id == c ? 1 : id == a ? 3 : 2) else { exit(64) }
            if id != c {
                guard let group = chat.turns.first?.planID, chat.turns.allSatisfy({ $0.planID == group }),
                      (id == a) == (group == parent) else { exit(68) }
            }
            for turn in chat.turns {
                guard let reply = turn.result, reply.error == nil, let answer = reply.answer, !answer.isEmpty else { exit(65) }
                print(turn.prompt, answer.prefix(90))
            }
        }
        let diagram = await InlineDiagram.snapshot("flowchart LR\n Client --> API --> Database")
        print("Diagram",diagram?.size ?? .zero)
        let ok = diagram != nil && order == [a,c,a,b,a,b] && state.result?.answer == state.active?.turns.last?.result?.answer
        print("Rotation",ok,"queue",state.queued.count,"selection and draft preserved")
        fflush(stdout)
        exit(ok ? 0 : 66)
    }

    // Native integration test. Isolate the workspace and never pull a real draft
    // or timer into the test. The file panel and review sheet drive the handoff.
    @MainActor private func verifyDesignReview() async {
        do {
            guard offline, approvals == "Auto", savedRoot.isEmpty else { exit(62) }
            let folder=state.history.deletingLastPathComponent().resolvingSymlinksInPath()
            try FileManager.default.createDirectory(at:folder,withIntermediateDirectories:true)
            let path=folder.resolvingSymlinksInPath().path
            state.start(root:path)
            state.mode=preferredEngine
            state.checkingReview=true
            let draft=ArtifactDraft(title:"Trail guide",format:"html",source:"""
            <!doctype html><html><head><title>Trail guide</title><style>body{font:20px system-ui;color:#143c31;background:#fff7e4;padding:24px}a{color:#143c31}</style></head><body><main><h1>Forest walks</h1><p>Meet at sunrise.</p><a href="#map">Open map</a><p id="map">North gate</p></main></body></html>
            """)
            let id=try state.saveArtifact(draft,owner:state.session,target:nil,base:nil,label:"Before",folder:path)
            print("WORKSPACE",path); fflush(stdout)
            try await Task.sleep(for:.milliseconds(400))
            showArtifact(id)
            for _ in 0..<200 {
                try await Task.sleep(for:.milliseconds(200))
                if state.reviewDrafts[state.session] != nil { break }
            }
            guard let item=state.selectedArtifact, item.reviews?.first?.open.count==1,
                  state.instruction.contains("Cedar trails"), !state.instruction.contains("Rename the gate") else {
                print("Review not drafted",state.error ?? "",state.instruction);exit(63)
            }
            print("DRAFT",state.instruction); fflush(stdout)
            try await Task.sleep(for:.milliseconds(500))
            run()
            for _ in 0..<1600 {
                try await Task.sleep(for:.milliseconds(250))
                if state.reviewRepainted || (!state.busy && (state.error != nil || state.result?.error != nil)) { break }
            }
            let reopened=WorkbenchState(history:state.history)
            reopened.restore(root:path)
            guard let after=reopened.selectedArtifact else {exit(64)}
            let html=try after.readFile(in:path).source
            print("RESULT",state.result?.route ?? "",state.result?.error ?? state.error ?? "",after.versions.count,html.prefix(1500))
            guard after.versions.count==2, state.reviewRepainted, after.reviews?.first?.open.count==1,
                  html.contains("Cedar trails"), !html.contains("Forest walks"),html.contains("Meet at sunrise."),
                  html.contains("North gate"),html.contains("#map"), try after.versions[0].load(state.history).source==draft.source
                  else {exit(65)}
            guard html==draft.source.replacingOccurrences(of:"Forest walks",with:"Cedar trails") else { exit(67) }
            print("PASS review revision, rerender, disk and history");fflush(stdout)
            for _ in 0..<300 {
                try await Task.sleep(for:.milliseconds(200))
                if state.directRepainted { break }
            }
            let latest=WorkbenchState(history:state.history)
            latest.restore(root:path)
            guard state.directRepainted,let result=latest.selectedArtifact,result.versions.count==3,
                  try result.readFile(in:path).source==html.replacingOccurrences(of:"<p id=\"map\">North gate",with:"<p id=\"map\" style=\"font-size:24px;font-weight:700;\">East &amp; west"),
                  try result.versions[1].load(state.history).source==html else {
                print("Failed direct edit",state.error ?? state.result?.error ?? ""); exit(68)
            }
            let inventory=RuntimeCheckpoint.inventory(bundledRuntime)
            print("REGISTERED",inventory.map(\.name))
            print("PASS direct text edit, escaping, rerender and history");fflush(stdout)
            state.panel = .work
            for _ in 0..<60 {
                try await Task.sleep(for:.milliseconds(200))
                if state.panel==nil { break }
            }
            let persisted=WorkbenchState(history:state.history)
            persisted.restore(root:path)
            guard state.panel==nil,files.selected==result.name,let task=persisted.active?.projectTasks?.first,
                  task.file==id,task.milestone=="Opening",task.status == .doing,
                  persisted.projectChats.first?.artifacts?.first?.reviews?.first?.open.count==1 else {exit(69)}
            print("PASS project task, milestone, status, linked file and open pin after reload");exit(0)
        } catch { print(error);exit(66) }
    }

    // Exercise the installed SwiftUI window without using the user's history. Model use requires --with-live-reply.
    // Explicitly present the window even when the last one was closed. The new-chat probe takes precedence.
    // --verify-project-chat --verify-new-chat --verify-draft-stream --with-live-reply -workspace '' -workOffline YES
    @MainActor private func verifyNewChat() async {
        guard savedRoot.isEmpty else { print("Use -workspace with an empty value"); exit(2) }
        let dir = state.history.deletingLastPathComponent()
        let folder = dir.appendingPathComponent("Field Notes", isDirectory:true)
        func settle() async { try? await Task.sleep(for:.milliseconds(450)) }
        do {
            try FileManager.default.createDirectory(at:folder,withIntermediateDirectories:true)
            state.start(root:"")
            await settle()
            guard isNewChat, let editor = state.mainComposer, let window = editor.window,
                  let host = window.contentView, let scroll = editor.enclosingScrollView else { exit(11) }
            print("Screenshots",dir.path); fflush(stdout)
            func capture(_ name:String) throws {
                host.layoutSubtreeIfNeeded()
                guard let rep = host.bitmapImageRepForCachingDisplay(in:host.bounds) else { exit(12) }
                host.cacheDisplay(in:host.bounds,to:rep)
                try rep.representation(using:.png,properties:[:])?.write(to:dir.appendingPathComponent(name+".png"))
            }
            func bottomGap() -> CGFloat {
                let frame = scroll.convert(scroll.bounds,to:host)
                return host.isFlipped ? host.bounds.maxY-frame.maxY : frame.minY-host.bounds.minY
            }
            if CommandLine.arguments.contains("--verify-split-placement") {
                for opening in [true,false,true,false] {
                    if opening { openSideChat() } else { browser.shown = false }
                    var samples = [Int]()
                    for _ in 0..<20 {
                        try await Task.sleep(for:.milliseconds(16))
                        host.layoutSubtreeIfNeeded()
                        samples.append(Int(bottomGap()))
                    }
                    let final = samples.last ?? 0
                    print("Split placement", opening, samples); fflush(stdout)
                    guard state.mainComposer === editor, isNewChat != opening,
                          opening ? final < 130 : final > Int(host.bounds.height * 0.25),
                          samples.dropFirst().allSatisfy({ abs($0-final) < 3 }) else { exit(61) }
                }
                print("PASS instant split placement"); exit(0)
            }
            if CommandLine.arguments.contains("--with-live-reply") {
                let other = dir.appendingPathComponent("Summer Camp",isDirectory:true)
                try FileManager.default.createDirectory(at:other,withIntermediateDirectories:true)
                let a = folder.appendingPathComponent("counts.csv"), b = other.appendingPathComponent("counts.csv")
                try "team,seats\nIndigo,45\nCedar,16\n".write(to:a,atomically:true,encoding:.utf8)
                try "team,seats\nWillow,61\nAmber,38\n".write(to:b,atomically:true,encoding:.utf8)
                func type(_ text:String) {
                    window.makeFirstResponder(editor)
                    editor.insertText(text,replacementRange:NSRange(location:0,length:(editor.string as NSString).length))
                }
                func confirm(_ ok:Bool,_ name:String) {
                    print(ok ? "PASS" : "FAIL",name,editor.string,state.relative,root,bottomGap(),state.error ?? "");fflush(stdout)
                    if !ok {exit(21)}
                }
                let question = "Show the first two rows of this table."
                func followUp(_ message:String) async throws -> String {
                    let count = state.active?.turns.count ?? 0
                    let id = state.session
                    type(message)
                    await settle()
                    editor.send?()
                    for _ in 0..<1500 {
                        try await Task.sleep(for:.milliseconds(100))
                        guard state.session == id else { exit(22) }
                        if let turns = state.active?.turns, turns.count == count + 1,
                           let turn = turns.last, turn.prompt == message, let result = turn.result {
                            guard result.error == nil else { print(result.error ?? ""); exit(23) }
                            return result.visibleAnswer ?? ""
                        }
                    }
                    exit(24)
                }
                type(question)
                await settle()
                switchProject(other.path)
                await settle()
                switchProject(folder.path)
                await settle()
                confirm(root == folder.path && editor.string == question && state.instruction == question && state.mainComposer === editor,"plain draft")
                attachSelectedFile(a)
                await settle()
                let owner = state.session
                confirm(isNewChat && hasTable && bottomGap() > host.bounds.height * 0.25 && editor.string == question,"attachment stays centered")
                switchProject(other.path)
                await settle()
                confirm(state.session != owner && !hasFile && editor.string.isEmpty,"isolated project")
                type("Which teams have reserved seats?")
                attachSelectedFile(b)
                await settle()
                switchProject(folder.path)
                await settle()
                confirm(state.session == owner && editor.string == question && state.relative == a.lastPathComponent && root == folder.path,"round trip")
                editor.send?()
                for _ in 0..<900 {
                    try await Task.sleep(for:.milliseconds(100))
                    if state.active?.turns.last?.result != nil { break }
                }
                let table = state.active?.turns.last?.result
                let answer = table?.visibleAnswer ?? ""
                confirm(answer.contains("Indigo") && !answer.contains("Willow") && table?.error == nil,"read correct attachment")
                if CommandLine.arguments.contains("--with-followups") {
                    let stats = try await followUp("What is the sum of seats in this file?")
                    confirm(stats.contains("61") && !stats.contains("Willow") && state.relative == a.lastPathComponent,
                            "attachment follow-up")
                }
                state.start(root:"")
                await settle()
                let prompt = ProcessInfo.processInfo.environment["TACKHAMMER_NEW_CHAT_PROMPT"] ??
                    "In three sentences explain how a bicycle stays balanced when moving."
                type(prompt)
                await settle()
                let begin = Date()
                editor.send?()
                var gaps = [Int](), frames = [String](), maxDelay = 0.0
                var decodeCounts = [Int]()
                var last = begin
                while Date().timeIntervalSince(begin)<150 {
                    try await Task.sleep(for:.milliseconds(16))
                    let now = Date()
                    if now.timeIntervalSince(begin)<0.7 { gaps.append(Int(bottomGap())) }
                    if state.busy, state.streamsReply, let text = state.sample?.partial, text != frames.last {
                        if frames.isEmpty { print("First live text",now.timeIntervalSince(begin),"tokens",state.sample?.tokens ?? 0); fflush(stdout) }
                        if !frames.isEmpty { maxDelay = max(maxDelay,now.timeIntervalSince(last)) }
                        if state.sample?.stage == "Decoding", let tokens = state.sample?.tokens,
                           state.active?.turns.last?.result == nil {
                            decodeCounts.append(tokens)
                        }
                        frames.append(text)
                        last = now
                    }
                    if state.active?.turns.last?.result != nil {break}
                }
                await settle()
                let final = state.active?.turns.last?.result?.visibleAnswer ?? ""
                print("Dock",gaps,"frames",frames.count,"max delay",maxDelay,"final",final.prefix(480),state.active?.turns.last?.result?.error ?? "")
                let still = NSWorkspace.shared.accessibilityDisplayShouldReduceMotion
                let smooth = gaps.count > 3 && zip(gaps,gaps.dropFirst()).allSatisfy { $1 <= $0 + 1 } &&
                    (still || gaps.contains { $0 > 130 && $0 < Int(host.bounds.height * 0.4) })
                let continuous = frames.count > 2 && zip(frames,frames.dropFirst()).allSatisfy { $1.hasPrefix($0) }
                print("Live decode counts",decodeCounts); fflush(stdout)
                let grew = (decodeCounts.last ?? 0) > (decodeCounts.first ?? 0)
                let streamed = smooth && continuous && grew && final.hasPrefix((frames.last ?? "").trimmingCharacters(in:.whitespacesAndNewlines)) && maxDelay < 0.25
                confirm(state.mainComposer === editor && editor.string.isEmpty && bottomGap()<130 &&
                    !final.isEmpty && (still ? frames.isEmpty : streamed),still ? "reduced motion" : "stream")
                if CommandLine.arguments.contains("--with-followups") {
                    let env = ProcessInfo.processInfo.environment
                    let revision = try await followUp(env["TACKHAMMER_FOLLOWUP"] ?? "Explain that again for a child, in one sentence.")
                    print("Follow-up",revision.prefix(650))
                    confirm(!revision.isEmpty && revision != final && state.active?.turns.count == 2,"same conversation")
                }
                exit(0)
            }
            let owner = state.session, message = "/kanban status"
            window.makeFirstResponder(editor)
            editor.insertText(message,replacementRange:NSRange(location:0,length:0))
            await settle()
            guard state.instruction == message else { exit(13) }
            switchProject(folder.path)
            await settle()
            let start = bottomGap()
            try capture("draft")
            guard state.session == owner, root == folder.path, state.active?.root == folder.path,
                  isNewChat, state.mainComposer === editor, editor.string == message,
                  state.instruction == message, start > host.bounds.height * 0.3 else { exit(14) }
            print("PASS project and draft",start); fflush(stdout)
            editor.send?()
            var gaps = [CGFloat]()
            for _ in 0..<32 {
                try await Task.sleep(for:.milliseconds(16))
                gaps.append(bottomGap())
            }
            await settle()
            try capture("sent")
            print("Editor bottom gaps",gaps.map { Int($0) }); fflush(stdout)
            guard !isNewChat, state.mainComposer === editor, editor.string.isEmpty,
                  state.active?.turns.count == 1, state.active?.turns.first?.prompt == message,
                  state.active?.turns.first?.result?.error == nil, bottomGap() < 130 else { exit(15) }
            state.settingsSection = "Skills"
            state.settingsOpen = true
            await settle()
            try capture("skills")
            print("PASS first turn and docked editor, captured Skills"); exit(0)
        } catch { print(error); exit(16) }
    }

    private func observeWorkspace() async {
            if CommandLine.arguments.contains("--verify-new-chat") && CommandLine.arguments.contains("--verify-draft-stream") {
                await verifyNewChat()
                return
            }
            if CommandLine.arguments.contains("--verify-turns") {
                ConversationCheck.mounted = true
                print("Workspace mounted"); fflush(stdout)
            }
            if approvals != "Preview only" {
                let runtime = bundledRuntime
                await Task.detached(priority:.utility) { StarterSkills.installMissing(runtime) }.value
            }
            if CommandLine.arguments.contains("--verify-specialists") {
                state.settingsSection="Specialists"
                state.settingsOpen=true
                return
            }
            if !CommandLine.arguments.contains(where: { $0.hasPrefix("--verify-") }) {
                let location=bundledRuntime
                Task.detached(priority:.background) { _ = try? SpecialistRelease.read(location,"sync") }
            }
            if let folder=BoardTestLocation.folder { await state.exerciseBoard(folder,openTask:openBoardTask) { message in state.instruction=message; run() };return }
            if CommandLine.arguments.contains("--verify-design-review") { await verifyDesignReview();return }
            if CommandLine.arguments.contains("--verify-steering") && CommandLine.arguments.contains("--verify-draft-stream") {
                await verifySteering()
                return
            }
            if CommandLine.arguments.contains("--verify-chat-rotation") && CommandLine.arguments.contains("--verify-draft-stream") {
                await verifyChatRotation()
                return
            }
            if CommandLine.arguments.contains("--verify-files-node") && CommandLine.arguments.contains("--verify-draft-stream") {
                await verifyNodeFiles()
                return
            }
            if CommandLine.arguments.contains("--verify-project-chat") && CommandLine.arguments.contains("--studio-smoke") {
                state.showingCodingTasks=true
                return
            }
            if CommandLine.arguments.contains("--verify-project-chat") {
                guard !ConversationCheck.started else { return }
                ConversationCheck.started = true
                await verifyProjectChat()
                return
            }
            if CommandLine.arguments.contains("--verify-node-lifecycle") { await verifyNodeLifecycle(); return }
            if CommandLine.arguments.contains("--verify-background-search") { await verifyBackgroundSearch(); return }
            if CommandLine.arguments.contains("--verify-idle-prompt") { await verifyIdle(); return }
            if CommandLine.arguments.contains("--verify-sidebar-input") {
                await verifySidebarInput()
                return
            }
            if CommandLine.arguments.contains("--verify-window-resize") {
                await verifyWindowResize()
                return
            }
            if approvals == "Allow offline checks" {
                offline = true
                approvals = "Ask first"
            }
            let documents = FileManager.default.homeDirectoryForCurrentUser.path + "/Documents"
            func inDocuments(_ path: String) -> Bool {
                path == documents || path.hasPrefix(documents + "/")
            }
            // Own the history before reading it. A login worker may still be
            // committing a turn when the window is reopened.
            let checkHandoff = CommandLine.arguments.contains("--verify-history-handoff") && CommandLine.arguments.contains("--verify-draft-stream")
            var fixture:BotLease? = checkHandoff ? BotLease(state.history,suffix:"schedule") : nil
            var ownership = BotLease(state.history,suffix:"schedule")
            state.waitingForSchedule = ownership == nil
            while ownership == nil {
                if checkHandoff, fixture != nil {
                    state.openingDraft = "Unsent handoff check"
                    try? await Task.sleep(for:.milliseconds(650))
                    guard state.waitingForSchedule, !state.busy else { exit(44) }
                    fixture = nil
                }
                do { try await Task.sleep(for:.milliseconds(200)) } catch { return }
                ownership = BotLease(state.history,suffix:"schedule")
            }
            defer { state.windowDetached = true; withExtendedLifetime(ownership) {} }
            let returningWindow = state.windowDetached
            state.windowDetached = false
            state.waitingForSchedule = false
            if state.sessions.isEmpty || returningWindow {
                state.restore(root: inDocuments(root) ? "" : root)
                state.mode = preferredEngine
                if let active = state.active { root = active.root }
            }
            if !state.openingDraft.isEmpty {
                root = ""
                state.start(root:"")
                state.instruction = state.openingDraft
                state.openingDraft = ""
            }
            if checkHandoff {
                guard state.instruction == "Unsent handoff check", !state.waitingForSchedule, !state.busy else { exit(45) }
                print("PASS schedule handoff preserved unsent draft")
                fflush(stdout)
                exit(0)
            }
            if CommandLine.arguments.contains("--verify-private-package") || CommandLine.arguments.contains("--verify-mcp-cards") { verifyPrivatePackage() }
            let verifying = CommandLine.arguments.contains("--verify-draft-stream")
            let gameTest = verifying ? ProcessInfo.processInfo.environment["TACKHAMMER_VERIFY_GAME"] : nil
            let testResume = verifying && CommandLine.arguments.contains("--verify-stop-resume")
            var stopIssued=false, resumedPrefix="", carried=false, reopenedAt=0, reopened=false
            var previous = 0, updates = 0, tokenUpdates = 0, previousTokens = 0
            let deadline = Date().addingTimeInterval(420)
            if verifying {
                root = ""
                state.start(root:"")
                state.mode = "Automatic"
                if let prompt = gameTest {
                    guard ArtifactDraft.kind(prompt) == "game" else { exit(30) }
                    submitChat(prompt,edit:false)
                } else {
                    submitChat("Create a standalone HTML page with a large heading and a button that switches between dark and light themes.",edit:false)
                }
            }
            // Let the GUI own scheduling only while its timer is mounted.
            var scheduler = BotLease(state.botsFile, suffix:"foreground")
            defer { withExtendedLifetime(scheduler) {} }
            var nextTimerCheck = Date.distantPast
            while !Task.isCancelled {
                if !verifying && Date() >= nextTimerCheck {
                    nextTimerCheck = Date().addingTimeInterval(1)
                    if scheduler == nil { scheduler = BotLease(state.botsFile, suffix:"foreground") }
                    if let target = BotNotificationDelegate.shared.pending, !state.busy,
                       !state.settingsOpen, state.panel == nil {
                        BotNotificationDelegate.shared.pending = nil
                        state.loadBots()
                        state.botEditor.requested = target
                        openBots()
                    }
                    browsers.refresh()
                    if !state.busy && state.instruction.isEmpty && state.sideDraft.isEmpty { recoverInterruptedJob() }
                    if !state.queued.isEmpty { drainQueue() }
                    deliverScheduled()
                    digestIfIdle()
                }
                revealDraftIfAvailable()
                if !state.streamsReply { refreshLiveReply() }
                if verifying {
                    let tokens = state.sample?.tokens ?? 0
                    if state.busy, browser.shown, state.tab == .files, state.liveDraft,
                       NSApp.windows.contains(where: { $0.isVisible }),
                       LiveSource.displayed != previous {
                        previous = LiveSource.displayed
                        updates += 1
                        if tokens > previousTokens { tokenUpdates += 1 }
                        previousTokens = tokens
                        print("visible draft",updates,previous,"tokens",tokens,"rate",state.sample?.tps ?? 0)
                        fflush(stdout)
                    }
                    if testResume && carried && state.busy && updates >= 3 && !reopened {
                        if reopenedAt == 0 {
                            reopenedAt = previous
                            closeTab(.files)
                            state.openTab(.launcher)
                            browser.shown = true
                        } else if state.tab == .launcher {
                            openFiles()
                            guard state.tab == .files, files.following, !files.writing.isEmpty,
                                  files.selected == files.writing, files.drafts[files.selected] != nil else { exit(76) }
                        } else if previous > reopenedAt && state.tab == .files {
                            reopened = true
                            print("Reopened Files while streaming",reopenedAt,"to",previous)
                        }
                    }
                    if testResume {
                        if !stopIssued, updates>=2, state.busy,
                           let source=ArtifactContinuation.read(state.draftDirectory)?["text"], source.count>=90 {
                            stopIssued=true
                            stopTurn()
                            stopTurn()
                            print("Requested stop twice during file generation")
                        }
                        if !state.busy && stopIssued && resumedPrefix.isEmpty {
                            let originalSession=state.session
                            state.restore(root:root)
                            guard state.session==originalSession, let last=state.active?.turns.last,
                                  let saved=last.resumable(in:root), let source=saved.draft?["text"], !source.isEmpty,
                                  last.resumable(in:root+"/different")==nil,
                                  (state.active?.artifacts ?? []).isEmpty,
                                  !FileManager.default.fileExists(atPath:state.draftDirectory.path),
                                  ["continue","Resume it","Keep going!","please finish that"].allSatisfy(ArtifactContinuation.requested),
                                  ["continue to explain","cancel","continue and publish","no","new project"].allSatisfy({ !ArtifactContinuation.requested($0) }) else {
                                print("Checkpoint failed",state.active?.turns.last?.result?.answer ?? "-");exit(74)
                            }
                            print("Restored",source.utf8.count,"bytes from session history")
                            resumedPrefix=source
                            updates=0; tokenUpdates=0; previousTokens=0; previous=0
                            state.instruction="continue"
                            run()
                            continue
                        }
                        if !carried && !resumedPrefix.isEmpty,
                           let draft=ArtifactContinuation.read(state.draftDirectory)?["text"],
                           draft.hasPrefix(resumedPrefix) && draft.count>resumedPrefix.count {
                            print("Stream continued from saved prefix")
                            carried=true
                        }
                    }
                    if Date() >= deadline || (!state.busy && !state.generating && state.active?.turns.last != nil) {
                        let result = state.active?.turns.last?.result
                        let clean = !state.liveDraft && !FileManager.default.fileExists(atPath:state.draftDirectory.path)
                        let complete = result?.artifact != nil || !(state.active?.artifacts ?? []).isEmpty
                        if gameTest != nil && complete && !ArtifactPreview.verifiedGame && Date() < deadline {
                            try? await Task.sleep(for:.milliseconds(100))
                            continue
                        }
                        if testResume {
                            guard carried, reopened, state.active?.turns.count==2, state.active?.artifacts?.count==1,
                                  let last=state.active?.turns.last,last.resumable(in:root)==nil,
                                  let artifact=state.active?.artifacts?.first, let file=try? artifact.readFile(in:root),
                                  !file.source.isEmpty, artifact.versions.count==1 else {
                                print("Resume failed",carried,result?.error ?? "-");exit(75)
                            }
                            print("One completed file",file.source.utf8.count,"bytes")
                        }
                        if gameTest != nil {
                            print("Three.js preview",ArtifactPreview.verifiedGame)
                            guard ArtifactPreview.verifiedGame else { print(result?.error ?? "No game preview");exit(31) }
                        }
                        print("updates",updates,"token updates",tokenUpdates,"cleanup",clean,"artifact",complete,"route",result?.route ?? "-", "error",result?.error ?? "-")
                        fflush(stdout)
                        exit(updates >= 2 && tokenUpdates >= 2 && clean && complete && !state.busy && result?.error == nil ? 0 : 2)
                    }
                }
                try? await Task.sleep(for: .milliseconds(220))
            }
    }

    var body: some View {
        workspace
        .environment(\.presentGallery) { state.gallery = $0 }
        .disabled(state.settingsOpen || state.gallery != nil)
        .accessibilityHidden(state.settingsOpen || state.gallery != nil)
        .overlay {
            if let gallery = state.gallery {
                GalleryOverlay(gallery:gallery,move:{ state.gallery?.move($0) },close:{ state.gallery = nil })
            } else if state.settingsOpen { storageSettings }
        }
        .sheet(isPresented: $state.composingMail) {
            EmailComposer(initial: state.instruction) { command in
                state.instruction = ""
                submitChat(command, edit: false)
            }
        }
        .sheet(item:$media.jump) { PDFReader(jump:$0,history:state.history) }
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
                    message:"“\(item.title)” and its history will be deleted. Its private session folder will move to Trash unless another chat uses it. Project folders stay in place.",
                    action:"Delete Session") {
                    if state.session == item.id { endTerminal() }
                    state.delete(item,protected:[worktreeFolder])
                    if let active = state.active { root = active.root }
                }
            }
        }
        .confirmationDialog("Send this query to " + state.lookupProvider + "?", isPresented: $state.confirmWeb, titleVisibility:.visible, presenting: state.webQuery) { query in
            Button("Look up") { searchWeb(query) }
            if state.scheduledOwner == nil && state.searchOwner == state.session && online && approvals != "Preview only" {
                Button(ServerBookmark.sessionOption) {
                    guard state.searchOwner==state.session, state.webQuery==query, state.webTurn != nil else { return }
                    state.searchGrants[state.session,default:[]].insert(state.searchScope)
                    searchWeb(query)
                }
                Button(WebPermissions.everywhere) {
                    guard state.searchOwner==state.session, state.webQuery==query, state.webTurn != nil,
                          state.scheduledOwner == nil, online, approvals != "Preview only" else { return }
                    WebPermissions.remember(["search", state.searchScope])
                    searchWeb(query)
                }
            }
            Button("Cancel", role: .cancel) { cancelLookup() }
        } message: { query in Text(query+"\n\nSession access includes future searches with this provider in this chat. Everywhere allows this provider across chats and restarts. Reset in Permissions.") }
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
                    if state.canBrowseChats, let first = state.matches.first, let item = state.sessions.first(where: { $0.id == first }) {
                        state.select(item)
                        root = item.root
                        closeSearch()
                    }
                }
            Button(action:closeSearch) { Image(systemName:"xmark.circle.fill").foregroundStyle(.secondary) }
                .buttonStyle(.plain).accessibilityLabel("Close search")
        }.modifier(RailSearch())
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
            Text(found.isEmpty ? "No matching sessions" : "Sessions · \(found.count)").modifier(RailHeading())
            ForEach(found) { item in
                VStack(alignment:.leading,spacing:1) {
                    sessionRow(item)
                    let folder = item.root.isEmpty ? "Recents" : URL(fileURLWithPath:item.root).lastPathComponent
                    Text((item.archived == true ? "Archived · " : "") + folder)
                        .lineLimit(1).font(.caption).foregroundStyle(.secondary).padding(.leading,RailStyle.inset)
                }
            }
        }
    }

    private func sidebar(compact: Bool) -> some View {
        VStack(spacing:0) {
            navigationControls(compact:compact).padding(.leading,86).padding(.trailing,12).frame(height:headerHeight)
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
        VStack(alignment:.leading,spacing:2) {
            if state.searchingSessions {
                sessionSearch
            } else {
                HStack(spacing:4) {
                    Button { root = ""; state.start(root:"") } label: {
                        RailLabel(title:"New chat",icon:"square.and.pencil")
                    }.buttonStyle(.plain).keyboardShortcut("n",modifiers:[.command,.shift]).disabled(!state.canBrowseChats)
                    audioMenu
                    Button { state.searchingSessions = true } label: {
                        Image(systemName:"magnifyingglass").frame(width:26,height:26).contentShape(Rectangle())
                    }.buttonStyle(.plain).foregroundStyle(.secondary).help("Search sessions (⇧⌘F)")
                        .accessibilityLabel("Search sessions").keyboardShortcut("f",modifiers:[.command,.shift])
                }
            }
            Button {
                state.narrowSidebar = false
                state.panel = state.panel == .scheduled ? nil : .scheduled
            } label: {
                RailLabel(title:"Scheduled",icon:"calendar.badge.clock")
                    .background(RoundedRectangle(cornerRadius:8).fill(Color.primary.opacity(state.panel == .scheduled ? 0.08 : 0)))
            }.buttonStyle(.plain).help("Manage scheduled follow-ups")
                .keyboardShortcut("j",modifiers:[.command,.shift])
            Button {
                state.narrowSidebar=false
                state.panel = state.panel == .work ? nil : .work
            } label: {
                RailLabel(title:"Project work",icon:"checklist")
                    .background(RoundedRectangle(cornerRadius:8).fill(Color.primary.opacity(state.panel == .work ? 0.08 : 0)))
            }.buttonStyle(.plain).help("Tasks and open design feedback").disabled(state.active == nil)
            Button(action:openBots) {
                RailLabel(title:"Bots",icon:"person.2")
            }.buttonStyle(.plain).help("Chat with bots and manage their routines").disabled(state.busy)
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
                monitor
            }
        }.font(RailStyle.text).padding(.horizontal,10).padding(.vertical,13).background(rail)
    }

    private var sessionGroups: some View {
        LazyVStack(alignment: .leading, spacing: 2) {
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
                Text("Recents").modifier(RailHeading())
                ForEach(recent) { sessionRow($0) }
            }
            let archived = state.sessions.filter { $0.archived == true }
            if !archived.isEmpty {
                sectionButton("Archive (\(archived.count))", $state.showArchive)
                if state.showArchive { ForEach(archived) { sessionRow($0) } }
            }
        }
    }

    private var storageSettings: some View {
        HStack(spacing:0) {
            SettingsTabs(selection:$state.settingsSection,name:profileName) { state.settingsOpen = false }
            VStack(alignment:.leading,spacing:10) {
                Text(SettingsTabs.title(state.settingsSection)).font(.system(size:26,weight:.regular))
                Text(SettingsTabs.details[state.settingsSection] ?? "").font(.system(size:15)).foregroundStyle(.secondary)
                Group {
                    switch state.settingsSection {
                    case "Accessibility": ReadingSettings()
                    case "General","Profile","Memory","Runtime":
                        ScrollView {
                            VStack(alignment:.leading,spacing:18) {
                                switch state.settingsSection {
                                case "General": generalSettings
                                case "Runtime": runtimeSettings
                                case "Profile":
                                    Text("About you").font(.headline)
                                    Divider()
                                    HStack {
                                        Text("What should I call you?")
                                        Spacer()
                                        TextField("Name (optional)",text:$profileName).textFieldStyle(.roundedBorder)
                                            .frame(maxWidth:220).onChange(of:profileName) { _,v in profileName = String(v.prefix(60)) }
                                    }
                                default: memorySettings
                                }
                            }.padding(4).frame(maxWidth:.infinity,alignment:.leading)
                        }
                    default:
                ExtensionSettings(canManageSkills:approvals != "Preview only" && !state.busy,section:state.settingsSection,canUseTools:online && !state.busy,runtime:bundledRuntime,
                    install:{
                        state.settingsOpen = false
                        DispatchQueue.main.async { installProfile() }
                    },connect:{ command in
                        state.settingsOpen = false
                        submitMCP(command)
                    },excluded:$excludedRoles,inspect:{ command,done in
                        guard !state.busy, online, approvals != "Preview only" else {
                            done("Enable network and tool permissions to continue."); return
                        }
                        perform(EditRequest(root:"",relative:"",instruction:command,mode:"",needle:"",replacement:"",operation:"mcp",mcp_settings:true)) {
                            done($0.error ?? $0.answer ?? "No response")
                        }
                    })
                    }
                }.id(state.settingsSection).padding(.top,28)
            }.padding(.horizontal,32).padding(.top,66).padding(.bottom,22)
                .frame(maxWidth:840,maxHeight:.infinity,alignment:.topLeading)
                .frame(maxWidth:.infinity)
                .background(Color(nsColor:.textBackgroundColor),in:RoundedRectangle(cornerRadius:15))
        }.background(Color.primary.opacity(0.055))
            .background(Color(nsColor:.textBackgroundColor))
            .overlay {
                if let prompt=state.question {
                    ZStack {
                        Color.black.opacity(0.18)
                        questionCard(prompt).frame(maxWidth:540,maxHeight:480).padding(24)
                    }
                }
            }
            .onExitCommand { if state.question != nil { state.reply(nil) } else { state.settingsOpen = false } }
    }

    private func settingSwitch(_ title:String, _ value:Binding<Bool>) -> some View {
        HStack {
            Text(title)
            Spacer()
            Toggle(title,isOn:value).labelsHidden().toggleStyle(.switch).controlSize(.small)
        }
    }

    @ViewBuilder private var memorySettings: some View {
        settingSwitch("Remember preferences and accepted code style",$memoryEnabled)
        Text("When idle, Tackhammer looks for lasting preferences in your messages on this Mac. Turn this off to pause learning and recall. Your profile name stays available.").foregroundStyle(.secondary)
        Divider()
        settingSwitch("Use related chats in the same project",$projectRecall).disabled(!memoryEnabled)
        settingSwitch("Suggest the next prompt from this chat",$idleSuggestions).disabled(!memoryEnabled)
        Text("Suggestions stay on this Mac. Press Tab to edit one or Escape to dismiss it. Suggestions clear when you quit.").foregroundStyle(.secondary)
        Text("Saved memories").font(.headline).padding(.top,12)
        let facts = LocalFact.read(localFacts)
        if facts.isEmpty && personalNotes.isEmpty {
            Text("No memories yet. Try saying “I prefer short answers.”").foregroundStyle(.secondary)
        }
        if !personalNotes.isEmpty {
            HStack { Text(personalNotes); Spacer(); Button("Forget notes") { state.invalidateDigest(); personalNotes = "" } }
        }
        ForEach(facts) { fact in
            Divider()
            HStack {
                VStack(alignment:.leading,spacing:5) {
                    Text(fact.text)
                    Text(fact.project.map { URL(fileURLWithPath:$0).lastPathComponent } ?? "All chats").foregroundStyle(.secondary).help(fact.project ?? "All chats")
                }
                Spacer()
                Button("Forget") {
                    state.invalidateDigest()
                    if let data = try? JSONEncoder().encode(facts.filter { $0.id != fact.id }) { localFacts = data }
                }.accessibilityLabel("Forget " + fact.text)
            }
        }
    }

    @ViewBuilder private var generalSettings: some View {
            Text("Permissions").font(.headline)
            Divider()
            HStack { Text("Action approval"); Spacer(); Text(approvals).foregroundStyle(.secondary); approvalPicker(inSettings:true) }
            settingSwitch("Offline Mode",$offline).disabled(state.busy || approvals == "Preview only")
            Text(online ? "The VM can use the network. Web searches and MCP are available." : "Network access is off. Local models and offline tools stay available.").foregroundStyle(.secondary)
            Text("Projects").font(.headline).padding(.top,16)
            Divider()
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
            SessionCleanup(state:state,protected:[worktreeFolder,root,shell.workspace ?? ""])
            if !worktreeFolder.isEmpty {
                Button("Ask each time") { worktreeFolder = ""; state.storageError = "" }.buttonStyle(.link)
            }
            if !state.storageError.isEmpty { Text(state.storageError).foregroundStyle(.red) }
    }

    private var runtimeSettings: some View {
        VStack(alignment:.leading,spacing:16) {
            Text("Provider").font(.headline)
            Divider()
            HStack {
                Label("Tackhammer",systemImage:"cpu")
                Spacer()
                Text(runtime.isEmpty ? "Missing runtime" : "Built in · On this Mac").foregroundStyle(.secondary)
            }
            Text("Upstream gateways").font(.headline).padding(.top,12)
            Divider()
            Text("This build runs inference locally. Upstream gateways are unavailable.").foregroundStyle(.secondary)
            Text("Installed components").font(.headline).padding(.top,12)
            Divider()
            if runtime.isEmpty {
                Text("Runtime missing. Install the portable build.").foregroundStyle(.secondary)
            } else {
                if downloads.enabled {
                    HStack {
                        Text(offline && !downloads.complete ? "Offline · downloads paused" : downloads.status).font(.callout)
                        Spacer()
                        if downloads.running {
                            Button("Pause") { downloads.pause() }
                        } else if !downloads.complete {
                            Button("Resume") { downloads.start(offline:offline,automatic:false) }.disabled(offline)
                        }
                    }
                    if downloads.running { ProgressView(value:downloads.progress) }
                }
                ForEach(RuntimeCheckpoint.inventory(bundledRuntime)) { model in
                    runtimeRow(model.name,model.icon,model.files)
                }
                runtimeRow("Qwen3 · 0.6B · Tasks", "bolt.horizontal", ["model-fast/model.safetensors"])
                runtimeRow("Qwen3 · 4B · Specialists", "brain", ["model/model.safetensors"])
                runtimeRow("Semantic search", "magnifyingglass", ["workbench/embedding/model.safetensors"])
                let layers = SpecialistGroup.installed(bundledRuntime).flatMap(\.layers)
                HStack {
                    Label("LoRA adapters",systemImage:"square.stack.3d.up")
                    Spacer()
                    Text("\(layers.count) · " + ByteCountFormatter.string(fromByteCount:Int64(layers.reduce(0){$0+$1.bytes}),countStyle:.file)).foregroundStyle(.secondary)
                }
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
            try? downloads.file(path).resourceValues(forKeys: [.fileSizeKey]).fileSize
        }
        let size = ByteCountFormatter.string(fromByteCount: Int64(sizes.reduce(0,+)), countStyle: .file)
        return HStack(spacing:8) {
            Image(systemName: icon).foregroundStyle(.secondary).frame(width: 24)
            Text(name)
            Spacer()
            if files.isEmpty || sizes.count < files.count {
                if downloads.enabled && files.first?.hasPrefix("model") == true { Text("Pending").foregroundStyle(.secondary) }
                else { Text("Incomplete").foregroundStyle(.orange) }
            }
            else { Text(check ? "Included" : (count ? "\(sizes.count) · " : "") + size).foregroundStyle(.secondary) }
        }
    }

    @ViewBuilder private var projectActions: some View {
        Button("Git status") { gitCommand("/status") }
        Button("Review staged and unstaged diff") { gitCommand("/diff") }
        Button("Recent commits") { gitCommand("/log") }
        Divider()
        Button("Coding tasks…") { state.showingCodingTasks=true }.disabled(runtime.isEmpty || root.isEmpty)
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
            }.modifier(RailHeading())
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
                        RailLabel(title:name,icon:closed ? "folder" : "folder.fill",folder:true)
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
                        if path != root && isNewChat {
                            switchProject(path)
                        } else {
                            root = path
                            state.collapsed.remove(path)
                            state.start(root: path)
                        }
                    } label: { sidebarPlus }.help("New session in this project")
                }.buttonStyle(.plain).disabled(state.busy)
                if !state.collapsed.contains(path) {
                    ForEach((groups[path] ?? []).filter { $0.pinned != true }) { sessionRow($0, indent: RailStyle.indent) }
                }
            }
        }
    }

    private func openRelated(_ item:EditSession) {
        guard !state.busy, !state.sideBusy, item.archived != true, item.root == state.active?.root else { return }
        state.details = false
        state.select(item)
        root = item.root
        if state.searchingSessions { closeSearch() }
    }

    private func sessionRow(_ item: EditSession, indent: CGFloat = 0) -> some View {
        let hovered = state.hoveredSession == item.id
        let selected = item.id == state.session && state.panel == nil
        let needsInput = state.needsInput(item)
        let pinned = item.pinned == true
        let pinLabel = pinned ? "Unpin session" : "Pin session"
        return HStack(spacing: 0) {
            Button {
                state.select(item)
                root = item.root
                if state.searchingSessions { closeSearch() }
            } label: {
                Text(item.title).lineLimit(1)
                    .padding(.leading, RailStyle.inset + indent)
                    .frame(maxWidth: .infinity, minHeight: RailStyle.height, alignment: .leading)
                    .contentShape(Rectangle())
            }.disabled(!state.canBrowseChats).help(item.title)
            if let page = browsers.sounding(item.id) { page.audioButton }
            if needsInput {
                Text("Needs input")
                    .font(.system(size: 11, weight: .medium))
                    .foregroundStyle(TackPalette.action)
                    .padding(.horizontal, 8).padding(.vertical, 3)
                    .background(TackPalette.action.opacity(0.13), in: Capsule())
                    .fixedSize()
                    .padding(.horizontal, 3)
                    .accessibilityLabel("Needs input for " + item.title)
                    .help("This chat is waiting for your response")
                    .onAppear { if CommandLine.arguments.contains("--verify-sidebar-input") { state.visibleInputBadges.insert(item.id) } }
                    .onDisappear { if CommandLine.arguments.contains("--verify-sidebar-input") { state.visibleInputBadges.remove(item.id) } }
            } else if item.id == state.workOwner && state.busy {
                ProgressView().controlSize(.small).frame(width:26,height:28)
                    .accessibilityLabel(state.sideBusy ? "Side chat working" : "Chat working")
            } else if state.queued.contains(where: { $0.session == item.id }) {
                Image(systemName:state.pausedQueues.contains(item.id) ? "pause.circle" : "clock")
                    .foregroundStyle(.secondary).help(state.pausedQueues.contains(item.id) ? "Paused" : "Queued")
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
        .modifier(RailSelection(selected:selected,hovered:hovered))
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
        }.disabled(state.busy || state.sideBusy)
    }

    private let headerHeight: CGFloat = 32
    private let headerControl: CGFloat = 26

    private func headerIcon(_ name: String) -> some View {
        Image(systemName: name).font(.system(size: 14, weight: .regular))
            .frame(width: headerControl, height: headerControl).contentShape(Rectangle())
    }

    private func navigationControls(compact: Bool) -> some View {
        HStack(spacing:4) {
            Button { if compact { state.narrowSidebar.toggle() } else { state.sidebar.toggle() } } label: { headerIcon("sidebar.left") }
                .buttonStyle(.plain).foregroundStyle(.secondary).help("Toggle sessions")
            Spacer(minLength:0)
            HStack(spacing: 0) {
                Button { if state.panel != nil { state.panel = nil } else { state.navigate(back: true) } } label: { headerIcon("chevron.left") }
                    .disabled(state.panel == nil && (state.busy || state.backStack.isEmpty))
                    .keyboardShortcut("[", modifiers: .command)
                    .accessibilityLabel("Back to previous session").help("Back to previous session (⌘[)")
                Button { state.navigate(back: false) } label: { headerIcon("chevron.right") }
                    .disabled(state.busy || state.forwardStack.isEmpty)
                    .keyboardShortcut("]", modifiers: .command)
                    .accessibilityLabel("Forward to next session").help("Forward to next session (⌘])")
            }.buttonStyle(.plain).foregroundStyle(.secondary)
        }
    }

    private func toolbar(_ layout: ChatLayout) -> some View {
        HStack(spacing:6) {
            if !layout.docked && !layout.overlay {
                navigationControls(compact:layout.compact).frame(width:94).padding(.leading,70)
            }
            Menu {
                if let item = state.active { sessionActions(item) }
                if !root.isEmpty { Divider(); projectActions }
            } label: {
                HStack(spacing:6) {
                    if isNewChat && state.active?.customTitle == nil {
                        Image(systemName:"ellipsis").frame(width:26,height:26)
                            .foregroundStyle(.secondary).accessibilityLabel("Session actions")
                    } else {
                        Text(state.active?.title ?? "New session").font(.system(size:14,weight:.medium)).lineLimit(1)
                        Image(systemName:"chevron.down").font(.caption2)
                    }
                }
            }.menuStyle(.button).buttonStyle(.plain).menuIndicator(.hidden).foregroundStyle(.primary).disabled(state.busy)
                .help(root.isEmpty ? "Session actions" : project + " · Session and project actions")
            Spacer(minLength: 4)
            Button { state.details.toggle() } label: { headerIcon("list.bullet") }
                .buttonStyle(.plain).help("Session details")
                .popover(isPresented:$state.details,arrowEdge:.bottom) { details }
            if state.liveDraft && (!browser.shown || state.tab != .files) {
                Button { openFiles() } label: { headerIcon("doc.text") }
                    .buttonStyle(.plain).help("Follow file generation")
            }
            if !browser.shown && !state.inspector {
                Button { browser.shown = true } label: { headerIcon("sidebar.right") }
                    .buttonStyle(.plain).help("Open side pane")
            }
        }.padding(.horizontal, 16).frame(height: headerHeight)
    }

    private var monitor: some View {
        let rate = state.busy ? state.sample?.liveRate : nil
        let status = state.busy ? ActivitySummary.current(state.events.last ?? "Working") : "Idle"
        let waiting = state.question != nil
        return Button {
            state.pinMonitor.toggle()
            state.showMonitor = state.pinMonitor
        } label: {
            InferencePulse(busy:state.busy,waiting:waiting,tokens:state.sample?.tokens,stage:status)
                .frame(width:32,height:30).contentShape(Rectangle())
        }
        .buttonStyle(.plain)
        .accessibilityLabel("Inference monitor")
        .accessibilityValue(rate ?? (waiting ? "Waiting" : status))
        .onHover { hovering in if !state.pinMonitor { state.showMonitor = hovering } }
        .onChange(of:state.showMonitor) { _,shown in if !shown { state.pinMonitor = false } }
        .onDisappear { state.pinMonitor = false; state.showMonitor = false }
        .popover(isPresented: $state.showMonitor, arrowEdge: .top) {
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
                let pending = RequestTokens(sample: state.metering ? state.sample : nil)
                let counts = TokenTotals.read(tokenTotals).current(adding: pending.total)
                Text("Input + output across local model calls").font(.caption).foregroundStyle(.secondary)
                monitorRow("Lifetime tokens", counts.lifetime.formatted())
                monitorRow("Monthly tokens", counts.month.formatted())
                monitorRow("Weekly tokens", counts.week.formatted())
                monitorRow("Daily tokens", counts.day.formatted())
                monitorRow("Estimated saved",String(format:"$%.4f",estimatedAPIUSD + Self.estimatedCost(input:pending.input,output:pending.output)))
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
                    ForEach(state.active?.turns ?? []) { turn in
                        conversation(turn).id(turn.id)
                    }
                    if let error = state.error { Label(error, systemImage: "exclamationmark.circle").foregroundStyle(.orange) }
                    Color.clear.frame(height: 1).id("bottom")
                }.frame(maxWidth: 810).padding(.horizontal, 27).padding(.vertical, 26)
                    .frame(maxWidth: .infinity)
            }
            .onChange(of: state.active?.turns.last?.steeringNotes?.count) { _, _ in proxy.scrollTo("bottom", anchor: .bottom) }
            .onChange(of: state.active?.turns.count) { _, _ in proxy.scrollTo("bottom", anchor: .bottom) }
            .onChange(of: state.busy) { _, _ in proxy.scrollTo("bottom", anchor: .bottom) }
            .onChange(of: state.workOwner == state.session ? state.sample?.partial : nil) { _, _ in proxy.scrollTo("bottom", anchor: .bottom) }
        }
    }

    // Keep the composer docked for split views, pending work and errors.
    private var isNewChat: Bool {
        state.active?.turns.isEmpty != false && pendingMessages.isEmpty &&
        state.error == nil && state.question == nil && !browser.shown &&
        !state.inspector && !state.liveDraft && state.mode != "Literal"
    }

    private var newChatProject: some View {
        Button {
            if root.isEmpty {
                let owner = state.session
                pickFolder { folder in
                    guard owner == state.session, isNewChat, !state.busy else { return }
                    switchProject(folder.path)
                }
            } else {
                NSWorkspace.shared.open(URL(fileURLWithPath: root, isDirectory: true))
            }
        } label: {
            HStack(spacing: 6) {
                Image(systemName: "folder").font(.system(size: 14))
                Text(root.isEmpty ? "Project" : project)
                    .lineLimit(1).truncationMode(.middle)
            }.frame(maxWidth: 170, alignment: .leading).frame(height: 30)
        }
        .buttonStyle(.plain)
        .disabled(root.isEmpty && state.busy)
        .help(root.isEmpty ? "Choose project folder" : "Open " + root + " in Finder")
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
                    if let clip = turn.recording {
                        ClipCard(clip:clip) { clips.playback = Playback(clip:clip,second:$0) }
                    }
                    if let picture = turn.picture, turn.result?.image_seed == nil {
                        ChatPictureCard(picture:picture,history:state.history) { showPicture(picture) }
                    }
                    TranscriptText(text: turn.originalPrompt ?? turn.prompt, root: root, canSave: false)
                    if !turn.path.isEmpty { Label(turn.path, systemImage: "doc").font(.caption).foregroundStyle(.secondary) }
                }.padding(13).background(.primary.opacity(0.085), in: RoundedRectangle(cornerRadius: 18))
            }
            ForEach(turn.steeringNotes ?? []) { note in
                HStack {
                    Spacer(minLength:36)
                    TranscriptText(text:note.instruction,root:root,canSave:false)
                        .padding(13).background(.primary.opacity(0.085),in:RoundedRectangle(cornerRadius:18))
                }
            }
            if let result = turn.result {
                if let error = result.error {
                    Label(error, systemImage: "exclamationmark.circle").foregroundStyle(.orange).textSelection(.enabled)
                } else if let id = result.artifactID, let work = state.active?.artifacts?.first(where:{ $0.id == id }) {
                    if ArtifactDraft.inlineFormats.contains(work.format), let version=work.versions.first(where:{$0.id==result.diagramVersion}) ?? work.versions.last {
                        ChatDiagramCard(version:version,history:state.history,title:work.name ?? work.title) { showArtifact(id) }
                    } else {
                    Button { showArtifact(id) } label: {
                        HStack(spacing:8) {
                            FileBadge(path:work.name ?? "document")
                            Text(work.name ?? (["docx","pdf"].contains(work.format) ? work.title+"."+work.format : "Save to Files…")).lineLimit(1).truncationMode(.middle)
                            Image(systemName:"arrow.up.right").font(.caption).foregroundStyle(.secondary)
                        }.padding(.horizontal,10).padding(.vertical,7).background(surface,in:RoundedRectangle(cornerRadius:9))
                    }.buttonStyle(.plain).help(work.name ?? work.title)
                    }
                    if ["docx","pdf"].contains(work.format), let version=work.versions.last {
                        Button("Save a copy…") {
                            do { ResponseDocument.save(try version.load(state.history).source,word:work.format=="docx") }
                            catch { state.error=error.localizedDescription }
                        }.buttonStyle(.plain).foregroundStyle(.secondary)
                    }
                    if work.format=="cjs", let summary=result.visibleAnswer {
                        Text(verbatim:summary).foregroundStyle(.secondary).textSelection(.enabled)
                    }
                } else if let answer = result.visibleAnswer {
                    VStack(alignment: .leading, spacing: 8) {
                        if let points = result.chart, !points.isEmpty { TablePlot(points:points) }
                        if let seed = result.image_seed, let picture = turn.picture {
                            ChatPictureCard(picture:picture,history:state.history) { showPicture(picture) }
                            HStack {
                                Button { submitChat(result.image_prompt.map { "/image " + $0 } ?? turn.prompt,edit:false) } label: {
                                    Label("Make another",systemImage:"arrow.clockwise")
                                }.disabled(state.busy)
                                Text("512 × 512 · RE5").foregroundStyle(.secondary)
                                    .help([result.image_settings ?? "", "Seed \(String(seed))"].filter { !$0.isEmpty }.joined(separator:" · "))
                            }.font(.caption)
                        }
                        if let card=result.mcp_card { mcpResultCard(card) }
                        else if result.route == "Browser · MCP" {
                            Text(verbatim:answer).textSelection(.enabled).fixedSize(horizontal:false,vertical:true)
                        } else if result.route == "Local workspace tool" || result.route?.hasPrefix("Tool LoRA") == true || result.route?.contains("Bash") == true {
                            CodePanel(language: String(turn.prompt.prefix(42)), code: answer, root: root, complete: false)
                        } else {
                            answerText(answer,turn:turn)
                        recordingSources(turn)
                        }
                        if turn.recording != nil || result.image_seed != nil {
                            Button { importArtifact(turn) } label: { Label(turn.recording != nil ? "Save transcript to Files" : "Save image to Files",systemImage:"square.stack") }.buttonStyle(.link)
                        }
                        if memoryEnabled, projectRecall, let ids = result.memory_sources, !ids.isEmpty {
                            let chats = state.memoryLinks(sources:ids)
                            if !chats.isEmpty {
                                Menu {
                                    ForEach(chats) { chat in
                                        Button(chat.title) { openRelated(chat) }
                                    }
                                } label: {
                                    Label(chats.count == 1 ? "1 related chat" : "\(chats.count) related chats",systemImage:"link")
                                }.menuStyle(.borderlessButton).fixedSize().font(.caption).foregroundStyle(.secondary)
                                    .help("Open a chat included in this answer’s context").disabled(state.busy || state.sideBusy)
                            }
                        }
                        if result.truncated == true && result.route?.hasSuffix(" · draft") != true {
                            Label("Partial reply", systemImage: "text.append")
                                .font(.caption).foregroundStyle(.secondary)
                        }
                        if state.active?.turns.last?.id == turn.id, let checkpoint=turn.resumable(in:root) {
                            Button(checkpoint.draft == nil ? "Retry creation" : "Resume draft") {
                                submitChat("Continue",edit:false)
                            }.disabled(state.busy || hasFile || state.mode=="Literal")
                        } else if result.route == "Interrupted" && state.active?.turns.last?.id == turn.id {
                            if let directory = turn.interruptedDrafts {
                                Button("Show unfinished files in Finder") {
                                    NSWorkspace.shared.activateFileViewerSelecting([directory])
                                }
                            }
                            Button("Restore request to composer") {
                                guard state.instruction.isEmpty else { return }
                                state.instruction = turn.prompt
                            }.disabled(state.busy || !state.instruction.isEmpty)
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
                        resultLinks(result)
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
                                Text("+\(added)").foregroundStyle(TackPalette.success)
                                Text("−\(removed)").foregroundStyle(.red)
                                Text(result.validation ?? "Patch ready").foregroundStyle(.secondary)
                            }.font(.caption)
                        }
                        Spacer()
                        Button("Review patch") {
                            reviewPatch(result, path:turn.path)
                        }.buttonStyle(.bordered).disabled(state.busy)
                    }.padding(12).background(surface, in: RoundedRectangle(cornerRadius: 12))
                        .overlay(RoundedRectangle(cornerRadius: 12).strokeBorder(.primary.opacity(0.09)))
                }
                if result.artifactID == nil { replyActions(turn,result:result,side:false) }
            } else if state.busy && !state.sideBusy && state.workOwner == state.session && state.active?.turns.last?.id == turn.id {
                liveReply(showText: turn.path.isEmpty)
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
                if let answer=result.visibleAnswer,!answer.isEmpty {
                    Menu {
                        if let draft=result.email_draft, let html=result.email_html {
                            Button("Preview in browser") { showEmail(html) }
                            Button("Save email draft…") { ResponseDocument.export(draft,ext:"eml") }
                            Button("Save HTML…") { ResponseDocument.export(Data(html.utf8),ext:"html") }
                            Button("Copy HTML") {
                                NSPasteboard.general.clearContents()
                                NSPasteboard.general.setString(html,forType:.string)
                            }
                            Divider()
                        }
                        Button("Save PDF…") { ResponseDocument.save(answer,word:false) }
                        Button("Save Word document…") { ResponseDocument.save(answer,word:true) }
                    } label: { Image(systemName:"square.and.arrow.down").frame(width:24,height:24) }
                    .menuStyle(.borderlessButton).menuIndicator(.hidden).fixedSize().help("Export document").accessibilityLabel("Export document")
                }
                if result.hasDetails {
                    activityTrail(result.activity ?? [],result:result)
                }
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

    private func showEmail(_ html: String) {
        state.inspector = false
        browser.emailPreview = html
        state.openTab(.web)
        browser.pageOpen = true
        browser.shown = true
    }

    private func mcpResultCard(_ card:MCPResult) -> some View {
        MCPResultCard(result:card,canOpen:online && !state.busy) { url in
            guard online, !state.busy, Browser.allowed(url) else { return }
            showBrowser()
            browser.address=url.absoluteString
            browser.go()
        }
    }

    private func showBrowser() {
        guard online else { return }
        browser.emailPreview = nil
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

    @ViewBuilder private func questionCard(_ prompt: StudioQuestion) -> some View {
        if let review=prompt.mcp_review, let id=prompt.reviewID {
            let remember=prompt.options.contains("Always allow") ?
                (review.repeatLabel ?? "Always allow this read on this server, including future inputs") : nil
            MCPApprovalCard(review:review,origin:prompt.source,workflow:prompt.workflow,taskAllowed:prompt.options.contains("Allow and monitor"),rememberLabel:remember,sessionAllowed:prompt.options.contains(ServerBookmark.sessionOption)) { choice in
                if state.question?.reviewID==id { state.reply(choice) }
            }.id(id)
        } else {
            standardQuestion(prompt)
        }
    }

    private func standardQuestion(_ prompt: StudioQuestion) -> some View {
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

    private func tracePresentation(_ label:String) {
        if CommandLine.arguments.contains("--verify-turns"), ProcessInfo.processInfo.environment["TACKHAMMER_VERIFY_LANES"] != nil {
            print("presented", state.sideBusy ? "side" : "main",label)
            fflush(stdout)
        }
    }

    @ViewBuilder
    private func revisionStatus(side: Bool) -> some View {
        if state.streamsReply, state.busy, state.sideBusy == side, state.workOwner == state.session,
           !state.writingFile, !state.stopping, state.question == nil,
           let text = state.sample?.partial, !text.isEmpty {
            RevisionStatus(edited: state.revisingText, events: state.events, trace: tracePresentation)
        }
    }

    @ViewBuilder
    private func liveReply(showText: Bool) -> some View {
        if state.question == nil {
            activityTrail(state.events)
                .opacity(state.revisingText ? 0 : 1)
                .accessibilityHidden(state.revisingText)
                .onAppear { tracePresentation(ConversationProgress.update(state.events) ?? "Thinking") }
                .onChange(of: ConversationProgress.update(state.events)) { _, message in
                    tracePresentation(message ?? "Thinking")
                }
            if showText, !state.writingFile, let partial = state.sample?.partial,
               !partial.trimmingCharacters(in:.whitespacesAndNewlines).isEmpty {
                TranscriptText(text: partial, root: root, streaming: true)
                    .onAppear { tracePresentation("stream") }
                    .onChange(of: partial) { old, new in
                        if CommandLine.arguments.contains("--verify-turns") {
                            tracePresentation(new.hasPrefix(old) ? "stream grew" : "stream edited")
                        }
                    }
            }
        }
    }

    private func activityTrail(_ items: [String], result: EditResult? = nil) -> some View {
        CanvasTrail(items: items, thinking: result == nil, streaming: !(state.sample?.partial ?? "").isEmpty) {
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
        }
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
                addItem("Files and folders","paperclip","CSV, XLSX and more · ⌘U") { attachItem() }
                if state.mode != "Literal" {
                    addItem("Format an email","envelope","Draft · HTML and plain text") {
                        state.composingMail = true
                    }.disabled(media.evidence != nil || state.busy || hasFile)
                    addItem("Search Wikipedia","books.vertical","Offline · /wiki") {
                        if !state.instruction.hasPrefix("/wiki ") { state.instruction = "/wiki " + state.instruction }
                    }.disabled(media.evidence != nil || state.busy)
                    addItem("Create image","photo.badge.plus","512 × 512 · On this Mac") {
                        if !state.instruction.hasPrefix("/image ") { state.instruction = "/image " + state.instruction }
                    }.disabled(media.evidence != nil || state.busy)
                    addItem("Add audio or video…","waveform","Transcribe on this Mac") { chooseRecording() }
                        .disabled(state.busy || !media.status.isEmpty || clips.pending != nil || !clips.status.isEmpty || media.evidence != nil || hasFile)
                    addItem("Search attachments","text.magnifyingglass","This chat") { clips.library = true }
                    addItem("Add picture or PDF…","doc.richtext","Read on this Mac") {
                        let panel = NSOpenPanel()
                        panel.allowedContentTypes = [.png,.jpeg,.heic,.tiff,.webP,.pdf]
                        if panel.runModal() == .OK, let file = panel.url { media.inspect(file:file) }
                    }.disabled(!media.status.isEmpty || clips.pending != nil || !clips.status.isEmpty)
                    if browser.livePage && browser.shown && state.tab == .web && !state.inspector {
                        addItem("Check visible page","viewfinder","Capture visible text") {
                            media.inspect(page:browser.web)
                        }.disabled(!media.status.isEmpty || clips.pending != nil || !clips.status.isEmpty)
                    }
                    addItem("Start voice conversation","waveform.circle","Auto-send after pauses · local chat only") {
                        media.conversation = true
                        media.spokenReplies = true
                        listen()
                    }.disabled(clips.pending != nil || !clips.status.isEmpty || !media.status.isEmpty || !state.instruction.isEmpty || hasFile || media.evidence != nil)
                    addItem(media.spokenReplies ? "Turn off spoken replies" : "Speak replies","waveform","This chat until you leave") {
                        if media.spokenReplies { media.reset() } else { media.spokenReplies = true }
                    }.disabled(!media.status.isEmpty || clips.pending != nil || !clips.status.isEmpty)
                }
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

    private var recordings:[Recording] { state.active?.turns.reversed().compactMap(\.recording) ?? [] }

    private func attachRecording(_ file:URL) {
        guard !state.busy, !media.recording, media.status.isEmpty, clips.status.isEmpty, !hasFile, media.evidence == nil else {
            state.error = "Finish the current activity or remove the other attachment first."
            return
        }
        let owner = state.session
        perform(EditRequest(root:"",relative:"",instruction:"",mode:state.mode,needle:"",replacement:"",
                            operation:"prepareRecording",network_allowed:false)) { reply in
            guard owner == state.session else { return }
            guard let threads = reply.media_threads else { state.error = reply.error ?? "Couldn’t prepare Whisper."; return }
            media.evidence = nil
            clips.prepare(file,history:state.history,threads:MediaPower.conserve ? 2 : threads,prefetch:reply.media_prefetch ?? 0)
        }
    }

    private func chooseRecording() {
        let panel = NSOpenPanel()
        panel.allowedContentTypes = Recording.extensions.compactMap { UTType(filenameExtension:$0) }
        if panel.runModal() == .OK, let file = panel.url { attachRecording(file) }
    }

    private func searchRecording(_ message:String, attachment:Recording? = nil, spoken:Bool = false) {
        let owner = state.session, history = state.history
        let collection = attachment.map { [$0] } ?? recordings
        let prior = state.active?.turns.last
        let recent = prior?.recording?.id ?? prior?.recordingID
        state.busy = true
        Task { @MainActor in
            let hit = await Task.detached(priority:.userInitiated) {
                MediaMatch.find(message,clips:collection,history:history,recent:recent,explicit:attachment != nil)
            }.value
            state.busy = false
            guard owner == state.session else {
                if attachment == nil && !spoken { state.enqueue(message,owner:owner) }
                return
            }
            guard let hit else {
                if attachment != nil { state.error = "Can’t find a matching recording segment."; return }
                if spoken { sendLocalConversation(message,picture:nil) }
                else { submitChat(message,edit:false,checkedRecording:true) }
                return
            }
            if attachment != nil { clips.pending = nil; state.instruction = "" }
            var turn = EditTurn(prompt:message,path:"")
            turn.recording = attachment
            turn.recordingID = hit.recording.id
            turn.cueTimes = hit.rows.map(\.second)
            state.add(turn)
            state.persist()
            if message.lowercased().trimmingCharacters(in:.punctuationCharacters) == "transcribe" {
                state.busy = true
                let summary = await Task.detached(priority:.userInitiated) {
                    hit.recording.transcriptReceipt(history)
                }.value
                state.busy = false
                state.complete(turn.id,with:summary,owner:owner)
                drainQueue()
                return
            }
            media.markTurn(turn.id)
            let notes = hit.rows.map { "[\($0.stamp)] \($0.text.prefix(350))" }
            let request = EditRequest(root:"",relative:"",instruction:message,mode:state.mode,needle:"",replacement:"",
                                      operation:"recording",network_allowed:false,session_id:owner.uuidString,
                                      spoken_style:media.spokenReplies,media_notes:notes)
            perform(request) { result in
                state.complete(turn.id,with:result,owner:owner)
                guard owner == state.session else { return }
                if result.error != nil || result.route == "Stopped" { media.reset(); return }
                media.reply(turn.id,result.visibleAnswer,resume:listen)
            }
        }
    }

    @ViewBuilder private func recordingSources(_ turn:EditTurn) -> some View {
        if let id = turn.recordingID, let clip = recordings.first(where:{ $0.id == id }), let times = turn.cueTimes {
            ScrollView(.horizontal,showsIndicators:false) {
                HStack {
                    Text("Sources").font(.caption).foregroundStyle(.secondary)
                    ForEach(Array(Set(times.map { Int($0) })).sorted(),id:\.self) { second in
                        Button(MediaCue.clock(Double(second))) {
                            clips.playback = Playback(clip:clip,second:Double(second))
                        }.monospacedDigit().controlSize(.small).help(clip.name)
                    }
                }
            }
        }
    }


    private func openMemory(_ link:MemoryLink) {
        let owner = state.session
        Task { @MainActor in
            try? await Task.sleep(for:.milliseconds(300))
            guard owner == state.session else { return }
            if let clip = link.recording { clips.playback = Playback(clip:clip,second:link.second) }
            if let pic = link.picture {
                if pic.isPDF { media.jump = PDFJump(picture:pic,page:link.page) }
                else { showPicture(pic) }
            }
        }
    }

    private func attachItem() {
        let panel = NSOpenPanel()
        panel.canChooseDirectories = true
        panel.canCreateDirectories = true
        if !root.isEmpty { panel.directoryURL = URL(fileURLWithPath:root) }
        guard panel.runModal() == .OK, let file = panel.url else { return }
        attachSelectedFile(file)
    }

    private func attachSelectedFile(_ file: URL) {
        if file.hasDirectoryPath { switchProject(file.path); return }
        guard clips.pending == nil, clips.status.isEmpty else { state.error = "Send or remove the recording first."; return }
        if Recording.extensions.contains(file.pathExtension.lowercased()), state.mode != "Literal" { attachRecording(file); return }
        if ["png","jpeg","jpg","heic","tiff","webp","pdf"].contains(file.pathExtension.lowercased()), state.mode != "Literal" {
            media.inspect(file:file)
            return
        }
        let folder = root.isEmpty ? file.deletingLastPathComponent().path : root
        guard ProjectFiles.inside(file,root:folder) else { state.error = "Choose a file inside this project."; return }
        if root.isEmpty { switchProject(folder) }
        let relative = String(file.resolvingSymlinksInPath().path.dropFirst(URL(fileURLWithPath:folder).resolvingSymlinksInPath().path.count+1))
        if ProjectFiles.media(relative,root:folder) != nil { previewMedia(relative); return }
        state.relative = relative + (file.pathExtension == "ipynb" ? "#cell=1" : "")
    }

    private func appendMedia(_ value:String) {
        state.instruction += (state.instruction.isEmpty ? "" : "\n") + value
    }

    private func listen() {
        guard media.conversation else { return }
        guard !state.busy, state.instruction.isEmpty, !hasFile, state.mode != "Literal" else { media.reset(); return }
        let chat = state.session
        media.dictate { text in
            guard media.conversation, chat == state.session else { return }
            guard !state.busy, state.instruction.isEmpty, !hasFile else { media.reset(); appendMedia(text); return }
            if !recordings.isEmpty { searchRecording(text,spoken:true) } else { sendLocalConversation(text, picture:nil) }
        }
    }

    private func showPicture(_ selected:ChatPicture) {
        let history = state.history
        let root = history.deletingLastPathComponent().appendingPathComponent("Pictures").path
        let items = (state.active?.turns ?? []).compactMap(\.picture).filter { !$0.isPDF }.map {
            ChatGallery.Item(url:$0.file(history),title:$0.title,root:root)
        }
        state.gallery = ChatGallery(items,selected:selected.file(history))
    }

    private func pdfLinks(_ turn:EditTurn) -> PDFLinks? {
        guard let id = turn.pdfID ?? turn.picture?.id,
              let doc = state.active?.turns.compactMap(\.picture).first(where:{ $0.id == id && $0.isPDF }) else { return nil }
        return PDFLinks(picture:doc,selected:turn.pdfHits ?? [])
    }

    @ViewBuilder private func resultLinks(_ result:EditResult) -> some View {
        if let links=result.links, !links.isEmpty {
            let buttons = ForEach(links, id: \.self) { link in
                if let url=URL(string:link.url), ["https","http"].contains(url.scheme?.lowercased() ?? "") {
                    Button(link.title) { showBrowser(); browser.address=url.absoluteString; browser.go() }
                        .buttonStyle(.link).font(.caption).disabled(state.busy || !online)
                }
            }
            if result.isSearchAnswer {
                DisclosureGroup {
                    VStack(alignment:.leading,spacing:6) { buttons }.padding(.top,4)
                } label: {
                    Label("Sources",systemImage:"link").font(.caption).foregroundStyle(.secondary)
                }.fixedSize(horizontal:false,vertical:true)
            } else { buttons }
        }
    }

    @ViewBuilder private func answerText(_ answer:String, turn:EditTurn) -> some View {
        let links = pdfLinks(turn)
        TranscriptText(text:links?.linked(answer) ?? answer,root:root,canSave:approvals != "Preview only" && !state.busy,
                       saved:{ state.recordOutput($0,event:.created) },openPage:{ page in
            if let links, links.allows(page) { media.jump = PDFJump(picture:links.picture,page:page) }
        })
        if let links, links.selected.isEmpty, let count = links.picture.pageCount, count > 0 {
            Menu {
                ForEach(1...count,id:\.self) { number in
                    Button("Page \(number)") { media.jump = PDFJump(picture:links.picture,page:number) }
                }
            } label: {
                Label("Open page · \(links.picture.title)",systemImage:"doc.text.magnifyingglass")
                    .lineLimit(1).truncationMode(.middle)
            }.menuStyle(.borderlessButton).fixedSize(horizontal:false,vertical:true).font(.caption)
        } else if let links, !links.selected.isEmpty {
            HStack {
                Text(verbatim:links.picture.title).lineLimit(1).truncationMode(.middle)
                ForEach(links.selected,id:\.self) { page in
                    Button("p. \(page)") { media.jump = PDFJump(picture:links.picture,page:page) }
                }
            }.font(.caption).foregroundStyle(.secondary)
        }
    }

    private func sendLocalConversation(_ text:String, picture:VisualEvidence?, match:PDFMatch? = nil, previous:String? = nil) {
        let history = state.active?.chatHistory ?? []
        let chat = state.session
        var turn = EditTurn(prompt:text, path:"")
        turn.pdfID = match?.document
        turn.pdfHits = match?.selected
        if let picture {
            do { turn.picture = try ChatPicture.save(picture, beside:state.history) }
            catch { state.error = "Couldn’t save attachment. " + error.localizedDescription; return }
            media.evidence = nil
            state.instruction = ""
        }
        state.add(turn)
        if picture != nil { state.persist() }
        media.markTurn(turn.id)
        let notes = picture?.pdfPages != nil ? nil : picture.map { Palette.note($0.thumbnail) + "\nPossible tags: " + $0.labels.joined(separator:", ") + "\nVisible text: " + String($0.text.prefix(1700)) }
        let prompt = previous.map { "Previous question for context only: \(String($0.prefix(300)))\nCurrent request: \(text)" } ?? text
        let request = EditRequest(root:"",relative:"",instruction:prompt,mode:state.mode,needle:"",replacement:"",
            operation:"localConversation",history:match == nil && picture?.pdfPages == nil ? history : [],network_allowed:false,session_id:chat.uuidString,
            pdf_pages:match?.pages ?? picture?.pdfPages,image_notes:notes,spoken_style:media.spokenReplies)
        perform(request) { response in
            state.complete(turn.id,with:response,owner:chat)
            guard chat == state.session else { return }
            guard response.error == nil, response.route != "Stopped", response.visibleAnswer != nil else { media.reset(); return }
            media.reply(turn.id,response.visibleAnswer,resume:listen)
        }
    }

    @ViewBuilder private var recordingControls:some View {
        if !media.liveText.isEmpty { Text(verbatim:media.liveText).lineLimit(2).foregroundStyle(.secondary) }
        if media.conversation && !media.recording && media.status.isEmpty && (!state.busy || state.cancellableTurn != nil) {
            Button(state.busy ? "Stop reply" : "Interrupt and listen") {
                media.interrupt()
                if state.busy { stopTurn() } else { listen() }
            }.buttonStyle(.link)
        }
        if let clip = clips.pending {
            HStack {
                Label(clip.name,systemImage:clip.video ? "film" : "waveform").lineLimit(1)
                Text(MediaCue.clock(clip.duration)).foregroundStyle(.secondary)
                Button("Remove") { clips.clear(state.history) }.disabled(state.busy)
            }
        } else if !clips.status.isEmpty {
            HStack {
                ProgressView().controlSize(.small)
                Text(clips.status)
                Button("Cancel") { clips.clear(state.history) }.buttonStyle(.link)
            }
        }
    }

    private var composer: some View {
        VStack(alignment: .leading, spacing: 10) {
            recordingControls
            if let picture = media.evidence {
                HStack(spacing:8) {
                    Image(decorative:picture.thumbnail,scale:1).resizable().scaledToFit()
                        .frame(width:38,height:34).clipShape(RoundedRectangle(cornerRadius:5))
                    Text(verbatim:picture.original?.lastPathComponent ?? "Picture attached").fontWeight(.medium).lineLimit(1).truncationMode(.middle)
                    Text(picture.labels.prefix(3).joined(separator:" · ")).foregroundStyle(.secondary).lineLimit(1)
                    Spacer()
                    if !root.isEmpty && !hasFile && !picture.text.isEmpty && state.instruction.isEmpty {
                        Button("Find in project") {
                            state.instruction = "/search --auto " + String(picture.text.split(whereSeparator: \.isWhitespace).joined(separator:" ").prefix(320))
                            media.evidence = nil
                        }
                    }
                    Button { media.evidence = nil } label: { Image(systemName:"xmark.circle.fill") }.help("Remove attachment")
                }.font(.caption).buttonStyle(.plain).padding(7).background(tint.opacity(0.1),in:RoundedRectangle(cornerRadius:8))
            }
            if !media.status.isEmpty {
                HStack {
                    Label(media.status,systemImage:media.recording ? "waveform" : "clock")
                    if media.status.hasPrefix("Reading PDF") {
                        Button("Cancel") { media.reset() }.buttonStyle(.link)
                    }
                }.font(.caption).foregroundStyle(.secondary)
            }
            if let owner=state.parallelOwner,let id=state.parallelTurn {
                HStack {
                    Label(state.parallelStage,systemImage:"bubble.left.and.bubble.right")
                    Text(state.parallelStart,style:.timer).monospacedDigit()
                    if owner != state.session,let chat=state.sessions.first(where:{$0.id==owner}) {
                        Button(chat.title) {state.select(chat);root=chat.root}.lineLimit(1)
                    }
                    Spacer()
                    Button("Stop reply") { Task {await Worker.parallel.stop(id)} }
                }.font(.caption).foregroundStyle(.secondary)
            }
            if let owner = state.runningChat, owner != state.session,
               let chat = state.sessions.first(where: { $0.id == owner }) {
                Button { state.select(chat); root = chat.root } label: {
                    Label((state.question == nil ? "Working in " : "Needs input in ") + chat.title, systemImage:"arrow.turn.up.left")
                        .font(.caption).lineLimit(1)
                }.buttonStyle(.plain).foregroundStyle(tint)
            }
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
                    let ghost = currentBrief?.suggestion
                    if let ghost {
                        Text(ghost).foregroundStyle(.secondary.opacity(0.66)).lineLimit(3).padding(.leading,5).padding(.top,1).padding(.trailing,48).allowsHitTesting(false)
                    } else if state.instruction.isEmpty {
                        Text(media.evidence?.pdfPages != nil ? "Ask about this PDF or send to summarize…" : media.evidence != nil ? "Ask about this picture…" : hasTable ? "Inspect a sheet or column…" : hasFile ? "Describe an edit…" : state.busy ? "Queue a follow-up…" : isNewChat && !root.isEmpty ? "New chat in \(project)" : "Ask Tackhammer…").lineLimit(1).truncationMode(.middle).foregroundStyle(.secondary).padding(.leading, 5).padding(.top, 1)
                            .allowsHitTesting(false)
                    }
                    let owner = state.session
                    ComposerEditor(text: $state.instruction, turns:state.active?.turns ?? [], send: run, ghost:ghost, dismissGhost:{ state.briefs[owner]?.suggestion = nil }, queueOwner:state)
                        .accessibilityHint(ghost.map { "Tab to accept suggestion. "+$0 } ?? "Press Enter to send or Shift and Enter for a new line")
                        .overlay(alignment:.topTrailing) {
                            if let ghost {
                                Button("Tab") { state.instruction = ghost; state.briefs[owner]?.suggestion = nil }
                                    .controlSize(.small).help("Use this suggestion without sending it. Escape dismisses it.")
                            }
                        }
                        .task(id:idleKey) { await prepareBrief() }
                        .onChange(of:memoryEnabled && idleSuggestions) { _, enabled in if !enabled { state.briefs.removeAll() } }
                }.modifier(ReadingStyle()).frame(height: ChatComposerFrame.editorHeight)
            }
            HStack(spacing: 5) {
                Button { state.showAdd.toggle() } label: {
                    Image(systemName:"plus").font(.system(size:16,weight:.medium)).frame(width:30,height:30)
                }.buttonStyle(.plain).modifier(FooterHint("Add files, tools or context",leading:true)).disabled(state.busy || media.conversation)
                    .popover(isPresented:$state.showAdd,arrowEdge:.bottom) { addMenu }
                approvalPicker()
                if isNewChat { newChatProject }
                Spacer(minLength:2)
                effortPicker
                if state.mode != "Literal" || media.recording {
                    if media.spokenReplies {
                        Button { media.reset() } label: { Image(systemName:media.conversation ? "phone.down.fill" : "speaker.wave.2.fill") }
                            .buttonStyle(.plain).help(media.conversation ? "End voice conversation" : "Stop spoken replies").foregroundStyle(tint)
                    }
                    Button { if media.conversation && !media.recording { media.reset() } else { media.dictate { appendMedia($0) } } } label: {
                        Image(systemName:media.recording ? "stop.circle.fill" : "mic")
                            .font(.system(size:16)).frame(width:30,height:30)
                            .foregroundStyle(media.recording ? Color.red : Color.primary)
                    }.buttonStyle(.plain).disabled(!media.recording && (state.busy || !media.status.isEmpty))
                        .keyboardShortcut("d",modifiers:[.command,.shift])
                        .modifier(FooterHint(media.recording ? "Stop and transcribe" : media.conversation ? "End conversation" : "Dictate",keys:"⇧⌘D"))
                }
                if state.cancellableTurn != nil && !state.sideBusy && state.workOwner == state.session {
                    stopButton
                }
                if state.cancellableTurn == nil || state.sideBusy || state.workOwner != state.session || ready {
                    Button(action: run) {
                        Image(systemName: state.busy ? "text.append" : "arrow.up").font(.system(size: 15, weight: .bold))
                            .foregroundStyle(canvas).frame(width: 32, height: 32)
                            .background(ready ? Color.primary : Color.gray.opacity(0.44), in: Circle())
                    }.buttonStyle(.plain).disabled(!ready)
                        .keyboardShortcut(.return, modifiers: .command)
                        .modifier(FooterHint(state.busy ? "Queue message" : hasTable ? "Inspect table" : hasFile ? "Preview edit" : "Send",keys:"⌘↩"))
                }
            }
        }.modifier(ChatComposerFrame(side: false)).frame(maxWidth: 810)
            .frame(maxWidth: .infinity)
    }

    private var effortPicker: some View {
        let level = state.mode == "4B local" ? 2 : state.mode.hasPrefix("0.6B") ? 0 : 1
        let title = state.mode == "Literal" ? "Replace" : ["Tasks","Work","Creative"][level]
        return Button { state.effortOpen.toggle() } label: {
            Text(title).padding(.horizontal,9).frame(height:30).contentShape(Capsule())
        }.buttonStyle(.plain).disabled(state.busy).modifier(FooterHint("Model and effort · " + title))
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
                            .help("Reset to Work")
                            .accessibilityLabel("Reset to Work")
                        }
                    if state.mode == "Literal" {
                        Text("Find and replace text").font(.callout).foregroundStyle(.secondary)
                    }
                    Slider(value:Binding(get:{ Double(level) },set:{ value in
                        state.mode = ["0.6B local","Automatic","4B local"][Int(value.rounded())]; preferredEngine = state.mode
                    }),in:0...2,step:1).accessibilityLabel("Effort").accessibilityValue(title)
                    HStack { Text("Tasks"); Spacer(); Text("Work"); Spacer(); Text("Creative") }.font(.caption).foregroundStyle(.secondary)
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

    private func approvalPicker(inSettings:Bool = false) -> some View {
        let symbol = approvals == "Preview only" ? "eye" : approvals == "Ask first" ? "shield" : "checkmark.shield"
        return Button { state.approvalOpen.toggle() } label: {
            Image(systemName:offline ? "wifi.slash" : symbol).font(.system(size:15)).foregroundStyle(.secondary).frame(width:30,height:30)
        }.buttonStyle(.plain).disabled(state.busy)
            .modifier(FooterHint("Permissions · " + (offline ? "Offline · " : "") + approvals,leading:!inSettings))
            .popover(isPresented:Binding(get:{ state.approvalOpen && state.settingsOpen == inSettings },set:{ state.approvalOpen = $0 }),arrowEdge:.bottom) {
                VStack(alignment:.leading,spacing:3) {
                    Text("How should Tackhammer approve actions?").font(.callout).foregroundStyle(.secondary).padding(8)
                    approvalRow("Ask first","hand.raised","Review each plan, shell command and web search.")
                    approvalRow("Auto","checkmark.shield","Allow offline Bash to read, edit and delete workspace files. Allow downloads and web lookups when online.")
                    approvalRow("Preview only","eye","See plans and diffs without running them.")
                    Divider().padding(.horizontal,8)
                    Button("Reset session approvals") {
                        ServerBookmark.clearSession(state.session)
                        state.searchGrants[state.session]=nil
                        browser.resetApprovals()
                        state.approvalOpen=false
                    }.padding(.horizontal,10)
                    Button("Reset persistent browser and search approvals") {
                        WebPermissions.reset()
                        state.approvalOpen=false
                    }.padding(.horizontal,10)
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
                if state.active?.threads.contains(where:{ !$0.turns.isEmpty }) == true {
                    Divider()
                    Text("Side chats").foregroundStyle(.secondary)
                    ForEach((state.active?.threads ?? []).filter { !$0.turns.isEmpty }) { thread in
                        Button { state.details = false; openSideChat(thread.id) } label: {
                            Label(thread.title,systemImage:"bubble.left").lineLimit(1)
                        }.disabled(state.sideBusy)
                    }
                }
                let semantic = memoryEnabled && projectRecall ? state.memoryLinks() : []
                let related = semantic + state.linked.filter { item in !semantic.contains { $0.id == item.id } }
                if !related.isEmpty {
                    Divider()
                    Text("Related chats").foregroundStyle(.secondary)
                    ForEach(related) { item in
                        let automatic = semantic.contains { $0.id == item.id }
                        Button { openRelated(item) } label: {
                            Label(item.title,systemImage:automatic ? "brain" : "link").lineLimit(1)
                        }.disabled(state.busy || state.sideBusy)
                            .help(automatic ? "Connected by shared memory" : "Linked by a mention or branch")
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
                                    .foregroundStyle(note.role == "Tests" ? TackPalette.action : note.role == "Review" ? Color.orange : Color.purple)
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

    private func openBots() {
        state.panel = nil
        state.narrowSidebar = false
        state.inspector = false
        state.openTab(.bots)
        browser.shown = true
        browser.expanded = true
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
        if target == .files && !state.liveDraft { files.reset() }
        if target == .web { closeWeb() } else { state.closeTab(target) }
        if last { collapsePane() }
    }

    private func tabLabel(_ tab:PaneTab) -> (String,String) {
        switch tab {
        case .bots: return ("Bots","person.2")
        case .launcher: return ("New tab","plus")
        case .web: return (browser.emailPreview == nil ? browser.title : "Email preview","globe")
        case .side(let id): return (state.active?.threads.first { $0.id == id }?.title ?? "Side chat","bubble.left")
        case .changes: return ("Changes","plusminus.square")
        case .terminal: return (liveTerminal ? terminalName : "Terminal","terminal")
        case .files: return files.selected.isEmpty ? ("Files","folder") : ((files.selected as NSString).lastPathComponent,"doc")
        case .coding(let id):
            let scope=state.active?.projectTasks?.first(where:{$0.id==id})?.codingScope ?? ""
            return (scope.isEmpty ? "Task files" : (scope as NSString).lastPathComponent,"doc")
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
            case .bots:
                BotsView(state:state,project:root,mode:preferredEngine,online:online,policy:approvals,
                         perform:perform,ui:state.botEditor,tint:tint,canvas:canvas,surface:surface,openBoard:{ collapsePane();state.panel = .work })
            case .launcher: launcher
            case .side(let id): sideConversation.id(id).background(canvas)
            case .changes: inspector
            case .terminal: terminalPane
            case .web:
                if let html = browser.emailPreview {
                    VStack(spacing:0) {
                        HStack {
                            Label("Unsent draft",systemImage:"envelope")
                            Spacer()
                            Button("Done") {
                                browser.emailPreview = nil
                                if !browser.hasPage || !online { closeTab(.web) }
                            }
                        }.padding(12)
                        Divider()
                        EmailPreview(html:html).id(state.session)
                    }
                } else {
                    WebPane(browser:browser,busy:state.busy) { browser.expanded = false; state.instruction = "/browser " }.id(state.session)
                }
            case .coding(let id):
                if let chat=state.active,let card=chat.projectTasks?.first(where:{$0.id==id}) {
                    CodingTasks(repository:chat.root,initialID:card.codingID,inlineStudio:state,card:card)
                        .id(id)
                } else { Text("This task is no longer available.") }
            case .files:
                if root.isEmpty && !state.liveDraft {
                    Button("Open a project…") { pickFolder { folder in
                        switchProject(folder.path)
                        DispatchQueue.main.async { state.openTab(.files); browser.shown = true }
                    } }.disabled(state.busy).frame(maxWidth:.infinity,maxHeight:.infinity)
                } else {
                    ProjectBrowser(root:root,attach:{ name in
                        state.relative = name
                        browser.expanded = false
                    },studio:state,restore:restoreFile,editText:editText,view:files)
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
                                if let error = result.error { Text(error).foregroundStyle(.orange) }
                                if let answer = result.visibleAnswer {
                                    if let card=result.mcp_card { mcpResultCard(card) }
                                    else if let id=result.artifactID, let work=state.active?.artifacts?.first(where:{$0.id==id}),
                                            ArtifactDraft.inlineFormats.contains(work.format),
                                            let version=work.versions.first(where:{$0.id==result.diagramVersion}) ?? work.versions.last {
                                        ChatDiagramCard(version:version,history:state.history,title:work.name ?? work.title) { showArtifact(id) }
                                    } else { TranscriptText(text: answer, root: root, canSave: false) }
                                    resultLinks(result)
                                    if result.truncated == true && result.route?.hasSuffix(" · draft") != true {
                                        Label("Partial reply", systemImage: "text.append")
                                            .font(.caption).foregroundStyle(.secondary)
                                    }
                                }
                                if result.patch != nil, let file = result.source_path {
                                    Button("Review patch") { reviewPatch(result, path:file) }
                                        .buttonStyle(.bordered).disabled(state.busy || state.sideBusy)
                                }
                                replyActions(turn,result:result,side:true)
                            } else if state.sideBusy && turns.last?.id == turn.id {
                                liveReply(showText: true)
                            }
                        }
                        Color.clear.frame(height: 1).id("side-end")
                    }.frame(maxWidth: .infinity, alignment: .leading).padding(16)
                }
                .onAppear { proxy.scrollTo("side-end",anchor:.bottom) }
                .onChange(of: state.sideBusy && state.workOwner == state.session ? state.sample?.partial : nil) { _,_ in proxy.scrollTo("side-end", anchor:.bottom) }
                .onChange(of: turns.count) { _,_ in proxy.scrollTo("side-end", anchor:.bottom) }
                .onChange(of: state.sideBusy) { _,_ in proxy.scrollTo("side-end", anchor:.bottom) }
            }
            if let prompt = state.question, state.sideBusy {
                questionCard(prompt).padding(.horizontal,14)
            }
            revisionStatus(side: true)
            sideComposer
        }
    }

    private var sideComposer: some View {
        let last = state.active?.sideTurns?.last?.result?.answer ?? ""
        let main = state.active?.turns.last?.result?.answer ?? ""
        let title = state.sideMode == "4B local" ? "Creative" : state.sideMode == "0.6B local" ? "Tasks" : "Work"
        return VStack(spacing:10) {
            ZStack(alignment:.topLeading) {
                if state.sideDraft.isEmpty {
                    Text("Ask a follow-up…").foregroundStyle(.secondary).padding(.leading,5).padding(.top,1).allowsHitTesting(false)
                }
                ComposerEditor(text:$state.sideDraft,turns:state.active?.sideTurns ?? [],send:sendSide)
            }.modifier(ReadingStyle()).frame(height: ChatComposerFrame.editorHeight)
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
                        Text("Tasks").tag("0.6B local")
                        Text("Work").tag("Automatic")
                        Text("Creative").tag("4B local")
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
        }.modifier(ChatComposerFrame(side: true)).padding([.horizontal, .top], 12)
    }

    private func diagramAction(_ text:String, side:Bool) -> Bool {
        guard let chat=state.active, state.scheduledOwner == nil,
              !text.hasPrefix("/"), (side ? state.sideMode : state.mode) != "Literal" else { return false }
        let last=(side ? chat.sideTurns?.last : chat.turns.last)?.result
        guard last?.pending_tool == nil else { return false }
        if let kind=ArtifactDraft.kind(text), (["svg","mmd"].contains(kind) || (side && kind=="html")), !ArtifactDraft.revision(text) {
            createArtifact(text,kind:kind,side:side)
            return true
        }
        guard let id=last?.artifactID,let doc=chat.artifacts?.first(where:{$0.id==id}),
              ArtifactDraft.inlineFormats.contains(doc.format),
              text.range(of:#"^(?:(?:please|now|then|can you|could you)\s+)*(?:rename|change|set|replace|update|add|remove|swap|recolor|move|reverse)\b"#, options:[.caseInsensitive,.regularExpression]) != nil else {return false}
        createArtifact(text,kind:doc.format,side:side,updating:doc)
        return true
    }

    private func sendSide() {
        let text = state.sideDraft.trimmingCharacters(in:.whitespacesAndNewlines)
        guard !text.isEmpty, !state.busy, !runtime.isEmpty, let parent = state.active,
              let index = state.sessions.firstIndex(where: { $0.id == parent.id }) else { return }
        if diagramAction(text,side:true) { return }
        func pairs(_ items: [EditTurn]) -> [ChatPair] {
            items.suffix(32).compactMap { turn in
                guard let result = turn.result, let answer = result.answer ?? result.patch ?? result.validation else { return nil }
                return ChatPair(user:String(turn.prompt.prefix(1200)),assistant:String(answer.prefix(2400)),outcome:turn.outcome,source_paths:turn.result?.sources?.prefix(4).map { $0.path },observation:turn.result?.observation,retry_paths:turn.result?.retry_paths)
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

    private func openBoardTask(_ chat:EditSession,_ task:ProjectTask) {
        guard state.canBrowseChats else { return }
        let same=chat.id==state.session
        if !same { state.pendingCodingFile=(chat.id,task.id) }
        state.select(chat)
        if same { openCodingFile(task.id) }
    }

    private func openCodingFile(_ id:UUID) {
        state.inspector=false
        state.openTab(.coding(id))
        browser.expanded=false
        browser.shown=true
    }

    private func openFiles() {
        if state.liveDraft {
            revealDraftIfAvailable()
            files.followCurrent()
            files.tree = true
            files.filter = ""
        }
        state.inspector = false
        state.openTab(.files)
        browser.shown = true
    }

    private func tile(_ title:String,_ icon:String,_ action:@escaping ()->Void) -> some View {
        Button(action:action) {
            VStack(alignment:.leading,spacing:14) {
                Image(systemName:icon)
                Text(title).lineLimit(1)
            }.padding(.leading,16).frame(maxWidth:.infinity,minHeight:82,alignment:.leading)
                .background(Color.primary.opacity(0.045),in:RoundedRectangle(cornerRadius:15))
        }.buttonStyle(.plain)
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
                        tile("Bots","person.2") { openBots() }.disabled(state.busy)
                        tile("Side chat","bubble.left") { openSideChat() }.disabled(state.busy)
                        tile("Terminal","terminal") { openTerminal() }.disabled(state.busy || approvals == "Preview only")
                        tile("Page","doc.text") { state.newPage() }.disabled(state.busy)
                        tile("Files","folder") { openFiles() }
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
                GitChanges(root:root, session:state.active) { name in
                    if let entry = state.active?.artifacts?.first(where:{ $0.folder == root && $0.name == name }) {
                        showArtifact(entry.id)
                    } else {
                        files.reset()
                        files.selected = name
                        state.inspector = false
                        state.openTab(.files)
                        browser.shown = true
                    }
                }.id(state.session)
            }
        }.padding(16).background(surface)
    }

    private func switchProject(_ path: String) {
        state.collapsed.remove(path)
        if root == path { return }
        // Changing sessions clears the media pipeline, including temporary recordings.
        if !root.isEmpty && isNewChat && (clips.pending != nil || media.evidence != nil ||
            !clips.status.isEmpty || !media.status.isEmpty || media.recording) {
            let alert = NSAlert()
            alert.messageText = "Send or remove the media attachment before switching projects."
            alert.runModal()
            return
        }
        // Assign the first project without replacing the editor or discarding its draft.
        if root.isEmpty, isNewChat, !state.busy, !state.sideBusy,
           let i = state.sessions.firstIndex(where: { $0.id == state.session }),
           state.sessions[i].root.isEmpty, !state.sessions[i].hasMessages {
            state.sessions[i].root = path
            root = path
            state.persist()
            return
        }
        let pending = isNewChat && !state.busy && !state.sideBusy && state.active?.hasMessages == false
        root = path
        if pending {
            state.openProjectDraft(path, carryText: !hasFile && state.sideDraft.isEmpty &&
                state.needle.isEmpty && state.replacement.isEmpty && media.evidence == nil && clips.pending == nil)
        } else {
            state.start(root: path)
        }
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
            .modifier(FooterHint("Stop response",keys:"⌘."))
    }

    private func stopTurn() {
        guard state.runningChat == nil || state.workOwner == state.session, let id = state.cancellableTurn, !state.stopping else { return }
        state.stopping = true
        if let i=state.sessions.firstIndex(where:{$0.id==state.session}) {
            if let j=state.sessions[i].turns.indices.last, state.sessions[i].turns[j].result?.interruptedJob==true {
                state.sessions[i].turns[j].result?.interruptedJob=false
            }
            if let j=state.sessions[i].sideTurns?.indices.last, state.sessions[i].sideTurns?[j].result?.interruptedJob==true {
                state.sessions[i].sideTurns?[j].result?.interruptedJob=false
            }
            state.persist()
        }
        if !pendingMessages.isEmpty { state.pausedQueues.insert(state.session) }
        if let item = state.steering {
            state.steering = nil
            state.queued.insert(item,at:0)
            state.pausedQueues.insert(item.session)
            state.persist()
        }
        if state.question != nil { state.reply(nil) }
        state.record("Stopping")
        Task { await Worker.shared.stop(id); await Worker.mcp.stop(id) }
    }

    private var pendingMessages: [WorkbenchState.FollowUp] {
        state.queued.filter { $0.session == state.session }
    }

    private var queuePanel: some View {
        let paused = state.pausedQueues.contains(state.session)
        let messages = pendingMessages
        return ScrollView {
            VStack(spacing:0) {
                ForEach(messages) { item in
                    queuedRow(item,first:item.id == messages.first?.id,paused:paused)
                }
            }
        }
        .frame(height:CGFloat(min(3,messages.count))*36)
        .scrollBounceBehavior(.basedOnSize)
        .padding(.bottom,15)
        .background(.primary.opacity(0.06),in:RoundedRectangle(cornerRadius:16))
        .overlay(RoundedRectangle(cornerRadius:16).strokeBorder(.primary.opacity(0.10)))
        .font(.callout).buttonStyle(.plain)
    }

    private func queuedRow(_ item:WorkbenchState.FollowUp, first:Bool, paused:Bool) -> some View {
        let decoding = state.workOwner == item.session && state.generating && state.sample?.stage == "Decoding"
        let locked = state.steering != nil || state.question != nil || state.stopping
        return HStack(spacing:9) {
            Image(systemName:paused ? "pause.circle" : "text.append").foregroundStyle(.secondary)
                .accessibilityLabel(paused ? "Paused" : "Queued")
            Text(verbatim:item.text).lineLimit(1).help(item.text)
                .frame(maxWidth:.infinity,alignment:.leading)
            if first && !paused && !locked && state.busy && state.workOwner != item.session && state.active?.turns.last?.result?.pending_tool==nil
                && state.parallelOwner == nil && state.mode == "Automatic" && state.scheduledOwner == nil {
                Button("Answer locally") { answerAlongside(item) }
                    .help("Start a separate text reply using this chat only. No files, web or tools.")
            } else if paused && first {
                Button("Resume") { state.pausedQueues.remove(item.session); drainQueue() }
                    .foregroundStyle(tint).disabled(locked)
            } else {
                Button("Steer",systemImage:"arrow.turn.down.right") {
                    if decoding { steer(item) } else { state.prioritize(item) }
                }.disabled(paused || locked || (!decoding && first))
                 .help(decoding ? "Update this reply with your message" : "Move to the front of this plan without interrupting the current action")
            }
            Button {
                state.removeFollowUp(item)
                if let editor = state.mainComposer { editor.window?.makeFirstResponder(editor) }
            } label: { Image(systemName:"trash").frame(width:20,height:26) }
                .help("Remove from plan (Control-Z to undo)").accessibilityLabel("Remove from plan")
            Menu {
                Button("Send next") { state.prioritize(item) }.disabled(first)
                Button("Copy message") {
                    NSPasteboard.general.clearContents()
                    NSPasteboard.general.setString(item.text,forType:.string)
                }
                if !paused { Button("Pause plan") { state.pausedQueues.insert(item.session) } }
            } label: { Image(systemName:"ellipsis").frame(width:20,height:26) }
            .menuStyle(.borderlessButton).menuIndicator(.hidden).fixedSize().accessibilityLabel("More options")
        }.frame(height:36).padding(.horizontal,12)
    }

    private func answerAlongside(_ item:WorkbenchState.FollowUp) {
        guard state.parallelOwner == nil, state.busy, state.workOwner != item.session,
              state.session==item.session, pendingMessages.first?.id==item.id,
              state.active?.turns.last?.result?.pending_tool==nil,
              !state.pausedQueues.contains(item.session), state.scheduledOwner==nil,
              !item.text.hasPrefix("/"), !state.stopping else {return}
        let request=EditRequest(root:"",relative:"",instruction:item.text,mode:"Automatic",
            needle:"",replacement:"",operation:"parallelConversation",history:state.active?.chatHistory ?? [],
            session_id:item.session.uuidString)
        var turn=EditTurn(prompt:item.text,path:"")
        turn.planID=item.planID
        let file=state.telemetry.appendingPathExtension("parallel")
        let directory=URL(fileURLWithPath:runtime,isDirectory:true)
        state.parallelOwner=item.session
        state.parallelTurn=turn.id
        state.parallelStart=Date()
        state.parallelStage="Preparing reply"
        state.queued.removeAll{$0.id==item.id}
        state.add(turn,owner:item.session)
        state.persist()
        Task { @MainActor in
            var reply:EditResult
            do {
                reply=try await Worker.parallel.run(request,id:turn.id,runtime:directory,telemetry:file,
                    browser:nil,interaction:{_ in nil},progress:{stage in
                        if state.parallelTurn==turn.id {state.parallelStage=ActivitySummary.current(stage)}
                    })
            } catch {reply=EditResult(route:"Interrupted",error:error.localizedDescription)}
            reply.activitySeconds=Date().timeIntervalSince(state.parallelStart)
            state.complete(turn.id,with:reply,owner:item.session)
            state.parallelOwner=nil
            state.parallelTurn=nil
            try? FileManager.default.removeItem(at:file)
            drainQueue()
        }
    }

    private func steer(_ item: WorkbenchState.FollowUp) {
        guard state.workOwner == state.session, state.generating, state.steering == nil, state.question == nil,
              state.sample?.stage == "Decoding", item.session == state.session,
              let index = state.queued.firstIndex(where: { $0.id == item.id }) else { return }
        do {
            try Data().write(to:state.interrupt,options:.atomic)
            state.steering = state.queued.remove(at:index)
            state.sample = InferenceSample(stage:"Updating reply")
        } catch { state.error = error.localizedDescription }
    }

    private func drainQueue() {
        guard clips.status.isEmpty, !state.busy, !state.sideBusy, state.scheduledOwner == nil,
              !state.confirmWeb, !state.confirmBash, state.question == nil,
              !media.conversation, let i = state.nextMessage() else { return }
        let message = state.dequeue(i)
        if message.session == state.session {
            submitChat(message.text, edit:false)
        } else if let chat = state.sessions.first(where: { $0.id == message.session }) {
            // Rebuild context after the previous turn commits, without changing the selected tab.
            let turn = EditTurn(prompt:message.text,path:"")
            let request = EditRequest(root:chat.workspacePath,relative:"",instruction:message.text,
                mode:state.mode,needle:"",replacement:"",operation:"chat",history:chat.chatHistory,
                handoffs:state.contextForMentions(in:message.text,owner:chat.id),
                session_id:chat.id.uuidString,pending_tool:chat.turns.last?.result?.pending_tool,
                steerable:true,permissions:approvals,excluded_roles:excludedRoles.split(separator:",").map(String.init))
            state.add(turn,owner:chat.id)
            answerTurn(request,turn:turn)
        }
    }

    private func fileDestination(_ owner:UUID, _ name:String?) throws -> String {
        guard owner == state.session, let session = state.active, root == session.workspacePath else {
            throw MediaFailure("Open the original chat to save this file.")
        }
        guard approvals != "Preview only" else { throw MediaFailure("Saving files is disabled in Preview only.") }
        let folder = root.isEmpty ? EditSession.sandbox(for:owner) : root
        if approvals != "Auto" && folder != EditSession.sandbox(for:owner) {
            let alert = NSAlert()
            alert.messageText = name.map { "Update " + $0 + "?" } ?? "Create a file in this project?"
            alert.informativeText = folder
            alert.addButton(withTitle:"Save")
            alert.addButton(withTitle:"Cancel")
            guard alert.runModal() == .alertFirstButtonReturn else { throw MediaFailure("Save cancelled.") }
        }
        guard owner == state.session else { throw MediaFailure("The active chat changed.") }
        return try liveFolder()
    }

    private func showArtifact(_ id:UUID) {
        guard let entry = state.active?.artifacts?.first(where:{ $0.id == id }) else { return }
        do {
            if ["docx","pdf"].contains(entry.format), let version=entry.versions.last {
                let url=try version.load(state.history).portableFile()
                if !NSWorkspace.shared.open(url) { NSWorkspace.shared.activateFileViewerSelecting([url]) }
                return
            }
            if entry.name == nil, let version = entry.versions.last {
                let folder = try fileDestination(state.session,nil)
                try state.saveArtifact(version.load(state.history),owner:state.session,target:id,base:version.id,label:"Saved to Files",folder:folder)
                showArtifact(id)
                return
            }
            guard entry.folder == root, let name = entry.name else { throw MediaFailure("Open the original folder to see this file.") }
            state.artifactID = id
            state.inspector = false
            files.reset()
            files.selected = name
            files.rendered = true
            files.tree = false
            state.openTab(.files)
            browser.shown = true
        } catch { state.error = error.localizedDescription }
    }

    private func restoreFile(_ entry:StudioArtifact,_ draft:ArtifactDraft,_ expected:String) {
        do {
            let folder = try fileDestination(state.session,entry.name)
            try state.saveArtifact(draft,owner:state.session,target:entry.id,base:entry.versions.last?.id,label:"Restored",folder:folder,expected:expected)
            files.revision = UUID()
        } catch { state.error = error.localizedDescription }
    }

    private func editText(_ entry:StudioArtifact,_ review:DesignReview,_ before:String,_ after:String,_ style:[String:String]) throws {
        guard !state.busy, approvals != "Preview only",state.instruction.isEmpty,
              state.active?.artifacts?.first(where:{$0.id==entry.id})?.versions.last?.id==review.version,
              entry.format=="html", entry.folder==root,entry.name==files.selected,
              DesignReview.hash(try entry.readFile(in:root).source)==review.digest else {
            throw MediaFailure("Finish other edits and reopen the current file with saving enabled.")
        }
        createArtifact("Edit text in "+(entry.name ?? entry.title),kind:entry.format,updating:entry,
                       copyEdit:[before,after],copyDigest:review.digest,style:style)
    }

    private func createArtifact(_ message:String,kind:String,side:Bool = false,updating:StudioArtifact? = nil,table:Bool = false,continuing:ArtifactContinuation? = nil,notes:[String]? = nil,copyEdit:[String]? = nil,copyDigest:Data? = nil,style:[String:String]? = nil) {
        let owner = state.session
        let base = updating?.versions.last
        let server = kind == "node-server"
        var request = EditRequest(root:table ? root : "",relative:table ? state.relative : "",instruction:message,mode:side ? state.sideMode : state.mode,needle:"",replacement:"",operation:"artifact",network_allowed:false)
        do {
            if ["docx","pdf"].contains(kind) || updating?.folder == nil { request.artifact = try base?.load(state.history) }
            else { request.artifact = try updating?.readFile(in:root) }
        }
        catch { state.error = error.localizedDescription; return }
        if let digest=copyDigest, request.artifact.map({DesignReview.hash($0.source)}) != digest {
            state.error="The file changed. Reopen it before editing."
            return
        }
        request.artifact_copy = copyEdit
        request.artifact_style = style
        request.review_notes = notes
        request.artifact_format = kind
        request.instruction = continuing?.goal ?? message
        request.artifact_resume = continuing?.draft
        if server {
            request.network_allowed = online
            request.permissions = approvals
        }
        var next = EditTurn(prompt:message,path:request.relative)
        if updating==nil && !table && !server && state.scheduledOwner==nil && ["html","game"].contains(kind) {
            next.continuation = continuing ?? ArtifactContinuation(goal:message,folder:root,format:kind)
            if continuing != nil, let last=state.active?.turns.last { next.planID=last.planID ?? last.id }
        }
        let turn=next
        if side {
            guard let i=state.sessions.firstIndex(where:{$0.id==owner}) else {return}
            let turns = state.sessions[i].sideTurns ?? []
            state.sessions[i].sideTurns = turns + [turn]
            state.sideDraft = ""
            state.sideBusy = true
        } else { state.add(turn) }
        perform(request) { response in
            defer { if side { state.sideBusy=false } }
            var report = response
            report.artifact = nil
            if response.artifact == nil, response.artifact_pdf == true, let updating, response.error == nil, owner == state.session {
                showArtifact(updating.id)
                report.artifactID = updating.id
                state.artifactPDF = base?.id
            }
            if let value = response.artifact, response.error == nil, response.route != "Stopped" {
                do {
                    if server {
                        guard approvals == request.permissions, let updating,
                              try updating.readFile(in:root).source == request.artifact?.source else {
                            throw MediaFailure("The page or permissions changed. Please try again.")
                        }
                        let folder = try fileDestination(owner,nil)
                        let id = try state.saveArtifact(value,owner:owner,target:nil,base:nil,label:message,folder:folder)
                        files.revision = UUID()
                        report.artifactID = id
                        if online, let address=response.preview_url,let url=URL(string:address),
                           url.scheme=="http",url.host=="127.0.0.1" {
                            showBrowser()
                            browser.address=address
                            browser.go()
                        } else { showArtifact(id) }
                        if side {
                guard let i=state.sessions.firstIndex(where:{$0.id==owner}),
                      let j=state.sessions[i].sideTurns?.firstIndex(where:{$0.id==turn.id}) else {return}
                state.sessions[i].sideTurns?[j].result=report
                state.persist()
            } else { state.complete(turn.id,with:report,owner:owner) }
                        return
                    }
                    if ["docx","pdf"].contains(value.format) {
                        _ = try ResponseDocument.data(value.source,word:value.format=="docx")
                        report.artifactID = try state.saveArtifact(value,owner:owner,target:updating?.id,base:base?.id,label:message)
                        report.answer = "Document ready."
                        if side {
                guard let i=state.sessions.firstIndex(where:{$0.id==owner}),
                      let j=state.sessions[i].sideTurns?.firstIndex(where:{$0.id==turn.id}) else {return}
                state.sessions[i].sideTurns?[j].result=report
                state.persist()
            } else { state.complete(turn.id,with:report,owner:owner) }
                        return
                    }
                    let folder = try fileDestination(owner,updating?.name)
                    let id = try state.saveArtifact(value,owner:owner,target:updating?.id,base:base?.id,label:message,folder:folder,expected:request.artifact?.source)
                    report.artifactID = id
                    if ArtifactDraft.inlineFormats.contains(value.format) {
                        report.diagramVersion = state.sessions.first(where:{$0.id==owner})?.artifacts?.first(where:{$0.id==id})?.versions.last?.id
                    }
                    report.answer = updating == nil ? "File created." : "File updated."
                    if owner == state.session {
                        if !side && table && state.relative == request.relative { state.relative = "" }
                        let wantsEditor = message.range(of:#"(?i)\b(?:open|show|display) (?:it |this |the preview )?(?:in )?(?:the )?(?:editor|side ?bar|side pane)\b"#,options:.regularExpression) != nil
                        if !wantsEditor && (side || (report.diagramVersion != nil && response.artifact_pdf != true)) { files.revision = UUID() }
                        else if state.tab == .files && browser.shown && !files.selected.isEmpty {
                            files.revision = UUID()
                            if let name = state.active?.artifacts?.first(where:{ $0.id == id })?.name,
                               files.pendingSelection != nil {
                                files.selected = name
                                files.pendingSelection = nil
                                files.rendered = true
                            }
                        } else { showArtifact(id) }
                        if response.artifact_pdf == true { state.artifactPDF = state.selectedArtifact?.versions.last?.id }
                    }
                } catch {
                    if !["docx","pdf"].contains(value.format), updating == nil, let id = try? state.saveArtifact(value,owner:owner,target:nil,base:nil,label:message) {
                        report.artifactID = id
                        report.answer = "Draft kept in chat."
                    } else { report.error = error.localizedDescription; report.answer = nil }
                }
            }
            if side {
                guard let i=state.sessions.firstIndex(where:{$0.id==owner}),
                      let j=state.sessions[i].sideTurns?.firstIndex(where:{$0.id==turn.id}) else {return}
                state.sessions[i].sideTurns?[j].result=report
                state.persist()
            } else { state.complete(turn.id,with:report,owner:owner) }
        }
    }

    private func artifactAction(_ message:String) -> Bool {
        guard state.mode != "Literal", !hasFile, state.scheduledOwner == nil else { return false }
        if diagramAction(message,side:false) { return true }
        if ArtifactContinuation.requested(message), let checkpoint=state.active?.turns.last?.resumable(in:root) {
            createArtifact(message,kind:checkpoint.format,continuing:checkpoint)
            return true
        }
        if !message.hasPrefix("/"), ArtifactDraft.wantsNodeServer(message), let chat=state.active {
            let pages=(chat.artifacts ?? []).filter { ["html","dashboard"].contains($0.format) && $0.folder==root }
            let last=chat.turns.suffix(4).reversed().compactMap { $0.result?.artifactID }.first
            let selected=state.tab == .files && browser.shown ? pages.first(where:{ $0.name==files.selected }) : nil
            if let page=selected ?? pages.first(where:{ $0.id==last }) ?? (pages.count==1 ? pages.first : nil) {
                createArtifact(message,kind:"node-server",updating:page)
                return true
            }
            if pages.count>1 {
                state.error="Open the HTML page you want to serve in Files, then try again."
                return true
            }
        }
        if message.lowercased() == "/versions" {
            let turn = EditTurn(prompt:message,path:"")
            state.add(turn)
            var answer = "No saved artifacts in this chat."
            if let item = state.selectedArtifact {
                let rows = item.versions.enumerated().reversed().prefix(30).map { index, version in
                    "v\(index + 1) · \(version.date.formatted()) · \(version.label)"
                }
                answer = ([item.name ?? item.title] + rows).joined(separator:"\n")
                showArtifact(item.id)
            }
            state.complete(turn.id,with:EditResult(answer:answer,route:"Artifact history"))
            return true
        }
        if let chat=state.active, let last=chat.turns.last?.result?.artifactID,
           let doc=chat.artifacts?.first(where:{ $0.id==last && ["pdf","docx"].contains($0.format) }),
           message.range(of:#"(?i)^(?:please )?(?:make it|revise it|shorten it|expand it|rewrite it|update (?:the )?(?:resume|document))\b"#,options:.regularExpression) != nil,
           ArtifactDraft.portableFormat(message)==nil {
            createArtifact(message,kind:doc.format,updating:doc)
            return true
        }
        if message.hasPrefix("/artifact ") {
            createArtifact(message,kind:ArtifactDraft.kind(message) ?? "md")
            return true
        }
        if state.tab == .files && browser.shown && !state.inspector && !files.showingChanges,
           let current = state.active?.artifacts?.first(where:{ $0.folder == root && $0.name == files.selected }),
           ArtifactDraft.revision(message) {
            createArtifact(message,kind:current.format,updating:current)
            return true
        }
        if !message.hasPrefix("/"), let kind = ArtifactDraft.kind(message) {
            createArtifact(message,kind:kind)
            return true
        }
        return false
    }

    private func importArtifact(_ turn:EditTurn) {
        let owner = state.session
        let history = state.history
        let folder = root
        let picture = turn.picture, recording = turn.recording, result = turn.result
        Task { @MainActor in
            do {
                let value = try await Task.detached {
                    try ArtifactDraft.imported(picture:picture,recording:recording,result:result,history:history,root:folder)
                }.value
                guard owner == state.session else { return }
                let id = try state.saveArtifact(value,owner:owner,target:nil,base:nil,label:"Imported",folder:fileDestination(owner,nil))
                showArtifact(id)
            } catch { state.error = error.localizedDescription }
        }
    }

    func run() {
        guard ready else { return }
        // Keep a prepared revision tied to its original file even if the user
        // changes tabs or edits the note text before sending.
        if let draft = state.reviewDrafts[state.session],
           state.instruction.trimmingCharacters(in:.whitespacesAndNewlines).hasPrefix(draft.heading) {
            do {
                let target = try state.checkedReviewTarget(draft.review,artifact:draft.artifact)
                guard !state.busy, clips.pending == nil, media.evidence == nil, !hasFile,
                      state.mode != "Literal", target.folder == root, state.tab == .files,
                      browser.shown, !files.showingChanges, files.selected == target.name else {
                    throw MediaFailure("Open the reviewed file in Files with no attachments before sending this revision.")
                }
                let message = state.instruction
                state.instruction = ""
                state.reviewDrafts[state.session] = nil
                let notes = message == draft.review.brief(target.name ?? target.title) ? draft.review.open.map(\.text) : nil
                createArtifact(message,kind:target.format,updating:target,notes:notes)
            } catch { state.error = error.localizedDescription }
            return
        }
        state.reviewDrafts[state.session] = nil
        if state.busy || state.parallelOwner==state.session {
            if pendingMessages.isEmpty { state.pausedQueues.remove(state.session) }
            state.enqueue(state.instruction,owner:state.session,fromComposer:true)
            state.instruction = ""
            if let editor = state.mainComposer { editor.window?.makeFirstResponder(editor) }
            return
        }
        let draft = state.instruction.trimmingCharacters(in: .whitespacesAndNewlines)
        if let clip = clips.pending {
            searchRecording(draft.isEmpty ? "Summarize this recording." : draft,attachment:clip)
            return
        }
        if let picture = media.evidence {
            sendLocalConversation(draft.isEmpty ? (picture.pdfPages != nil ? "Summarize this PDF." : "Describe this picture briefly.") : draft, picture:picture)
            return
        }
        if hasTable && !isToolCommand, let kind = ArtifactDraft.kind(draft,table:true) {
            state.instruction = ""
            createArtifact(draft,kind:kind,table:true)
            return
        }
        if hasTable && !isToolCommand {
            let turn = EditTurn(prompt:draft,path:state.relative)
            state.add(turn)
            state.instruction = ""
            perform(EditRequest(root:root,relative:state.relative,instruction:draft,mode:state.mode,
                                needle:"",replacement:"",operation:"table",network_allowed:false)) {
                state.complete(turn.id,with:$0)
                drainQueue()
            }
            return
        }
        let lower = draft.lowercased()
        let workspaceIntent = !hasFile && state.scheduledOwner==nil && state.mode != "Literal" ? WorkspaceIntent.classify(draft,following:state.active?.turns.last?.result?.route=="Kanban" && state.active?.projectTasks?.isEmpty==false) : "other"
        if workspaceIntent != "other" {
            let owner=state.session,turn=EditTurn(prompt:draft,path:"")
            state.instruction=""
            state.add(turn)
            state.busy=true
            Task { @MainActor in
                defer {state.busy=false; drainQueue()}
                do {
                    let answer:String
                    if workspaceIntent=="help" {answer=state.workspaceHelp(offline:offline,policy:approvals)}
                    else if workspaceIntent=="start" && approvals=="Preview only" {answer="Preview only is on. I haven’t queued any changes."}
                    else {answer=try await state.planBoard(workspaceIntent=="status" ? "/kanban status" : WorkspaceIntent.command(draft),owner:owner,question:draft)}
                    state.complete(turn.id,with:EditResult(answer:answer,route:"Kanban"),owner:owner)
                } catch {
                    state.complete(turn.id,with:EditResult(response_state:"failed",answer:error.localizedDescription,route:"Kanban"),owner:owner)
                }
            }
            return
        }
        let directURL = lower.range(of: #"^(?:(?:could|can|would) you )?(?:please )?(?:open|visit|go to) (?:https?://|(?:[a-z0-9-]+\.)+[a-z]{2,}(?:[/? ]|$))"#,options:.regularExpression) != nil
        let browserIntent = browser.shown && browser.livePage && state.tab == .web && !state.inspector && !hasFile && lower.range(of: #"^(click |hover |scroll |type |summarize this page|what.s on this page)"#,options:.regularExpression) != nil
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
            perform(EditRequest(root:"",relative:"",instruction:goal,mode:"Automatic",needle:"",replacement:"",operation:"browser",history:state.active?.chatHistory.suffix(4).reversed().prefix { $0.observation == "BROWSER" }.reversed().map { $0 },session_id:state.session.uuidString)) {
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
        guard clips.status.isEmpty, !runtime.isEmpty else { return }
        if let request = state.claimBot(now:Date(),mode:preferredEngine,policy:approvals,online:online) {
            perform(request) { result in state.finishBot(request,result,automatic:true) }
            return
        }
        guard let delivery = state.claimScheduled(at: Date(), mode:preferredEngine,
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

    private func searchPDF(_ message:String) -> Bool {
        let q = message.trimmingCharacters(in:.whitespacesAndNewlines).lowercased()
        let forced = q.hasPrefix("/pdf ")
        guard forced || (!q.hasPrefix("/") && (q.hasSuffix("?") || q.range(of:#"^(what|where|who|how|when|which|why|find|search|summari[sz]e|explain|and|tell me|does|is|page|show me|more|give me)\b|\b(pdf|document)\b"#,options:.regularExpression) != nil)) else { return false }
        let docs = state.active?.turns.reversed().compactMap(\.picture).filter(\.isPDF) ?? []
        guard !docs.isEmpty else { return false }
        let chat = state.session, url = state.history
        let last = state.active?.turns.last
        let recent = last?.pdfID ?? (last?.picture?.isPDF == true ? last?.picture?.id : nil)
        let prior = last?.pdfHits ?? []
        state.busy = true
        Task { @MainActor in
            let result = await Task.detached(priority:.userInitiated) {
                Result { try PDFMatch.search(message,documents:docs,history:url,recent:recent,prior:prior) }
            }.value
            state.busy = false
            guard state.session == chat else {
                state.enqueue(message,owner:chat)
                return
            }
            switch result {
            case .success(let match?):
                sendLocalConversation(message,picture:nil,match:match,previous:recent == match.document ? last?.prompt : nil)
            case .success(nil): submitChat(message,edit:false,checkedPDF:true)
            case .failure(let error):
                let turn = EditTurn(prompt:message,path:"")
                state.add(turn)
                state.complete(turn.id,with:EditResult(receivedAt:Date(),answer:error.localizedDescription,route:"PDF search"))
                drainQueue()
            }
        }
        return true
    }

    private func submitChat(_ message: String, edit: Bool, resuming: EditTurn? = nil, folder: String? = nil, checkedPDF:Bool = false, checkedRecording:Bool = false) {
        if !edit, resuming == nil, state.active?.turns.last?.result?.pending_tool == nil, artifactAction(message) { return }
        if !edit, resuming == nil, state.scheduledOwner == nil, let proposal = TimerCommand.parse(message) {
            let owner = state.session
            let turn = EditTurn(prompt:message, path:"")
            state.add(turn)
            var request = EditRequest(root:"",relative:"",instruction:message,mode:state.mode,needle:"",replacement:"",operation:"chat",session_id:owner.uuidString)
            switch proposal {
            case .help: request.timer_candidate = "help"
            case .list: request.timer_candidate = "list"
            case .add(let minutes,let text): request.timer_candidate = "Every \(minutes) minutes: \(text)"
            case .update(_,let change):
                switch change {
                case .edit(let minutes,let text): request.timer_candidate = "Every \(minutes) minutes: \(text)"
                case .remove: request.timer_candidate = "remove"
                case .pause: request.timer_candidate = "pause"
                case .resume: request.timer_candidate = "resume"
                }
            }
            perform(request) { result in
                var report = result
                if result.timer_reviewed == true, owner == state.session, state.scheduledOwner == nil {
                    let changes: Bool
                    switch proposal {
                    case .list, .help: changes = false
                    default: changes = true
                    }
                    var allowed = !changes || approvals == "Auto"
                    if changes && approvals == "Ask first" {
                        let alert = NSAlert()
                        alert.messageText = "Change scheduled tasks in this chat?"
                        alert.informativeText = message
                        alert.addButton(withTitle:"Allow")
                        alert.addButton(withTitle:"Cancel")
                        allowed = alert.runModal() == .alertFirstButtonReturn
                    }
                    if allowed, owner == state.session, let answer = state.timerTool(message) {
                        report = EditResult(answer:answer,route:"Scheduled tasks")
                    }
                }
                state.complete(turn.id,with:report,owner:owner)
                drainQueue()
            }
            return
        }
        let history = state.active?.chatHistory ?? []
        let previous = state.active?.turns.last?.result
        let pending = edit ? nil : previous?.pending_tool
        if !checkedPDF, !checkedRecording, !edit, resuming == nil, pending == nil, state.scheduledOwner == nil,
           !recordings.isEmpty, !message.hasPrefix("/") { searchRecording(message); return }
        if !checkedPDF, !edit, resuming == nil, pending == nil, state.scheduledOwner == nil, searchPDF(message) { return }
        let request = EditRequest(root: folder ?? root, relative: edit ? state.relative.trimmingCharacters(in: .whitespaces) : "",
                                  instruction: message, mode: edit && state.mode.hasPrefix("0.6B") ? "0.6B adapter" : state.mode,
                                  needle: state.needle, replacement: state.replacement,
                                  operation: edit ? nil : "chat", history: edit ? nil : history,
                                  browser_page: edit || resuming != nil ? nil : (hasResearch || (browser.livePage && browser.shown && state.tab == .web)),
                                  handoffs: state.contextForMentions(in: message),
                                  session_id: state.session.uuidString,
                                  pending_tool: pending, steerable: edit ? nil : !message.trimmingCharacters(in:.whitespacesAndNewlines).hasPrefix("/"),
                                  permissions: edit ? nil : approvals,
                                  excluded_roles: edit ? nil : excludedRoles.split(separator:",").map(String.init),
                                  spoken_style: !edit && media.spokenReplies)
        let prompt = request.mode == "Literal" ? "Replace “\(request.needle)” with “\(request.replacement)”" : request.instruction
        let turn = resuming ?? EditTurn(prompt: prompt, path: request.relative)
        if resuming == nil { state.add(turn) }
        if !edit && state.scheduledOwner == nil { media.markTurn(turn.id) }
        state.error = nil
        state.vmStatus = nil
        state.needle = ""
        state.replacement = ""
        answerTurn(request, turn:turn)
    }

    private func answerTurn(_ request: EditRequest, turn: EditTurn) {
        let owner = request.session_id.flatMap { UUID(uuidString:$0) } ?? state.session
        if request.steerable == true && state.scheduledOwner == nil { state.runningChat = owner }
        state.generating = request.steerable == true
        perform(request) { response in
            state.runningChat = nil
            state.generating = false
            if let prompt = state.applySteering(to:turn.id,owner:owner,response:response) {
                var revised = request
                revised.operation = "revise"
                revised.instruction = prompt
                answerTurn(revised,turn:turn)
                return
            }
            if owner != state.session {
                state.complete(turn.id,with:response,owner:owner)
                recordOutputs(response,request:request,owner:owner)
            } else {
                finishTurn(response, request:request, turn:turn)
            }
        }
    }

    private func finishTurn(_ reply: EditResult, request: EditRequest, turn: EditTurn) {
        let response:EditResult = {
            var result=reply
            if result.route == "Search review", request.session_id == state.session.uuidString,
               let last=state.active?.turns.dropLast().last?.result, last.public_query == result.public_query {
                result.links=last.links
            }
            return result
        }()
        if response.route == "Search review",
           response.public_query == nil || response.public_query != request.history?.last?.public_query {
            state.complete(turn.id,with:EditResult(response_state:"failed",answer:"I couldn’t match this comparison to the last search.",route:"Tackhammer"),owner:request.session_id.flatMap { UUID(uuidString:$0) })
            return
        }
        if response.email_preview == true, let html = response.email_html,
           request.session_id == state.session.uuidString, state.scheduledOwner == nil {
            showEmail(html)
        }
        if let goal = response.browser_goal, request.browser_page != nil {
            guard online, request.session_id == state.session.uuidString else {
                state.complete(turn.id,with:EditResult(answer:"Browser session unavailable.",route:"Tackhammer"))
                return
            }
            let quiet = response.background_research == true || (hasResearch && !(browser.shown && state.tab == .web) && !goal.hasPrefix("https://"))
            if quiet {
                research.researchOwner=state.session
                research.backgroundRead=true
                research.shown=true
                research.needsInput=false
                research.web.setFrameSize(NSSize(width:1024,height:800))
            } else { showBrowser() }
            executeRequest(EditRequest(root:"",relative:"",instruction:goal,mode:"Automatic",needle:"",replacement:"",operation:"browser",history:state.active?.chatHistory.suffix(4).reversed().prefix { $0.observation == "BROWSER" }.reversed().map { $0 },session_id:state.session.uuidString), backgroundRead:quiet) {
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
        if response.web_query == nil && request.session_id == state.session.uuidString && response.error == nil {
            media.reply(turn.id, response.visibleAnswer)
        }
        state.reviewPath = response.source_path ?? turn.path
        state.gitStatus = nil
        recordOutputs(response, request:request, owner:state.session)
        if online, request.session_id == state.session.uuidString, state.scheduledOwner == nil, let address = response.preview_url,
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
        state.searchOwner=state.session
        state.webSide = side
        state.lookupID = response.lookup_id
        state.lookupProvider = response.provider ?? "Bing"
        state.webQuery = query
        let granted = state.searchGrants[state.session]?.contains(state.searchScope)==true
            || WebPermissions.permits(["search", state.searchScope])
        if (granted || (response.lookup_id=="google" && approvals=="Auto")), approvals != "Preview only", online, !state.busy, state.scheduledOwner==nil {
            searchWeb(query)
        } else { state.confirmWeb = true }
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
        guard online, approvals != "Preview only", state.searchOwner==state.session, !state.busy, let id = state.webTurn else { cancelLookup(); return }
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
        if state.lookupID == "google" {
            let session=state.session
            let policy=approvals
            state.busy=true
            state.stopping=false
            state.activityStart=Date()
            state.events=["Searching Google in the background"]
            state.cancellableTurn=UUID()
            Task { @MainActor in
                let search=BackgroundSearch()
                let result=await search.search(query) {
                    online && approvals==policy && session==state.session && !state.stopping && state.scheduledOwner==nil
                }
                if result.response_state=="observed", !search.evidence.isEmpty, online,
                   session==state.session, approvals==policy, !state.stopping {
                    let request=EditRequest(root:"",relative:"",instruction:query,mode:side ? state.sideMode : state.mode,
                        needle:"",replacement:"",operation:"searchReview",search_evidence:search.evidence,session_id:session.uuidString)
                    perform(request) { reviewed in
                        state.sideBusy=false
                        guard session==state.session else { return }
                        var final=result
                        if reviewed.route=="Stopped" || !online || approvals != policy {
                            final=EditResult(response_state:"stopped",answer:"Search stopped.",route:"Stopped")
                        } else if reviewed.route=="Search review", reviewed.public_query==query, let answer=reviewed.answer, !answer.isEmpty {
                            final.answer=answer
                            final.review_model=reviewed.review_model
                            final.review_generated=reviewed.review_generated
                        }
                        finishLookup(id,side:side,reply:final)
                    }
                    return
                }
                state.busy=false
                state.sideBusy=false
                state.cancellableTurn=nil
                state.stopping=false
                if session==state.session { finishLookup(id,side:side,reply:result) }
                drainQueue()
            }
            return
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

    private func reviewPatch(_ result: EditResult, path: String) {
        state.result = result
        state.reviewPath = result.source_path ?? path
        state.gitStatus = nil
        state.vmStatus = nil
        state.inspector = true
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

    private func digestIfIdle() {
        guard memoryEnabled, !state.busy, !state.sideBusy, !media.recording,
              !state.memoryQueue.isEmpty, Date() >= state.digestAfter else { return }
        let owners = Set(state.sessions.filter { $0.archived != true }.map(\.id))
        let batch = state.memoryQueue.filter { owners.contains($0.0) }
        state.memoryQueue.removeAll()
        guard !batch.isEmpty else { return }
        let generation = state.memoryGeneration
        let snapshot = localFacts
        let request = EditRequest(root:"", relative:"", instruction:"", mode:state.mode, needle:"", replacement:"",
            operation:"digestMemory", history:batch.map { ChatPair(user:$0.1,assistant:"") },
            network_allowed:false, learn_memory:true,
            saved_facts:LocalFact.read(snapshot).filter { $0.applies(to:"") })
        Task(priority:.utility) {
            guard let response = try? await Worker.shared.run(request,id:UUID(),runtime:URL(fileURLWithPath:runtime),
                      telemetry:state.telemetry,browser:nil,interaction:{ _ in nil },progress:{ _ in }),
                  memoryEnabled, state.memoryGeneration == generation, localFacts == snapshot,
                  batch.allSatisfy({ pair in state.sessions.contains { $0.id == pair.0 && $0.archived != true } }),
                  let facts = response.learned_facts, !facts.isEmpty else { return }
            localFacts = LocalFact.merge(snapshot,facts,root:"")
        }
    }

    // Only the accepted text reaches the transcript and spoken preview.
    // Grow one immutable prefix without tying up the inference worker.
    func perform(_ request: EditRequest, receive: @escaping (EditResult) -> Void) {
        executeRequest(request,backgroundRead:false,receive:receive)
    }

    func executeRequest(_ request: EditRequest, backgroundRead:Bool, receive: @escaping (EditResult) -> Void) {
        var request = request
        let owner = state.runningChat ?? state.session
        let chat = state.sessions.first { $0.id == owner }
        if ["chat","side","revise","localConversation","recording","prepareRecording"].contains(request.operation ?? "") { request.conserve_energy = MediaPower.conserve }
        if request.operation == "apply" { request.learn_memory = memoryEnabled }
        request.creative_enabled = creativeEnabled
        if request.operation=="mcp", state.scheduledOwner == nil, request.mcp_settings != true {
            request.session_id=owner.uuidString
        }
        if request.operation != "bash" {
            request.live_workspace = !request.root.isEmpty && ((owner == state.session && shell.workspace == request.root) || chat?.terminalWorkspace == true || chat?.artifacts?.contains(where:{ $0.folder == request.root }) == true)
        }
        if let op = request.operation, ["chat","bash","web","lookup","mcp","browser","side","revise"].contains(op) {
            request.network_allowed = request.operation == "bash" && request.live_workspace == true ? false : online
            request.permissions = approvals
        }
        if request.operation=="botRun", online, let bot=state.bots.first(where:{$0.id.uuidString==request.session_id}),
           bot.allowsInternet, request.bot_internet == true, bot.plan.tools.contains("web"), !bot.paused, bot.approvedCalls, !bot.folderChanged,
           bot.plan == request.bot_plan, bot.projectInputs == request.bot_inputs {
            request.bot_web_query=bot.projectInputs?["web"]
        }
        if state.scheduledOwner == nil, request.operation == "chat" || request.operation == "side" {
            let turns = request.operation == "side" ? chat?.sideTurns : chat?.turns
            request.attachMCPHistory(turns)
        }
        let jobSide = request.operation == "side"
        let jobTurn = request.operation?.hasPrefix("bot") == true ? nil : (jobSide ? chat?.sideTurns : chat?.turns)?.last?.id
        // Persist the original user goal for every tool before dispatch. Only
        // typed recovery handlers can resume side effects after a restart.
        if request.recover_job != true, state.scheduledOwner == nil, let jobTurn,
           let i=state.sessions.firstIndex(where:{$0.id==owner}) {
            var changed=false
            if jobSide, let j=state.sessions[i].sideTurns?.indices.last,
               state.sessions[i].sideTurns?[j].id==jobTurn, state.sessions[i].sideTurns?[j].result==nil {
                state.sessions[i].sideTurns?[j].inFlight=true
                changed=true
            } else if !jobSide, let j=state.sessions[i].turns.indices.last,
                      state.sessions[i].turns[j].id==jobTurn, state.sessions[i].turns[j].result==nil {
                state.sessions[i].turns[j].inFlight=true
                if request.operation == "artifact" {
                    let stem = state.telemetry.deletingPathExtension().lastPathComponent
                    state.sessions[i].turns[j].artifactDraftID = UUID(uuidString:String(stem.dropFirst("impulse-studio-".count)))
                }
                changed=true
            }
            if changed && !state.persist() {
                receive(EditResult(error:"Could not save the goal. No new tool was started."))
                return
            }
        }
        let memoryGeneration = state.memoryGeneration
        let voice = request.operation == "localConversation" && request.pdf_pages == nil && request.image_notes == nil
        if (request.operation == "chat" || request.operation == "side" || voice), state.scheduledOwner == nil {
            request.preview_bridge = request.operation=="chat" && owner == state.session && online && request.session_id == owner.uuidString
            if !voice { request.snapshot_bridge = owner == state.session && (shell.running || (browser.livePage && browser.shown && state.tab == .web)) }
            request.profile_name = String(profileName.trimmingCharacters(in:.whitespacesAndNewlines).prefix(60))
            if memoryEnabled {
                request.user_memory = String(personalNotes.prefix(3000))
                request.learn_memory = request.operation == "chat" || voice
                request.saved_facts = LocalFact.read(localFacts).filter { $0.applies(to:request.root) }
            }
            if memoryEnabled, projectRecall, request.operation == "chat", !request.root.isEmpty, request.root == chat?.root {
                request.project_memory = state.sessions.lazy.filter {
                    $0.id != owner && $0.archived != true && $0.root == request.root
                }.prefix(8).map { chat in
                    chat.chatHistory.filter { $0.observation == nil && ($0.source_paths ?? []).isEmpty && !$0.user.hasPrefix("/") }
                        .suffix(12).map { ChatPair(origin_chat:chat.id,user:String($0.user.prefix(400)),assistant:String($0.assistant.prefix(300)),outcome:$0.outcome) }
                }
            }
        }
        try? FileManager.default.removeItem(at:state.interrupt)
        let id = UUID()
        state.liveDraft = false
        files.endDrafts()
        try? FileManager.default.removeItem(at:state.draftDirectory)
        state.streamsReply = state.scheduledOwner == nil && request.pdf_pages == nil &&
            request.image_notes == nil && !NSWorkspace.shared.accessibilityDisplayShouldReduceMotion &&
            ["chat","side","revise","localConversation"].contains(request.operation ?? "")
        state.writingFile = request.operation == "artifact"
        state.cancellableTurn = ["chat","side","revise","preview","localConversation","recording","artifact","botPlan","botRun","botChat","searchReview"].contains(request.operation ?? "preview") ? id : nil
        state.stopping = false
        state.liveAgents = []
        state.busy = true
        try? FileManager.default.removeItem(at: state.telemetry)
        state.activityStart = Date()
        state.phaseStart=state.activityStart
        state.phaseTotals=[:]
        state.lastTelemetryStage = ""
        state.events = [request.operation == "searchReview" ? "Comparing results and tradeoffs" : request.operation == "mcp" ? "Preparing MCP request" : "Starting · " + (request.operation ?? "edit")]
        state.sample = InferenceSample(stage: "Starting")
        state.metering = request.operation != "mcp"
        let runtimeURL = URL(fileURLWithPath: runtime, isDirectory: true)
        Task {
            var response: EditResult
            let worker = request.operation == "mcp" ? Worker.mcp : Worker.shared
            let saved = UserDefaults.standard.data(forKey:"tackhammer.servers.v1")
            let servers = state.scheduledOwner == nil ? ServerBookmark.decode(saved) : []
            do {
                if state.stopping { throw CancellationError() }
                response = try await worker.run(request, id:id, runtime: runtimeURL, telemetry: state.telemetry, browser: request.operation == "browser" ? (backgroundRead ? research : browser) : nil,
                connections:servers, mcpAllowed:{
                    guard state.scheduledOwner == nil, !state.stopping else { return false }
                    if request.operation == "browser" {
                        return online && owner==state.session && (backgroundRead ? (research.researchOwner==owner && research.shown) : (state.tab == .web && browser.shown)) &&
                            approvals==request.permissions && approvals != "Preview only"
                    }
                    if request.operation == "botRun" {
                        return state.permitsBotStep(request, policy:approvals, online:online, servers:saved)
                    }
                    return online && UserDefaults.standard.data(forKey:"tackhammer.servers.v1") == saved && owner == state.workOwner && approvals == request.permissions
                }, snapshot: { tool in
                    if tool.hasPrefix("PREVIEW ") {
                        guard request.preview_bridge == true, online, owner==state.session,
                              state.scheduledOwner==nil, !state.stopping, approvals==request.permissions,
                              let url=URL(string:String(tool.dropFirst(8))),
                              url.absoluteString.range(of:"^http://127[.]0[.]0[.]1:[0-9]{4,5}/[a-f0-9]{32}/$",options:.regularExpression) != nil,
                              let port=url.port, (1024...65535).contains(port) else { return nil }
                        showBrowser()
                        browser.address=url.absoluteString
                        browser.go()
                        for _ in 0..<100 {
                            try? await Task.sleep(for:.milliseconds(120))
                            guard owner==state.session, !state.stopping, online, approvals==request.permissions,
                                  state.tab == .web, browser.shown, !Task.isCancelled else { return nil }
                            if browser.web.url==url, !browser.web.isLoading, browser.web.window?.isVisible==true,
                               let text=try? await browser.web.evaluateJavaScript("document.body.innerText.slice(0, 4096)") as? String,
                               !text.isEmpty, browser.web.url==url, owner==state.session {
                                return text
                            }
                        }
                        return nil
                    }
                    guard request.snapshot_bridge == true, owner == state.session,
                          !state.stopping, approvals != "Preview only" else { return nil }
                    let value = await liveSnapshot(tool, shell:shell, browser:browser,
                                                   allowBrowser:online && state.tab == .web)
                    guard owner == state.session, !state.stopping, approvals != "Preview only",
                          tool != "BROWSER" || (online && state.tab == .web && browser.shown) else { return nil }
                    return value
                },
                checkpoint: { record in
                    guard let jobTurn, state.scheduledOwner == nil else { return false }
                    return state.checkpointJob(record,owner:owner,turn:jobTurn,side:jobSide)
                },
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
                state.receiveSample(sample)
                var metrics = sample
                metrics.partial = nil
                if metrics.model != nil { state.lastInference = metrics }
            }
            if let stage = state.sample?.stage { state.recordStage(stage) }
            if let paths = response.sources { for hit in paths { state.record("Read " + hit.path) } }
            let usage = RequestTokens(sample:state.sample,response:response)
            // Preserve a checkpoint if the worker process exits before the final reply.
            if response.error != nil, !state.stopping, let jobTurn, state.workOwner==owner,
               let latest = state.sessions.first(where: { $0.id == owner }),
               let last=(jobSide ? latest.sideTurns : latest.turns)?.last,
               last.id==jobTurn, let saved=last.result, saved.interruptedJob != nil {
                response=saved
            }
            state.streamsReply = false
            if state.stopping && response.outputs == nil {
                let partial = state.writingFile ? "" : (state.sample?.partial ?? "")
                response = EditResult(answer:partial.isEmpty ? "Stopped." : partial + "\n\n_Stopped._",route:"Stopped")
                if request.operation=="artifact", let jobTurn,
                   let i=state.sessions.firstIndex(where:{$0.id==owner}),
                   let j=state.sessions[i].turns.firstIndex(where:{$0.id==jobTurn}),
                   var checkpoint=state.sessions[i].turns[j].continuation {
                    checkpoint.draft=ArtifactContinuation.read(state.draftDirectory) ?? checkpoint.draft
                    state.sessions[i].turns[j].continuation=checkpoint
                    response.response_state="stopped"
                    response.answer=checkpoint.draft == nil ? "Stopped before a draft was saved. You can retry the request." : "Stopped. Your draft is saved. Say “continue” to resume."
                    state.persist()
                }
                if state.queued.contains(where: { $0.session == owner }) { state.pausedQueues.insert(owner) }
            }
            state.cancellableTurn = nil
            state.stopping = false
            state.record(response.error == nil ? (response.route ?? "Completed") : "Failed")
            state.metering = false
            if request.operation != "mcp", usage.total > 0 {
                let updated = TokenTotals.read(tokenTotals).current(adding: usage.total)
                if let data = try? JSONEncoder().encode(updated) { tokenTotals = data }
                estimatedAPIUSD += Self.estimatedCost(input:usage.input,output:usage.output)
            }
            if memoryEnabled, state.memoryGeneration == memoryGeneration, request.learn_memory == true, owner == state.session, response.error == nil,
               !state.stopping, let additions = response.learned_facts {
                localFacts = LocalFact.merge(localFacts, additions, root:request.root)
            }
            if memoryEnabled, state.memoryGeneration == memoryGeneration, request.learn_memory == true, owner == state.session, !state.stopping,
               response.error == nil, response.visibleAnswer != nil, response.route != "Stopped",
               request.operation == "chat" || voice, request.pending_tool == nil, request.handoffs?.isEmpty != false,
               request.instruction.count <= 900, !request.instruction.hasPrefix("/") {
                state.memoryQueue.append((owner,request.instruction))
                state.memoryQueue = Array(state.memoryQueue.suffix(12))
            }
            state.digestAfter = Date().addingTimeInterval(12)
            response.learned_facts = nil
            response.receivedAt = Date()
            response.activitySeconds = max(0,Date().timeIntervalSince(state.activityStart))
            state.finishPhase()
            response.activity = state.events + (state.timingSummary.isEmpty ? [] : [state.timingSummary])
            state.liveDraft = false
            files.endDrafts()
            try? FileManager.default.removeItem(at:state.draftDirectory)
            state.writingFile = false
            state.busy = false
            receive(response)
            drainQueue()
        }
    }

    func checkGuest() {
        guard approvals != "Preview only", let result = state.result, let candidate = result.candidate else { return }
        state.vmStatus = "Starting the offline workspace…"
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

private struct RevisionStatus: View {
    let edited: Bool
    let events: [String]
    let trace: (String) -> Void


    var body: some View {
        Group {
            if let label = ConversationProgress.revision(events, edited: edited) {
                HStack(spacing: 6) {
                    ProgressView().controlSize(.mini).accessibilityHidden(true)
                    Text(label).font(.callout).foregroundStyle(.secondary)
                }
                .frame(maxWidth: .infinity, alignment: .leading)
                .padding(.horizontal, 16).padding(.vertical, 4)
                .accessibilityElement(children: .combine)
                .onAppear { trace("footer " + label) }
                .onChange(of: label) { _, value in trace("footer " + value) }
            }
        }
    }
}

// Keep execution details available without adding a second transcript.
enum ConversationProgress {
    static func revision(_ events: [String], edited: Bool) -> String? {
        if edited { return "Revising…" }
        for event in events.reversed() {
            switch event {
            case "Decoding", "Working", "Writing": continue
            case "Checking an alternate ending", "Finishing the story from the last complete scene":
                return "Revising the ending…"
            case "Checking the resolution against the original request":
                return "Checking the ending…"
            case "Developing the scene before the ending":
                return "Expanding the scene…"
            case "Checking the revised scene against earlier events":
                return "Checking continuity…"
            case "Retrying after repetition": return "Revising the draft…"
            default:
                if event.hasPrefix("Revising ") { return "Revising the draft…" }
                if event.hasPrefix("Checking the ") { return "Checking the draft…" }
                return nil
            }
        }
        return nil
    }

    // Only describe observed events. Never interpolate model output or tool arguments.
    static func update(_ items: [String]) -> String? {
        guard let event = items.last else { return nil }
        switch event {
        case "Waiting for another local task to release the model":
            return nil
        case "Context automatically compacted":
            return "I’ve condensed the conversation for the next step. The full chat is still here."
        case "Checking an alternate ending":
            return "I’m revising the ending."
        case "Checking the resolution against the original request":
            return "I’m checking whether the ending delivers what you asked for."
        case "Checking the revised scene against earlier events":
            return "I’m checking that the revised scene still fits what happened earlier."
        case "Finishing the story from the last complete scene":
            return "I’m picking up from the last complete scene to finish the story."
        case "Developing the scene before the ending":
            return "I’m giving the scene before the ending more room to unfold."
        case "Retrying after repetition":
            return "The draft started repeating itself. I’m taking another pass."
        default:
            if event.hasPrefix("Checking the "), event.hasSuffix("-word draft") { return "Checking the draft" }
            if event.hasPrefix("Memory available · resuming") { return "I have room to continue where I left off." }
            if event.hasPrefix("Waiting for memory") { return "I’ll continue automatically when more memory is available." }
            return nil
        }
    }
}

private final class CanvasTrailState: ObservableObject { @Published var shown = false }

private struct CanvasTrail<Detail: View>: View {
    let items: [String]
    let thinking: Bool
    let streaming: Bool
    private var label: String {
        ConversationProgress.update(items) ?? (streaming ? "Writing" : "Thinking")
    }
    @ViewBuilder let detail: () -> Detail
    @StateObject private var panel = CanvasTrailState()

    private var milestones: [String] {
        var result: [String] = []
        for item in items {
            let step: String
            if item == "Context automatically compacted" { step = "Conversation compacted" }
            else if item.hasPrefix("Memory available · resuming") { step = "Resumed after a memory wait" }
            else { step = ActivitySummary.current(item) }
            guard !["Thinking", "Working", "Starting", "Planning", "Writing a reply"].contains(step),
                  !result.contains(step) else { continue }
            result.append(step)
        }
        return Array(result.suffix(4))
    }

    var body: some View {
        Button { panel.shown.toggle() } label: {
            if thinking {
                Text(verbatim: label)
                    .font(.callout).foregroundStyle(.secondary)
                    .multilineTextAlignment(.leading).fixedSize(horizontal:false, vertical:true)
            } else {
                Image(systemName:"ellipsis").frame(width:24,height:24)
            }
        }
        .buttonStyle(.plain)
        .accessibilityLabel(thinking ? label + ", show activity" : "Show activity")
        .help("Show activity")
        .popover(isPresented:$panel.shown) {
            VStack(alignment:.leading,spacing:10) {
                ForEach(milestones,id:\.self) { step in
                    Text(verbatim:step).lineLimit(2).foregroundStyle(.secondary)
                }
                DisclosureGroup("Details") {
                    ScrollView { detail() }.frame(maxHeight:250)
                }
            }
            .font(.callout).frame(width:290,alignment:.leading).padding(14)
        }
    }
}

private struct InferencePulse: View {
    let busy: Bool
    let waiting: Bool
    let tokens: Int?
    let stage: String
    @Environment(\.accessibilityReduceMotion) private var reduceMotion
    final class Light: ObservableObject { @Published var flash = false }
    @StateObject private var light = Light()

    var body: some View {
        let color: Color = waiting ? .orange : (busy ? TackPalette.action : .secondary)
        let bright = busy && !waiting && (light.flash || reduceMotion)
        Circle()
            .fill(color.opacity(bright || waiting ? 1 : busy ? 0.55 : 0.35))
            .frame(width:8,height:8)
            .overlay(Circle().stroke(.primary.opacity(0.12),lineWidth:0.5))
            .shadow(color:bright ? color.opacity(0.65) : .clear,radius:3)
            .accessibilityHidden(true)
            .task(id:"\(busy)-\(waiting)-\(stage)-\(tokens ?? 0)-\(reduceMotion)") {
                light.flash = false
                guard busy, !waiting, !reduceMotion else { return }
                light.flash = true
                do { try await Task.sleep(for:.milliseconds(105)) } catch { return }
                light.flash = false
            }
    }
}

private struct FooterHint: ViewModifier {
    let label:String
    let keys:String
    let leading:Bool
    final class Hover: ObservableObject { @Published var active = false }
    @StateObject private var hover = Hover()
    init(_ label:String,keys:String = "",leading:Bool = false) {
        self.label = label
        self.keys = keys
        self.leading = leading
    }
    func body(content:Content) -> some View {
        content.background(Color.primary.opacity(hover.active ? 0.07 : 0),in:Capsule())
            .contentShape(Rectangle()).onHover { hover.active = $0 }
            .accessibilityLabel(label)
            .overlay(alignment:leading ? .topLeading : .topTrailing) {
                if hover.active {
                    HStack(spacing:7) {
                        Text(label)
                        if !keys.isEmpty { Text(keys).padding(.horizontal,6).padding(.vertical,2).background(.white.opacity(0.22),in:Capsule()) }
                    }.font(.system(size:12,weight:.medium)).foregroundStyle(.white).fixedSize()
                        .padding(.horizontal,11).frame(height:32).background(Color(white:0.12),in:Capsule())
                        .shadow(color:.black.opacity(0.16),radius:5,y:2).offset(y:-38)
                        .allowsHitTesting(false).accessibilityHidden(true)
                }
            }
    }
}

struct LocalFact: Codable, Identifiable, Sendable {
    var kind, text, vector: String
    var replaces: [String]? = nil
    var project: String?
    var id: String { kind + "\n" + (project ?? "") + "\n" + text.lowercased() }
    func applies(to root:String) -> Bool {
        kind == "personal" ? project == nil : kind == "project" && !root.isEmpty && project == root
    }
    static func read(_ data:Data) -> [Self] {
        (try? JSONDecoder().decode([Self].self,from:data)) ?? []
    }
    // Replace single-valued corrections only within the same scope.
    private var slot:String? {
        let value = text.lowercased()
        if kind == "personal" {
            if value.hasPrefix("my name is ") || value.hasPrefix("my preferred name is ") || value.hasPrefix("call me ") { return "name" }
            if value.hasPrefix("my pronouns are ") { return "pronouns" }
        }
        if kind == "project", value.hasPrefix("in this project, "), let range = value.range(of:" indentation uses ") {
            return String(value[..<range.lowerBound])
        }
        return nil
    }
    static func merge(_ data:Data,_ items:[Self],root:String) -> Data {
        var facts = read(data)
        for var item in items {
            item.project = item.kind == "project" ? root : nil
            guard item.applies(to:root), Data(base64Encoded:item.vector)?.count == 512 else { continue }
            let replaced = Set(item.replaces ?? [])
            item.replaces = nil
            facts.removeAll { prior in
                (item.kind == "personal" && prior.kind == "personal" && prior.project == nil && replaced.contains(prior.text)) ||
                prior.id == item.id || (item.slot != nil && prior.slot == item.slot &&
                    prior.kind == item.kind && prior.project == item.project)
            }
            facts.insert(item,at:0)
        }
        return (try? JSONEncoder().encode(Array(facts.prefix(128)))) ?? data
    }
}

private enum RailStyle {
    static let text = Font.system(size:14)
    static let height: CGFloat = 34
    static let inset: CGFloat = 9
    static let icon: CGFloat = 22
    static let gap: CGFloat = 9
    static let indent = icon + gap
}

private struct RailLabel: View {
    let title:String
    let icon:String
    var folder = false
    var body: some View {
        HStack(spacing:RailStyle.gap) {
            Image(systemName:icon).foregroundStyle(folder ? Color.secondary : Color.primary)
                .frame(width:RailStyle.icon)
            Text(title).lineLimit(1).truncationMode(folder ? .middle : .tail)
        }.padding(.leading,RailStyle.inset)
            .frame(maxWidth:.infinity,minHeight:RailStyle.height,alignment:.leading)
            .contentShape(Rectangle())
    }
}

private struct RailHeading: ViewModifier {
    func body(content:Content) -> some View {
        content.font(.callout).foregroundStyle(.secondary)
            .padding(.leading,10).padding(.vertical,9)
    }
}

private struct RailSearch: ViewModifier {
    func body(content:Content) -> some View {
        content.padding(9).overlay(RoundedRectangle(cornerRadius:16).strokeBorder(.secondary.opacity(0.25)))
    }
}

private struct RailSelection: ViewModifier {
    let selected:Bool
    var hovered = false
    func body(content:Content) -> some View {
        content.background(Color.primary.opacity(selected ? 0.07 : hovered ? 0.045 : 0),
                           in:RoundedRectangle(cornerRadius:10))
    }
}

struct SettingsTabs: View {
    @Binding var selection:String
    let name:String
    let back:() -> Void
    final class Query: ObservableObject { @Published var value = "" }
    @StateObject private var filterText = Query()
    static let details = [
        "Profile":"Your name stays on this Mac.",
        "Memory":"Choose what Tackhammer remembers between chats.",
        "General":"Manage permissions, network access and worktrees.",
        "Accessibility":"Adjust text and spacing for chats and pages.",
        "Runtime":"Review local models, search and installed components.",
        "Skills":"Manage instructions and agent profiles.",
        "Specialists":"Tackhammer chooses the right specialists for each task.",
        "Plugins":"Manage MCP servers and their tools."
    ]
    static func title(_ key:String) -> String {
        key == "Runtime" ? "Model Providers & Gateways" : key == "Plugins" ? "MCP Servers" : key
    }
    let groups = [["You","Profile","Memory"],["App","General","Accessibility"],["Agent","Runtime","Specialists","Skills","Plugins"]]
    let icons = ["Profile":"person.crop.circle","Memory":"brain","General":"gearshape","Accessibility":"accessibility","Runtime":"cpu","Specialists":"person.2","Skills":"wand.and.stars","Plugins":"puzzlepiece.extension"]
    func matches(_ key:String) -> Bool {
        let aliases = ["General":"offline approval auto folders","Profile":name,"Runtime":"Qwen MLX VM","Memory":"forget preferences","Specialists":"LoRA"]
        let index = [key,Self.title(key),Self.details[key] ?? "",aliases[key] ?? ""].joined(separator:" ")
        return filterText.value.isEmpty || index.localizedCaseInsensitiveContains(filterText.value)
    }
    var body: some View {
        VStack(alignment:.leading,spacing:16) {
            Button(action:back) { Label("Back to app",systemImage:"arrow.left") }.padding(.leading,10)
            HStack {
                Image(systemName:"magnifyingglass").foregroundStyle(.secondary)
                TextField("Search settings",text:$filterText.value).textFieldStyle(.plain)
                if !filterText.value.isEmpty { Button { filterText.value = "" } label:{ Image(systemName:"xmark.circle.fill") }.help("Clear search") }
            }.modifier(RailSearch())
            ScrollView {
                VStack(alignment:.leading,spacing:2) {
                    if !icons.keys.contains(where:matches) { Text("No matching settings").foregroundStyle(.secondary) }
                    ForEach(groups,id:\.self) { group in
                        let keys = group.dropFirst().filter(matches)
                        if !keys.isEmpty {
                            Text(group[0]).modifier(RailHeading())
                            ForEach(keys,id:\.self) { key in
                                Button { selection = key } label: {
                                    HStack(spacing:RailStyle.gap) {
                                        if key == "Profile" && !name.isEmpty {
                                            Text(name.split(separator:" ").prefix(2).map { String($0.prefix(1)) }.joined().uppercased())
                                                .font(.system(size:10,weight:.medium)).foregroundStyle(.white).frame(width:RailStyle.icon,height:22).background(TackPalette.action,in:Circle())
                                        } else { Image(systemName:icons[key] ?? "gear").frame(width:RailStyle.icon) }
                                        Text(key == "Profile" && !name.isEmpty ? name : key == "Runtime" ? "Model Providers" : Self.title(key)).lineLimit(1)
                                    }.padding(.horizontal,RailStyle.inset).frame(maxWidth:.infinity,minHeight:RailStyle.height,alignment:.leading)
                                        .modifier(RailSelection(selected:selection == key)).contentShape(Rectangle())
                                }.accessibilityAddTraits(selection == key ? .isSelected : [])
                            }
                        }
                    }
                }
            }
        }.buttonStyle(.plain).font(RailStyle.text).padding(.horizontal,10).padding(.top,50).frame(width:220)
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
    var isSearchAnswer:Bool { public_query != nil || route == "Search review" }
    var visibleAnswer: String? {
        if isSearchAnswer, let answer {
            return answer.replacingOccurrences(of:#"[ \t]*\[\d{1,2}\](?!\()"#,with:"",options:.regularExpression)
        }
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


// Opt-in installed-app regression. Keep diagnostic turns out of saved chats.
private extension EditRequest {
    mutating func attachMCPHistory(_ turns: [EditTurn]?) {
        // Only the last completed turn in this pane can supply a discovery subject.
        mcp_context = turns?.last(where: { $0.result != nil })?.result?.mcp_context
        mcp_refs = Array((turns ?? []).lazy.compactMap { $0.result?.mcp_receipt }.suffix(32))
        // Older builds saved the running receipt in the transcript only.
        // Only the last MCP result on this pane can restore a session handle.
        if let last=turns?.last(where: { $0.result != nil })?.result,
           last.route=="MCP",last.response_state=="observed",last.mcp_receipt==nil,
           let server=last.mcp_context,let body=last.answer,
           body.contains("--- Structured fields (for tooling) ---") {
            let ids=body.components(separatedBy:"\n").filter { $0.hasPrefix("session_id=") }
            if ids.count==1 {
                let sid=String(ids[0].dropFirst(11))
                if UUID(uuidString:sid) != nil {
                    mcp_refs?.append(["server":server,"workflow":"metrics","session_id":sid])
                }
            }
        }

    }
}

// Exercise the installed worker without writing a chat or changing any grants.
@MainActor private func verifyMCPFollowup(_ name: String) async {
    let defaults = UserDefaults.standard
    let saved = defaults.data(forKey: "tackhammer.servers.v1")
    let matches = ServerBookmark.decode(saved).filter { $0.name == name && !$0.local }
    guard matches.count == 1, let server = matches.first,
          name.range(of: #"^[a-zA-Z0-9 -]{1,60}$"#, options: .regularExpression) != nil
    else { print("MCP verification unavailable"); fflush(stdout); return }
    let runtime = Bundle.main.bundleURL.appendingPathComponent("Contents/Resources/Runtime")
    let worker = Worker()
    let log = FileManager.default.temporaryDirectory.appendingPathComponent(UUID().uuidString)
    defer { try? FileManager.default.removeItem(at: log); fflush(stdout) }
    do {
        for mode in ["0.6B local", "4B local"] {
            var session = EditSession(root: "")
            let trainingCheck = CommandLine.arguments.contains("--verify-training-discovery")
            let prompts = trainingCheck ? ["Can you use the " + name + " MCP tools?", "Can you train a model using " + name + "?", "Can you train a model using it?"] : ["Can you use the " + name.lowercased() + " MCP?", "What tools are does the connection have?", "What tools can you use?"]
            for prompt in prompts {
                var request = EditRequest(root:"",relative:"",instruction:prompt,mode:mode,
                    needle:"",replacement:"",operation:"chat",history:session.chatHistory,
                    network_allowed:!defaults.bool(forKey:"workOffline"),permissions:defaults.string(forKey:"approvals"))
                request.attachMCPHistory(session.turns)
                let result = try await worker.run(request,id:UUID(),runtime:runtime,telemetry:log,
                    browser:nil,connections:[server],mcpAllowed:{
                        !defaults.bool(forKey:"workOffline") && defaults.string(forKey:"approvals") == "Auto"
                        && defaults.data(forKey:"tackhammer.servers.v1") == saved
                    },interaction:{ _ in nil },progress:{ _ in })
                guard result.route == "MCP", result.mcp_context == server.contextKey,
                      let text = result.visibleAnswer,
                      session.turns.isEmpty ? text.hasPrefix("Yes,") : (trainingCheck ? (result.response_state == "discovered" && text.contains("predict") && text.contains(name)) : text.contains(" available.") && text.contains("\n"))
                else { throw CocoaError(.fileReadUnknown) }
                print("MCP verified", mode, text.prefix(80))
                session.turns.append(EditTurn(prompt:prompt,path:"",result:result))
            }
        }
        print("MCP follow-up passed")
    } catch { print("MCP follow-up failed",error) }
}

@MainActor private func verifyNodeCreation() async {
    let fm = FileManager.default
    let runtime = Bundle.main.bundleURL.appendingPathComponent("Contents/Resources/Runtime")
    let worker = Worker()
    let temp = fm.temporaryDirectory.appendingPathComponent(UUID().uuidString)
    let project = temp.appendingPathComponent("empty")
    let session = UUID().uuidString
    let scratch = fm.homeDirectoryForCurrentUser.appendingPathComponent("Library/Application Support/Tackhammer/Sandboxes").appendingPathComponent(session)
    do {
        try fm.createDirectory(at:project,withIntermediateDirectories:true)
        defer { try? fm.removeItem(at:temp) }
        guard !fm.fileExists(atPath:scratch.path) else { throw CocoaError(.fileWriteFileExists) }
        defer { try? fm.removeItem(at:scratch) }
        let goal="Write me a test resume using mock data in a word file"
        guard ArtifactDraft.kind("Suggest a short title for my report")==nil,
              ArtifactDraft.kind("Write a report about titles")=="md",
              ArtifactDraft.kind(goal)=="docx", ArtifactDraft.kind("Explain how to write a Word file")==nil,
              ArtifactDraft.kind("Write a Python script to generate a Word file")==nil,
              ArtifactDraft.kind("Please prepare a PDF resume")=="pdf" else { throw CocoaError(.fileReadUnknown) }
        let document=EditRequest(root:"",relative:"",instruction:goal,mode:"Automatic",needle:"",replacement:"",operation:"artifact",network_allowed:false,session_id:session,permissions:"Auto",artifact_format:ArtifactDraft.kind(goal))
        let doc=try await worker.run(document,id:UUID(),runtime:runtime,telemetry:temp.appendingPathComponent("events.jsonl"),browser:nil,interaction:{ _ in nil },progress:{ print($0) })
        guard let draft=doc.artifact, draft.format=="docx", doc.need_project != true else {
            print(doc.error ?? "Missing Word draft"); throw CocoaError(.fileReadUnknown)
        }
        let file=try draft.portableFile()
        defer { try? fm.removeItem(at:file.deletingLastPathComponent()) }
        let parsed=try NSAttributedString(url:file,options:[.documentType:NSAttributedString.DocumentType.officeOpenXML],documentAttributes:nil)
        print(String(parsed.string.prefix(250)))
        guard parsed.length>200, parsed.string.localizedCaseInsensitiveContains("experience") else { throw CocoaError(.fileReadCorruptFile) }
        print("PASS portable DOCX without a folder",parsed.length)
        fflush(stdout)
        for folder in [project, scratch] {
            let preview = folder == project
            let request=EditRequest(root:preview ? folder.path : "",relative:"",instruction:"Can you write me a nodejs application that serves hello world?",mode:"Automatic",
                needle:"",replacement:"",operation:"chat",browser_page:false,network_allowed:preview,
                live_workspace:true,session_id:session,permissions:"Auto")
            let reply=try await worker.run(request,id:UUID(),runtime:runtime,
                telemetry:temp.appendingPathComponent("events.jsonl"),browser:nil,
                interaction:{ _ in nil },progress:{ print($0) })
            print(reply.error ?? reply.answer ?? "No reply")
            guard reply.verified == true, reply.need_project != true,
                ["index.js","package.json","index.test.js"].allSatisfy({ fm.fileExists(atPath:folder.appendingPathComponent($0).path) })
                else { throw CocoaError(.fileReadUnknown) }
            if preview {
                guard let url = reply.preview_url.flatMap(URL.init(string:)), url.host=="127.0.0.1" else { throw CocoaError(.fileReadUnknown) }
                let (data,response) = try await URLSession.shared.data(from:url)
                guard (response as? HTTPURLResponse)?.statusCode == 200, data == Data("hello world".utf8) else { throw CocoaError(.fileReadCorruptFile) }
                let browser = Browser()
                defer { browser.close() }
                browser.address = url.absoluteString
                browser.go()
                var loaded = false
                for _ in 0..<100 {
                    try await Task.sleep(nanoseconds: 150_000_000)
                    if let text = try? await browser.web.evaluateJavaScript("document.body.innerText") as? String,
                       text.trimmingCharacters(in:.whitespacesAndNewlines) == "hello world" {
                        loaded = true
                        break
                    }
                }
                guard loaded else { print(browser.status); throw CocoaError(.fileReadUnknown) }
                print("PASS WebKit side browser",url.port ?? 0)
                func checkAction(_ command:String, bash:Bool = false) async throws -> String? {
                    var action=request
                    action.instruction=command
                    if bash {
                        action.operation="bash"
                        action.online_approved=true
                        action.network_allowed=false
                        action.live_workspace=false
                    }
                    let result=try await worker.run(action,id:UUID(),runtime:runtime,
                        telemetry:temp.appendingPathComponent("events.jsonl"),browser:nil,
                        interaction:{ _ in nil },progress:{ print($0) })
                    print(result.error ?? result.answer ?? "No result")
                    guard result.error == nil else { throw CocoaError(.fileReadUnknown) }
                    return bash ? result.answer : result.preview_url
                }
                guard reply.response_state == "verified" else { throw CocoaError(.fileReadUnknown) }
                var status = request
                status.instruction = "Is it still running?"
                status.history = [ChatPair(user:request.instruction,assistant:reply.answer ?? "",response_state:reply.response_state)]
                let checked = try await worker.run(status,id:UUID(),runtime:runtime,telemetry:temp.appendingPathComponent("events.jsonl"),browser:nil,interaction:{ _ in nil },progress:{ print($0) })
                guard checked.response_state == "verified", checked.answer?.contains("200") == true else { throw CocoaError(.fileReadUnknown) }
                print("PASS response evidence", checked.response_focus ?? "default",checked.answer ?? "")
                _ = try await checkAction("/stop-preview")
                let probe = URLRequest(url:url,cachePolicy:.reloadIgnoringLocalAndRemoteCacheData,timeoutInterval:3)
                guard (try? await URLSession.shared.data(for:probe)) == nil else { throw CocoaError(.fileReadUnknown) }
                guard let restarted=try await checkAction("/serve 4317"), let address=URL(string:restarted),
                      address.host=="127.0.0.1" else { throw CocoaError(.fileReadUnknown) }
                let (again,_) = try await URLSession.shared.data(from:address)
                guard again == data else { throw CocoaError(.fileReadCorruptFile) }
                _ = try await checkAction("/stop-preview")
                print("PASS stop and restart on a different guest port")
                guard let shell = try await checkAction("printf 'shell-%s' 42",bash:true),
                      shell.contains("Exit 0"),shell.contains("shell-42") else { throw CocoaError(.fileReadUnknown) }
                print("PASS offline Bash")
            } else if reply.preview_url != nil { throw CocoaError(.fileReadUnknown) }
            print(preview ? "PASS empty folder and HTTP preview" : "PASS private workspace and offline HTTP")
            fflush(stdout)
        }
    } catch { print("FAIL",error) }
    fflush(stdout)
    NSApp.terminate(nil)
}

@MainActor private func verifyTurnPlanning() async {
    let fm = FileManager.default
    let runtime = Bundle.main.bundleURL.appendingPathComponent("Contents/Resources/Runtime")
    let worker = Worker()
    let temp = fm.temporaryDirectory.appendingPathComponent(UUID().uuidString)
    let project = temp.appendingPathComponent("app")
    do {
        try fm.createDirectory(at:project,withIntermediateDirectories:true)
        defer { try? fm.removeItem(at:temp) }
        try "{}".write(to:project.appendingPathComponent("package.json"),atomically:true,encoding:.utf8)
        try "require('node:assert').strictEqual(2+2,4)".write(to:project.appendingPathComponent("index.test.js"),atomically:true,encoding:.utf8)
        var history:[ChatPair] = []
        for (i,prompt) in ["test", "Run the tests for this project", "test", "Explain how unit tests work in one sentence. Do not run anything.", "test", "Plan how to test the project without running anything."].enumerated() {
            let request=EditRequest(root:i==0 ? "" : project.path,relative:"",instruction:prompt,mode:"Automatic",
                needle:"",replacement:"",operation:"chat",history:history,browser_page:false,network_allowed:false,
                live_workspace:true,permissions:"Auto")
            var events:[String]=[]
            let reply=try await worker.run(request,id:UUID(),runtime:runtime,
                telemetry:temp.appendingPathComponent("events.jsonl"),browser:nil,
                interaction:{ _ in nil },progress:{ events.append($0) })
            let answer=reply.answer ?? ""
            let execute = i==1 || i==2
            let planned=events.firstIndex { $0.hasPrefix("Intent ·") }
            let snapshot=events.firstIndex { $0.hasPrefix("Snapshot ·") }
            let verified=reply.verified==true && answer.contains("exit 0")
            let ok = planned != nil && !answer.isEmpty && reply.need_project != true && reply.error==nil && reply.patch==nil &&
                (execute ? verified && (snapshot ?? -1) > (planned ?? Int.max) : snapshot==nil && !verified)
            print(i,ok ? "PASS" : "FAIL",events.filter { $0.hasPrefix("Intent ·") || $0.hasPrefix("Snapshot ·") }, (reply.error ?? answer).prefix(180))
            fflush(stdout)
            history.append(ChatPair(user:prompt,assistant:answer))
        }
    } catch { print("FAIL",error) }
    fflush(stdout)
    NSApp.terminate(nil)
}

@MainActor private func verifyChatStart() async {
    let fm = FileManager.default
    let runtime = Bundle.main.bundleURL.appendingPathComponent("Contents/Resources/Runtime")
    let worker = Worker()
    let temp = fm.temporaryDirectory.appendingPathComponent(UUID().uuidString)
    let empty = temp.appendingPathComponent("empty")
    do {
        try fm.createDirectory(at: empty, withIntermediateDirectories: true)
        defer { try? fm.removeItem(at: temp) }
        for root in ["", empty.path] {
            let request = EditRequest(root:root, relative:"", instruction:"test", mode:"Automatic",
                needle:"", replacement:"", operation:"chat", browser_page:false, network_allowed:false,
                live_workspace:true, permissions:"Auto")
            let reply = try await worker.run(request,id:UUID(),runtime:runtime,
                telemetry:temp.appendingPathComponent("events.jsonl"),browser:nil,
                interaction:{ _ in nil },progress:{ _ in })
            let untouched = try fm.contentsOfDirectory(atPath:empty.path).isEmpty
            let ok = untouched && reply.need_project != true && reply.error == nil && reply.answer?.isEmpty == false && reply.patch == nil
            print(root.isEmpty ? "no folder" : "empty folder", ok ? "PASS" : "FAIL", (reply.answer ?? reply.error ?? "").prefix(150))
            fflush(stdout)
        }
    } catch { print("Chat verification failed", error) }
    fflush(stdout)
    NSApp.terminate(nil)
}

@MainActor private func verifyLanguageRepairs() async {
    let fm = FileManager.default
    let runtime = Bundle.main.bundleURL.appendingPathComponent("Contents/Resources/Runtime")
    let worker = Worker()
    let fixtures: [(String,String,[String:String])] = [
        ("limit.py", "def fits(n):\n    return n < 7", ["test_limit.py":"from limit import fits\ndef test_bounds():\n    assert fits(6) and fits(7) and not fits(8)"]),
        ("limit.js", "function fits(n) {\n  return n < 7\n}\nmodule.exports = fits", ["limit.test.js":"const fits=require('./limit'); require('node:assert')(fits(6)&&fits(7)&&!fits(8))"]),
        ("limit.go", "package limit\nfunc fits(n int) bool {\n    return n < 7\n}", ["go.mod":"module limit\ngo 1.20","limit_test.go":"package limit\nimport \"testing\"\nfunc TestFits(t *testing.T) { if !fits(6)||!fits(7)||fits(8) { t.Fatal() } }"]),
        ("limit.rs", "pub fn fits(n: i32) -> bool {\n    n < 7\n}", ["Cargo.toml":"[package]\nname='limits'\nversion='0.1.0'\n[lib]\npath='limit.rs'", "tests/check.rs":"#[test] fn check(){assert!(limits::fits(6)&&limits::fits(7)&&!limits::fits(8));}"]),
        ("limit.rb", "def fits(n)\n  n < 7\nend", ["test/limit_test.rb":"require_relative '../limit'\nraise unless fits(6) && fits(7) && !fits(8)"]),
        ("limit.ex", "defmodule Limit do\n  def fits(n) do\n    n < 7\n  end\nend", ["mix.exs":"defmodule Limits.MixProject do\n use Mix.Project\n def project, do: [app: :limits, version: \"0.1.0\"]\nend","test/test_helper.exs":"ExUnit.start()\nCode.require_file(\"limit.ex\")","test/limit_test.exs":"defmodule LimitTest do\n use ExUnit.Case\n test \"boundary\", do: assert Limit.fits(6) and Limit.fits(7) and not Limit.fits(8)\nend"]),
        ("limit.ts","function fits(n: number): boolean {\n  return n < 7\n}",[:]),
        ("limit.swift","func fits(_ n: Int) -> Bool {\n  return n < 7\n}",[:]),
        ("limit.kt","fun fits(n: Int): Boolean {\n  return n < 7\n}",[:]),
        ("Limit.java","class Limit { static boolean fits(int n) {\n  return n < 7;\n}}",[:]),
        ("Limit.cs","class Limit { static bool Fits(int n) {\n  return n < 7;\n}}",[:]),
        ("limit.c","int fits(int n) {\n  return n < 7;\n}",[:]),
        ("limit.cpp","bool fits(int n) {\n  return n < 7;\n}",[:]),
        ("Limit.sol","contract Limit { function fits(uint n) public pure returns (bool) {\n  return n < 7;\n}}",[:]),
        ("limit.sql","SELECT n FROM items\nWHERE n < 7;",[:]),
        ("limit.sh","fits() {\n  [ \"$1\" -lt 7 ]\n}",[:]),
        ("limit.vue","<script setup>\nfunction fits(n) {\n  return n < 7\n}\n</script>",[:]),
        ("limit.svelte","<script>\nfunction fits(n) {\n  return n < 7\n}\n</script>",[:]),
        ("limit.html","<script>\nfunction fits(n) {\n  return n < 7\n}\n</script>",[:]),
        ("limit.css","@media (width < 7px) {\n  .badge { display: none; }\n}",[:])
    ]
    for (name,body,tests) in fixtures {
        let root = fm.temporaryDirectory.appendingPathComponent(UUID().uuidString)
        var route = ""
        do {
            try fm.createDirectory(at: root, withIntermediateDirectories: false)
            defer { try? fm.removeItem(at: root) }
            let before = body + "\n"
            let file = root.appendingPathComponent(name)
            try before.write(to: file, atomically: true, encoding: .utf8)
            for (path,contents) in tests {
                let url = root.appendingPathComponent(path)
                try fm.createDirectory(at: url.deletingLastPathComponent(), withIntermediateDirectories: true)
                try (contents+"\n").write(to:url, atomically:true, encoding:.utf8)
            }
            let line = body.components(separatedBy:"\n").firstIndex { $0.contains(" < 7") || $0.contains(" -lt ") }! + 1
            let request = EditRequest(root:root.path, relative:"", instruction:"Fix line \(line) in \(name). The upper limit of 7 should be inclusive. Accept 7 and smaller values, reject larger values.",
                mode:"Automatic", needle:"", replacement:"", operation:"chat", browser_page:false, network_allowed:false, live_workspace:true, permissions:"Auto")
            let reply = try await worker.run(request,id:UUID(),runtime:runtime,telemetry:root.appendingPathComponent("events.jsonl"),browser:nil,
                interaction:{ _ in nil },progress:{ if $0.hasPrefix("Qwen3 repair LoRA · ") { route=$0 } })
            let expected = before.replacingOccurrences(of:" < 7",with:" <= 7").replacingOccurrences(of:" -lt ",with:" -le ")
            let ok = !route.isEmpty && reply.patch?.isEmpty == false && reply.candidate == expected && (tests.isEmpty || reply.validation?.contains("offline VM") == true)
            let unchanged = try String(contentsOf:file,encoding:.utf8) == before
            print(name,ok && unchanged ? "PASS" : "FAIL",route,reply.validation ?? reply.error ?? reply.answer ?? "no patch")
        } catch { print(name,"FAIL",route,error) }
        fflush(stdout)
    }
    NSApp.terminate(nil)
}

@MainActor private func verifySWERepair() async {
    let root = FileManager.default.temporaryDirectory.appendingPathComponent(UUID().uuidString)
    let runtime = Bundle.main.bundleURL.appendingPathComponent("Contents/Resources/Runtime")
    do {
        try FileManager.default.createDirectory(at: root, withIntermediateDirectories: false)
        defer { try? FileManager.default.removeItem(at: root) }
        let file = root.appendingPathComponent("inventory.py")
        let before = "def can_fulfill(stock, requested):\n    return stock > requested\n"
        try before.write(to: file, atomically: true, encoding: .utf8)
        try """
        import unittest
        from inventory import can_fulfill
        class StockTests(unittest.TestCase):
            def test_limits(self):
                self.assertTrue(can_fulfill(4, 4))
                self.assertTrue(can_fulfill(5, 4))
                self.assertFalse(can_fulfill(3, 4))
        """.write(to: root.appendingPathComponent("test_inventory.py"), atomically: true, encoding: .utf8)
        let request = EditRequest(root: root.path, relative: "", instruction:
            "Fix can_fulfill in inventory.py. Orders for exactly the available stock are incorrectly rejected. Reject only orders exceeding stock.",
            mode: "Automatic", needle: "", replacement: "", operation: "chat",
            browser_page: false, network_allowed: false, live_workspace: true, permissions: "Auto")
        var routed = false
        let reply = try await Worker().run(request, id: UUID(), runtime: runtime,
            telemetry: root.appendingPathComponent("events.jsonl"), browser: nil,
            interaction: { _ in nil }, progress: { label in
                print(label)
                if label.hasPrefix("Qwen3 repair LoRA · ") { routed = true }
            })
        print(reply.validation ?? reply.error ?? reply.answer ?? "No result")
        guard routed, reply.patch?.isEmpty == false, reply.validation?.contains("offline VM") == true,
              try String(contentsOf: file, encoding: .utf8) == before else { throw CocoaError(.fileReadUnknown) }
        print("SWE repair verification passed")
    } catch { print("SWE repair verification failed", error) }
    fflush(stdout)
    NSApp.terminate(nil)
}

@MainActor private func verifyLiveWorkspace() async {
    let fm = FileManager.default
    let root = fm.temporaryDirectory.appendingPathComponent(UUID().uuidString)
    let runtime = Bundle.main.bundleURL.appendingPathComponent("Contents/Resources/Runtime")
    let worker = Worker()
    do {
        try fm.createDirectory(at: root, withIntermediateDirectories: false)
        defer { try? fm.removeItem(at: root) }
        var session = EditSession(root: root.path)
        let file = root.appendingPathComponent("sample.txt")
        let marker = UUID().uuidString
        let checks: [(String, String?, String)] = [
            ("Can you see sample.txt on the file system?", "", "empty"),
            ("How about now?", marker, marker),
            ("Is it still there?", nil, "couldn’t read"),
            ("Check again", "restored", "restored")
        ]
        for (prompt, body, expected) in checks {
            if let body {
                try body.write(to: file, atomically: true, encoding: .utf8)
            } else {
                try fm.removeItem(at: file)
            }
            let request = EditRequest(root: root.path, relative: "", instruction: prompt,
                mode: "Automatic", needle: "", replacement: "", operation: "chat",
                history: session.chatHistory, browser_page: false, network_allowed: false,
                live_workspace: true, permissions: "Preview only")
            var read = false
            let reply = try await worker.run(request, id: UUID(), runtime: runtime,
                telemetry: root.appendingPathComponent("events.jsonl"), browser: nil,
                interaction: { _ in nil }, progress: { if $0.contains("Checking file") { read = true } })
            guard read, reply.route == "Workspace inspection", reply.visibleAnswer?.contains(expected) == true else {
                throw CocoaError(.fileReadUnknown)
            }
            session.turns.append(EditTurn(prompt: prompt, path: "", result: reply))
        }
        print("Live workspace verification passed (4 turns)")
    } catch {
        print("Live workspace verification failed", error)
    }
    fflush(stdout)
}


@MainActor func liveSnapshot(_ tool:String, shell:TerminalSession, browser:Browser, allowBrowser:Bool) async -> String? {
    switch tool {
    case "TERMINAL":
        guard shell.running, shell.ready else { return nil }
        return String(TerminalSession.styled(String(shell.transcript.suffix(3200))).characters)
    case "BROWSER":
        guard allowBrowser, browser.livePage, browser.shown,
              let raw = try? await browser.invoke("browser_snapshot", [:]),
              let page = try? JSONSerialization.jsonObject(with:Data(raw.utf8)) as? [String:Any]
        else { return nil }
        return String(((page["title"] as? String ?? "") + "\n" + (page["text"] as? String ?? "")).prefix(3200))
    default: return nil
    }
}

// Read the same registered files as the engine. Opening Settings should never
// hash gigabytes of weights. Integrity checks stay in the bundler and loader.
struct RuntimeCheckpoint:Identifiable {
    struct Entry:Decodable { let path:String; let sha256:[String:String] }
    let id:String
    let files:[String]
    var name:String { "Qwen3.5 · " + id + (id == "4B" ? " · Work & Creative" : " · Work") }
    var icon:String { id == "4B" ? "brain" : "bolt.horizontal" }

    static func inventory(_ runtime:URL) -> [Self] {
        let data = try? Data(contentsOf:runtime.appendingPathComponent("coding-model.json"))
        let models = data.flatMap { try? JSONDecoder().decode([String:Entry].self,from:$0) } ?? [:]
        return ["0.8B","2B","4B"].compactMap { size in
            let path = "model-q35/" + size
            guard let entry=models[size],entry.path==path else {
                return size=="2B" ? nil : Self(id:size,files:[])
            }
            let names=Set(entry.sha256.keys.filter { !$0.contains("/") && $0 != ".." && $0 != "." && !$0.isEmpty })
            return Self(id:size,files:names.union(["config.json","model.safetensors","tokenizer.json"]).sorted().map { path+"/"+$0 })
        }
    }
}

// Model data lives outside the signed starter. Only the packaged manifest
// selects a host and file. Chat text and project paths never reach this process.
@MainActor final class ModelDownloads:ObservableObject {
    struct Pack:Decodable { let version:String }
    struct Receipt:Decodable { let key:String?; let done:Int64?; let total:Int64?; let error:String? }
    @Published var progress:Double=0
    @Published var status="Tasks mode is ready offline"
    @Published var running=false
    @Published var complete=false
    private var child:Process?
    private let runtime:URL
    private let roots:[String:URL]
    init() {
        let runtime=Bundle.main.bundleURL.appendingPathComponent("Contents/Resources/Runtime")
        self.runtime=runtime
        let data=try? Data(contentsOf:runtime.appendingPathComponent("model-packs.json"))
        let packs=data.flatMap {try? JSONDecoder().decode([String:Pack].self,from:$0)} ?? [:]
        let base=FileManager.default.homeDirectoryForCurrentUser.appendingPathComponent("Library/Application Support/Tackhammer/Models")
        roots=packs.mapValues { base.appendingPathComponent($0.version) }
    }
    var enabled:Bool { !roots.isEmpty }
    func file(_ path:String)->URL {
        let key=String(path.prefix { $0 != "/" })
        let pack=key=="model-q35" ? path.split(separator:"/").prefix(2).joined(separator:"/") : key
        return (roots[pack] ?? runtime).appendingPathComponent(path)
    }
    func pause() {
        if let process=child,process.isRunning { process.terminate() }
        child=nil
        running=false
        status="Download paused · Tasks mode is available"
    }
    func start(offline:Bool, automatic:Bool=true) {
        guard enabled,!running,!complete,!offline else { return }
        if automatic && roots.keys.allSatisfy({FileManager.default.fileExists(atPath:file($0+"/model.safetensors").path)}) {
            status="Models downloaded"
            complete=true
            return
        }
        let process=Process(), pipe=Pipe()
        process.currentDirectoryURL=runtime
        process.executableURL=runtime.appendingPathComponent(".venv/bin/python")
        process.arguments=["-IB","workbench/model_packs.py"]
        process.standardOutput=pipe
        process.standardError=FileHandle.nullDevice
        do { try process.run() } catch { status=error.localizedDescription; return }
        child=process
        running=true
        status="Preparing model downloads"
        Task {
            var failed=false
            do {
                for try await line in pipe.fileHandleForReading.bytes.lines {
                    guard child===process else { return }
                    let event=try JSONDecoder().decode(Receipt.self,from:Data(line.utf8))
                    if let reason=event.error { status=reason; failed=true; break }
                    if let key=event.key,let done=event.done,let total=event.total,total>0 {
                        progress=Double(done)/Double(total)
                        let name=key=="model" ? "Specialists" : String(key.split(separator:"/").last ?? "")
                        status="Downloading "+name+" · "+progress.formatted(.percent)
                    }
                }
            } catch { failed=true;status="Transfer interrupted. Resume to retry." }
            guard child===process else { return }
            running=false;child=nil
            complete = !failed && progress==1 && roots.keys.allSatisfy { FileManager.default.fileExists(atPath:file($0+"/model.safetensors").path) }
            if complete { status="All models verified" }
            else if !failed { status="Download paused" }
        }
    }
}
