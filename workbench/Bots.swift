import SwiftUI
import AppKit

import CryptoKit

// Only the native editor creates bindings. Neither generated plans nor tool output
// may add calls or replace their arguments.
struct BotBinding: Codable, Equatable, Sendable, Identifiable {
    var id = UUID()
    let server, provider, name, digest: String
    let repeatable: Bool
    var input = "{}"
    var title:String { provider + " · " + name.replacingOccurrences(of:"_",with:" ") }
    var arguments:[String:Any]? {
        guard input.utf8.count <= 4096 else { return nil }
        return (try? JSONSerialization.jsonObject(with:Data(input.utf8))) as? [String:Any]
    }
    func call() throws -> String {
        guard let arguments else { throw ServerBookmark.Problem("Review the saved inputs.") }
        let plan:[String:Any] = ["kind":"call","name":name,"arguments":arguments,"digest":digest]
        return String(decoding:try JSONSerialization.data(withJSONObject:plan,options:.sortedKeys),as:UTF8.self)
    }
}

extension ServerBookmark {
    var botEpoch:String { UserDefaults.standard.string(forKey:"bot.epoch."+id.uuidString) ?? "" }
    static var botServers:[ServerBookmark] {
        decode(UserDefaults.standard.data(forKey:"tackhammer.servers.v1"))
    }
}

extension LocalBot {
    var bindings:[BotBinding] { connected ?? [] }
    var approvalKey:String { "bot.approval."+id.uuidString }
    // The receipt lives outside conversation history. Resetting provider grants
    // invalidates existing receipts even if a saved bot file is restored later.
    var bindingReceipt:String? {
        guard requiresApproval, (!requiresNetwork || allowsInternet), bindings.count <= 12 else { return nil }
        var epochs = [String]()
        for binding in bindings {
            let servers = ServerBookmark.botServers.filter { $0.contextKey == binding.server }
            guard servers.count == 1, servers[0].name == binding.provider, binding.arguments != nil else { return nil }
            epochs.append(servers[0].botEpoch)
        }
        struct Scope:Encodable {
            let id:UUID, plan:BotPlan, root:String, adaptive:Bool?, internet:Bool?, inputs:[String:String]?, directory:String?, skills:[String:String], calls:[BotBinding], epochs:[String], folders:[String:String]?, report:UUID?, share:Bool?, sources:[String:String]?
        }
        let encoder = JSONEncoder()
        encoder.outputFormatting = [.sortedKeys]
        guard let data = try? encoder.encode(Scope(id:id,plan:plan,root:root,adaptive:adaptive,internet:internet,inputs:projectInputs,directory:directoryID,skills:grants,calls:bindings,epochs:epochs,folders:boardFolders,report:reportID,share:share,sources:sources)) else { return nil }
        return Data(SHA256.hash(data:data)).base64EncodedString()
    }
    var approvedCalls:Bool {
        guard let receipt = bindingReceipt else { return false }
        return UserDefaults.standard.string(forKey:approvalKey) == receipt
    }
    func rememberApproval() {
        UserDefaults.standard.set(bindingReceipt,forKey:approvalKey)
    }
}

struct BotPlan: Codable, Equatable, Sendable {
    var board:Bool? = nil
    var name = ""
    var task = ""
    var minutes = 0
    var tools: [String] = []
    var skills: [String] = []
    static let options = ["status":"Git status", "diff":"Staged and unstaged changes", "log":"Recent commits", "files":"Source file names","read":"Read a file","search":"Search project","findfile":"Find a file","wiki":"Offline Wikipedia","page":"Inspect a public webpage · read only","web":"Search the web · Bing","bash":"Bash · offline, read-only project","edit":"Edit named text files"]
    var valid: Bool {
        !name.trimmingCharacters(in:.whitespacesAndNewlines).isEmpty && name.count <= 60 &&
        !task.trimmingCharacters(in:.whitespacesAndNewlines).isEmpty && task.count <= 1800 &&
        (0...525600).contains(minutes) && Set(skills).count == skills.count &&
        tools.count <= Self.options.count && Set(tools).isSubset(of:Self.options.keys) && Set(tools).count == tools.count
    }
}

struct ProjectStep: Decodable {
    let title,milestone:String
    let after:Int
    static func cards(_ data:Data) throws -> [ProjectTask] {
        let steps=try JSONDecoder().decode([Self].self,from:data)
        guard (2...12).contains(steps.count) else {throw MediaFailure("Review the number of steps.")}
        var cards=[ProjectTask](), seen=Set<String>()
        for step in steps {
            let title=step.title.trimmingCharacters(in:.whitespacesAndNewlines)
            guard !title.isEmpty,title.count<=240,!step.milestone.isEmpty,step.milestone.count<=80,
                  seen.insert(title.lowercased()).inserted,(0...cards.count).contains(step.after) else {
                throw MediaFailure("Check the proposed tasks and dependencies.")
            }
            var card=ProjectTask(title:title,milestone:step.milestone)
            if step.after>0 {card.prerequisite=cards[step.after-1].id}
            cards.append(card)
        }
        try ProjectTask.validate(cards)
        return cards
    }
}

struct BotSkill: Codable, Identifiable, Sendable {
    var name, summary, digest: String
    var id: String { name }
}

struct BotMessage: Codable, Identifiable {
    var id = UUID()
    var date = Date()
    var question, answer: String
    var tools: [String] = []
    var automatic = false
    var manual:Bool?
    var verifiedScope:String?
}

struct LocalBot: Codable, Identifiable {
    var id = UUID()
    var plan = BotPlan()
    var root = ""
    var grants: [String:String] = [:]
    var paused = false
    var boardFolders:[String:String]?
    var reportID:UUID?
    // Pin the complete source configuration, including its own upstream grants.
    var teamID:UUID?
    var share:Bool?
    var sources:[String:String]?
    var linked:Bool { !(sources ?? [:]).isEmpty }
    var localOnly:Bool { !allowsInternet && !plansActions && !requiresNetwork }
    var canShare:Bool {
        share == true && localOnly && !paused && inputsValid && approvedCalls && !folderChanged
    }
    var latestOutput:BotMessage? {
        guard canShare, let scope=bindingReceipt else {return nil}
        return messages.last(where:{$0.verifiedScope==scope && ($0.automatic || $0.manual==true)})
    }
    var boardRoots:[String] { [root] + (boardFolders ?? [:]).keys.sorted().filter{$0 != root} }
    var directoryID:String?
    var timer: ScheduledTask?
    var messages: [BotMessage] = []
    var projectInputs:[String:String]?
    var adaptive:Bool?
    var internet:Bool?
    // Legacy approvals cover only their original pinned calls and query.
    var allowsInternet:Bool { internet ?? requiresNetwork }
    var plansActions:Bool { adaptive == true || plan.tools.contains("bash") || plan.tools.contains("edit") }
    var requiresApproval:Bool { share == true || linked || reportID != nil || plan.board==true || requiresNetwork || plansActions }
    var connected:[BotBinding]?
    var pendingRun:UUID?
    var retried:Bool?

    var requiresNetwork:Bool { !bindings.isEmpty || plan.tools.contains("web") || plan.tools.contains("page") }
    var needsFolder:Bool { plan.board==true || !Set(plan.tools).subtracting(["web","wiki","page"]).isEmpty }
    var usesProject:Bool { needsFolder || !plan.skills.isEmpty }
    static func team(_ goal:String,_ root:String,_ skills:[String],_ catalog:[BotSkill],_ hourly:Bool,software:Bool=true)->[LocalBot]? {
        let id=UUID()
        var team=[LocalBot]()
        for (name,role) in [("Planner","Explain the milestones, dependencies and acceptance criteria."),
                            software ? ("Engineer","Report the implementation status, next technical change and a verification step. Never claim tests ran without evidence.") :
                            ("Project specialist","Draft the next useful deliverable from the brief and board. Flag missing evidence and keep external actions for review."),
                            ("Program manager","Summarize verified progress, risks, pending reviews and the next decision.")] {
            var bot=LocalBot(root:root,internet:false)
            bot.teamID=id
            bot.plan.name=name
            bot.plan.task=role+" Project brief: "+goal
            bot.plan.board=true
            bot.plan.skills=skills
            bot.plan.tools=software ? ["files"] : []
            if team.count<2 {bot.share=true}
            if team.count==2 && hourly {bot.plan.minutes=60}
            for peer in team {
                guard let receipt=peer.bindingReceipt else {return nil}
                if bot.sources==nil {bot.sources=[:]}
                bot.sources?[peer.id.uuidString]=receipt
            }
            guard bot.authorize(catalog,now:Date()) else {return nil}
            team.append(bot)
        }
        return team
    }
    var scheduleSummary:String {
        if paused || timer?.paused == true { return "Paused" }
        guard let timer else { return "On demand" }
        return timer.cadence + " · Next " + timer.next.formatted()
    }

    private var identity:String? {Self.folderID(root)}
    static func folderID(_ root:String)->String? {
        guard !root.isEmpty, let info = try? FileManager.default.attributesOfItem(atPath:root),
              let device = info[.systemNumber], let inode = info[.systemFileNumber] else { return nil }
        return "\(device)-\(inode)"
    }

    var inputsValid:Bool {
        if (plan.board==true || reportID != nil || linked || share==true) && !localOnly {return false}
        if (sources?.count ?? 0)>6 || sources?[id.uuidString] != nil {return false}
        guard !requiresNetwork || allowsInternet else { return false }
        if plan.tools.contains("page") {
            guard internet == true, let text=projectInputs?["page"], text.count<=500,
                  let url=URL(string:text), url.scheme=="https", Browser.allowed(url),
                  url.port==nil, url.query==nil, url.fragment==nil, let host=url.host,
                  host.contains("."), !host.hasSuffix(".local"), host.last?.isLetter==true
            else { return false }
        }
        if plan.tools.contains("edit") {
            let paths=(projectInputs?["edit"] ?? "").split(separator:"\n")
            guard (1...8).contains(paths.count), Set(paths).count == paths.count,
                  paths.allSatisfy({ path in
                      !path.hasPrefix("/") && path.count <= 220 && path.trimmingCharacters(in:.whitespaces)==String(path) &&
                      path.split(separator:"/",omittingEmptySubsequences:false).allSatisfy { !$0.isEmpty && !$0.hasPrefix(".") }
                  }) else { return false }
        }
        return plan.tools.filter { ["read","search","findfile","wiki","web","page"].contains($0) }.allSatisfy {
            !(projectInputs?[$0] ?? "").trimmingCharacters(in:.whitespacesAndNewlines).isEmpty
        }
    }

