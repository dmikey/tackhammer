import SwiftUI
import Foundation

struct CodingTaskRow: Decodable, Identifiable, Sendable {
    let id, goal, file, state, plan, command, log, patch, digest: String
    let attempt: Int
}

struct CodingReply: Decodable, Sendable {
    struct Job:Decodable,Sendable {let project:Int; let scope,check,goal:String; let after:Int?}
    var retryable:Bool?
    var jobs:[Job]?
    var rows: [CodingTaskRow]?
    var id, error, root, phase: String?
}

// No shell interpretation. The command to check lives in the JSON request,
// and only the offline guest receives it as an executable command.
enum CodingBridge {
    static func call(_ payload: [String:String]) async throws -> CodingReply {
        try await Task.detached(priority:.userInitiated) {
            let root=Bundle.main.bundleURL.appendingPathComponent("Contents/Resources/Runtime")
            let process=Process(), input=Pipe(), output=Pipe()
            process.executableURL=root.appendingPathComponent(".venv/bin/python")
            process.currentDirectoryURL=root
            process.arguments=["-B","workbench/studio_agent.py"]
            var env=ProcessInfo.processInfo.environment
            for key in Array(env.keys) where key.hasPrefix("GIT_") || key.hasPrefix("PYTHON") { env.removeValue(forKey:key) }
            env["PYTHONNOUSERSITE"]="1"
            env["TACKHAMMER_GUEST"]=Bundle.main.bundleURL.appendingPathComponent("Contents/MacOS/ImpulseGuest").path
            process.environment=env
            process.standardOutput=output
            process.standardInput=input
            process.standardError=FileHandle.nullDevice
            let data=try JSONEncoder().encode(payload)
            try process.run()
            try input.fileHandleForWriting.write(contentsOf:data)
            try input.fileHandleForWriting.close()
            let bytes=output.fileHandleForReading.readDataToEndOfFile()
            process.waitUntilExit()
            guard process.terminationStatus==0 else { throw CocoaError(.executableRuntimeMismatch) }
            let result=try JSONDecoder().decode(CodingReply.self,from:bytes)
            if let error=result.error {
                throw NSError(domain:"CodingTasks",code:1,userInfo:[NSLocalizedDescriptionKey:error])
            }
            return result
        }.value
    }
}

struct CodingTasks: View {
    let repository: String
    var initialID:String? = nil
    var smoke=false
    var inlineStudio:WorkbenchState?=nil
    var card:ProjectTask?=nil
    @StateObject private var files=ProjectBrowser.BrowserState()
    @Environment(\.dismiss) private var dismiss
    @AppStorage("approvals") private var policy="Ask first"
    private final class Panel:ObservableObject {
        @Published var taskRoot=""
        @Published var details=false
        @Published var goal=""
        @Published var file=""
        @Published var command=""
        @Published var selection=""
        @Published var message=""
        @Published var fixture=""
        @Published var rows=[CodingTaskRow]()
        @Published var applying=false
        weak var anchor:NSView?
        @Published var creating=false
    }
    // Present on the sheet that owns the diff even if another window gained focus.
    private struct ReviewAnchor:NSViewRepresentable {
        let panel:Panel
        func makeNSView(context:Context)->NSView {
            let view=NSView()
            panel.anchor=view
            return view
        }
        func updateNSView(_ view:NSView,context:Context) { panel.anchor=view }
    }
    @StateObject private var panel=Panel()
    private var repo:String { smoke ? panel.fixture : repository }
    private var selected:CodingTaskRow? { panel.rows.first { $0.id==panel.selection } ?? panel.rows.first }
    private var writable:Bool { policy != "Preview only" && !repo.isEmpty }

    private func request(_ action:String,_ fields:[String:String]=[:]) async throws -> CodingReply {
        var data=fields
        data["action"]=action
        data["repo"]=repo
        if smoke { data["test"]="1"; if CommandLine.arguments.contains("--stack-test") { data["stack"]="1" } }
        return try await CodingBridge.call(data)
    }

    private func refresh() async throws {
        if inlineStudio != nil,let initialID {
            let result=try await request("inspect",["id":initialID])
            guard !Task.isCancelled,let root=result.root,let row=result.rows?.first,row.id==initialID else {return}
            panel.rows=[row]
            panel.selection=initialID
            if panel.taskRoot != root {
                let selection=files.selected
                files.reset()
                files.selected=selection.isEmpty ? (row.file.components(separatedBy:", ").first ?? "") : selection
                panel.taskRoot=root
            }
            return
        }
        panel.rows=try await request("list").rows ?? []
    }

    private func launch(_ id:String) {
        panel.selection=id
        Task {
            do {
                _=try await request("run",["id":id])
                try await refresh()
            } catch { panel.message=error.localizedDescription }
        }
    }

    private func start(_ goal:String,_ file:String,_ command:String) async throws {
        guard writable else {return}
        guard let id=try await request("create",["goal":goal,"file":file,"command":command]).id else {
            throw CocoaError(.fileReadCorruptFile)
        }
        launch(id)
        try await refresh()
    }

