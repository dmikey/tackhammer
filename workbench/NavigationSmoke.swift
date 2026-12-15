import Foundation

@main
struct NavigationSmoke {
    @MainActor static func main() throws {
        let path = FileManager.default.temporaryDirectory.appendingPathComponent(UUID().uuidString)
        defer { try? FileManager.default.removeItem(at: path) }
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
        let tree = ProjectIndex(files:["README","src/a.swift","src/lib/b.swift"])
        precondition(tree.rows(expanded:[],filter:"") == ["README","src/"])
        precondition(tree.rows(expanded:["src/"],filter:"") == ["README","src/","src/a.swift","src/lib/"])
        precondition(tree.rows(expanded:[],filter:"b.swift") == ["src/lib/b.swift"])
        let a = EditSession(root:"/project-a", customTitle:"A")
        let b = EditSession(root:"/project-b", customTitle:"B")
        let c = EditSession(root:"/project-c", customTitle:"C")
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
