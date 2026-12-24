import UserNotifications
// Standalone integration test. Use a disposable Git folder and private history.
import Foundation

@main struct BotScheduleSmoke {
    @MainActor static func main() async throws {
        let runtime = URL(fileURLWithPath:CommandLine.arguments[1])
        let dir = URL(fileURLWithPath:CommandLine.arguments[2]).resolvingSymlinksInPath()
        guard let canonical = realpath(dir.appendingPathComponent("repo").path,nil) else { exit(16) }
        defer { free(canonical) }
        let project = URL(fileURLWithPath:String(cString:canonical))
        let history = dir.appendingPathComponent("sessions.json")
        let meter = dir.appendingPathComponent("meter.json")
        let mode = ProcessInfo.processInfo.environment["TACKHAMMER_BOT_TEST_MODE"] ?? "0.6B local"
        func run(_ req:EditRequest) async throws -> EditResult {
            let result = try await Worker.shared.run(req,id:UUID(),runtime:runtime,telemetry:meter,
                browser:nil,interaction:{_ in nil},progress:{print($0)})
            print(result.error ?? result.answer ?? "No response")
            guard result.error == nil else { exit(1) }
            return result
        }
        var request = EditRequest(root:project.path,relative:"",
            instruction:"Create a bot that checks Git status every 30 minutes and summarizes changes.",
            mode:mode,needle:"",replacement:"",operation:"botPlan",network_allowed:false)
        request.bot_plan = BotPlan()
        let draft = try await run(request)
        guard let plan = draft.bot_plan, plan.valid, plan.minutes == 30, plan.tools.contains("status"),
              FileManager.default.fileExists(atPath:meter.path) else { exit(2) }
        let start = Date(timeIntervalSince1970:1800000000)
        let state = WorkbenchState(history:history)
        var bot = LocalBot(plan:plan,root:project.path)
        guard bot.authorize([],now:start), state.storeBot(bot) else { exit(3) }
        let reopened = WorkbenchState(history:history)
        reopened.loadBots()
        func claim(_ seconds:Double) -> EditRequest? {
            reopened.claimBot(now:start.addingTimeInterval(seconds),mode:mode,policy:"Auto")
        }
        guard claim(1799)==nil,let due = claim(1800),due.scheduled_delivery==true,claim(1800)==nil else {exit(4)}
        let result = try await run(due)
        reopened.finishBot(due,result,automatic:true)
        state.loadBots()
        guard let saved = state.bots.first, saved.messages.count==1, let receipt=saved.messages.last,
              receipt.automatic,receipt.tools == ["status"],receipt.answer.contains("notes.txt"),
              receipt.answer.localizedCaseInsensitiveContains("untracked"),
              saved.timer?.next == start.addingTimeInterval(3600),!saved.paused else {exit(5)}
        reopened.finishBot(due,result,automatic:true)
        guard reopened.bots[0].messages.count == 1 else { exit(6) }
        request.instruction = "Remind me to stretch every hour."
        let setup = try await run(request)
        guard let routine = setup.bot_plan, routine.minutes == 60, routine.tools.isEmpty, routine.skills.isEmpty else { exit(17) }
        var reminder = LocalBot(plan:routine,root:project.path)
        guard reminder.authorize([],now:start),reminder.root.isEmpty,state.saveBots([reminder]),
              let manual = reminder.request(reminder.plan.task,mode:mode,policy:"Auto") else { exit(7) }
        func verifyDelivery(_ response:EditResult) {
            let answer=(response.answer ?? "").lowercased()
            guard answer.contains("stretch"), !answer.contains("cannot"), !answer.contains("scheduled"),
                  !answer.contains("sent"), !answer.contains("delivered"), !answer.contains("every hour"),
                  !answer.contains("no reminder"), !answer.contains("can't") else { exit(8) }
        }
        let once = try await run(manual)
        verifyDelivery(once)
        state.finishBot(manual,once,automatic:false)
        guard state.bots[0].timer?.next==start.addingTimeInterval(3600),
              state.bots[0].messages.last?.manual==true else { exit(9) }
        var status = manual
        status.operation = "botChat"
        status.instruction = "When is my next reminder?"
        let summary = try await run(status)
        guard summary.answer?.contains("Every hour")==true else { exit(10) }
        let now=start.addingTimeInterval(3600)
        guard state.claimBot(now:now,mode:mode,policy:"Preview only")==nil,
              let interrupted=state.claimBot(now:now,mode:mode,policy:"Auto") else { exit(11) }
        let resumed=WorkbenchState(history:history)
        guard resumed.claimBot(now:now,mode:mode,policy:"Auto")==nil else {exit(30)}
        state.botLease=nil // simulate process exit after the checkpoint
        resumed.loadBots()
        guard let recovered=resumed.claimBot(now:now,mode:mode,policy:"Auto"),
              resumed.runningBot == interrupted.bot_run_id,
              resumed.claimBot(now:now,mode:mode,policy:"Auto")==nil else { exit(12) }
        let delivered=try await run(recovered)
        verifyDelivery(delivered)
        resumed.finishBot(recovered,delivered,automatic:true)
        state.loadBots()
        guard state.bots[0].messages.last?.id == interrupted.bot_run_id,state.bots[0].messages.count==2,state.bots[0].messages.last?.automatic==true,
              state.bots[0].timer?.next==start.addingTimeInterval(7200),
              state.bots[0].pendingRun==nil else { exit(13) }
        var paused=state.bots[0]
        paused.paused=true
        guard resumed.storeBot(paused),resumed.claimBot(now:start.addingTimeInterval(8000),mode:mode,policy:"Auto")==nil else { exit(14) }
        guard paused.authorize([],now:now),resumed.storeBot(paused),
              resumed.claimBot(now:start.addingTimeInterval(12000),mode:mode,policy:"Auto") != nil,
              resumed.bots[0].timer?.next==start.addingTimeInterval(14400) else { exit(15) }
        // Test authority and recovery independently of any real account or network.
        let fixture = ServerBookmark(name:"Fixture",address:"https://example.invalid/mcp",local:false,arguments:[])
        let defaults = UserDefaults.standard
        let key = "tackhammer.servers.v1"
        let previous = defaults.data(forKey:key)
        defaults.set(try JSONEncoder().encode([fixture]),forKey:key)
        let binding = BotBinding(server:fixture.contextKey,provider:fixture.name,name:"list_items",
                                 digest:"fixture",repeatable:true)
        var connected = LocalBot(plan:BotPlan(name:"Review",task:"Report items",minutes:1),connected:[binding])
        defer {
            defaults.set(previous,forKey:key)
            defaults.removeObject(forKey:connected.approvalKey)
            defaults.removeObject(forKey:"bot.epoch."+fixture.id.uuidString)
        }
        guard connected.authorize([],now:start), !connected.approvedCalls else { exit(18) }
        connected.rememberApproval()
        guard connected.approvedCalls else { exit(19) }
        var changed = connected
        changed.connected?[0].input = #"{"count":10}"#
        guard !changed.approvedCalls else { exit(20) }
        changed = connected
        changed.plan.minutes = 2
        guard !changed.approvedCalls else { exit(21) }
        let isolated = WorkbenchState(history:dir.appendingPathComponent("access.json"))
        guard isolated.storeBot(connected),
              isolated.claimBot(now:now,mode:mode,policy:"Auto",online:false)==nil,
              isolated.bots.first?.timer?.next == connected.timer?.next,
              isolated.claimBot(now:now,mode:mode,policy:"Ask first",online:true)?.bot_bindings == [binding] else { exit(22) }
        changed = connected
        changed.internet = false
        guard !changed.approvedCalls, !changed.authorize([],now:start) else { exit(25) }
        var editor = LocalBot(plan:BotPlan(name:"Editor",task:"Check notes",minutes:5,tools:["bash","edit"]),
                              root:project.path,projectInputs:["edit":"notes.txt"],internet:false)
        guard editor.authorize([],now:start) else { exit(26) }
        editor.rememberApproval()
        defer { defaults.removeObject(forKey:editor.approvalKey) }
        guard editor.approvedCalls, let turn=editor.request(editor.plan.task,mode:mode,policy:"Auto"),
              turn.bot_adaptive==true,turn.bot_internet==false else { exit(27) }
        changed=editor
        changed.projectInputs?["edit"]="another.txt"
        guard !changed.approvedCalls else { exit(28) }
        editor.pendingRun=UUID()
        let interruptedEdit=WorkbenchState(history:dir.appendingPathComponent("edit.json"))
        guard interruptedEdit.storeBot(editor),
              interruptedEdit.claimBot(now:now,mode:mode,policy:"Auto")==nil,
              interruptedEdit.bots.first?.paused==true else { exit(29) }
        fixture.revoke()
        guard !connected.approvedCalls else { exit(23) }
        connected.connected = [BotBinding(server:fixture.contextKey,provider:fixture.name,name:"save_item",digest:"fixture",repeatable:false)]
        connected.pendingRun = UUID()
        connected.rememberApproval()
        let restored = WorkbenchState(history:dir.appendingPathComponent("access.json"))
        isolated.botLease=nil
        restored.loadBots()
        guard restored.storeBot(connected), restored.claimBot(now:now,mode:mode,policy:"Auto",online:true)==nil,
              restored.bots.first?.paused==true else { exit(24) }
        let notice=BotNotice(bot:editor.id,run:UUID(),attention:true)
        let alert=notice.request(name:editor.plan.name)
        guard BotNotice.target(alert)==editor.id, alert.content.body.contains("attention"),
              !alert.content.body.contains("notes.txt"), alert.content.userInfo.count==2,
              BotNotice.target(UNNotificationRequest(identifier:"unrelated",content:alert.content,trigger:nil))==nil
        else { exit(31) }
        let done=BotNotice(bot:editor.id,run:UUID(),attention:false).request(name:editor.plan.name)
        guard done.content.body.contains("finished"), BotNotice.target(done)==editor.id else {exit(32)}
        let waiting=WorkbenchState(history:dir.appendingPathComponent("needs.json"))
        guard waiting.storeBot(reminder),
              let question=waiting.claimBot(now:now,mode:mode,policy:"Auto") else {exit(33)}
        waiting.finishBot(question,EditResult(response_state:"needs_input",answer:"Which section?"),automatic:true)
        waiting.finishBot(question,EditResult(answer:"duplicate"),automatic:true)
        guard waiting.bots.first?.paused==true, waiting.bots.first?.messages.count==1,
              waiting.bots.first?.messages.last?.answer=="Which section?",waiting.bots.first?.pendingRun==nil,
              waiting.claimBot(now:now.addingTimeInterval(7200),mode:mode,policy:"Auto")==nil else {exit(34)}
        print("PASS private notification payload, bot identity, paused question, duplicate suppression")
        print("PASS pinned calls, offline deferral, revocation, no uncertain write replay")
        print("PASS manual run, schedule question, interruption recovery, duplicate suppression, pause and missed intervals")
        print("PASS draft, authorization, reload, due run, status, persisted report and next deadline")
    }
}