    private func approve(_ row:CodingTaskRow) async throws {
        guard writable, !panel.applying, row.state=="review", !row.digest.isEmpty else {return}
        panel.applying=true
        defer { panel.applying=false }
        _=try await request("apply",["id":row.id,"digest":row.digest])
        try await refresh()
    }

    @MainActor private func confirm(_ row:CodingTaskRow) async throws {
        guard let window=panel.anchor?.window,window.isVisible,window.attachedSheet==nil,
              !panel.applying,writable else {
            panel.message="Open the diff window and finish any pending review first."
            return
        }
        let alert=NSAlert()
        alert.messageText="Apply this reviewed diff?"
        alert.informativeText="Update \(row.file) in \(repo). All changes will remain unstaged."
        alert.addButton(withTitle:"Cancel")
        let apply=alert.addButton(withTitle:"Apply to checkout")
        let choice=await withCheckedContinuation { continuation in
            alert.beginSheetModal(for:window) { continuation.resume(returning:$0) }
            if (smoke && !panel.fixture.isEmpty) || BoardTestLocation.owns(repo) {
                DispatchQueue.main.asyncAfter(deadline:.now()+0.6) {
                    guard alert.window.isVisible else { window.endSheet(alert.window,returnCode:.abort); return }
                    print("Native approval",apply.title);fflush(stdout)
                    apply.performClick(nil)
                }
            }
        }
        if choice == .alertSecondButtonReturn { try await approve(row) }
    }

    private var editor:some View {
        VStack(alignment:.leading,spacing:8) {
            TextField("What should Qwen change?",text:$panel.goal)
            TextField("Tracked files separated by commas, or a folder ending in /",text:$panel.file)
            TextField("Offline test command",text:$panel.command)
            HStack {
                Text("Works on a copy of HEAD. Your checkout changes only after approval.")
                    .font(.caption).foregroundStyle(.secondary)
                Spacer()
                Button("Start task") {
                    let args=(panel.goal,panel.file,panel.command)
                    panel.creating=true
                    panel.message=""
                    Task {
                        defer { panel.creating=false }
                        do {
                            try await start(args.0,args.1,args.2)
                            if panel.goal==args.0 { panel.goal="" }
                        } catch { panel.message=error.localizedDescription }
                    }
                }.buttonStyle(.borderedProminent)
                .disabled(!writable || panel.creating || panel.goal.isEmpty || panel.file.isEmpty || panel.command.isEmpty)
            }
        }.textFieldStyle(.roundedBorder)
    }

    private func review(_ row:CodingTaskRow) -> some View {
        VStack(alignment:.leading,spacing:10) {
            Text(row.goal).font(.headline)
            Text(row.file+" · "+row.state.capitalized).foregroundStyle(.secondary)
            if !row.plan.isEmpty { Text(row.plan).textSelection(.enabled) }
            DisclosureGroup("Verification · \(row.attempt) attempts") {
                Text(row.command+"\n"+row.log).font(.system(.caption,design:.monospaced))
                    .textSelection(.enabled).frame(maxWidth:.infinity,alignment:.leading)
            }
            if !row.patch.isEmpty {
                ScrollView(.horizontal) {
                    VStack(alignment:.leading,spacing:2) {
                        ForEach(Array(row.patch.components(separatedBy:"\n").enumerated()),id:\.offset) { _,line in
                            Text(verbatim:line).foregroundStyle(line.hasPrefix("+") ? Color.green : line.hasPrefix("-") ? Color.red : Color.primary)
                        }
                    }.font(.system(.callout,design:.monospaced)).textSelection(.enabled)
                }
            }
            if row.state=="review" {
                Button("Review and apply…") {
                    Task { do { try await confirm(row) } catch { panel.message=error.localizedDescription } }
                }.disabled(!writable || panel.applying)
            } else if ["ready","paused","failed"].contains(row.state) {
                Button("Resume in worktree") { panel.message=""; launch(row.id) }.disabled(!writable)
            }
        }.padding().frame(maxWidth:.infinity,alignment:.leading)
    }