    mutating func authorize(_ catalog: [BotSkill], now: Date) -> Bool {
        guard inputsValid, !requiresApproval || bindingReceipt != nil, plan.valid, !needsFolder || !root.isEmpty else { return false }
        var pins = [String:String]()
        for name in plan.skills {
            guard let skill = catalog.first(where:{ $0.name == name }) else { return false }
            pins[name] = skill.digest
        }
        if plan.board==true {
            var pins=[String:String]()
            for path in boardRoots.dropFirst() {
                guard let value=Self.folderID(path) else {return false}
                pins[path]=value
            }
            boardFolders=pins.isEmpty ? nil : pins
        } else {boardFolders=nil}
        if !usesProject { root = "" }
        pendingRun = nil
        retried = nil
        directoryID = identity
        guard root.isEmpty || directoryID != nil else { return false }
        grants = pins
        paused = false
        timer = plan.minutes == 0 ? nil : ScheduledTask(message:plan.task,minutes:plan.minutes,next:now.addingTimeInterval(Double(plan.minutes)*60))
        return true
    }

    var folderChanged:Bool {
        if (boardFolders ?? [:]).contains(where:{Self.folderID($0.key) != $0.value}) {return true}
        return usesProject && !root.isEmpty && (identity == nil || directoryID != identity)
    }

    func request(_ text:String, mode:String, policy:String) -> EditRequest? {
        guard !folderChanged, !paused, inputsValid, plan.valid, Set(grants.keys) == Set(plan.skills),
              ["Auto","Ask first","Allow offline checks"].contains(policy) else { return nil }
        var req = EditRequest(root:usesProject ? root : "",relative:"",instruction:text,mode:mode,needle:"",replacement:"",
                              operation:"botRun",network_allowed:false,session_id:id.uuidString,permissions:"Bot read only")
        req.bot_internet = allowsInternet
        req.bot_adaptive = plansActions
        req.bot_inputs = projectInputs
        req.bot_bindings = bindings
        req.bot_plan = plan
        req.bot_schedule = scheduleSummary
        req.bot_grants = grants
        req.history = messages.suffix(3).map { ChatPair(user:String($0.question.prefix(500)),assistant:String($0.answer.prefix(900))) }
        return req
    }
}

// OS releases these advisory locks on exit, including a crash. Lock a stable
// sibling because saving the JSON atomically replaces its inode.
final class BotLease {
    let fd:Int32
    init?(_ file:URL, suffix:String = "run") {
        do { try FileManager.default.createDirectory(at:file.deletingLastPathComponent(),withIntermediateDirectories:true) }
        catch { return nil }
        fd = open(file.appendingPathExtension(suffix).path,O_RDWR|O_CREAT|O_NOFOLLOW|O_CLOEXEC|O_EXLOCK|O_NONBLOCK,0o600)
        guard fd >= 0 else { return nil }
    }
    deinit { close(fd) }
}

extension WorkbenchState {
    var botsFile:URL { history.deletingPathExtension().appendingPathExtension("bots.json") }

    func loadBots() {
        guard FileManager.default.fileExists(atPath:botsFile.path) else { return }
        do {
            let bytes = try Data(contentsOf:botsFile)
            guard bytes != botSnapshot || botsLocked else { return }
            bots = try JSONDecoder().decode([LocalBot].self,from:bytes)
            botSnapshot = bytes
            botsLocked = false
        }
        catch { botError = "Couldn’t load saved bots. The original file was preserved."; botsLocked = true }
    }

    @discardableResult
    func saveBots(_ items:[LocalBot]) -> Bool {
        guard !botsLocked else { return false }
        do {
            try FileManager.default.createDirectory(at:botsFile.deletingLastPathComponent(),withIntermediateDirectories:true)
            guard let lock = botLease ?? BotLease(botsFile) else {
                botError = "A routine is running. Try again when it finishes."
                return false
            }
            defer { withExtendedLifetime(lock) {} }
            let disk = FileManager.default.fileExists(atPath:botsFile.path) ? try Data(contentsOf:botsFile) : nil
            guard disk == botSnapshot else {
                loadBots()
                botError = "Bots changed in the background. Review your changes and try again."
                return false
            }
            let encoded = try JSONEncoder().encode(items)
            try encoded.write(to:botsFile,options:.atomic)
            botSnapshot = encoded
            bots = items
            botError = nil
            return true
        } catch { botError = error.localizedDescription; return false }
    }

    func storeBot(_ bot:LocalBot) -> Bool {
        var items = bots
        if let i = items.firstIndex(where:{ $0.id == bot.id }) { items[i] = bot }
        else { items.append(bot) }
        return saveBots(items)
    }

    private func pauseForReview(_ item:LocalBot,_ reason:String) {
        var bot = item
        bot.paused = true
        let run = bot.pendingRun ?? UUID()
        bot.messages.append(BotMessage(id:run,question:bot.plan.task,answer:reason,automatic:true))
        bot.messages = Array(bot.messages.suffix(100))
        guard storeBot(bot) else { return }
        botError = reason
        BotNotice(bot:bot.id,run:run,attention:true).post(name:bot.plan.name)
    }

    func storeTeam(_ team:[LocalBot])->Bool {
        guard team.count==3, !team.contains(where:{$0.folderChanged || !$0.inputsValid || $0.bindingReceipt==nil}),
              saveBots(bots+team) else {return false}
        for bot in team {bot.rememberApproval()}
        return true
    }
    func boardCards(_ root:String) -> [ProjectTask] {
        guard !root.isEmpty else {return []}
        return sessions.filter{$0.root==root && $0.archived != true}.flatMap{$0.projectTasks ?? []}
    }
    func boardPhase(_ card:ProjectTask)->String {
        if let dep=card.prerequisite,!sessions.contains(where:{$0.archived != true && $0.projectTasks?.contains(where:{$0.id==dep && $0.status == .done})==true}) {return "Waiting on a dependency"}
        return card.codingPhase ?? card.status.rawValue
    }
    // Validate every edge before starting any work. A diamond visits its
    // shared prerequisite only once. No tool arguments come from a report.
    func workflow(_ root:LocalBot) -> [LocalBot]? {
        var path=Set<UUID>(), seen=Set<UUID>(), order=[LocalBot]()
        func walk(_ item:LocalBot) -> Bool {
            if seen.contains(item.id) {return true}
            guard path.count<8, path.insert(item.id).inserted else {return false}
            for (key,stamp) in (item.sources ?? [:]).sorted(by:{$0.key<$1.key}) {
                let matches=bots.filter{$0.id.uuidString==key}
                guard matches.count==1,let source=matches.first,source.canShare,
                      source.bindingReceipt==stamp,walk(source) else {return false}
            }
            path.remove(item.id)
            seen.insert(item.id); order.append(item)
            return order.count<=24
        }
        return walk(root) ? order : nil
    }

