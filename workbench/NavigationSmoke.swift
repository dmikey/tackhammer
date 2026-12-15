import Foundation

@main
struct NavigationSmoke {
    @MainActor static func checkSchedules() throws {
        let folder = FileManager.default.temporaryDirectory.appendingPathComponent(UUID().uuidString)
        defer { try? FileManager.default.removeItem(at:folder) }
        let url = folder.appendingPathComponent("history.json")
        let now = Date(timeIntervalSince1970:1234567890)
        let due = now.addingTimeInterval(900)
        let state = WorkbenchState(history:url)
        state.start(root:"/project-a")
        let a = state.session
        for input in ["Check why the build fails every hour", "Don't run tests every hour", "Every hour the app crashes", "How can I check the build every hour?", "Run tests every hour?"] {
            precondition(TimerCommand.parse(input) == nil)
        }
        guard case .add(15,"Check the build") = TimerCommand.parse("Check the build every 15 minutes"),
              case .add(60,"Run tests") = TimerCommand.parse("Run tests every hour"),
              case .add(120,"review the logs") = TimerCommand.parse("Every 2 hours, review the logs") else {
            preconditionFailure("Direct schedule intent")
        }
        precondition(state.timerTool("How do I schedule a timer?") == nil)
        precondition(state.timerTool("Write code to schedule a task every 4 minutes") == nil)
        precondition(state.timerTool("/schedule every 0 minutes invalid")?.contains("Try") == true)
        precondition(state.timerTool("/schedule every 10 months invalid")?.contains("Try") == true)
        precondition(state.timerTool("Please remind me every 15 minutes to check Git status", now:now)?.contains("Scheduled") == true)
        let timer = state.active!.schedules!.first!
        precondition(timer.message == "check Git status" && timer.next == due)
        precondition(state.timerTool("/schedule every 15m check Git status",now:now)?.contains("Already") == true)
        precondition(state.timerTool("/schedule list")?.contains(timer.code) == true)
        state.start(root:"/project-b")
        precondition(state.sessions.count == 2 && state.timerTool("/schedule remove " + timer.code)?.contains("No scheduled") == true)
        let b = state.session
        state.rename(b,to:"B")
        state.instruction = "Draft"
        state.busy = true
        func claim(_ at: Date) -> ScheduledDelivery? {
            state.claimScheduled(at:at, mode:"Automatic", roles:[])
        }
        precondition(claim(due) == nil)
        state.busy = false
        state.confirmWeb = true
        precondition(claim(due) == nil)
        state.confirmWeb = false
        state.confirmApply = true
        precondition(claim(due) == nil)
        state.confirmApply = false
        state.webTurn = UUID()
        precondition(claim(due) == nil)
        state.webTurn = nil
        state.result = EditResult(answer:"Unrelated",pending_tool:"unrelated")
        precondition(claim(now) == nil)
        let late = due.addingTimeInterval(3605)
        let delivery = claim(late)!
        precondition(delivery.chat == a && delivery.request.root == "/project-a" && delivery.request.session_id == a.uuidString)
        precondition(delivery.request.operation == "chat" && delivery.request.instruction == timer.message)
        precondition(delivery.request.online_approved == nil && delivery.request.pending_tool == nil)
        precondition(state.session == b && state.instruction == "Draft" && claim(late) == nil)
        let interrupted = WorkbenchState(history:url)
        interrupted.restore(root:"/project-a")
        precondition(interrupted.active?.turns.last?.result?.answer?.contains("interrupted") == true)
        precondition(interrupted.claimScheduled(at:late,mode:"Automatic",roles:[]) == nil)
        state.complete(delivery.turn.id,with:EditResult(answer:"OK"),owner:a)
        precondition(state.result?.pending_tool == "unrelated" && state.active!.turns.isEmpty)
        let restored = WorkbenchState(history:url)
        restored.restore(root:"/project-a")
        precondition(restored.session == a && restored.active?.turns.count == 1)
        precondition(restored.active?.turns.last?.result?.answer == "OK")
        precondition(restored.active?.schedules?.first?.next == due.addingTimeInterval(4500))
        precondition(restored.timerTool("Pause the timer")?.contains("Paused") == true)
        precondition(restored.claimScheduled(at:late.addingTimeInterval(2000),mode:"Automatic",roles:[]) == nil)
        _ = restored.timerTool("/schedule resume " + timer.code,now:late)
        _ = restored.timerTool("Change this timer to every 2 hours",now:late)
        precondition(restored.active?.schedules?.first?.minutes == 120)
        _ = restored.timerTool("/schedule edit " + timer.code + " every 1h Review logs",now:late)
        precondition(restored.active?.schedules?.first?.message == "Review logs")
        _ = restored.timerTool("Schedule a build every day",now:late)
        precondition(restored.active?.schedules?.count == 2)
        precondition(restored.timerTool("Cancel this timer")?.contains("Choose") == true)
        _ = restored.timerTool("/schedule remove " + timer.code)
        precondition(restored.active?.schedules?.count == 1)
        restored.archive(restored.active!)
        precondition(restored.sessions.first(where:{$0.id == a})?.schedules?.first?.paused == true)
        restored.delete(restored.sessions.first(where:{$0.id == a})!)
        let reopened = WorkbenchState(history:url)
        reopened.restore(root:"/project-b")
        precondition(!reopened.sessions.contains(where:{$0.id == a}))
        print("Timer tool, chat binding, busy handling, coalescing, restart and removal passed.")
    }