    @ViewBuilder var body:some View {
        if let studio=inlineStudio,let item=card {
            VStack(spacing:0) {
                HStack(spacing:8) {
                    Button {studio.panel = .work} label:{Image(systemName:"rectangle.3.group")}
                        .help("Back to board")
                    Text(item.title).lineLimit(1).help(item.title)
                    Spacer(minLength:4)
                    Text(selected?.state.capitalized ?? item.codingPhase ?? "").foregroundStyle(.secondary)
                    if selected != nil {
                        Button(panel.details ? "Files" : selected?.state=="review" ? "Review diff" : "Details") {panel.details.toggle()}
                    }
                }.font(.callout).padding(10)
                Divider()
                if !panel.message.isEmpty {Text(panel.message).foregroundStyle(.orange).padding(8)}
                if panel.details,let row=selected {
                    ScrollView { review(row) }.frame(maxWidth:.infinity,maxHeight:.infinity)
                } else if !panel.taskRoot.isEmpty {
                    ProjectBrowser(root:panel.taskRoot,attach:{_ in},studio:studio,restore:{_,_,_ in},
                        editText:{_,_,_,_,_ in throw CocoaError(.fileWriteNoPermission)},view:files,taskPreview:true)
                } else {
                    Text(item.codingPhase=="Queued" ? "Waiting for this task to start." : "Opening task files…")
                        .foregroundStyle(.secondary).frame(maxWidth:.infinity,maxHeight:.infinity)
                }
            }
            .background(ReviewAnchor(panel:panel).frame(width:0,height:0))
            .onChange(of:files.preview) { _,text in
                if BoardTestLocation.owns(repo),CommandLine.arguments.contains("--verify-board-files"),
                   !text.isEmpty,files.index.files.contains(files.selected),studio.tab == .coding(item.id),
                   !studio.showingCodingTasks,studio.panel == nil {
                    print("Session files loaded",files.selected,text.utf8.count,"bytes")
                    fflush(stdout)
                }
            }
            .task(id:[item.codingPhase ?? "",String(panel.details)]) {
                guard item.codingPhase != "Queued" else {return}
                repeat {
                    do {
                        try await refresh()
                        panel.message=""
                        if !panel.details || !["running","ready"].contains(selected?.state ?? "") {return}
                    } catch {
                        if Task.isCancelled {return}
                        panel.message=error.localizedDescription
                    }
                    try? await Task.sleep(for:.seconds(3))
                } while !Task.isCancelled
            }
        } else { manager }
    }

    private var manager:some View {
        VStack(alignment:.leading,spacing:12) {
            HStack {
                Text("Coding tasks").font(.title2.bold())
                Spacer()
                Button("Done") { dismiss() }
            }
            editor
            if !panel.message.isEmpty { Text(panel.message).foregroundStyle(.orange).textSelection(.enabled) }
            HSplitView {
                List(panel.rows,selection:$panel.selection) { row in
                    VStack(alignment:.leading,spacing:4) {
                        Text(row.goal).lineLimit(2)
                        Text(row.state.capitalized).font(.caption).foregroundStyle(.secondary)
                    }.tag(row.id)
                }.frame(minWidth:180,idealWidth:210,maxWidth:290)
                ScrollView {
                    if let row=selected { review(row).id(row.id) }
                    else { Text("Start a task to see its plan, checks and diff.").foregroundStyle(.secondary).padding() }
                }.frame(minWidth:420)
            }
        }.padding(18).frame(minWidth:720,minHeight:500)
        .background(ReviewAnchor(panel:panel).frame(width:0,height:0))
        .task {
            if smoke { await exercise(); return }
            if let initialID {
                panel.selection=initialID
                if BoardTestLocation.owns(repo) {
                    do {
                        try await refresh()
                        guard let row=panel.rows.first(where:{$0.id==initialID}) else {exit(82)}
                        guard row.state=="review" else {dismiss();return}
                        panel.selection=initialID
                        try await Task.sleep(for:.seconds(1))
                        for _ in 0..<30 {
                            if let window=panel.anchor?.window,window.isVisible,window.attachedSheet==nil {break}
                            panel.anchor?.window?.sheetParent?.makeKeyAndOrderFront(nil)
                            try await Task.sleep(for:.milliseconds(200))
                        }
                        try await confirm(row)
                        guard panel.rows.contains(where:{$0.id==initialID && $0.state=="applied"}) else {
                            print("Review unavailable",panel.message,panel.anchor?.window?.isVisible == true,writable)
                            fflush(stdout)
                            exit(83)
                        }
                        dismiss()
                    } catch { print(error);exit(84) }
                    return
                }
            }
            while !Task.isCancelled {
                do { try await refresh() } catch { panel.message=error.localizedDescription; return }
                try? await Task.sleep(for:.seconds(panel.rows.contains { $0.state=="running" } ? 2 : 5))
            }
        }
    }

