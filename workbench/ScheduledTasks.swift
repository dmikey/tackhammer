import SwiftUI

/// Stored inside its owning chat. Absence on old sessions means no timers.
struct ScheduledTask: Codable, Identifiable {
    var id = UUID()
    var message: String
    var minutes: Int
    var next: Date
    var paused = false

    var code: String { String(id.uuidString.prefix(8)).lowercased() }
    var interval: TimeInterval { Double(minutes) * 60 }
    var valid: Bool {
        (1...525600).contains(minutes) && !message.trimmingCharacters(in:.whitespacesAndNewlines).isEmpty
    }
    var cadence: String {
        for (scale, unit) in [(1440,"day"),(60,"hour"),(1,"minute")] where minutes.isMultiple(of:scale) {
            let count = minutes / scale
            return count == 1 ? "Every " + unit : "Every \(count) \(unit)s"
        }
        return ""
    }
    var summary: String {
        let when = paused ? "Paused" : next.formatted(.dateTime.month().day().hour().minute())
        return when + "  ·  " + cadence
    }

    mutating func resume(at now: Date) {
        paused = false
        if next <= now { next = now.addingTimeInterval(interval) }
    }

    /// Retain the original cadence across sleep or a busy chat, without replaying a backlog.
    mutating func advance(at now: Date) {
        guard valid, !paused, next <= now else { return }
        next.addTimeInterval((floor(now.timeIntervalSince(next) / interval) + 1) * interval)
    }
}

struct ScheduledDelivery {
    let chat: UUID
    let turn: EditTurn
    let request: EditRequest
}

extension WorkbenchState {
    @discardableResult
    func setTimers(_ tasks: [ScheduledTask], chat: UUID) -> Bool {
        guard let index = sessions.firstIndex(where: { $0.id == chat }), tasks.allSatisfy(\.valid) else { return false }
        let previous = sessions[index].schedules
        sessions[index].schedules = tasks.isEmpty ? nil : tasks
        guard persist() else {
            sessions[index].schedules = previous
            return false
        }
        return true
    }

    /// Only a direct user message can invoke this tool. Never feed a timer's
    /// own message, generated text or tool output back into this parser.
    func timerTool(_ text: String, now: Date = Date()) -> String? {
        guard let owner = active, owner.archived != true,
              let command = TimerCommand.parse(text) else { return nil }
        var tasks = owner.schedules ?? []
        func save(_ report: String) -> String {
            setTimers(tasks, chat: owner.id) ? report : "Couldn’t save this schedule."
        }
        func describe(_ item: ScheduledTask) -> String {
            "`\(item.code)` · \(item.summary) — \(item.message)"
        }
        switch command {
        case .help:
            return "Try `/schedule every 15 minutes check the build` or `/schedule list`. Use `/schedule edit ID every 2 hours` to change the interval, optionally followed by a new message. You can also pause, resume or remove a task by ID."
        case .list:
            return tasks.isEmpty ? "No scheduled tasks in this chat." : tasks.map(describe).joined(separator:"\n\n")
        case let .add(minutes, message):
            let task = ScheduledTask(message:message, minutes:minutes, next:now.addingTimeInterval(Double(minutes)*60))
            if let existing = tasks.first(where:{ $0.minutes == minutes && $0.message == message }) {
                return "Already scheduled here. " + describe(existing)
            }
            tasks.append(task)
            return save("Scheduled in this chat. " + describe(task))
        case let .update(code, change):
            let matches = tasks.indices.filter { code == nil || tasks[$0].code == code }
            guard matches.count == 1, let i = matches.first else {
                return tasks.isEmpty ? "No scheduled tasks in this chat." : "Choose a task by ID in this chat.\n\n" + tasks.map(describe).joined(separator:"\n\n")
            }
            switch change {
            case .pause: tasks[i].paused = true
            case .resume: tasks[i].resume(at:now)
            case .remove:
                let removed = tasks.remove(at:i)
                return save("Removed scheduled task `" + removed.code + "` from this chat.")
            case let .edit(minutes, message):
                tasks[i].minutes = minutes
                tasks[i].next = now.addingTimeInterval(Double(minutes)*60)
                if !message.isEmpty { tasks[i].message = message }
            }
            return save("Updated in this chat. " + describe(tasks[i]))
        }
    }