    func attachBoard(_ bot:LocalBot,to request:inout EditRequest) {
        guard bot.approvedCalls,bot.inputsValid,!bot.folderChanged else {return}
        if let id=bot.reportID {
            request.bot_report=""
            for source in bots where source.id != bot.id {
                if let message=source.messages.first(where:{$0.id==id && ($0.automatic || $0.manual==true)}) {
                    request.bot_report=source.plan.name+" · "+message.date.formatted()+"\n"+String(message.answer.prefix(2400))
                    break
                }
            }
        }
        if bot.linked {
            guard let order=workflow(bot),request.bot_report != "" else {request.bot_report="";return}
            var sections=[String]()
            if let pinned=request.bot_report {sections.append(pinned)}
            for source in order where bot.sources?[source.id.uuidString] != nil {
                guard let output=source.latestOutput else {request.bot_report="";return}
                sections.append(source.plan.name+" · "+output.date.formatted()+"\n"+output.answer)
            }
            let budget=2350/max(1,sections.count)
            request.bot_report=sections.map{String($0.prefix(budget))}.joined(separator:"\n\n")
        }
        guard bot.plan.board==true,!bot.root.isEmpty,bot.root==request.root else {return}
        let roots=bot.boardRoots
        let allowed=Set(roots)
        let chats=sessions.filter{$0.archived != true && allowed.contains($0.root)}
        guard Set(chats.map(\.root))==allowed else {return}
        var index=[UUID:(String,ProjectTask)]()
        var ordered=[UUID]()
        for chat in chats {
            for card in chat.projectTasks ?? [] {
                guard index[card.id]==nil else {return}
                index[card.id]=(URL(fileURLWithPath:chat.root).lastPathComponent,card)
                ordered.append(card.id)
            }
        }
        var blockers=Set<UUID>()
        for (_,card) in index.values where card.status != .done {
            if let dep=card.prerequisite,index[dep]?.1.status != .done {blockers.insert(dep)}
        }
        var groups=[[String](),[String](),[String](),[String]()]
        var done=0
        func clean(_ text:String)->String {text.components(separatedBy:.newlines).joined(separator:" ").replacingOccurrences(of:" · ",with:" / ")}
        for id in ordered {
            guard let (name,card)=index[id] else {continue}
            if card.status == .done {done+=1;continue}
            var phase=card.codingPhase ?? card.status.rawValue
            var title=clean(card.title)
            var rank=blockers.contains(id) ? 0 : (["Blocked","Failed","Review","Paused"].contains(phase) ? 1 : 3)
            if let dep=card.prerequisite,index[dep]?.1.status != .done {
                phase="Waiting on a dependency";rank=2
                if let (project,prior)=index[dep] {title+=" — needs "+clean(project)+" / "+clean(prior.title)}
                else {title+=" — prerequisite outside this view"}
            }
            groups[rank].append(phase+" · "+clean(name)+" · "+title)
        }
        let summary=groups.flatMap{$0}.prefix(15)
        let projects=roots.count==1 ? "1 project" : "\(roots.count) projects"
        request.bot_board=(["\(ordered.count-done) open, \(done) complete across \(projects). Prioritized tasks follow."]+summary).joined(separator:"\n")
    }
    func claimBot(now:Date,mode:String,policy:String,online:Bool = false) -> EditRequest? {
        guard runningBot == nil, !busy, !botsLocked, !settingsOpen, question == nil,
              waiting == nil, !generating, queued.isEmpty, webTurn == nil, !confirmWeb, !confirmBash,
              !confirmGuest, !confirmApply, !confirmRemoval, !confirmDelete, !fileSheet, renameTarget == nil else { return nil }
        guard !bots.isEmpty || FileManager.default.fileExists(atPath:botsFile.path) else { return nil }
        guard let lock = BotLease(botsFile) else {
            if !backgroundRun { backgroundRun = true }
            return nil
        }
        if backgroundRun { backgroundRun = false; botError = nil }
        botLease = lock
        defer { if runningBot == nil { botLease = nil } }
        loadBots()
        guard !botsLocked, FileManager.default.fileExists(atPath:botsFile.path) else { return nil }
        let due = bots.filter { bot in
            guard online || !bot.requiresNetwork, let timer = bot.timer else { return false }
            return !bot.paused && timer.valid && !timer.paused && timer.minutes == bot.plan.minutes &&
                timer.message == bot.plan.task && (timer.next <= now || bot.pendingRun != nil)
        }
        // A claimed run already advanced its next date. Reconcile it before new work.
        let ready=due.filter { candidate in
            if candidate.pendingRun != nil || !candidate.linked {return true}
            guard let order=workflow(candidate) else {return true}
            return !order.dropLast().contains { upstream in due.contains(where:{$0.id==upstream.id}) }
        }
        guard var bot = ready.min(by:{ left,right in
            if (left.pendingRun != nil) != (right.pendingRun != nil) {return left.pendingRun != nil}
            return left.timer!.next < right.timer!.next
        }) else { return nil }
        if !bot.inputsValid || (bot.requiresApproval && !bot.approvedCalls) {
            pauseForReview(bot,"Approved access changed. Review this bot’s tools and approve before resuming.")
            return nil
        }
        if bot.folderChanged {
            pauseForReview(bot,"The project folder changed. Review the bot before resuming.")
            return nil
        }
        if bot.linked {
            guard let order=workflow(bot),let scheduled=bot.timer?.next else {
                pauseForReview(bot,"A prerequisite changed or is unavailable. Review linked routines.")
                return nil
            }
            if bot.pendingRun == nil {
                // A scheduled provider owns its cadence. Only approved on-demand
                // providers can be run here, and only once per due interval.
                var required=Set<UUID>([bot.id])
                for node in order.reversed() where required.contains(node.id) && (node.id==bot.id || node.timer==nil) {
                    for key in (node.sources ?? [:]).keys {
                        if let id=UUID(uuidString:key) {required.insert(id)}
                    }
                }
                for source in order.dropLast() where required.contains(source.id) {
                    let latest=source.latestOutput
                    let newerInput=order.contains { other in
                        source.sources?[other.id.uuidString] != nil &&
                        (other.latestOutput?.date ?? .distantPast) > (latest?.date ?? .distantPast)
                    }
                    if source.timer != nil {
                        guard latest != nil,source.pendingRun==nil,source.timer?.paused==false else {
                            pauseForReview(bot,"Wait for a successful scheduled source report and resume this routine.")
                            return nil
                        }
                    } else if source.pendingRun != nil || (latest?.date ?? .distantPast)<scheduled || newerInput {
                        bot=source
                        break
                    }
                }
            }
        }
        guard var request = bot.request(bot.plan.task,mode:mode,policy:policy) else { return nil }
        attachBoard(bot,to:&request)
        if (bot.plan.board==true && request.bot_board==nil) || request.bot_report=="" {
            pauseForReview(bot,"A selected project or report is unavailable. Review the routine’s sources.")
            return nil
        }
        // Checkpoint before dispatch. A read-only run may be recovered once after relaunch.
        if bot.pendingRun != nil && (bot.retried == true || bot.plan.tools.contains("edit") || bot.bindings.contains(where:{ !$0.repeatable })) {
            pauseForReview(bot,"Interrupted routine. Check any external changes before resuming.")
            return nil
        }
        bot.retried = bot.pendingRun != nil
        bot.pendingRun = bot.pendingRun ?? UUID()
        request.bot_run_id = bot.pendingRun
        request.scheduled_delivery = true
        if let next = bot.timer?.next, next <= now { bot.timer?.advance(at:now) }
        request.bot_schedule = bot.scheduleSummary
        guard storeBot(bot) else { return nil }
        runningBot = bot.pendingRun
        return request
    }

    func finishBot(_ req:EditRequest,_ result:EditResult,automatic:Bool) {
        if automatic {
            guard let run = req.bot_run_id, runningBot == run else { return }
            runningBot = nil
        }
        defer { if automatic { botLease = nil } }
        guard var bot = bots.first(where:{ $0.id.uuidString == req.session_id }),
              bot.plan == req.bot_plan, !bot.paused else { return }
        if automatic {
            guard req.bot_run_id == bot.pendingRun else { return }
            bot.pendingRun = nil
            bot.retried = nil
        }
        let answer = result.error ?? result.answer ?? "No response received."
        let messageID = req.bot_run_id ?? UUID()
        bot.messages.append(BotMessage(id:messageID,question:req.instruction,answer:answer,tools:result.bot_receipt ?? [],automatic:automatic,manual:!automatic && req.operation == "botRun"))
        bot.messages = Array(bot.messages.suffix(100))
        let run = automatic || req.operation == "botRun"
        let attention = result.error != nil || result.answer?.trimmingCharacters(in:.whitespacesAndNewlines).isEmpty != false ||
            ["waiting","blocked","failed","needs_input"].contains(result.response_state ?? "")
        if run && attention { bot.paused = true }
        if run && !attention && bot.canShare && !bot.messages.isEmpty {
            let scope=bot.bindingReceipt
            bot.messages[bot.messages.count-1].verifiedScope=scope
        }
        if storeBot(bot), run {
            BotNotice(bot:bot.id,run:messageID,attention:attention).post(name:bot.plan.name)
        }
    }
}

struct BotCatalog:Decodable {
    struct Tool:Decodable { let name,digest,hint:String; let repeatable_read:Bool }
    let tools:[Tool]
}

final class BotEditor: ObservableObject {
    @Published var background = BackgroundBots.enabled
    @Published var tools:[BotBinding] = []
    @Published var hints:[String:String] = [:]
    enum Assignment: String, Identifiable {
        case skills = "Skills", tools = "Tools", connected = "Connected tools"
        var id: String { rawValue }
        var icon: String {
            switch self {
            case .skills: return "square.grid.2x2"
            case .tools: return "wrench.and.screwdriver"
            case .connected: return "globe"
            }
        }
    }
    @Published var assignment: Assignment?
    var discoveryID = UUID()
    @Published var skillSearch=""
    @Published var software=false
    @Published var teamSetup=false
    @Published var brief=""
    @Published var hourly=false
    @Published var rosterSearch = ""
    @Published var draft = LocalBot()
    @Published var catalog:[BotSkill] = []
    @Published var setup:[BotMessage] = []
    @Published var input = ""
    @Published var details = false
    @Published var editing = true
    @Published var warning = ""
    @Published var confirming = false
    @Published var removing = false
    @Published var started = false
    @Published var requested:UUID?
}