    // Never auto-approve a user repository. This panel.fixture is created by the
    // helper in a fresh temporary Git repository with its own task database.
    @MainActor private func exercise() async {
        do {
            guard let path=try await request("fixture").root else {exit(2)}
            panel.fixture=path
            print("Test repository",path); fflush(stdout)
            if CommandLine.arguments.contains("--stack-test") {
                try await start("In pricing.ts calculate the total in cents by multiplying unit price by quantity. In receipt.ts change the heading to Order total. Preserve the dynamic value.", "shop/", "node test-shop.ts")
                try await start("In format.ts lowercase the label and match the project format. In profile.ts change the heading to Public handle. Preserve the dynamic value.", "people/", "node test-people.ts")
            } else {
            try await start("In the bash backend convert hours to minutes by multiplying by 60. In the HTML view use Minutes as the heading. Preserve the dynamic value.", "time/", "bash check-time.sh")
            try await start("In the bash backend lowercase the label and match the project format. In the HTML view change the heading to Slug. Preserve the dynamic value.", "tags/", "bash check-tags.sh")
            }
            var last=""
            for _ in 0..<480 {
                try await refresh()
                let status=panel.rows.map { "\($0.file) \($0.state) \($0.attempt)" }.joined(separator:", ")
                if status != last {print(status);fflush(stdout);last=status}
                if panel.rows.count==2 && panel.rows.allSatisfy({$0.state=="review"}) {break}
                if !panel.message.isEmpty || panel.rows.contains(where:{["paused","failed"].contains($0.state)}) {break}
                try await Task.sleep(for:.seconds(1))
            }
            for row in panel.rows {print(row.plan,row.patch,row.log)}
            guard panel.rows.count==2, panel.rows.allSatisfy({$0.state=="review"}),let first=panel.rows.first(where:{$0.file.hasPrefix("time/") || $0.file.hasPrefix("shop/")}) else {
                print(panel.message);fflush(stdout);exit(3)
            }
            panel.selection=first.id
            try await Task.sleep(for:.seconds(1))
            try await confirm(first)
            print("After approval", panel.rows.map { $0.file+" "+$0.state })
            fflush(stdout)
            exit(panel.rows.filter{$0.state=="applied"}.count==1 ? 0 : 4)
        } catch {print(error.localizedDescription);fflush(stdout);exit(5)}
    }
}

// Only the explicit integration-test entry point can operate on disposable clones.
enum BoardTestLocation {
    static var folder:URL? {
        guard CommandLine.arguments.contains("--verify-project-chat"),
              CommandLine.arguments.contains("--board-test"),
              let path=ProcessInfo.processInfo.environment["STUDIO_BOARD_TEST"] else {return nil}
        let url=URL(fileURLWithPath:path).resolvingSymlinksInPath()
        guard url.deletingLastPathComponent().path==FileManager.default.temporaryDirectory.resolvingSymlinksInPath().path,
              url.lastPathComponent.hasPrefix("TackhammerBoard-") else {return nil}
        return url
    }
    static func owns(_ path:String)->Bool {
        guard let folder,!path.isEmpty else {return false}
        return URL(fileURLWithPath:path).resolvingSymlinksInPath().deletingLastPathComponent().path==folder.path
    }
}

// A local route prediction can propose board work, never grant permissions.
enum WorkspaceIntent {
    static let weights:[String:[String:Double]] = {
        let file=Bundle.main.bundleURL.appendingPathComponent("Contents/Resources/Runtime/workbench/workspace-intent.json")
        guard let data=try? Data(contentsOf:file) else {return [:]}
        return (try? JSONDecoder().decode([String:[String:Double]].self,from:data)) ?? [:]
    }()
    static func classify(_ text:String,following:Bool=false,model:[String:[String:Double]]=weights)->String {
        let raw=text.lowercased()
        if raw=="/kanban" || raw=="/kanban status" {return "status"}
        if raw.hasPrefix("/kanban ") {return "start"}
        guard !raw.hasPrefix("/"),text.count<=4000,!raw.contains("```") else {return "other"}
        let tokens=raw.split(whereSeparator:{!$0.isLetter && !$0.isNumber}).map(String.init)
        let words=Set(tokens)
        let features=words.union(zip(tokens,tokens.dropFirst()).map{$0+" "+$1}).union(["_bias"])
        let scores=model.mapValues{row in features.reduce(0.0){$0+(row[$1] ?? 0)}}.sorted{$0.value>$1.value}
        guard scores.count>=2,scores[0].value-scores[1].value>0.45 else {return "other"}
        let action=scores[0].key
        func has(_ terms:Set<String>)->Bool {!words.isDisjoint(with:terms)}
        let work=has(["board","boards","kanban","tasks","milestones","dependencies","tickets","sprint","bots","team","phases","workstreams"])
        if action=="status" && following && tokens.count<16 {return "status"}
        if action=="help" && has(["capabilities","permissions","access","features","yourself","tools"]) && has(["you","your","bots","tackhammer"]) {return "help"}
        if action=="help" && (has(["tackhammer"]) || (has(["you","your"]) && work)) {return action}
        if action=="status" && (work || has(["blocked","blockers","progress"])) {return action}
        let engineering=has(["app","application","backend","frontend","repository","repo","stack","api","software","service","database","codebase","website"])
        guard action=="start",work || engineering,(has(["build","implement","fix","code","ship","develop","repair","deliver","execute","start","coding","wire","edit","create","queue"]) || (words.contains("put") && words.contains("together"))),
              !has(["not","never","don","dont","without","avoid","wait","stop","pause","explain","example","imagine","hypothetical","instead","draft","summarize","email","poem","story","tutorial","translate","pretend","should","would","why","how","if","maybe"]),
              !has(["later","hypothetically","unless","discuss","whether","consider","couldn","planning","maybe"]),
              !raw.contains("board game"),!raw.contains("board component"),!raw.contains("no implementation"),
              !raw.contains("plan only"), !raw.contains("just plan"),!raw.contains("just a plan"),
              !raw.contains("no changes"),!raw.contains("no edits"),!raw.contains("no code"),
              !raw.contains("\"/kanban"),!raw.contains("“"),!raw.contains("‘") else {return "other"}
        return "start"
    }
    static func command(_ text:String)->String {
        if text.lowercased().hasPrefix("/kanban ") {return text}
        let lines=text.components(separatedBy:"\n").map{$0.trimmingCharacters(in:.whitespaces)}.filter{!$0.isEmpty}
        if lines.count>2,lines[0].lowercased().contains("boards"),
           lines.dropFirst().allSatisfy({$0.hasPrefix("- ") || $0.hasPrefix("• ")}) {
            return lines.dropFirst().map{"/kanban "+$0.dropFirst(2)+"\n"+lines[0]}.joined(separator:"\n")
        }
        return "/kanban "+text
    }
}

