import Foundation

@main
struct NavigationSmoke {
    @MainActor static func main() throws {
        let path = FileManager.default.temporaryDirectory.appendingPathComponent(UUID().uuidString)
        defer { try? FileManager.default.removeItem(at: path) }
        let state = WorkbenchState(history: path)
        let a = EditSession(root:"/project-a", customTitle:"A")
        let b = EditSession(root:"/project-b", customTitle:"B")
        let c = EditSession(root:"/project-c", customTitle:"C")
        state.sessions = [a,b,c]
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
        state.sessions[0].sideTurns = [EditTurn(prompt:"follow up",path:"",result:EditResult(answer:"done"))]
        state.persist()
        let restored = WorkbenchState(history:path)
        restored.restore(root:"")
        precondition(restored.session == id && restored.active?.sideTurns?.first?.result?.answer == "done")
        precondition(restored.active?.turns.isEmpty == true)
        print("Session history, branch, archive, delete, drafts and independent side persistence passed.")
    }
}