struct BotsView: View {
    @ObservedObject var state:WorkbenchState
    let project:String
    let mode:String
    let online:Bool
    let policy:String
    let perform:(EditRequest,@escaping (EditResult)->Void)->Void
    @ObservedObject var ui:BotEditor
    let tint,canvas,surface:Color
    let openBoard:()->Void
    private var current: LocalBot? { state.bots.first { $0.id == ui.draft.id } }
    private var needsConnection:Bool { current?.requiresNetwork == true && !online }
    private var paused:Bool { current?.paused == true }
    private var messages:[BotMessage] { ui.editing ? ui.setup : current?.messages ?? [] }
    private var blocked:Bool { policy == "Preview only" || state.botsLocked }
    private var cadence:String {
        ui.draft.plan.minutes == 0 ? "On demand" : ScheduledTask(message:"",minutes:ui.draft.plan.minutes,next:Date()).cadence
    }
    private func load(_ item:LocalBot?) {
        ui.draft = item ?? LocalBot(root:project,internet:false)
        if !ui.draft.usesProject && item != nil && ui.draft.bindings.isEmpty { ui.draft.root = "" }
        ui.editing = item == nil
        ui.details = false
        ui.input = ""; ui.warning = ""; ui.setup = []
        refresh()
    }
    private func refresh() {
        ui.tools = []; ui.hints = [:]
        let draftID=ui.draft.id
        let root=ui.draft.root
        ui.catalog = []
        let req = EditRequest(root:ui.draft.root,relative:"",instruction:"",mode:mode,needle:"",replacement:"",operation:"botCatalog",network_allowed:false)
        perform(req) { result in
            guard draftID==ui.draft.id, root==ui.draft.root else {return}
            ui.catalog = (result.bot_catalog ?? []).sorted{$0.name<$1.name}
            ui.warning = result.error ?? ""
        }
    }
    private func send(_ text:String,manual:Bool = false) {
        let message = text.trimmingCharacters(in:.whitespacesAndNewlines)
        guard !message.isEmpty, !state.busy else { return }
        var request:EditRequest
        if manual && current?.requiresApproval == true && current?.approvedCalls != true {
            ui.warning = "Approved access changed. Review and approve this routine again."
            return
        }
        if ui.editing {
            request = EditRequest(root:ui.draft.root,relative:"",instruction:message,mode:mode,needle:"",replacement:"",operation:"botPlan",network_allowed:false)
            request.bot_plan = ui.draft.plan
        } else {
            guard let req = current?.request(message,mode:mode,policy:policy) else {
                ui.warning = "Check the routine’s project and permissions before running it."
                return
            }
            request = req
            if let current {state.attachBoard(current,to:&request)}
            if !manual,let item=current,item.linked,state.workflow(item) != nil,item.approvedCalls,request.bot_report=="" {
                request.bot_report=nil
            }
            if manual && current?.linked==true && (request.bot_report ?? "").isEmpty {
                ui.warning="Run the approved prerequisites first or wait for the scheduled workflow."
                return
            }
            if !manual { request.operation = "botChat" }
        }
        if !manual { ui.input = "" }
        ui.warning = ""
        let wasEditing = ui.editing
        perform(request) { result in
            if wasEditing || result.bot_plan != nil {
                ui.editing = true
                if var plan = result.bot_plan { plan.skills=ui.draft.plan.skills; ui.draft.plan = plan }
                ui.setup.append(BotMessage(question:message,answer:result.error ?? result.answer ?? "Try again."))
            } else {
                state.finishBot(request,result,automatic:false)
                if let current { ui.draft = current }
            }
        }
    }
    private func runWithSources(_ owner:LocalBot,_ remaining:[UUID]?=nil) {
        guard !state.busy,!blocked,current?.id==owner.id,
              owner.bindingReceipt==current?.bindingReceipt,owner.approvedCalls,
              let order=state.workflow(owner) else {ui.warning="Review the linked routines before running.";return}
        var ids=remaining ?? order.dropLast().filter{$0.timer==nil && $0.latestOutput==nil}.map{$0.id}
        if ids.isEmpty {send(owner.plan.task,manual:true);return}
        let id=ids.removeFirst()
        guard let source=order.first(where:{$0.id==id}),source.pendingRun==nil,
              var req=source.request(source.plan.task,mode:mode,policy:policy) else {
            ui.warning="A linked routine is unavailable.";return
        }
        state.attachBoard(source,to:&req)
        guard req.bot_report != "",source.plan.board != true || req.bot_board != nil else {ui.warning="Check the sources for "+source.plan.name;return}
        let request=req
        perform(request) { result in
            state.finishBot(request,result,automatic:false)
            guard let saved=state.bots.first(where:{$0.id==id}),saved.latestOutput != nil else {
                ui.warning=source.plan.name+" needs review.";return
            }
            runWithSources(owner,ids)
        }
    }
    private var header:some View {
        HStack(spacing:12) {
            Menu {
                Button("New bot",systemImage:"plus") { load(nil) }
                Button("New project team",systemImage:"person.3") { load(nil);ui.teamSetup=true }.disabled(!ui.input.isEmpty || ui.editing && !ui.draft.plan.task.isEmpty)
                Divider()
                ForEach(state.bots) { item in
                    Button { load(item) } label:{
                        Label(item.plan.name,systemImage:item.paused ? "pause.circle" : "person.crop.circle")
                    }
                }
            } label:{
                Text(ui.draft.plan.name.isEmpty ? "New bot" : ui.draft.plan.name).font(.headline).lineLimit(1)
            }.menuStyle(.borderlessButton).fixedSize(horizontal:false,vertical:true).help("Switch bots")
            Spacer()
            Button { load(nil) } label:{ Image(systemName:"plus") }.help("New bot")
            Button { ui.details.toggle() } label:{
                Image(systemName:ui.details ? "bubble.left" : "slider.horizontal.3")
            }.help(ui.details ? "Back to chat" : "Routine and access")
        }.buttonStyle(.plain).disabled(state.busy).padding(16)
    }
    private var conversation:some View {
        VStack(spacing:0) {
            if let item = current, !ui.editing {
                HStack {
                    Text(needsConnection && !item.paused ? "Waiting for network access" : item.scheduleSummary)
                        .font(.caption).foregroundStyle(.secondary)
                    Spacer()
                    if item.paused {
                        Button("Review routine") {
                            ui.draft = item
                            ui.details = true
                            ui.editing = true
                            ui.setup = []
                            refresh()
                        }.disabled(state.busy)
                    } else {
                        Button("Run now") { if item.linked {runWithSources(item)} else {send(item.plan.task,manual:true)} }.disabled(blocked || needsConnection || state.busy)
                    }
                }.padding(.horizontal,16).padding(.top,10)
            }
            ScrollViewReader { reader in
                ScrollView {
                    LazyVStack(alignment:.leading,spacing:16) {
                        if messages.isEmpty {
                            Text(ui.editing ? "What should I do for you?" : "Ready when you are.").font(.title3.weight(.medium))
                            Text(ui.editing ? "Tell me what to do and when. I’ll suggest a setup for you to approve." : "Ask about previous reports. Run now checks your approved tools for fresh results.").foregroundStyle(.secondary)
                            if ui.editing {
                                Button {ui.brief=ui.input; ui.teamSetup=true} label:{
                                    Label("Start a project team",systemImage:"person.3.fill")
                                }.buttonStyle(.borderedProminent)
                                role("Project lead","rectangle.3.group","Give a direct project briefing. Flag blocked work, approvals and the next useful step. Never guess deadlines.",60,board:true)
                                role("Release reviewer","checklist","Be a careful reviewer. Separate completed work from unverified changes. Highlight the highest release risk.",240,board:true)
                                role("Vendor risk analyst","shield","Assess third-party risk. Separate documented controls from gaps. Recommend evidence to request, without declaring approval.",0)
                                role("Market researcher","chart.bar","Compare audience signals, cite the supplied evidence and propose one measurable experiment.",0)
                                role("Campaign lead","megaphone","Turn the brief into a campaign, draft channel copy and define a measurable test. Leave publishing for review.",0)
                                role("Real estate coordinator","house","Compare documented listing details, flag missing disclosures and prepare a showing checklist. Never invent availability.",0)
                                role("Legal project assistant","doc.text","Organize supplied records into a chronology, identify missing documents and draft questions for counsel. Never assume a deadline.",0)
                                role("Research coordinator","books.vertical","Compare the supplied evidence, flag conflicting findings and propose the next check. Keep unsupported claims separate.",0)
                                role("Job Seeker","briefcase","Compare job postings with my résumé. Highlight matches and gaps, then draft a tailored application using only my experience. Never submit it.",0)
                                role("Recruiting partner","person.2","Compare job requirements with documented experience. Flag unknowns and draft job-related interview questions. Leave decisions to the hiring team.",0)
                                role("Writing partner","pencil.line","Be a candid editor. Keep my voice, challenge vague claims and suggest one concrete rewrite.",0)
                            }
                        }
                        ForEach(messages) { item in
                            VStack(alignment:.leading,spacing:10) {
                                if item.automatic || item.manual == true {
                                    Label(item.automatic ? "Scheduled run" : "Run now", systemImage:item.automatic ? "clock" : "play")
                                        .font(.caption).foregroundStyle(.secondary)
                                } else {
                                    Text(item.question).padding(11).background(tint.opacity(0.11),in:RoundedRectangle(cornerRadius:15))
                                    .frame(maxWidth:.infinity,alignment:.trailing)
                                }
                                Text(item.answer).textSelection(.enabled).fixedSize(horizontal:false,vertical:true).padding(12).background(surface,in:RoundedRectangle(cornerRadius:15))
                                Text(([item.date.formatted(date:.abbreviated,time:.shortened)] + item.tools).joined(separator:" · "))
                                    .font(.caption).foregroundStyle(.secondary)
                            }.id(item.id)
                        }
                    }.padding(20)
                }.onChange(of:messages.last?.id,initial:true) { _,id in if let id { reader.scrollTo(id,anchor:.bottom) } }
            }
            if ui.editing && !ui.setup.isEmpty {
                if online && ui.draft.allowsInternet && ui.draft.bindings.isEmpty {
                    ForEach(ServerBookmark.botServers.filter { server in
                        ui.setup.last?.question.localizedStandardContains(server.name) == true
                    }) { server in
                        Button("Choose a tool from " + server.name) {
                            ui.details = true
                            discover(server)
                        }.disabled(state.busy)
                    }
                }
                Button("Review setup") { ui.details = true }.buttonStyle(.borderedProminent).disabled(state.busy)
            }
            if state.busy { ProgressView().controlSize(.small).padding(6) }
            if !ui.warning.isEmpty || state.botError != nil { Text(state.botError ?? ui.warning).foregroundStyle(.orange).padding(8) }
            HStack {
                TextField(ui.editing ? "Describe a routine…" : "Message this bot…",text:$ui.input,axis:.vertical)
                    .lineLimit(1...5).textFieldStyle(.plain).onSubmit { send(ui.input) }
                Button { send(ui.input) } label:{ Image(systemName:"arrow.up.circle.fill").font(.title) }.buttonStyle(.plain)
                    .disabled(ui.input.trimmingCharacters(in:.whitespacesAndNewlines).isEmpty)
            }.disabled(state.busy || (!ui.editing && (current?.paused == true || blocked)))
                .padding(12).background(surface,in:RoundedRectangle(cornerRadius:19)).overlay(RoundedRectangle(cornerRadius:19).stroke(.primary.opacity(0.10))).padding(16)
        }.frame(maxWidth:.infinity)
    }
    private func choice(_ key:String,_ label:String,_ list:Binding<[String]>) -> some View {
        Toggle(label,isOn:Binding(get:{list.wrappedValue.contains(key)},set:{ on in
            list.wrappedValue.removeAll { $0 == key }
            if on { list.wrappedValue.append(key) }
        })).disabled(!ui.editing)
    }
    private func discover(_ server:ServerBookmark) {
        do {
            let query = ui.draft.plan.task
            let plan = try JSONEncoder().encode(["kind":"discover","query":String(query.prefix(240)),"catalog":"bot"])
            var req = EditRequest(root:"",relative:"",instruction:try server.command(),mode:mode,needle:"",replacement:"",operation:"mcp",mcp_settings:true,mcp_agent:String(decoding:plan,as:UTF8.self))
            req.network_allowed = true
            req.permissions = policy
            let requestID=UUID()
            ui.discoveryID=requestID
            ui.tools = []; ui.skillSearch = ""; ui.warning = ""
            perform(req) { result in
                guard ui.discoveryID==requestID, ui.assignment == .connected, ui.draft.allowsInternet else { return }
                guard let text=result.answer, let data=try? JSONDecoder().decode(BotCatalog.self,from:Data(text.utf8)) else {
                    ui.warning=result.error ?? "Couldn’t load tools. Check sign-in in Settings."
                    return
                }
                ui.tools=data.tools.map { tool in
                    BotBinding(server:server.contextKey,provider:server.name,name:tool.name,digest:tool.digest,repeatable:tool.repeatable_read)
                }
                ui.hints=Dictionary(uniqueKeysWithValues:data.tools.map { ($0.name,$0.hint) })
                if ui.tools.isEmpty { ui.warning="No tools available." }
            }
        } catch { ui.warning=error.localizedDescription }
    }
    private var connections:some View {
        VStack(alignment:.leading,spacing:8) {

            ForEach(ui.draft.bindings.filter { matches($0.title) }) { binding in
                VStack(alignment:.leading) {
                    Toggle(binding.title,isOn:Binding(get:{ ui.draft.bindings.contains { $0.id==binding.id } },set:{ enabled in
                        if !enabled { ui.draft.connected?.removeAll { $0.id==binding.id } }
                    })).disabled(!ui.editing)
                    if !binding.repeatable { Text("May change external data every run. No automatic retry.").foregroundStyle(.orange).font(.caption) }
                    if ui.editing {
                        if let hint=ui.hints[binding.name] { Text(hint).font(.caption).foregroundStyle(.secondary) }
                        DisclosureGroup(binding.input == "{}" ? "Inputs · defaults" : "Fixed inputs") {
                            TextField("Input object",text:Binding(get:{binding.input},set:{ value in
                                if let i=ui.draft.connected?.firstIndex(where:{$0.id==binding.id}) { ui.draft.connected?[i].input=value }
                            }),axis:.vertical).font(.system(.caption,design:.monospaced))
                        }
                        if binding.arguments==nil { Text("Enter a valid object up to 4 KB.").foregroundStyle(.orange) }
                    } else if binding.input != "{}" { Text(binding.input).font(.caption) }
                }
            }
            if ui.editing {
                Menu("Add a connected tool") {
                    ForEach(ServerBookmark.botServers) { server in Button(server.name) { discover(server) } }
                }.disabled(!online || ServerBookmark.botServers.isEmpty)
                if !online { Text("Enable network access to use connected tools.").font(.caption) }
                if ServerBookmark.botServers.isEmpty { Text("Connect a server in Settings first.").font(.caption) }
                if !ui.tools.isEmpty {
                    ForEach(ui.tools.filter { tool in
                        matches(tool.title) && !ui.draft.bindings.contains { $0.server==tool.server && $0.name==tool.name }
                    }) { tool in
                        Toggle(tool.title,isOn:Binding(get:{false},set:{ enabled in
                            guard enabled, ui.draft.bindings.count<12 else { return }
                            ui.draft.connected=ui.draft.bindings+[tool]
                        })).disabled(ui.draft.bindings.count>=12).help(ui.hints[tool.name] ?? "")
                    }
                }
                if !ui.warning.isEmpty { Text(ui.warning).foregroundStyle(.orange) }
            }
        }
    }
    private var details:some View {
        ScrollView {
            VStack(alignment:.leading,spacing:12) {
                HStack {
                    Text(ui.editing ? "Your draft" : "Routine").font(.headline)
                    Spacer()
                    if let item = current {
                        Button(ui.editing ? "Discard edits" : "Edit") {
                            ui.draft = item; ui.editing.toggle(); ui.setup = []; refresh()
                        }
                    }
                }
                if ui.editing {
                    if let current, !current.paused, current.timer != nil { Text("The approved routine stays active until you save changes.").font(.caption).foregroundStyle(.secondary) }
                    TextField("Bot name",text:$ui.draft.plan.name)
                    TextField("Instructions",text:$ui.draft.plan.task,axis:.vertical).lineLimit(3...7)
                    Toggle("Read this project’s Kanban",isOn:Binding(get:{ui.draft.plan.board==true},set:{ui.draft.plan.board=$0 ? true : nil}))
                    if ui.draft.plan.board==true {
                        Text("Shares task titles, milestones and progress locally. Requires a project folder. Turn off internet and autonomous actions.").font(.caption).foregroundStyle(.secondary)
                    }
                    projectSources
                    Toggle("Repeat",isOn:Binding(get:{ui.draft.plan.minutes > 0},set:{ui.draft.plan.minutes = $0 ? 60 : 0}))
                    if ui.draft.plan.minutes > 0 {
                        HStack {
                            Text("Every")
                            TextField("Minutes",value:$ui.draft.plan.minutes,format:.number.grouping(.never)).frame(width:70)
                            Text("minutes")
                        }
                    }
                } else {
                    Text(ui.draft.plan.task).fixedSize(horizontal:false,vertical:true)
                    Label(current?.paused == true ? "Paused" : cadence,systemImage:"clock")
                    if let timer = current?.timer, !paused {
                        Text("Next · " + timer.next.formatted()).font(.caption).foregroundStyle(.secondary)
                    }
                    HStack {
                        Button("Run now") { send(ui.draft.plan.task,manual:true) }.disabled(blocked || needsConnection || paused)
                        Button(paused ? "Resume" : "Pause") {
                            if paused { ui.confirming = true }
                            else { var item = current ?? ui.draft; item.paused = true; if state.storeBot(item) { ui.draft = item } }
                        }.disabled(paused && blocked)
                    }
                }
                BotNotificationSettings()
                Toggle("Run scheduled bots after quitting",isOn:Binding(get:{ui.background},set:{ enabled in
                    do { try BackgroundBots.configure(enabled) }
                    catch { state.botError = error.localizedDescription }
                    ui.background = BackgroundBots.enabled
                }))
                Text(ui.background ? "All scheduled bots run while you’re signed in. Missed intervals become one run." : "Bots run while Tackhammer is open.").font(.caption).foregroundStyle(.secondary)
                Divider()
                Label("Execution",systemImage:"play.circle").font(.headline)
                Toggle("Choose steps automatically",isOn:Binding(get:{ui.draft.plansActions},set:{ui.draft.adaptive=$0 ? true : nil}))
                    .disabled(!ui.editing || ui.draft.plan.tools.contains("bash") || ui.draft.plan.tools.contains("edit"))
                Text(ui.draft.plansActions ? "The bot can choose and check approved actions during each run." : "Run the selected tools in order each time.").font(.caption).foregroundStyle(.secondary)
                Toggle("Internet access",isOn:Binding(get:{ui.draft.allowsInternet},set:{ enabled in
                    ui.draft.internet = enabled
                    if !enabled {
                        ui.draft.connected = nil
                        ui.draft.plan.tools.removeAll { ["web","page"].contains($0) }
                        ui.draft.projectInputs?.removeValue(forKey:"web")
                        ui.draft.projectInputs?.removeValue(forKey:"page")
                        ui.tools = []
                    }
                })).disabled(!ui.editing)
                Text(ui.draft.allowsInternet ? "Only approved public pages, web searches and connected tools. Offline mode overrides this setting. Turning it off removes these tools from the draft." : "Local tools only. Turn on Internet access to add pages, searches or connected tools.").font(.caption).foregroundStyle(.secondary)
                Divider()
                Text("Project folder").font(.headline)
                Text(ui.draft.root.isEmpty ? "No project selected" : ui.draft.root).font(.caption).foregroundStyle(.secondary).textSelection(.enabled)
                if ui.editing {
                    Button("Choose folder…") {
                        let panel = NSOpenPanel()
                        panel.canChooseFiles = false; panel.canChooseDirectories = true
                        if panel.runModal() == .OK, let url = panel.url {
                            ui.draft.root = url.resolvingSymlinksInPath().path
                            ui.draft.plan.skills = []; ui.draft.plan.tools = []; ui.draft.projectInputs = nil; refresh()
                        }
                    }
                }
                Divider()
                Text("Assignments").font(.headline)
                VStack(spacing:0) {
                    assignmentRow(.skills,skillSummary)
                    Divider()
                    assignmentRow(.tools,selectionCount(ui.draft.plan.tools.count))
                    if ui.draft.allowsInternet {
                        Divider()
                        assignmentRow(.connected,selectionCount(ui.draft.bindings.count))
                    }
                }.padding(.horizontal,12).background(surface,in:RoundedRectangle(cornerRadius:12))
                if !ui.draft.inputsValid {
                    Text("Review the selected tools and their required inputs.").font(.caption).foregroundStyle(.orange)
                }
                if ui.draft.needsFolder && ui.draft.root.isEmpty {
                    Text("Choose a project folder for the selected tools.").font(.caption).foregroundStyle(.orange)
                }
                if current?.folderChanged == true { Text("Project folder changed. Review access.").foregroundStyle(.orange) }
                if blocked { Text("Bot runs are disabled. Check permissions.").foregroundStyle(.orange) }
                if ui.editing {
                    Button("Review and turn on…") { ui.confirming = true }.buttonStyle(.borderedProminent)
                        .disabled(blocked || !ui.draft.inputsValid || (ui.draft.requiresNetwork && (!online || ui.draft.bindingReceipt == nil)) || !ui.draft.plan.valid || (ui.draft.needsFolder && ui.draft.root.isEmpty))
                }
                if current != nil {
                    Divider()
                    Button("Revoke and delete bot",role:.destructive) { ui.removing = true }
                }
            }.frame(maxWidth:.infinity,alignment:.leading).padding(18)
        }.frame(maxWidth:.infinity)
    }
    private var approvalSummary:String {
        let web = ui.draft.plan.tools.contains("web") ? "The approved web query goes to Bing on each run. " : ""
        let page = ui.draft.plan.tools.contains("page") ? "Read the public page at " + (ui.draft.projectInputs?["page"] ?? "") + " once per run. " : ""
        var scope = (ui.draft.allowsInternet ? "Internet · approved tools only" : "Internet · off") + "\n" + web + page
        if ui.draft.plansActions { scope += "Qwen chooses the steps for each run.\n" }
        if ui.draft.plan.tools.contains("bash") { scope += "Generated Bash runs offline and can read the entire folder, including hidden files.\n" }
        if ui.draft.plan.tools.contains("edit") { scope += "Can modify the listed files without another prompt.\n" }
        if ui.draft.bindings.isEmpty { return scope.isEmpty ? "No external calls or file edits." : scope }
        return scope + "Manual and scheduled runs may call these tools with fixed inputs.\n" + ui.draft.bindings.map {
            $0.title + ($0.repeatable ? " · Read" : " · May make changes") + "\n" + ($0.input=="{}" ? "Default inputs" : $0.input)
        }.joined(separator:"\n")
    }
    private func startIfReady() {
        guard !state.busy else { return }
        if let id = ui.requested {
            ui.requested = nil
            if !ui.input.isEmpty || (ui.editing && (!ui.setup.isEmpty || !ui.draft.plan.task.isEmpty || !ui.draft.plan.name.isEmpty || !ui.draft.plan.tools.isEmpty)) {
                ui.warning = "Finish your current bot draft before switching routines."
                return
            }
            guard let target = state.bots.first(where:{ $0.id == id }) else {
                ui.warning = "This bot is no longer available."
                return
            }
            ui.started = true
            load(target)
            if ui.draft.id == id { NSLog("Opened requested bot in Bots pane") }
            return
        }
        guard !ui.started else { return }
        ui.started = true
        load(state.bots.first)
    }