extension WorkbenchState {
    @MainActor func workspaceHelp(offline:Bool,policy:String)->String {
        let project=active?.root ?? ""
        let tasks=boardCards(project)
        let available=bots.filter{$0.root==project && !$0.paused && $0.approvedCalls && !$0.folderChanged}
        var lines=["I can split a coding project into boards, work through dependencies, run offline tests and show you each diff for review."]
        if project.isEmpty {lines.append("Open a Git project with tests to get started.")}
        else {
            lines.append("In "+URL(fileURLWithPath:project).lastPathComponent+" I see "+String(tasks.filter{$0.status != .done}.count)+" open tasks and "+String(available.count)+" approved Bots.")
        }
        lines.append((offline ? "Offline" : "Online access subject to permissions")+" · "+policy+".")
        return lines.joined(separator:"\n\n")
    }

    @MainActor private func boardEngineer(_ root:String,team:UUID?) -> LocalBot? {
        let candidates=bots.filter { bot in
            bot.root==root && bot.teamID != nil && (team==nil || bot.teamID==team) &&
            bot.plan.board==true && bot.plan.tools.contains("files") && bot.linked && bot.canShare &&
            workflow(bot) != nil
        }
        return candidates.count==1 ? candidates[0] : nil
    }

    @MainActor func planBoard(_ message:String,owner:UUID,team:UUID?=nil,question:String="") async throws -> String {
        guard let active=sessions.first(where:{$0.id==owner && $0.archived != true}),!active.root.isEmpty else {
            throw MediaFailure("Open a project before planning.")
        }
        let body=String(message.dropFirst("/kanban".count)).trimmingCharacters(in:.whitespacesAndNewlines)
        if body.isEmpty || body.lowercased()=="status" {
            var cards=active.projectTasks ?? []
            // A background repair may have advanced a paused checkpoint.
            // Refresh the answer only. A status question must never schedule a job.
            if cards.contains(where:{["Failed","Paused"].contains($0.codingPhase ?? "")}),
               let rows=try? await CodingBridge.call(["repo":active.root,"action":"list"]).rows {
                for i in cards.indices {
                    let card=cards[i]
                    guard ["Failed","Paused"].contains(card.codingPhase ?? ""),
                          let row=rows.first(where:{$0.id==card.codingID && $0.file==card.codingScope &&
                              $0.goal==card.title && $0.command==card.codingCheck}) else {continue}
                    cards[i].codingPhase=row.state.capitalized
                    if row.state=="applied" {cards[i].status = .done}
                }
            }
            guard !cards.isEmpty else {return "There’s no work queued in this session yet."}
            let open=cards.filter{$0.status != .done}
            let status="\(cards.count-open.count) of \(cards.count) complete."
            let focus=Set(question.lowercased().split(whereSeparator:{!$0.isLetter}).map(String.init))
            func label(_ card:ProjectTask)->String {card.codingScope ?? String(card.title.prefix(80))}
            func memberName(_ id:UUID?)->String? {bots.first{$0.id==id}?.plan.name}
            if !focus.isDisjoint(with:["who","whose","assigned","ownership","owner","owners"]) {
                var groups=[String:[String]]()
                for card in cards {
                    let person=memberName(card.assignedBot) ?? "Unassigned"
                    groups[person,default:[]].append(label(card))
                }
                var summary=[status]
                for name in groups.keys.sorted() {
                    let tasks=groups[name] ?? []
                    summary.append(name+" · "+tasks.prefix(5).joined(separator:", ")+(tasks.count>5 ? " and \(tasks.count-5) more" : ""))
                }
                let roles=[("Planning",cards.compactMap{memberName($0.planningBot)}),("Reporting",cards.compactMap{memberName($0.reportingBot)})]
                for (role,names) in roles where !names.isEmpty {summary.append(role+" · "+Set(names).sorted().joined(separator:", "))}
                return summary.joined(separator:"\n")
            }
            if !focus.isDisjoint(with:["waiting","blocked","blockers","dependencies","stuck"]) {
                let waits=open.compactMap { card -> String? in
                    if let parent=cards.first(where:{$0.id==card.prerequisite && $0.status != .done}) {
                        return label(card)+" needs "+label(parent)+" first."
                    }
                    let phase=boardPhase(card)
                    return ["review","failed","blocked","waiting","approval","paused"].contains(where:{phase.lowercased().contains($0)}) ? label(card)+" · "+phase : nil
                }
                return ([status]+(waits.isEmpty ? ["No pending dependencies or reviews."] : Array(waits.prefix(6)))).joined(separator:"\n")
            }
            let lines=open.prefix(6).map { card -> String in
                let member=bots.first{$0.id==card.assignedBot}
                let name=member.map{$0.plan.name+" · "} ?? ""
                return name+boardPhase(card)+" · "+(card.codingScope ?? String(card.title.prefix(80)))
            }
            return ([status]+lines).joined(separator:"\n")
        }
        var owners=[owner],roots=[active.root]
        for token in body.split(whereSeparator:{$0.isWhitespace}) where token.first=="@" {
            let name=String(token.dropFirst()).trimmingCharacters(in:CharacterSet(charactersIn:",:;."))
            let matches=sessions.filter{$0.archived != true && !$0.root.isEmpty && URL(fileURLWithPath:$0.root).lastPathComponent==name}
            guard Set(matches.map(\.root)).count==1,let match=matches.first else {throw MediaFailure("Choose a unique open project for @"+name+".")}
            if !roots.contains(match.root) {owners.append(match.id);roots.append(match.root)}
        }
        let briefs=body.components(separatedBy:"\n/kanban ").map{$0.trimmingCharacters(in:.whitespacesAndNewlines)}
        guard briefs.count<=8,Set(briefs).count==briefs.count,!briefs.contains("") else {
            throw MediaFailure("Give each board a different goal. Plan up to eight at once.")
        }
        let keys=briefs.map{([$0]+roots.sorted()).joined(separator:"\n")}
        let split=briefs.count==1 && body.lowercased().split(whereSeparator:{!$0.isLetter}).contains("boards")
        func existing()->Bool {sessions.contains{chat in chat.projectTasks?.contains{ item in
            guard let key=item.featureKey else {return false}
            return keys.contains(key) || keys.contains(where:{key.hasSuffix("\nboard-id:"+$0)})
        }==true}}
        if existing() {panel = .work;return "A requested board already exists. No duplicate work queued."}
        let paths=String(decoding:try JSONEncoder().encode(roots),as:UTF8.self)
        var batches=[[CodingReply.Job]]()
        for brief in briefs {
            let reply=try await CodingBridge.call(["action":"plan","repo":active.root,"projects":paths,"goal":brief])
            guard let jobs=reply.jobs,!jobs.isEmpty,!existing(),!Task.isCancelled else {throw MediaFailure("The plan was cancelled or already exists.")}
            batches.append(jobs)
        }
        loadBots()
        var updated=sessions,ids=[UUID]()
        for (index,jobs) in batches.enumerated() {
          let start=ids.count
          for job in jobs {
            guard owners.indices.contains(job.project),let i=updated.firstIndex(where:{$0.id==owners[job.project] && $0.root==roots[job.project] && $0.archived != true}) else {
                throw MediaFailure("A selected project changed. Reopen it before planning.")
            }
            var item=ProjectTask(title:job.goal,milestone:String(briefs[index].prefix(60)))
            if let dep=job.after {
                guard dep>=0,start+dep<ids.count else {throw MediaFailure("Invalid dependency.")}
                item.prerequisite=ids[start+dep]
            }
            // A batch is an ordered delivery. One predecessor per card keeps
            // the entire earlier chain available to each isolated checkout.
            if briefs.count>1 || split {item.prerequisite=ids.last}
            if let member=boardEngineer(roots[job.project],team:team) {
                item.planningBot=workflow(member)?.dropLast().first?.id
                item.reportingBot=bots.first(where:{candidate in
                    candidate.teamID==member.teamID && !candidate.paused && candidate.approvedCalls &&
                    candidate.sources?[member.id.uuidString]==member.bindingReceipt && workflow(candidate) != nil
                })?.id
                item.teamOwner=member.teamID;item.assignedBot=member.id;item.assignmentReceipt=member.bindingReceipt
            } else if team != nil || body.lowercased().split(whereSeparator:{!$0.isLetter}).contains("bots") {throw MediaFailure("Review the assigned team’s access before planning.")}
            item.featureKey=split ? job.scope+"\nboard-id:"+keys[index] : keys[index]
            item.featureBrief=briefs[index]
            item.codingScope=job.scope;item.codingCheck=job.check;item.codingPhase="Queued"
            updated[i].projectTasks=(updated[i].projectTasks ?? [])+[item]
            ids.append(item.id)
          }
        }
        try ProjectTask.validate(updated.flatMap{$0.projectTasks ?? []})
        let original=sessions
        sessions=updated
        guard persist() else {sessions=original;throw MediaFailure("Couldn’t save the plan.")}
        if session==owner {panel = .work}
        let tasks=ids.count==1 ? "1 task" : "\(ids.count) tasks"
        let location=owners.count==1 ? "this project" : "\(owners.count) projects"
        let boards=split ? ids.count : briefs.count
        let count=boards==1 ? "one board" : "\(boards) boards"
        return "Queued \(tasks) on \(count) for \(location). I’ll check each edit before review."
    }