    /// Claim the oldest due task and save its next deadline and message together
    /// before starting inference. Never switch the displayed session or touch drafts.
    func claimScheduled(at now: Date, mode: String, roles: [String]) -> ScheduledDelivery? {
        guard !busy, !confirmBash, !confirmWeb, !confirmApply, !confirmGuest, question == nil,
              !confirmDelete, !confirmRemoval, webTurn == nil, waiting == nil, !generating, !settingsOpen, gallery == nil, !fileSheet, renameTarget == nil else { return nil }
        var first: (chat: Int, timer: Int, date: Date)?
        for (i, chat) in sessions.enumerated() {
            guard let timers = chat.schedules, chat.archived != true,
                  !pausedQueues.contains(chat.id), !queued.contains(where:{ $0.session == chat.id }) else { continue }
            for (j, timer) in timers.enumerated() where timer.valid && !timer.paused && timer.next <= now {
                if timer.next < (first?.date ?? .distantFuture) { first = (i,j,timer.next) }
            }
        }
        guard let slot = first else { return nil }
        let original = sessions[slot.chat]
        guard let timer = original.schedules?[slot.timer] else { return nil }
        let request = EditRequest(root:original.workspacePath, relative:"", instruction:timer.message,
                                  mode:mode, needle:"", replacement:"", operation:"chat",
                                  history:original.chatHistory.filter { $0.timer_setup != true }, session_id:original.id.uuidString, scheduled_delivery:true, excluded_roles:roles)
        let turn = EditTurn(prompt:timer.message, path:"", scheduledAt:now)
        sessions[slot.chat].schedules?[slot.timer].advance(at:now)
        sessions[slot.chat].turns.append(turn)
        guard persist() else {
            sessions[slot.chat] = original
            return nil
        }
        return ScheduledDelivery(chat:original.id, turn:turn, request:request)
    }
}

extension EditSession {
    var chatHistory: [ChatPair] {
        turns.suffix(32).compactMap { turn -> ChatPair? in
            guard let answer = turn.result?.answer, !turn.prompt.hasPrefix("![Preview](") else { return nil }
            let brief = turn.result?.image_seed == nil ? nil : (turn.result?.image_prompt ?? turn.prompt)
            // Preserve an addressable entry for every section, including the middle of a long plan.
            let excerpt:String
            if answer.count > 2400 && turn.result?.route?.hasSuffix(" · outline") == true {
                let lines = answer.components(separatedBy:"\n").filter { !$0.isEmpty }
                let budget = max(1, 2400 / max(1,lines.count) - 2)
                excerpt = lines.map { $0.count <= budget ? $0 : String($0.prefix(budget)) + "…" }
                    .joined(separator:"\n")
            } else {
                excerpt = answer.count <= 2400 ? answer : String(answer.prefix(1600)) + "\n…\n" + String(answer.suffix(790))
            }
            return ChatPair(timer_setup:turn.result?.route == "Scheduled tasks" ? true : nil,image_prompt:brief.map { String($0.prefix(1200)) },user:String(turn.prompt.prefix(1200)), assistant:excerpt, outcome:turn.outcome,source_paths:turn.result?.sources?.prefix(4).map { $0.path },observation:turn.result?.observation,retry_paths:turn.result?.retry_paths,response_state:turn.result?.response_state,public_query:turn.result?.public_query)
        }
    }

    static func sandbox(for id: UUID) -> String {
        FileManager.default.urls(for:.applicationSupportDirectory, in:.userDomainMask)[0]
            .appendingPathComponent("Tackhammer/Sandboxes/" + id.uuidString).path
    }

    var workspacePath: String {
        if !root.isEmpty { return root }
        let path = Self.sandbox(for:id)
        return terminalWorkspace == true || outputs?.contains(where:{ $0.hasPrefix(path + "/") }) == true ? path : ""
    }

    mutating func pauseTimers() {
        if let tasks = schedules {
            schedules = tasks.map { var task = $0; task.paused = true; return task }
        }
    }
}

enum TimerCommand {
    enum Change { case pause, resume, remove, edit(Int,String) }
    case list, help, add(Int,String), update(String?,Change)