    private func avatar(_ bot:LocalBot) -> some View {
        let colors:[Color]=[.indigo,.teal,.orange,.pink,.blue,.purple,.green]
        let color=colors[Int(bot.id.uuid.0)%colors.count]
        let initials=bot.plan.name.split(separator:" ").prefix(2).compactMap{$0.first}.map(String.init).joined()
        return ZStack {
            Circle().fill(color.gradient)
            if initials.isEmpty {Image(systemName:"sparkles")} else {Text(initials.uppercased()).font(.system(size:12,weight:.bold))}
        }.foregroundStyle(.white).frame(width:34,height:34)
    }

    private var roster:some View {
        VStack(spacing:12) {
            HStack {
                Text("Bots").font(.title2.bold())
                Spacer()
                Button { load(nil) } label:{Image(systemName:"plus")}.buttonStyle(.plain).help("New bot")
            }.padding(.horizontal,8)
            HStack {
                Image(systemName:"magnifyingglass").foregroundStyle(.secondary)
                TextField("Search bots",text:$ui.rosterSearch).textFieldStyle(.plain)
            }.padding(8).background(.primary.opacity(0.055),in:RoundedRectangle(cornerRadius:9))
            ScrollView {
                LazyVStack(spacing:3) {
                    ForEach(state.bots.filter{ui.rosterSearch.isEmpty || ($0.plan.name+" "+$0.plan.task+" "+$0.root).localizedCaseInsensitiveContains(ui.rosterSearch)}) { bot in
                        Button {load(bot)} label:{
                            HStack(spacing:9) {
                                avatar(bot)
                                VStack(alignment:.leading,spacing:4) {
                                    HStack {
                                        Text(bot.plan.name).font(.headline).lineLimit(1)
                                        Spacer(minLength:2)
                                        if bot.paused {Image(systemName:"pause.circle").foregroundStyle(.secondary)}
                                        else if let last=bot.messages.last {Text(last.date,style:.time).font(.caption2).foregroundStyle(.secondary)}
                                    }
                                    Text(verbatim:bot.messages.last?.answer ?? bot.plan.task).font(.callout).foregroundStyle(.secondary).lineLimit(1)
                                }
                            }.padding(8).background(current?.id==bot.id ? tint.opacity(0.14) : .clear,in:RoundedRectangle(cornerRadius:11))
                        }.buttonStyle(.plain)
                    }
                    if state.bots.isEmpty {Text("Your routines will appear here.").font(.callout).foregroundStyle(.secondary).padding(.vertical,20)}
                }
            }
        }.padding(.horizontal,10).padding(.top,17).background(surface).disabled(state.busy)
    }