    @MainActor func advanceBoard() async {
        let chats=sessions.filter{$0.archived != true && !$0.root.isEmpty}
        let all=chats.flatMap{$0.projectTasks ?? []}
        for chat in chats {
            for card in chat.projectTasks ?? [] {
                guard !Task.isCancelled, let prior=card.codingPhase,card.status != .done,
                      let scope=card.codingScope,let check=card.codingCheck,
                      !boardWorkers.contains(card.codingID),
                      card.prerequisite==nil || all.contains(where:{$0.id==card.prerequisite && $0.status == .done}) else {continue}
                if prior=="Blocked" {continue}
                let id=card.codingID
                var next=card
                do {
                    if let bot=card.assignedBot {
                        loadBots()
                        guard let member=boardEngineer(chat.root,team:card.teamOwner),member.id==bot,
                              member.bindingReceipt==card.assignmentReceipt else {
                            throw MediaFailure("The assigned Bot changed or paused. Review its access.")
                        }
                    }
                    var parents=[String]()
                    var ancestor=card.prerequisite
                    var visited:Set<UUID>=[card.id]
                    while let parent=ancestor {
                        guard visited.insert(parent).inserted,let item=all.first(where:{$0.id==parent}),item.status == .done else {
                            throw MediaFailure("Check the dependency chain before continuing this task.")
                        }
                        if item.codingPhase=="Applied" && chats.contains(where:{$0.root==chat.root && $0.projectTasks?.contains(item)==true}) {parents.append(item.codingID)}
                        ancestor=item.prerequisite
                    }
                    if prior=="Queued" {
                        next.codingPhase="Preparing"
                        next.status = .doing
                        try updateTask(in:chat.id,from:card,to:next,acrossProjects:true,scheduler:true)
                        // Reconcile other cards before presenting any pending review.
                        continue
                    }
                    let request=["repo":chat.root,"action":"board","id":id,"file":scope,
                                 "goal":card.title,"brief":card.featureBrief ?? "","command":check,"parents":parents.reversed().joined(separator:",")]
                    let response=try await CodingBridge.call(request)
                    guard let phase=response.phase else {continue}
                    let retry=phase=="failed" && prior=="Running" && response.retryable==true
                    let run=(phase=="ready" || phase=="paused" && prior=="Running" || retry)
                    next.codingPhase=run ? "Running" : phase.capitalized
                    if phase=="applied" {next.status = .done}
                    if next != card {
                        try updateTask(in:chat.id,from:card,to:next,acrossProjects:true,scheduler:true)
                    }
                    if run && !Task.isCancelled {
                        boardWorkers.insert(id)
                        Task { @MainActor in
                            defer { self.boardWorkers.remove(id) }
                            do {
                                _=try await CodingBridge.call(["repo":chat.root,"action":retry ? "recover":"run","id":id])
                            } catch {
                                if let current=self.sessions.first(where:{$0.id==chat.id})?.projectTasks?.first(where:{$0.id==card.id}),current.codingPhase=="Running" {
                                    var paused=current
                                    paused.codingPhase="Paused"
                                    try? self.updateTask(in:chat.id,from:current,to:paused,acrossProjects:true,scheduler:true)
                                }
                                self.error=error.localizedDescription
                            }
                        }
                    }
                } catch {
                    var blocked=card
                    blocked.codingPhase="Blocked"
                    try? updateTask(in:chat.id,from:card,to:blocked,acrossProjects:true,scheduler:true)
                    self.error=error.localizedDescription
                }
            }
        }
    }