    static func parse(_ input: String) -> Self? {
        let text = input.trimmingCharacters(in:.whitespacesAndNewlines)
        let explicit = text.range(of:#"^/(?:schedule|timer)(?:\s+|$)"#, options:[.regularExpression,.caseInsensitive])
        let prefix = #"(?i)^(?:(?:can|could|would) you )?(?:please )?"#
        var command = explicit.map { String(text[$0.upperBound...]) } ??
            text.replacingOccurrences(of:prefix, with:"", options:.regularExpression)
        func match(_ pattern: String) -> [String]? {
            guard let regex = try? NSRegularExpression(pattern:"(?is)^" + pattern + "$"),
                  let found = regex.firstMatch(in:command, range:NSRange(command.startIndex..., in:command)) else { return nil }
            return (0..<found.numberOfRanges).map { i in
                Range(found.range(at:i), in:command).map { String(command[$0]) } ?? ""
            }
        }
        if explicit != nil && match(#"(?:list|show)?"#) != nil ||
            match(#"(?:list|show)(?: me)? (?:my |the )?(?:scheduled tasks|timers)(?: in this chat)?[.?]?"#) != nil { return .list }

        let target = explicit == nil ? #"\s+(?:(?:my|the|this|that) )?(?:scheduled task|timer|schedule)"# : ""
        let identifier = #"(?:\s+([a-f0-9]{8}))?"#
        if let m = match(#"(pause|resume|delete|remove|cancel|stop)"# + target + identifier + #"[.?]?"#) {
            let action = m[1].lowercased()
            return .update(m[2].isEmpty ? nil : m[2].lowercased(),
                           action == "pause" ? .pause : action == "resume" ? .resume : .remove)
        }
        // Parse the request envelope separately from the interval and the user's message.
        let scope = #"(?:here|in this (?:chat|thread|conversation|session))"#
        let noun = #"(?:(?:a|an|the|my)\s+)?(?:(?:recurring|repeating|scheduled)\s+)?(?:task|reminder|timer|follow[- ]up)"#
        let create = #"(?:schedule(?:\s+"# + noun + #")?|(?:set(?:\s+up)?|create|add|start)\s+"# + noun + #"|remind me|follow up)"#
        let envelope = create + #"(?:\s+"# + scope + #")?(?:\s+(?:to|for|that))?[\s,:]+(.+)"#
        var scheduling = false
        var editing = false
        var code: String?
        if let m = match(#"(?:edit|update|change|reschedule)"# + target + identifier + #"\s+(?:to )?(every .+)"#) {
            editing = true
            code = m[1].isEmpty ? nil : m[1].lowercased()
            command = m[2]
        } else if explicit == nil, let m = match(envelope) {
            scheduling = true
            command = m[1].replacingOccurrences(of:#"(?i)^run\s+(?=every\s)"#,with:"",options:.regularExpression)
            if let scoped = match(#"(.+?)\s+"# + scope + #"\s+(every\s+(?:\d{1,6}\s*)?(?:minutes?|mins?|m|hours?|hrs?|h|days?|d|weeks?|w)[.!]?)"#) {
                command = scoped[1] + " " + scoped[2]
            }
        } else if explicit == nil {
            let action = #"(?:run|check|monitor|review|test|report|inspect|summarize|send|remind|follow up|verify|track|watch|show|update|notify|tell|scan|build|refresh)\b"#
            guard !command.hasSuffix("?"), !command.contains("\n"),
                  command.range(of:#"(?i)\b(?:why|whether|how|should|instead|not|never|don.t|if)\b"#, options:.regularExpression) == nil,
                  match(action + #".+ every .+"#) != nil ||
                match(#"every [^,.:!?]+?[, :] *"# + action + ".*") != nil else { return nil }
        }
        let period = #"every\s+(?:(\d{1,6})\s*)?(minutes?|mins?|m|hours?|hrs?|h|days?|d|weeks?|w)\b"#
        var fields: [String]?
        if let m = match(period + #"(?:\s*[:,\-]\s*|\s+(?:to )?)?(.*)"#) {
            fields = m
        } else if let m = match(#"(.+?)\s+"# + period + #"[.!]?"#) {
            fields = [m[0],m[2],m[3],m[1]]
        }
        // Keep both parts of an instruction when the interval separates two actions.
        else if explicit == nil, !editing,
                let m = match(#"(.+?)\s+"# + period + #"(?:,?\s+)(and|then|to)\s+(.+)"#),
                m[1].range(of:#"(?i)\bevery\b"#,options:.regularExpression) == nil,
                m[5].range(of:#"(?i)\bevery\b"#,options:.regularExpression) == nil {
            fields = [m[0],m[2],m[3],m[1] + " " + m[4] + " " + m[5]]
        }
        guard let m = fields else { return explicit != nil || editing || scheduling && command.range(of:#"(?i)\bevery\b"#,options:.regularExpression) != nil ? .help : nil }
        let number = Int(m[1]) ?? 1
        let factor = ["m":1, "h":60, "d":1440, "w":10080][String(m[2].lowercased().prefix(1))] ?? 1
        let message = m[3].trimmingCharacters(in:.whitespacesAndNewlines)
        let payload = scheduling ? message.replacingOccurrences(of:#"(?i)^(?:and\s+)?says?\s+"#,with:"say ",options:.regularExpression) : message
        if scheduling && message.range(of:"^" + noun + "(?:\\s+" + scope + ")?$",options:[.regularExpression,.caseInsensitive]) != nil { return .help }
        guard (1...525600).contains(number*factor), editing || !message.isEmpty else { return .help }
        return editing ? .update(code,.edit(number*factor,message)) : .add(number*factor,payload)
    }
}

private struct ScheduleRow: Identifiable {
    let chat: UUID
    let title: String
    var task: ScheduledTask
    var id: UUID { task.id }
}

private final class ScheduleSelection: ObservableObject {
    @Published var search = ""
    @Published var filter = "All"
    @Published var editing: ScheduleRow?
    @Published var removing: ScheduleRow?
    @Published var saveFailed = false
    @Published var backgroundEnabled = BackgroundSchedules.job.enabled
    @Published var backgroundError: String?

}

struct ScheduledTasksView: View {
    @ObservedObject var state: WorkbenchState
    @Environment(\.colorScheme) private var scheme
    @StateObject private var selection = ScheduleSelection()

    let openBot: (LocalBot) -> Void

    private var routines: [LocalBot] {
        state.bots.filter { bot in
            guard bot.timer != nil else { return false }
            if selection.filter != "All" && (bot.paused || bot.timer?.paused == true) != (selection.filter == "Paused") { return false }
            return selection.search.isEmpty || [bot.plan.name,bot.plan.task].contains { $0.localizedStandardContains(selection.search) }
        }
    }

    private var rows: [ScheduleRow] {
        var rows: [ScheduleRow] = []
        for chat in state.visibleSessions {
            for task in chat.schedules ?? [] {
                if selection.filter != "All" && task.paused != (selection.filter == "Paused") { continue }
                let values = [chat.title, task.message, task.code]
                if !selection.search.isEmpty && !values.contains(where: { $0.localizedStandardContains(selection.search) }) { continue }
                rows.append(ScheduleRow(chat:chat.id, title:chat.title, task:task))
            }
        }
        return rows.sorted { a,b in
            a.task.paused == b.task.paused ? a.task.next < b.task.next : !a.task.paused
        }
    }

    private var controls: some View {
        HStack(spacing:14) {
                Menu {
                    Picker("Show", selection:$selection.filter) {
                        ForEach(["All","Active","Paused"],id:\.self) { Text($0) }
                    }
                } label: {
                    Image(systemName:selection.filter == "All" ? "line.3.horizontal.decrease" : "line.3.horizontal.decrease.circle.fill")
                }.menuStyle(.borderlessButton).menuIndicator(.hidden).fixedSize().help("Filter tasks · " + selection.filter)
                    .accessibilityLabel("Filter tasks")
                HStack {
                    Image(systemName:"magnifyingglass").foregroundStyle(.secondary)
                    TextField("Search",text:$selection.search).textFieldStyle(.plain)
                    if !selection.search.isEmpty {
                        Button { selection.search = "" } label: { Image(systemName:"xmark.circle.fill") }
                            .buttonStyle(.plain).accessibilityLabel("Clear search")
                    }
                }.padding(.horizontal,12).frame(height:34).overlay(Capsule().stroke(.secondary.opacity(0.25)))
                    .frame(maxWidth:264)
                Button {
                    guard let active = state.active else { return }
                    selection.editing = ScheduleRow(chat:active.id,title:active.title,
                        task:ScheduledTask(message:"",minutes:60,next:Date().addingTimeInterval(3600)))
                } label: {
                    Label("Add",systemImage:"plus").padding(.horizontal,6).padding(.vertical,3)
                        .frame(height:34).padding(.horizontal,10)
                        .foregroundStyle(scheme == .dark ? Color.black : Color.white)
                        .background(Capsule().fill(Color.primary))
                }.buttonStyle(.plain).disabled(state.active == nil)
        }
    }

    private func columns(_ title:String, _ next:String, _ cadence:String, width:CGFloat) -> some View {
        HStack(spacing:12) {
            Text(verbatim:title).lineLimit(2).frame(maxWidth:.infinity,alignment:.leading)
            Text(next).foregroundStyle(.secondary).frame(width:width * 0.235,alignment:.leading)
            Text(cadence).foregroundStyle(.secondary).frame(width:width * 0.21,alignment:.leading)
        }
    }

    @ViewBuilder private func details(_ title:String, _ task:ScheduledTask, paused:Bool, width:CGFloat) -> some View {
        let next = paused ? "Paused" : task.next.formatted(.dateTime.month().day().hour().minute())
        if width >= 610 {
            columns(title,next,task.cadence,width:width)
        } else {
            VStack(alignment:.leading,spacing:5) {
                Text(verbatim:title).lineLimit(2)
                Text(next + " · " + task.cadence).foregroundStyle(.secondary)
            }.frame(maxWidth:.infinity,alignment:.leading)
        }
    }

    var body: some View {
        GeometryReader { proxy in
            let inset = min(52,proxy.size.width * 0.045)
            let width = proxy.size.width - 2 * inset
            VStack(alignment:.leading,spacing:18) {
                HStack {
                    Text("Scheduled").font(.system(size:26,weight:.medium)).accessibilityAddTraits(.isHeader)
                    Spacer()
                    if width >= 610 { controls }
                }
                if width < 610 { controls }
                if width >= 610 {
                    columns("Task","Next run","Scheduled",width:width)
                        .padding(.trailing,36).padding(.horizontal,12).padding(.vertical,6)
                        .foregroundStyle(.secondary).accessibilityAddTraits(.isHeader)
                }
                let visible = rows
                let scheduledBots = routines
                if visible.isEmpty && scheduledBots.isEmpty {
                    VStack(spacing:10) {
                        Image(systemName:"calendar.badge.clock").font(.largeTitle).foregroundStyle(.secondary)
                        Text(selection.filter == "All" && selection.search.isEmpty ? "No scheduled tasks" : "No matching tasks").font(.headline)
                        Text("Add a task here or type “/schedule every 15 minutes check Git status” in a chat.")
                            .foregroundStyle(.secondary).multilineTextAlignment(.center).frame(maxWidth:300)
                    }.frame(maxWidth:.infinity,maxHeight:.infinity)
                } else {
                    ScrollView {
                        LazyVStack(spacing:0) {
                            ForEach(scheduledBots) { bot in
                                if let timer = bot.timer {
                                    Button { openBot(bot) } label: {
                                        HStack(spacing:8) {
                                            details(bot.plan.name,timer,paused:bot.paused || timer.paused,width:width)
                                            Image(systemName:"person.2").foregroundStyle(.secondary).frame(width:28)
                                        }.padding(.horizontal,12).frame(minHeight:64).contentShape(Rectangle())
                                    }.buttonStyle(.plain).disabled(state.busy).help("Open Bot · " + bot.plan.name)
                                        .accessibilityHint("Open Bot")
                                    Divider().opacity(0.5)
                                }
                            }
                            ForEach(visible) { row in
                                taskRow(row,width:width)
                                Divider().opacity(0.5)
                            }
                        }
                    }
                }
                VStack(alignment:.leading,spacing:5) {
                    Toggle("Run chat tasks after quitting",isOn:Binding(get:{ selection.backgroundEnabled },set:{ value in
                        do { try BackgroundSchedules.job.configure(value); selection.backgroundError = nil }
                        catch { selection.backgroundError = error.localizedDescription }
                        selection.backgroundEnabled = BackgroundSchedules.job.enabled
                    })).toggleStyle(.switch).controlSize(.small)
                    Text(selection.backgroundError ?? (selection.backgroundEnabled
                        ? "Runs locally after sign-in. Missed intervals run once. Manage Bots separately."
                        : "Chat tasks run while Tackhammer is open. Manage background Bots separately."))
                        .font(.caption).foregroundStyle(.secondary)
                }
            }.font(.system(size:14)).padding(.horizontal,inset).padding(.top,inset).padding(.bottom,16)
        }
        .onExitCommand { state.panel = nil }
        .sheet(item:$selection.editing) { row in
            ScheduleEditor(state:state, initial:row)
        }
        .sheet(item:$selection.removing) { row in
            ActionConfirmation(title:"Remove scheduled task?",
                message:"“\(String(row.task.message.prefix(100)))” will stop sending follow-ups. Chat history stays intact.",
                action:"Remove Task") { change(row, remove:true) }
        }
        .alert("Couldn’t save task",isPresented:$selection.saveFailed) {} message: { Text(state.error ?? "Try again.") }
    }

    private func taskRow(_ row: ScheduleRow, width:CGFloat) -> some View {
        HStack(spacing:8) {
            Button { selection.editing = row } label: {
                details(row.task.message,row.task,paused:row.task.paused,width:width)
                    .frame(minHeight:64).contentShape(Rectangle())
            }.buttonStyle(.plain).help(row.title + " · " + row.task.message)
                .accessibilityHint("Edit chat timer for " + row.title)
            Menu {
                Button("Edit…") { selection.editing = row }
                Button(row.task.paused ? "Resume" : "Pause") { change(row, remove:false) }
                Button("Open chat") {
                    if let chat = state.sessions.first(where:{ $0.id == row.chat }) {
                        state.select(chat)
                    }
                }.disabled(state.busy)
                Divider()
                Button("Remove…",role:.destructive) { selection.removing = row }
            } label: {
                Image(systemName:"ellipsis").frame(width:25,height:25).contentShape(Rectangle())
            }.menuStyle(.borderlessButton).menuIndicator(.hidden).frame(width:28).accessibilityLabel("Task actions")
        }.padding(.horizontal,12)
    }

    private func change(_ row: ScheduleRow, remove: Bool) {
        guard var tasks = state.sessions.first(where:{ $0.id == row.chat })?.schedules,
              let i = tasks.firstIndex(where:{ $0.id == row.id }) else { return }
        if remove { tasks.remove(at:i) }
        else if tasks[i].paused { tasks[i].resume(at:Date()) }
        else { tasks[i].paused = true }
        selection.saveFailed = !state.setTimers(tasks,chat:row.chat)
    }
}

private final class ScheduleDraft: ObservableObject {
    @Published var chat: UUID
    @Published var message: String
    @Published var amount: String
    @Published var scale: Int
    @Published var next: Date
    @Published var customStart = false
    @Published var error = ""

    init(_ initial: ScheduleRow) {
        chat = initial.chat
        message = initial.task.message
        let minutes = initial.task.minutes
        let unit = minutes.isMultiple(of:1440) ? 1440 : minutes.isMultiple(of:60) ? 60 : 1
        amount = String(minutes/unit)
        scale = unit
        next = initial.task.next
    }
}

private struct ScheduleEditor: View {
    @ObservedObject var state: WorkbenchState
    let initial: ScheduleRow
    @Environment(\.dismiss) private var dismiss
    @StateObject private var draft: ScheduleDraft

    init(state: WorkbenchState, initial: ScheduleRow) {
        self.state = state
        self.initial = initial
        _draft = StateObject(wrappedValue:ScheduleDraft(initial))
    }

    private var adding: Bool { initial.task.message.isEmpty }
    private var minutes: Int? {
        guard let n = Int(draft.amount), (1...525600/draft.scale).contains(n) else { return nil }
        return n * draft.scale
    }

    var body: some View {
        VStack(alignment:.leading,spacing:16) {
            Text(adding ? "Add scheduled task" : "Edit scheduled task").font(.title2.bold())
            Picker("Chat", selection:$draft.chat) {
                ForEach(state.visibleSessions) { owner in Text(owner.title).tag(owner.id) }
            }.disabled(!adding)
            TextField("Follow-up message",text:$draft.message,axis:.vertical)
                .lineLimit(3...7).textFieldStyle(.roundedBorder)
            HStack {
                Text("Every")
                TextField("Interval",text:$draft.amount).frame(width:70)
                Picker("Unit",selection:$draft.scale) {
                    Text("Minutes").tag(1)
                    Text("Hours").tag(60)
                    Text("Days").tag(1440)
                }.labelsHidden().frame(width:115)
            }
            Toggle("Choose next run",isOn:$draft.customStart)
            if draft.customStart {
                DatePicker("Next run",selection:$draft.next,displayedComponents:[.date,.hourAndMinute])
            }
            Text("Sends a message to this chat. Background runs are local only. Changing the interval restarts the timer.").foregroundStyle(.secondary)
                .fixedSize(horizontal:false,vertical:true)
            if !draft.error.isEmpty { Text(draft.error).foregroundStyle(.orange) }
            HStack {
                Spacer()
                Button("Cancel") { dismiss() }.keyboardShortcut(.cancelAction)
                Button(adding ? "Add" : "Save") { save() }
                    .keyboardShortcut(.defaultAction)
                    .disabled(minutes == nil || draft.message.trimmingCharacters(in:.whitespacesAndNewlines).isEmpty)
            }
        }.padding(22).frame(width:440)
    }

    private func save() {
        guard let minutes, let owner = state.sessions.first(where:{ $0.id == draft.chat }) else { return }
        var tasks = owner.schedules ?? []
        // A timer can fire while the editor is open. Merge onto its live deadline
        // and pause state so a message-only edit never replays a claimed run.
        let index = tasks.firstIndex { $0.id == initial.task.id }
        var edited = initial.task
        if !adding {
            guard let index else { draft.error = "This task no longer exists."; return }
            edited = tasks[index]
            guard edited.message == initial.task.message, edited.minutes == initial.task.minutes else {
                draft.error = "This task changed. Reopen it to edit the latest version."
                return
            }
        }
        edited.message = draft.message.trimmingCharacters(in:.whitespacesAndNewlines)
        edited.minutes = minutes
        if draft.customStart {
            guard draft.next > Date() else { draft.error = "Choose a future time."; return }
            edited.next = draft.next
        } else if adding || initial.task.minutes != minutes {
            edited.next = Date().addingTimeInterval(edited.interval)
        }
        if adding { tasks.append(edited) }
        else if let index { tasks[index] = edited }
        if state.setTimers(tasks, chat:draft.chat) { dismiss() }
        else { draft.error = state.error ?? "Couldn’t save this task." }
    }
}

/// The GUI owns this same lease from before restore until its scheduler unmounts.
/// A claim writes both the advanced deadline and the turn in one atomic replace.
enum BackgroundSchedules {
    static let job = LoginJob(suffix:".schedules",argument:"--background-schedules")

    @MainActor static func tick() async {
        let state = WorkbenchState()
        guard job.enabled, let owner = BotLease(state.history,suffix:"schedule") else { return }
        defer { withExtendedLifetime(owner) {} }
        guard let data = try? Data(contentsOf:state.history),
              let saved = try? JSONDecoder().decode([EditSession].self,from:data) else { return }
        state.backgroundHistory = true
        state.sessions = saved
        for i in state.sessions.indices {
            let chat = saved[i]
            if chat.pendingPlan?.isEmpty == false { state.pausedQueues.insert(chat.id) }
            if let last = chat.turns.last, last.result == nil {
                if last.scheduledAt != nil {
                    state.sessions[i].turns[chat.turns.count-1].result = EditResult(response_state:"blocked",
                        answer:"The scheduled task was interrupted. Check the result before retrying.",route:"Scheduled tasks")
                } else if last.inFlight == true { state.pausedQueues.insert(chat.id) }
            }
        }
        let defaults = UserDefaults.standard
        let runtime = Bundle.main.bundleURL.appendingPathComponent("Contents/Resources/Runtime")
        let now = Date()
        // Freeze the cutoff so a slow response cannot repeatedly claim a short timer.
        while job.enabled, let delivery = state.claimScheduled(at:now,
            mode:defaults.string(forKey:"preferredEngine") ?? "Automatic",
            roles:(defaults.string(forKey:"excludedRoles") ?? "").split(separator:",").map(String.init)) {
            var request = delivery.request
            request.permissions = "Preview only"
            request.network_allowed = false
            request.root = ""
            let worker = Worker.shared
            let id = UUID()
            let timeout = Task {
                do { try await Task.sleep(for:.seconds(120)) } catch { return }
                await worker.stop(id)
            }
            defer { timeout.cancel() }
            var result:EditResult
            do {
                result = try await worker.run(request,id:id,runtime:runtime,telemetry:state.telemetry,
                    browser:nil,interaction:{ _ in nil },progress:{ _ in })
                if result.web_query != nil || result.pending_tool != nil || result.need_project == true {
                    result = EditResult(response_state:"blocked",answer:"This task needs your input. Open the chat to continue.",route:"Scheduled tasks")
                }
            } catch {
                result = EditResult(response_state:"blocked",answer:"The background run was interrupted. Check before retrying.",route:"Scheduled tasks")
            }
            state.complete(delivery.turn.id,with:result,owner:delivery.chat)
            if state.error != nil { return }
        }
    }
}