    private var routineSummary:String {
        let bot=ui.draft
        var lines=[bot.plan.name,bot.plan.task,cadence,bot.root]
        lines.append("Skills · "+skillSummary)
        let tools=bot.plan.tools.map{ $0 + " " + (bot.projectInputs?[$0] ?? "") }
        lines.append("Approved tools · " + (tools.isEmpty ? "None" : tools.joined(separator:", ")))
        if bot.plan.board==true {lines.append("Local Kanban · "+bot.boardRoots.joined(separator:", "))}
        if let id=bot.reportID {lines.append("Local report · "+reportLabel(id))}
        if bot.share==true {lines.append("Share successful local reports. Linked schedules may start on-demand routines.")}
        if let order=state.workflow(bot) {
            for source in order.dropLast() {
                let mode=source.timer==nil ? "Run first" : "Latest report"
                lines.append([source.plan.name,mode,source.root,source.plan.task].joined(separator:" · "))
            }
        } else {lines.append("Review linked routines.")}
        lines.append(approvalSummary)
        lines.append("Pause or revoke at any time.")
        return lines.joined(separator:"\n")
    }

    private var skillSummary:String {
        let selected=Set(ui.draft.plan.skills),available=Set(ui.catalog.map{$0.name})
        if selected.isEmpty {return available.isEmpty ? "None installed" : "None"}
        if selected==available {return "All "+String(selected.count)}
        let missing=selected.subtracting(available).count
        return missing>0 ? String(missing)+" unavailable" : String(selected.count)+" of "+String(available.count)
    }
    private func selectionCount(_ count:Int)->String { count==0 ? "None" : String(count)+" selected" }
    private func matches(_ text:String)->Bool {
        ui.skillSearch.isEmpty || text.localizedCaseInsensitiveContains(ui.skillSearch)
    }
    private func assignmentRow(_ item:BotEditor.Assignment,_ summary:String)->some View {
        Button {
            ui.skillSearch=""
            ui.discoveryID=UUID()
            ui.tools=[]
            ui.assignment=item
        } label:{
            HStack(spacing:9) {
                Image(systemName:item.icon).frame(width:18).foregroundStyle(tint)
                Text(item.rawValue).fontWeight(.medium)
                Spacer()
                Text(summary).font(.callout).foregroundStyle(.secondary)
                Image(systemName:"chevron.right").font(.caption).foregroundStyle(.tertiary)
            }.padding(.vertical,11).contentShape(Rectangle())
        }.buttonStyle(.plain).accessibilityHint(ui.editing ? "Manage assignments" : "View assignments")
    }
    @ViewBuilder private var toolChoices:some View {
                ForEach(BotPlan.options.keys.filter { (!["web","page"].contains($0) || ui.draft.allowsInternet) && matches(BotPlan.options[$0] ?? $0) }.sorted(),id:\.self) { key in
                    choice(key,BotPlan.options[key]!, $ui.draft.plan.tools)
                    if key == "edit" && ui.draft.plan.tools.contains(key) {
                        Text("Existing project files only, one relative path per line. Changes are saved on each run.").font(.caption)
                        TextField("Path inside the project",text:Binding(get:{ui.draft.projectInputs?["edit"] ?? ""},set:{ value in
                            var inputs=ui.draft.projectInputs ?? [:]
                            inputs["edit"]=value; ui.draft.projectInputs=inputs
                        }),axis:.vertical).lineLimit(2...8).disabled(!ui.editing)
                    }
                    if ["read","search","findfile","wiki","web","page"].contains(key) && ui.draft.plan.tools.contains(key) {
                        if key=="page" { Text("One public HTTPS page per run. No query strings, account cookies, redirects, scripts or clicks.").font(.caption) }
                        TextField(key=="page" ? "https://example.org/status" : key=="read" ? "Project-relative file" : "Search text",text:Binding(get:{ui.draft.projectInputs?[key] ?? ""},set:{ value in
                            var inputs=ui.draft.projectInputs ?? [:]
                            inputs[key]=value; ui.draft.projectInputs=inputs
                        })).disabled(!ui.editing)
                    }
                }
    }
    private func assignmentSheet(_ item:BotEditor.Assignment)->some View {
        VStack(alignment:.leading,spacing:12) {
            HStack {
                Label(item.rawValue,systemImage:item.icon).font(.title2.bold())
                Spacer()
                Button("Done"){ui.assignment=nil}.keyboardShortcut(.defaultAction)
            }
            Group {
                switch item {
                case .skills: Text("Skills provide instructions. They don’t grant tool access.")
                case .tools: Text("Choose actions and set their inputs. Only selected actions can run.")
                case .connected: Text("Choose a server, then select the tools this bot can use.")
                }
            }.font(.callout).foregroundStyle(.secondary)
            TextField("Search "+item.rawValue.lowercased(),text:$ui.skillSearch).textFieldStyle(.roundedBorder)
            ScrollView {
                LazyVStack(alignment:.leading,spacing:12) {
                    switch item {
                    case .skills:
                        ForEach(ui.catalog.filter { matches($0.name+" "+$0.summary) }) { skill in
                            VStack(alignment:.leading,spacing:3) {
                                choice(skill.name,"/"+skill.name,$ui.draft.plan.skills)
                                Text(skill.summary).font(.caption).foregroundStyle(.secondary).padding(.leading,21)
                            }
                        }
                        ForEach(ui.draft.plan.skills.filter { name in !ui.catalog.contains { $0.name == name } },id:\.self) { name in
                            choice(name,name+" · unavailable",$ui.draft.plan.skills)
                        }
                        if ui.catalog.isEmpty { Text("Install skills in Settings → Skills.").foregroundStyle(.secondary) }
                    case .tools: toolChoices
                    case .connected: connections
                    }
                }.padding(10).toggleStyle(.checkbox)
            }.background(surface,in:RoundedRectangle(cornerRadius:10))
            if item == .skills && ui.editing {
                HStack {
                    Button("Select all"){ui.draft.plan.skills=ui.catalog.map{$0.name}}
                    Button("Clear all"){ui.draft.plan.skills=[]}
                }.buttonStyle(.link)
            }
        }.padding(20).frame(width:480,height:490).tint(tint)
    }
    private var teamSheet:some View {
        VStack(alignment:.leading,spacing:12) {
            Text("Start a project team").font(.title2.bold())
            Picker("Team type",selection:$ui.software) {
                Text("General project").tag(false)
                Text("Software").tag(true)
            }.pickerStyle(.segmented)
            Text(project.isEmpty ? "Choose a project folder first." : project).font(.caption).foregroundStyle(.secondary)
            TextField("What should the team deliver?",text:$ui.brief,axis:.vertical).lineLimit(3...7).textFieldStyle(.roundedBorder)
            Label("Planner · Break the brief into Kanban tasks",systemImage:"list.bullet")
            if ui.software {Label("Engineer · Prepare and test changes in a copy",systemImage:"hammer")}
            else {Label("Project specialist · Draft the next deliverable",systemImage:"doc.text")}
            Label("Program manager · Track blockers and reviews",systemImage:"person.2")
            Toggle("Refresh the team briefing every hour",isOn:$ui.hourly)
            Text("Skills · "+skillSummary).font(.caption)
            Text(ui.software ? "The team can read the board and file names locally. The coding workflow reads tracked source and runs checks offline. Review each diff before it reaches your checkout." : "Creates local tasks and shares board updates within this team. No file access, messages or publishing.").font(.callout).foregroundStyle(.secondary)
            if !ui.warning.isEmpty {Text(ui.warning).foregroundStyle(.orange)}
            HStack {
                Button("Cancel"){ui.teamSetup=false}.keyboardShortcut(.cancelAction)
                Spacer()
                Button("Approve and plan"){startTeam()}.buttonStyle(.borderedProminent)
                    .disabled(project.isEmpty || state.busy || blocked || ui.brief.trimmingCharacters(in:.whitespacesAndNewlines).isEmpty || ui.brief.count>1300)
            }
        }.padding(22).frame(width:480)
    }
    private func startTeam() {
        let goal=ui.brief.trimmingCharacters(in:.whitespacesAndNewlines)
        guard !state.busy,!blocked,!goal.isEmpty,goal.count<=1300,goal.lowercased() != "status",
              (!ui.software || !goal.split(whereSeparator:{$0.isWhitespace}).contains(where:{$0.first=="@"})),
              let chat=state.active,chat.root==project,!project.isEmpty else {
            ui.warning="Use the active project only. Remove @folder references.";return
        }
        let skills=ui.draft.plan.skills
        guard let team=LocalBot.team(goal,project,skills,ui.catalog,ui.hourly,software:ui.software) else {
            ui.warning="Review the project folder and available skills.";return
        }
        guard !state.bots.contains(where:{$0.teamID != nil && $0.root==project && $0.plan.task==team[0].plan.task}) else {
            ui.warning="This brief already has a team. Open its Planner in Bots.";return
        }
        if !ui.software {
            var request=EditRequest(root:"",relative:"",instruction:goal,mode:mode,needle:"project-milestones",replacement:"",operation:"botPlan",network_allowed:false)
            request.bot_plan=ui.draft.plan
            let draft=ui.draft.id
            perform(request) { result in
                guard ui.teamSetup,ui.draft.id==draft,ui.brief.trimmingCharacters(in:.whitespacesAndNewlines)==goal,
                      !ui.software,ui.hourly==(team.last?.timer != nil),ui.draft.plan.skills==skills,
                      state.active?.id==chat.id,let i=state.sessions.firstIndex(where:{$0.id==chat.id && $0.root==project}),
                      !team[0].folderChanged,!blocked else {ui.warning="The setup changed. Review and try again.";return}
                do {
                    guard let answer=result.answer else {throw MediaFailure(result.error ?? "No plan received.")}
                    let cards=try ProjectStep.cards(Data(answer.utf8))
                    let previous=state.sessions[i].projectTasks
                    let known=Set((previous ?? []).map{$0.title.lowercased()})
                    guard !cards.contains(where:{known.contains($0.title.lowercased())}) else {throw MediaFailure("A task already exists on this board. Review it first.")}
                    state.sessions[i].projectTasks=cards+(previous ?? [])
                    guard state.persist() else {
                        state.sessions[i].projectTasks=previous
                        throw MediaFailure("Couldn’t save the board.")
                    }
                    var members=team
                    let summary=cards.enumerated().map{index,card in String(index+1)+". "+card.title}.joined(separator:"\n")
                    members[0].messages.append(BotMessage(question:goal,answer:summary))
                    guard state.storeTeam(members) else {
                        state.sessions[i].projectTasks=previous
                        if !state.persist() {throw MediaFailure("Check the board before retrying.")}
                        throw MediaFailure("Couldn’t save the team.")
                    }
                    ui.draft=members[0];ui.teamSetup=false;ui.editing=false;ui.details=false
                    ui.brief="";ui.hourly=false;ui.warning="";ui.input="";ui.setup=[]
                } catch {ui.warning=error.localizedDescription}
            }
            return
        }
        guard state.storeTeam(team) else {ui.warning="Couldn’t save the team. Review its access.";return}
        ui.teamSetup=false;ui.editing=false;ui.details=false;ui.input="";ui.setup=[];ui.draft=team[0]
        ui.brief="";ui.hourly=false;ui.warning=""
        state.busy=true
        Task { @MainActor in
            defer {state.busy=false}
            var answer:String
            do {answer=try await state.planBoard("/kanban "+goal,owner:chat.id,team:team[0].teamID)}
            catch {answer="Planning stopped. "+error.localizedDescription}
            if var planner=state.bots.first(where:{$0.id==team[0].id}) {
                planner.messages.append(BotMessage(question:goal,answer:answer))
                _=state.storeBot(planner)
            }
        }
    }
    private var projectSources:some View {
        VStack(alignment:.leading,spacing:8) {
            if ui.draft.localOnly || ui.draft.linked || ui.draft.share==true {
                Toggle("Share successful reports with approved Bots",isOn:Binding(get:{ui.draft.share==true},set:{ui.draft.share=$0 ? true : nil}))
                if ui.draft.share==true && ui.draft.plan.minutes==0 {
                    Text("Linked schedules can run this local routine on demand.").font(.caption).foregroundStyle(.secondary)
                }
                ForEach(state.bots.filter{$0.id != ui.draft.id && $0.canShare}) { other in
                    Toggle(other.plan.name+" · "+(other.timer==nil ? "Run first" : "Latest report"),isOn:Binding(get:{
                        ui.draft.sources?[other.id.uuidString]==other.bindingReceipt
                    },set:{ value in
                        var links=ui.draft.sources ?? [:]
                        links[other.id.uuidString]=value ? other.bindingReceipt : nil
                        ui.draft.sources=links.isEmpty ? nil : links
                    })).help(other.plan.task+" · "+other.root)
                }
                if ui.draft.linked {
                    Button("Clear linked routines"){ui.draft.sources=nil}
                }
            }
            if ui.draft.plan.board==true {
                Text("Also include").font(.headline)
                ForEach(Array(Set(state.sessions.filter{$0.archived != true && !$0.root.isEmpty && $0.root != ui.draft.root}.map(\.root))).sorted(),id:\.self) { path in
                    Toggle(URL(fileURLWithPath:path).lastPathComponent,isOn:Binding(get:{ui.draft.boardFolders?[path] != nil},set:{ value in
                        var roots=ui.draft.boardFolders ?? [:]
                        roots[path]=value ? "pending" : nil
                        ui.draft.boardFolders=roots
                    })).help(path)
                }
            }
            Menu {
                Button("None") {ui.draft.reportID=nil}
                ForEach(state.bots.filter{$0.id != ui.draft.id}) { bot in
                    ForEach(bot.messages.filter{$0.automatic || $0.manual==true}.suffix(4).reversed()) { m in
                        Button(bot.plan.name+" · "+m.date.formatted()) {ui.draft.reportID=m.id}
                    }
                }
            } label:{Text(ui.draft.reportID==nil ? "Use a saved report…" : "Change saved report…")}
            if let id=ui.draft.reportID {
                Text(reportLabel(id)+" · Local only").font(.caption)
            }
        }
    }
    private func reportLabel(_ id:UUID)->String {
        for bot in state.bots {
            if let m=bot.messages.first(where:{$0.id==id}) {return bot.plan.name+" · "+m.date.formatted()}
        }
        return "Report unavailable"
    }
    private var profile:some View {
        let bot=ui.editing ? ui.draft : (current ?? ui.draft)
        let cards=(bot.plan.board==true ? bot.boardRoots : [bot.root]).flatMap{state.boardCards($0)}.filter{bot.teamID==nil || $0.teamOwner==nil || $0.teamOwner==bot.teamID}
        let done=cards.filter{$0.status == .done}.count
        return ScrollView {
            VStack(alignment:.leading,spacing:16) {
                HStack {avatar(bot); Text(bot.plan.name.isEmpty ? "New bot" : bot.plan.name).font(.headline)}
                Text(bot.plan.task.isEmpty ? "Choose a role or describe the work you want to delegate." : bot.plan.task)
                    .font(.callout).foregroundStyle(.secondary).textSelection(.enabled)
                Divider()
                Label("Routine",systemImage:"clock").font(.headline)
                Text(ui.editing ? cadence : bot.scheduleSummary).foregroundStyle(.secondary)
                Button("Routine and access") {ui.details=true}.buttonStyle(.link)
                if !bot.root.isEmpty {
                    Divider()
                    Label(URL(fileURLWithPath:bot.root).lastPathComponent,systemImage:"folder").font(.headline).lineLimit(1).help(bot.root)
                    Text(bot.plan.board==true ? "Kanban · Read only · \(bot.boardRoots.count) project(s)" : "Kanban access off").font(.caption).foregroundStyle(.secondary)
                    if !cards.isEmpty {
                        ProgressView(value:Double(done),total:Double(cards.count)).tint(tint)
                        Text("\(done) of \(cards.count) complete").font(.caption).foregroundStyle(.secondary)
                        ForEach(cards.filter{$0.status != .done}.prefix(6)) { card in
                            VStack(alignment:.leading,spacing:3) {
                                Text(card.title).lineLimit(2).help(card.title)
                                Text(state.boardPhase(card)).font(.caption).foregroundStyle(.secondary)
                            }
                        }
                        Button("Open project board") {
                            if let chat=state.sessions.first(where:{$0.root==bot.root && $0.archived != true}) {
                                state.select(chat);openBoard()
                            }
                        }.disabled(state.busy || !state.canBrowseChats)
                    }
                }
                Divider()
                Label(bot.allowsInternet ? "Internet allowed" : "Local only",systemImage:bot.allowsInternet ? "globe" : "lock")
                ForEach(bot.plan.tools,id:\.self) { key in Text(BotPlan.options[key] ?? key).font(.callout) }
            }.frame(maxWidth:.infinity,alignment:.leading).padding(18)
        }.background(surface)
    }
    private func role(_ title:String,_ icon:String,_ task:String,_ interval:Int,board:Bool=false) -> some View {
        Button {
            load(nil)
            ui.draft.plan.name=title
            ui.draft.plan.task=task
            ui.draft.plan.minutes=interval
            ui.draft.plan.board=board ? true : nil
            ui.details=true
        } label:{
            HStack(spacing:12) {
                Image(systemName:icon).foregroundStyle(tint).frame(width:30,height:30).background(tint.opacity(0.12),in:Circle())
                VStack(alignment:.leading,spacing:3) {
                    Text(title).font(.headline)
                    Text(task).lineLimit(2).font(.callout).foregroundStyle(.secondary)
                }
                Spacer()
                Image(systemName:"chevron.right").foregroundStyle(.tertiary)
            }.padding(12).background(surface,in:RoundedRectangle(cornerRadius:13))
        }.buttonStyle(.plain)
    }