    @MainActor func exerciseBoard(_ folder:URL,openTask:@MainActor (EditSession,ProjectTask)->Void,send:@MainActor (String)->Void) async {
        struct Spec:Decodable { let project,goal,scope,check:String; let after:Int? }
        do {
            let teamTest=CommandLine.arguments.contains("--team-board-test")
            let teamFile=folder.appendingPathComponent("team.json")
            let feature=folder.appendingPathComponent("feature.txt")
            let planning=FileManager.default.fileExists(atPath:feature.path)
            let specs=planning ? [] : try JSONDecoder().decode([Spec].self,from:Data(contentsOf:folder.appendingPathComponent("jobs.json")))
            let checkpoint=folder.appendingPathComponent("board.json")
            if FileManager.default.fileExists(atPath:checkpoint.path) {
                sessions=try JSONDecoder().decode([EditSession].self,from:Data(contentsOf:checkpoint))
                sessions.removeAll{$0.root.isEmpty && ($0.projectTasks ?? []).isEmpty && $0.turns.isEmpty}
                guard sessions.allSatisfy({BoardTestLocation.owns($0.root)}),let first=sessions.first else { exit(85) }
                if teamTest {
                    bots=try JSONDecoder().decode([LocalBot].self,from:Data(contentsOf:teamFile))
                    guard bots.allSatisfy({ BoardTestLocation.owns($0.root) && $0.localOnly && $0.approvedCalls }) else {exit(86)}
                }
                select(first)
                print("Restored board",sessions.count)
            } else if planning {
                let lines=try String(contentsOf:feature,encoding:.utf8).split(separator:"\n").map(String.init)
                for name in lines.dropLast() {
                    let path=folder.appendingPathComponent(name).path
                    guard BoardTestLocation.owns(path) else {exit(86)}
                    start(root:path)
                }
                guard let last=lines.last else {exit(85)}
                let message=last.replacingOccurrences(of:"\\n",with:"\n")
                if teamTest {
                    guard let project=active?.root,BoardTestLocation.owns(project),
                          let members=LocalBot.team(message,project,[],[],false) else {exit(86)}
                    bots=members
                    for member in members {member.rememberApproval()}
                    try JSONEncoder().encode(members).write(to:teamFile,options:.atomic)
                }
                for _ in 0..<2 {
                    send(message)
                    while busy {try await Task.sleep(for:.milliseconds(200))}
                    guard let turn=active?.turns.last,turn.prompt==message,let result=turn.result else {print("Composer did not dispatch");exit(85)}
                    print(result.answer ?? "No plan");fflush(stdout)
                    guard result.response_state != "failed",active?.projectTasks?.isEmpty==false else {exit(85)}
                }
            } else {
                var ids=[UUID]()
                for job in specs {
                    let path=folder.appendingPathComponent(job.project).path
                    guard BoardTestLocation.owns(path) else {exit(86)}
                    if let existing=sessions.first(where:{$0.root==path}) {select(existing)} else {start(root:path)}
                    var item=ProjectTask(title:job.goal,milestone:"Integration")
                    if let dep=job.after {item.prerequisite=ids[dep]}
                    item.codingScope=job.scope;item.codingCheck=job.check;item.codingPhase="Queued"
                    try updateTask(in:session,from:nil,to:item)
                    ids.append(item.id)
                }
            }
            if teamTest && planning {
                let before=sessions.flatMap{$0.projectTasks ?? []}
                var previousAnswer=""
                for followup in ["Who is handling these tasks?", "What is still waiting?"] {
                    send(followup)
                    while busy {try await Task.sleep(for:.milliseconds(150))}
                    guard let turn=active?.turns.last,turn.prompt==followup,turn.result?.route=="Kanban",
                          let answer=turn.result?.answer,answer.contains("complete"),answer != previousAnswer,
                          sessions.flatMap({$0.projectTasks ?? []})==before else {exit(93)}
                    previousAnswer=answer
                    print("Follow-up:",answer);fflush(stdout)
                }
            }
            panel = .work
            var last=""
            var visited=Set<UUID>()
            for _ in 0..<900 {
                if !showingCodingTasks {
                    await advanceBoard()
                    try JSONEncoder().encode(sessions).write(to:checkpoint,options:.atomic)
                    let cards=sessions.flatMap{$0.projectTasks ?? []}
                    if CommandLine.arguments.contains("--verify-board-files"),
                       let next=cards.first(where:{$0.codingPhase=="Running" && !visited.contains($0.id)}),
                       let owner=sessions.first(where:{$0.projectTasks?.contains(next)==true}) {
                        openTask(owner,next)
                        guard session==owner.id,!showingCodingTasks,panel==nil else {exit(94)}
                        visited.insert(next.id)
                    }
                    let line=cards.map{$0.codingID+" "+($0.codingPhase ?? "?")}.joined(separator:", ")
                    if last != line {print(line);fflush(stdout);last=line}
                    if cards.contains(where:{["Blocked","Failed","Paused"].contains($0.codingPhase ?? "")}) {print(error);exit(87)}
                    if !cards.isEmpty && (planning || cards.count==specs.count) && cards.allSatisfy({$0.status == .done}) {
                        if teamTest {
                            guard Set(cards.compactMap{$0.featureKey}).count>1,cards.allSatisfy({$0.assignedBot != nil && $0.planningBot != nil && $0.reportingBot != nil}) else {exit(91)}
                            print("Verified assigned boards",cards.count)
                        }
                        exit(0)
                    }
                    if let review=cards.first(where:{$0.codingPhase=="Review"}),
                       let chat=sessions.first(where:{$0.projectTasks?.contains(review)==true}) {
                        if CommandLine.arguments.contains("--checkpoint-board") {print("Checkpoint before approval");exit(0)}
                        boardTarget=(chat.root,review.codingID)
                        showingCodingTasks=true
                    }
                }
                try await Task.sleep(for:.seconds(1))
            }
            exit(88)
        } catch {print(error);exit(89)}
    }
}