    @MainActor static func main() throws {
        try checkSchedules()
        let browsers = SessionBrowsers(), firstPage = UUID(), nextPage = UUID()
        let originalPage = browsers.page(firstPage)
        originalPage.hasPage = true
        precondition(originalPage !== browsers.page(nextPage))
        browsers.prune([firstPage,nextPage],active:nextPage)
        precondition(browsers.page(firstPage) === originalPage)
        browsers.closeOthers(nextPage)
        precondition(!originalPage.hasPage && browsers.page(firstPage) !== originalPage)
        precondition(Browser.allowed(URL(string:"https://example.org")!))
        precondition(!Browser.allowed(URL(string:"file:///tmp/example")!))
        precondition(!Browser.allowed(URL(string:"https://user:secret@example.org")!))
        let path = FileManager.default.temporaryDirectory.appendingPathComponent(UUID().uuidString)
        defer { try? FileManager.default.removeItem(at: path) }
        var calendar = Calendar(identifier:.iso8601)
        calendar.timeZone = TimeZone(secondsFromGMT:0)!
        let sunday = calendar.date(from:DateComponents(year:2026,month:12,day:13))!
        let usage = TokenTotals().current(adding:17,at:sunday,calendar:calendar)
        let restoredUsage = TokenTotals.read(try JSONEncoder().encode(usage))
        let monday = restoredUsage.current(adding:3,at:sunday.addingTimeInterval(86400),calendar:calendar)
        precondition(monday.lifetime == 20 && monday.month == 20 && monday.week == 3 && monday.day == 3)
        let january = monday.current(at:sunday.addingTimeInterval(32*86400),calendar:calendar)
        precondition(january.month == 0 && january.lifetime == 20)
        var history = PromptHistory(turns:[EditTurn(prompt:"one",path:""),EditTurn(prompt:"two",path:"")])
        precondition(history.move(older:true,draft:"draft") == nil)
        precondition(history.move(older:true,draft:"") == "two")
        precondition(history.move(older:true,draft:"two") == "one")
        precondition(history.move(older:false,draft:"one") == "two")
        precondition(history.move(older:false,draft:"two") == "")
        precondition(history.move(older:true,draft:"") == "two")
        history.turns = [EditTurn(prompt:"side",path:"")]
        precondition(history.move(older:true,draft:"") == "side")
        precondition(history.move(older:true,draft:"edited") == nil)
        let continuation = WorkbenchState(history:path)
        continuation.recordStage("Loading model")
        continuation.record("Reading file")
        continuation.recordStage("Loading model")
        precondition(continuation.events.last == "Reading file")
        for i in 1...50 { continuation.record("Cached \(i)/50 · package") }
        precondition(continuation.events.count == 3)
        precondition(ActivitySummary.current("Starting · chat") == "Thinking")
        precondition(ActivitySummary.current("Running cargo test · offline Apple VM") == "Running commands in the local VM")
        let plan = ["Plan · Check Git and run tests", "Preview only"]
        precondition(ActivitySummary.describe(plan,result:EditResult()).title == "Prepared a plan")
        var consoleReceipt = EditResult(verified:true, answer:"Created main.js in /tmp/example.\n\nVerified `node main.js` in the offline VM. Output follows.\n\n    hello world", route:"Project agent",outputs:["main.js"],created:["main.js"])
        precondition(consoleReceipt.hasDetails && consoleReceipt.visibleAnswer!.contains("hello world") && !consoleReceipt.visibleAnswer!.contains("/tmp"))
        consoleReceipt.error = "Verification failed"
        precondition(consoleReceipt.visibleAnswer == consoleReceipt.answer)
        let done = ["Checked Git status","Checked Git diff","Read file","Command exited · 0"]
        precondition(ActivitySummary.describe(done,result:EditResult()).title == "Checked Git, read files, ran commands")
        precondition(ActivitySummary.describe(done,result:EditResult(route:"Stopped")).title == "Stopped")
        precondition(ActivitySummary.describe(["Command exited · 1"],result:EditResult(verified:false)).title == "Check failed, ran commands")
        continuation.start(root:"")
        let sessionID = continuation.session
        let blocked = EditTurn(prompt:"Create an app",path:"")
        continuation.add(blocked)
        continuation.complete(blocked.id,with:EditResult(need_project:true))
        continuation.instruction = "unsent draft"
        let retry = continuation.resumeInFolder("/tmp/project",turn:blocked.id)
        precondition(retry?.id == blocked.id && continuation.session == sessionID)
        precondition(continuation.resumeInFolder("/tmp/project",turn:blocked.id) == nil)
        precondition(continuation.instruction == "unsent draft")
        continuation.complete(blocked.id,with:EditResult(answer:"Verified"))
        let resumedState = WorkbenchState(history:path)
        resumedState.restore(root:"/tmp/project")
        precondition(resumedState.sessions.count == 1 && resumedState.session == sessionID)
        precondition(resumedState.active?.turns.count == 1 && resumedState.active?.turns.first?.result?.answer == "Verified")
        try FileManager.default.removeItem(at:path)
        let state = WorkbenchState(history: path)
        state.start(root:"")
        state.openTab(.terminal)
        state.openTab(.launcher)
        state.newPage()
        let first = state.tab
        state.newPage()
        let second = state.tab
        precondition(first != second && state.tabs == [.terminal,first,second])
        state.closeTab(second)
        state.openTab(.terminal)
        precondition(state.tabs == [.terminal,first])
        state.closeTab(.terminal)
        precondition(state.tab == first)
        let wiki = WorkbenchState(history:path)
        wiki.restore(root:"")
        precondition(wiki.active?.pages?.count == 2)
        guard case .page(let firstID) = first, case .page(let secondID) = second else { fatalError() }
        wiki.openTab(first)
        wiki.deletePage(firstID)
        precondition(wiki.tab == .launcher && !wiki.tabs.contains(first))
        let pageHistory = WorkbenchState(history:path)
        pageHistory.restore(root:"")
        precondition(pageHistory.active?.pages?.map(\.id) == [secondID])
        wiki.deletePage(secondID)
        precondition(wiki.active?.pages?.isEmpty == true)
        wiki.openSide()
        let sideA = wiki.tab
        wiki.sessions[0].sideTurns = [EditTurn(prompt:"first",path:"",result:EditResult(answer:"reply"))]
        wiki.sideDraft = "draft A"
        wiki.openSide()
        let sideB = wiki.tab
        precondition(sideA != sideB && wiki.sideDraft.isEmpty && wiki.active?.sideTurns?.isEmpty == true)
        wiki.sideDraft = "draft B"
        wiki.openTab(sideA)
        precondition(wiki.sideDraft == "draft A" && wiki.active?.sideTurns?.first?.prompt == "first")
        wiki.openTab(sideB)
        precondition(wiki.sideDraft == "draft B")
        let saved = WorkbenchState(history:path)
        saved.restore(root:"")
        saved.openTab(sideA)
        precondition(saved.active?.sideTurns?.first?.prompt == "first")
        let lines = DiffLine.parse("@@ -3,2 +5,2 @@\n same\n-old\n+new")
        precondition(lines[2].old == 4 && lines[2].new == nil && lines[3].old == nil && lines[3].new == 6)
        precondition(abs(Workbench.estimatedCost(input:1000,output:1000)-0.016) < 0.000001)
        let repo = FileManager.default.temporaryDirectory.appendingPathComponent(UUID().uuidString)
        defer { try? FileManager.default.removeItem(at:repo) }
        let folder = repo.appendingPathComponent("nested")
        try FileManager.default.createDirectory(at:folder,withIntermediateDirectories:true)
        _ = try GitChanges.git(repo.path,["init","-q"])
        let tracked = folder.appendingPathComponent("file one.txt")
        try "first\n".write(to:tracked,atomically:true,encoding:.utf8)
        _ = try GitChanges.git(repo.path,["add","nested/file one.txt"])
        try "second\n".write(to:tracked,atomically:true,encoding:.utf8)
        try "hello\n".write(to:folder.appendingPathComponent("new.txt"),atomically:true,encoding:.utf8)
        let indexed = ProjectIndex.read(folder.path)
        precondition(indexed.files == ["file one.txt","new.txt"])
        precondition(indexed.states["file one.txt"] == "AM" && indexed.states["new.txt"] == "??")
        let entries = try GitChanges.entries(folder.path,scope:"Working tree")
        precondition(entries.map(\.path) == ["file one.txt","new.txt"])
        precondition(entries.map(\.status) == ["Changed","New"])
        let stagedEntries = try GitChanges.entries(folder.path,scope:"Staged")
        precondition(stagedEntries.count == 1 && stagedEntries.first?.status == "New")
        let working = try GitChanges.diff(folder.path,scope:"Working tree",path:"file one.txt")
        let staged = try GitChanges.diff(folder.path,scope:"Staged",path:"file one.txt")
        let added = try GitChanges.diff(folder.path,scope:"Working tree",path:"new.txt")
        precondition(working.contains("+second") && staged.contains("+first") && added.contains("+hello"))
        let jsonLine = #""version": "1.0""#
        precondition(String(SourcePreview.highlight(jsonLine).characters) == jsonLine)
        let tree = ProjectIndex(files:["README","src/a.swift","src/lib/b.swift"])
        precondition(tree.rows(expanded:[],filter:"") == ["README","src/"])
        precondition(tree.rows(expanded:["src/"],filter:"") == ["README","src/","src/a.swift","src/lib/"])
        precondition(tree.rows(expanded:[],filter:"b.swift") == ["src/lib/b.swift"])
        let a = EditSession(root:"/project-a", customTitle:"A")
        let b = EditSession(root:"/project-b", customTitle:"B")
        let c = EditSession(root:"/project-c", customTitle:"C")
        let projects = WorkbenchState(history:path)
        let pinned = EditSession(root:a.root,customTitle:"Pin",pinned:true)
        let archivedItem = EditSession(root:a.root,customTitle:"Archive",archived:true)
        projects.sessions = [a,b,pinned,archivedItem]
        projects.select(a)
        projects.instruction = "unsent"
        projects.removeProject(a.root)
        precondition(projects.active?.root == "" && projects.instruction == "unsent")
        let afterRemoval = WorkbenchState(history:path)
        afterRemoval.restore(root:"")
        precondition(afterRemoval.sessions.count == 4 && afterRemoval.sessions[1].root == b.root)
        precondition(afterRemoval.sessions.filter { $0.root.isEmpty }.count == 3)
        precondition(afterRemoval.sessions[2].pinned == true && afterRemoval.sessions[3].archived == true)
        state.sessions = [a,b,c]
        state.pinsOpen = false
        state.pin(b)
        precondition(state.pinsOpen && state.visibleSessions.first?.id == b.id)
        let pinnedState = WorkbenchState(history: path)
        pinnedState.restore(root: b.root)
        precondition(pinnedState.active?.pinned == true && pinnedState.active?.root == b.root)
        pinnedState.pin(b)
        let reopened = WorkbenchState(history: path)
        reopened.restore(root: b.root)
        precondition(reopened.active?.id == b.id && reopened.active?.pinned == false)
        let recent = EditSession(root:"", handoff:"Notes", customTitle:"Query planner")
        let other = EditSession(root:"", customTitle:"Review")
        reopened.sessions = [recent,other]
        reopened.select(other)
        precondition(reopened.contextForMentions(in:"Use the Query planner chat") == ["Query planner — Notes"])
        reopened.pin(recent)
        reopened.pin(recent)
        precondition(reopened.visibleSessions.first?.pinned == false)
        state.collapsed.insert(b.root)
        state.pin(b)
        precondition(!state.collapsed.contains(b.root) && state.visibleSessions.first?.id == a.id)
        state.select(a)
        state.instruction = "keep this"
        state.sideDraft = "side draft"
        state.select(b)
        state.select(c)
        state.select(c)
        precondition(state.backStack == [a.id,b.id])
        state.navigate(back:true)
        precondition(state.session == b.id && state.sideDraft.isEmpty)
        state.navigate(back:true)
        precondition(state.session == a.id && state.instruction == "keep this" && state.sideDraft == "side draft")
        state.navigate(back:false)
        precondition(state.session == b.id)
        state.select(a)
        precondition(state.forwardStack.isEmpty)
        state.archive(b)
        precondition(!state.backStack.contains(b.id))
        state.select(c)
        state.delete(a)
        precondition(state.backStack.isEmpty)
        state.start(root:"")
        let id = state.session
        precondition(state.sideMode == "Automatic" && state.shareMain)
        state.sideMode = "4B local"
        state.shareMain = false
        state.sessions[0].sideTurns = [EditTurn(prompt:"follow up",path:"",result:EditResult(answer:"done"))]
        state.persist()
        let restored = WorkbenchState(history:path)
        restored.restore(root:"")
        precondition(restored.session == id && restored.active?.sideTurns?.first?.result?.answer == "done")
        precondition(restored.active?.turns.isEmpty == true)
        precondition(restored.active?.matches("FOLLOW UP") == true)
        precondition(restored.active?.matches("done") == true)
        precondition(restored.active?.sideTitle == "follow up")
        precondition(restored.sideMode == "4B local" && !restored.shareMain && restored.mode == "Automatic")
        restored.instruction = "Main draft"
        restored.resetSide()
        precondition(restored.active?.sideTurns?.isEmpty == true && restored.instruction == "Main draft")
        precondition(a.matches("project-A"))
        var legacy = a
        legacy.outputs = ["/project-a/index.html"]
        var receipt = EditResult(answer:"Created index.html",route:"Project agent")
        receipt.outputs = ["index.html"]
        legacy.turns = [EditTurn(prompt:"Create a page",path:"",result:receipt)]
        legacy.restoreFileEvents()
        precondition(legacy.fileEvents?["/project-a/index.html"] == .created)
        var remote = ServerBookmark(name:"Test",address:"https://example.org/mcp",local:false,arguments:[])
        let listing = try remote.command()
        precondition(listing == "/mcp https://example.org/mcp tools")
        let call = try remote.command(tool:"lookup",input:"{}")
        precondition(call == "/mcp https://example.org/mcp call lookup {}")
        remote.address = "https://example.org/mcp?token=secret"
        precondition((try? remote.command()) == nil)
        remote.address = "http://example.org/mcp"
        precondition((try? remote.command()) == nil)
        let local = ServerBookmark(name:"Loopback",address:"/usr/bin/true",local:true,arguments:["one two"])
        let localCall = try local.command()
        precondition(localCall.contains("one two") && localCall.hasPrefix("/mcp stdio tools "))
        print("Session history, branch, archive, delete, drafts and independent side persistence passed.")
    }
}