    private var center:some View {
        VStack(spacing:0) {
            header
            Divider()
            if state.backgroundRun { Label("Background routine in progress",systemImage:"clock").font(.caption).padding(6) }
            if let team=current?.teamID,!ui.editing {
                ScrollView(.horizontal,showsIndicators:false) {
                    HStack {
                        ForEach(state.bots.filter{$0.teamID==team}) { member in
                            Button {load(member)} label:{
                                HStack(spacing:4) {
                                    if member.pendingRun != nil {ProgressView().controlSize(.mini)}
                                    Text(member.plan.name).lineLimit(1)
                                }.padding(.horizontal,9).padding(.vertical,5)
                                    .background(tint.opacity(member.id==current?.id ? 0.18 : 0.05),in:Capsule())
                            }.buttonStyle(.plain).disabled(state.busy || !ui.input.isEmpty).help(member.plan.task)
                        }
                    }.font(.callout).padding(.horizontal,14).padding(.top,6)
                }
            }
            if ui.details { details.disabled(state.busy) }
            else { conversation }
        }.frame(maxWidth:.infinity,maxHeight:.infinity)
    }
    var body:some View {
        GeometryReader { size in
            HStack(spacing:0) {
                if size.size.width>=700 {
                    roster.frame(width:min(260,size.size.width*0.28))
                    Divider()
                }
                center
                if size.size.width>=980 {
                    Divider()
                    profile.frame(width:min(310,size.size.width*0.255))
                }
            }
        }.background(canvas).tint(tint).disabled(state.backgroundRun)
        .sheet(item:$ui.assignment) { assignmentSheet($0) }
        .sheet(isPresented:$ui.teamSetup) { teamSheet }
        .onAppear { startIfReady() }
        .onChange(of:ui.requested) { _,_ in startIfReady() }
        .onChange(of:state.busy) { _,_ in startIfReady() }
        .onChange(of:current?.messages.last?.id) { _,_ in if !ui.editing, let current { ui.draft = current } }
        .alert("Approve this routine?",isPresented:$ui.confirming) {
            Button("Cancel",role:.cancel) {}
            Button("Approve") {
                var item = ui.draft
                item.messages = current?.messages ?? []
                if !state.busy && !blocked && (!item.requiresNetwork || online) && item.authorize(ui.catalog,now:Date()) && state.workflow(item) != nil && state.storeBot(item) {
                    item.rememberApproval()
                    ui.draft = item; ui.editing = false; ui.details = false; ui.input = ""; ui.warning = ""
                } else { ui.warning = "Review the folder, schedule and selected skills." }
            }
        } message:{
            Text(routineSummary)
        }
        .alert("Delete this bot and its history?",isPresented:$ui.removing) {
            Button("Cancel",role:.cancel) {}
            Button("Delete",role:.destructive) {
                if !state.busy && state.saveBots(state.bots.filter{$0.id != ui.draft.id}) { UserDefaults.standard.removeObject(forKey:ui.draft.approvalKey); load(state.bots.first) }
            }
        }
    }
}

extension WorkbenchState {
    func permitsBotStep(_ request:EditRequest, policy:String, online:Bool, servers:Data?) -> Bool {
        guard let bot=bots.first(where:{$0.id.uuidString==request.session_id}),
              !bot.paused, bot.plan == request.bot_plan, bot.bindings == request.bot_bindings,
              bot.projectInputs == request.bot_inputs, bot.root == request.root || !bot.usesProject,
              bot.allowsInternet == request.bot_internet, bot.plansActions == request.bot_adaptive,
              bot.grants == request.bot_grants, bot.approvedCalls, !bot.folderChanged, !botsLocked,
              ["Ask first","Auto"].contains(policy),
              !bot.requiresNetwork || (online && UserDefaults.standard.data(forKey:"tackhammer.servers.v1") == servers)
        else { return false }
        return request.scheduled_delivery != true || (bot.pendingRun != nil && bot.pendingRun == request.bot_run_id)
    }
}

struct LoginJob {
    let suffix:String
    let argument:String
    var label:String { (Bundle.main.bundleIdentifier ?? "local.tackhammer") + suffix }
    var domain:String { "gui/" + String(getuid()) }
    var file:URL {
        FileManager.default.homeDirectoryForCurrentUser.appendingPathComponent("Library/LaunchAgents/\(label).plist")
    }
    var enabled:Bool { FileManager.default.fileExists(atPath:file.path) }

    private func launch(_ args:[String]) throws {
        let process = Process()
        process.executableURL = URL(fileURLWithPath:"/bin/launchctl")
        process.arguments = args
        try process.run()
        process.waitUntilExit()
        if process.terminationStatus != 0 {
            throw NSError(domain:label,code:Int(process.terminationStatus),userInfo:[
                NSLocalizedDescriptionKey:"Couldn’t update the background scheduler. Check Login Items in System Settings."])
        }
    }

    func configure(_ enable:Bool) throws {
        if !enable {
            if enabled { try FileManager.default.removeItem(at:file) }
            try launch(["bootout",domain+"/"+label])
            return
        }
        guard let executable = Bundle.main.executableURL else { throw CocoaError(.fileNoSuchFile) }
        let values:[String:Any] = ["Label":label,"ProgramArguments":[executable.path,argument],
            "RunAtLoad":true,"StartInterval":30,"ProcessType":"Background","LimitLoadToSessionType":"Aqua"]
        let bytes = try PropertyListSerialization.data(fromPropertyList:values,format:.xml,options:0)
        try FileManager.default.createDirectory(at:file.deletingLastPathComponent(),withIntermediateDirectories:true)
        if enabled, (try? Data(contentsOf:file)) == bytes,
           (try? launch(["print",domain+"/"+label])) != nil { return }
        if enabled { try? launch(["bootout",domain+"/"+label]) }
        try bytes.write(to:file,options:.atomic)
        do { try launch(["bootstrap",domain,file.path]) }
        catch { try? FileManager.default.removeItem(at:file); throw error }
    }

}

enum BackgroundBots {
    static let job = LoginJob(suffix:".bots",argument:"--background-bots")
    static var enabled:Bool { job.enabled }
    static func configure(_ enable:Bool) throws { try job.configure(enable) }

    @MainActor static func tick() async {
        let state = WorkbenchState()
        guard enabled, FileManager.default.fileExists(atPath:state.botsFile.path),
              let foreground = BotLease(state.botsFile,suffix:"foreground") else { return }
        defer { withExtendedLifetime(foreground) {} }
        let defaults = UserDefaults.standard
        let runtime = Bundle.main.bundleURL.appendingPathComponent("Contents/Resources/Runtime")
        let worker = Worker.shared
        // Bound one wake to the routines due at entry, even for a slow model.
        let now = Date()
        state.loadBots()
        if state.bots.contains(where:{$0.plan.board==true}),
           let data=try? Data(contentsOf:state.history),
           let saved=try? JSONDecoder().decode([EditSession].self,from:data) {state.sessions=saved}
        for _ in state.bots.indices {
            let policy = defaults.string(forKey:"approvals") ?? "Ask first"
            let online = !defaults.bool(forKey:"workOffline") && ["Auto","Ask first"].contains(policy)
            let saved = defaults.data(forKey:"tackhammer.servers.v1")
            guard enabled, var req = state.claimBot(now:now,mode:defaults.string(forKey:"preferredEngine") ?? "Automatic",
                    policy:policy,online:online) else { break }
            if online, req.bot_internet == true, req.bot_plan?.tools.contains("web") == true {
                req.bot_web_query = req.bot_inputs?["web"]
            }
            let request = req
            do {
                let result = try await worker.run(request,id:UUID(),runtime:runtime,telemetry:state.telemetry,
                    browser:nil,connections:ServerBookmark.decode(saved),mcpAllowed:{
                        enabled && state.permitsBotStep(request,policy:defaults.string(forKey:"approvals") ?? "Ask first",
                            online:online && !defaults.bool(forKey:"workOffline"),servers:saved)
                    },interaction:{_ in nil},progress:{_ in})
                state.finishBot(request,result,automatic:true)
            } catch {
                // Leave the checkpoint intact. Only repeatable reads may retry.
                return
            }
        }
    }
}

import UserNotifications

// A notification is a navigation hint. Never include a tool response, a
// project path, credentials or an executable action in its payload.
struct BotNotice: Sendable {
    let bot:UUID
    let run:UUID
    let attention:Bool

    var identifier:String { "bot." + bot.uuidString + "." + run.uuidString }

    func request(name:String) -> UNNotificationRequest {
        let content = UNMutableNotificationContent()
        content.title = name
        content.body = attention ? "Needs your attention. Open Bots to review." : "Run finished. Open Bots to see the result."
        content.threadIdentifier = bot.uuidString
        content.userInfo = ["bot":bot.uuidString,"run":run.uuidString]
        return UNNotificationRequest(identifier:identifier,content:content,trigger:nil)
    }

    static func target(_ request:UNNotificationRequest) -> UUID? {
        let info = request.content.userInfo
        guard let raw = info["bot"] as? String, let bot = UUID(uuidString:raw),
              let token = info["run"] as? String, let run = UUID(uuidString:token),
              request.identifier == BotNotice(bot:bot,run:run,attention:false).identifier else { return nil }
        return bot
    }

    static let preference = "bots.notifications"
    static let deliveries = DispatchGroup()

    func post(name:String) {
        let choice = UserDefaults.standard.string(forKey:Self.preference)
        guard choice == "all" || (attention && choice == "attention"),
              Bundle.main.bundleURL.pathExtension == "app" else { return }
        Self.deliveries.enter()
        UNUserNotificationCenter.current().add(request(name:name)) { error in
            if let error { NSLog("Bot notification failed: %@",error.localizedDescription) }
            Self.deliveries.leave()
        }
    }

    static func drain() async {
        await withCheckedContinuation { continuation in
            deliveries.notify(queue:.main) { continuation.resume() }
        }
    }

    @MainActor static func enable(_ choice:String) async -> Bool {
        do {
            guard try await UNUserNotificationCenter.current().requestAuthorization(options:[.alert]) else { return false }
            UserDefaults.standard.set(choice,forKey:preference)
            return true
        } catch { return false }
    }
}

final class BotNotificationDelegate: NSObject, UNUserNotificationCenterDelegate, @unchecked Sendable {
    static let shared = BotNotificationDelegate()
    @MainActor var pending:UUID?
    @MainActor var showWindow:(() -> Void)?

    func userNotificationCenter(_ center:UNUserNotificationCenter, willPresent notification:UNNotification,
                                withCompletionHandler complete:@escaping (UNNotificationPresentationOptions)->Void) {
        complete([.list,.banner])
    }

    func userNotificationCenter(_ center:UNUserNotificationCenter, didReceive response:UNNotificationResponse,
                                withCompletionHandler complete:@escaping ()->Void) {
        if response.actionIdentifier == UNNotificationDefaultActionIdentifier,
           let id = BotNotice.target(response.notification.request) {
            Task { @MainActor in
                self.pending = id
                self.showWindow?()
                NSApp.activate(ignoringOtherApps:true)
            }
        }
        complete()
    }
}

private final class NotificationAccess: ObservableObject {
    @Published var denied = false
    @Published var asking = false
}

private struct BotNotificationSettings: View {
    @AppStorage(BotNotice.preference) private var choice = "off"
    @StateObject private var access = NotificationAccess()
    var body:some View {
        Picker("Bot notifications",selection:Binding(get:{choice},set:{ value in
            if value == "off" { choice = value; access.denied = false; return }
            access.asking = true
            Task { access.denied = !(await BotNotice.enable(value)); access.asking = false }
        })) {
            Text("Off").tag("off")
            Text("Needs attention only").tag("attention")
            Text("Finished or needs attention").tag("all")
        }.disabled(access.asking)
        .task {
            let settings = await UNUserNotificationCenter.current().notificationSettings()
            access.denied = choice != "off" && settings.authorizationStatus == .denied
        }
        if access.denied {
            Text("Allow Tackhammer in System Settings → Notifications, then select a notification option again.")
                .font(.caption).foregroundStyle(.secondary)
        }
    }
}
