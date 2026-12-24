import Foundation
import AppKit

@main
struct NavigationSmoke {
    @MainActor static func checkSchedules() throws {
        let fact = LocalFact(kind:"project",text:"We chose Swift.",vector:Data(repeating:1,count:512).base64EncodedString())
        let first = LocalFact(kind:"personal",text:"My name is Pat.",vector:fact.vector)
        let correction = LocalFact(kind:"personal",text:"Call me Sam.",vector:fact.vector)
        let corrected = LocalFact.read(LocalFact.merge(Data(),[first,correction,fact],root:"/a"))
        precondition(corrected.count == 2 && corrected.contains { $0.text == correction.text })
        let records = LocalFact.read(LocalFact.merge(Data(),[fact,fact],root:"/a"))
        precondition(records.count == 1 && records[0].applies(to:"/a") && !records[0].applies(to:"/b"))
        precondition(LocalFact.read(LocalFact.merge(Data(),[fact],root:"")).isEmpty)
        let folder = FileManager.default.temporaryDirectory.appendingPathComponent(UUID().uuidString)
        defer { try? FileManager.default.removeItem(at:folder) }
        let url = folder.appendingPathComponent("history.json")
        let now = Date(timeIntervalSince1970:1234567890)
        let due = now.addingTimeInterval(900)
        let middle = WorkbenchState(history:folder.appendingPathComponent("middle.json"))
        middle.start(root:"")
        middle.openTab(.bots)
        middle.botEditor.input = "unsent draft"
        middle.openTab(.files)
        middle.openTab(.bots)
        precondition(middle.tabs.filter { $0 == .bots }.count == 1 && middle.botEditor.input == "unsent draft")
        middle.closeTab(.bots)
        precondition(middle.tab == .files)
        let phrase = "schedule a task to check here every 5 minutes and say hello"
        precondition(middle.timerTool(phrase,now:now)?.contains("Scheduled in this chat") == true)
        let restarted = WorkbenchState(history:middle.history)
        restarted.restore(root:"")
        let dueMessage = restarted.claimScheduled(at:now.addingTimeInterval(300),mode:"Automatic",roles:[])
        precondition(dueMessage?.request.instruction == "check here and say hello" && dueMessage?.request.scheduled_delivery == true)
        precondition(restarted.active?.schedules?.first?.next == now.addingTimeInterval(600))
        // A login worker may die after its claim but before it records a result.
        let handoff = WorkbenchState(history:middle.history)
        handoff.restore(root:"")
        precondition(handoff.active?.turns.last?.result != nil)
        precondition(handoff.claimScheduled(at:now.addingTimeInterval(301),mode:"Automatic",roles:[]) == nil)
        let delayedWake = now.addingTimeInterval(1210)
        handoff.backgroundHistory = true
        guard let lease = BotLease(handoff.history,suffix:"schedule") else { preconditionFailure("Missing history lease") }
        withExtendedLifetime(lease) {
            precondition(BotLease(handoff.history,suffix:"schedule") == nil)
            precondition(handoff.claimScheduled(at:delayedWake,mode:"Automatic",roles:[]) != nil)
            precondition(handoff.claimScheduled(at:delayedWake,mode:"Automatic",roles:[]) == nil)
        }
        let reopenedSchedule = WorkbenchState(history:middle.history)
        reopenedSchedule.restore(root:"")
        precondition(reopenedSchedule.active?.turns.count == 2)
        precondition(reopenedSchedule.active?.schedules?.first?.next == now.addingTimeInterval(1500))
        precondition(reopenedSchedule.claimScheduled(at:delayedWake,mode:"Automatic",roles:[]) == nil)
        var bot = LocalBot()
        bot.plan = BotPlan(name:"Notebook",task:"Write a note",minutes:5)
        precondition(bot.authorize([],now:now) && middle.storeBot(bot))
        restarted.loadBots()
        precondition(restarted.claimBot(now:due,mode:"Automatic",policy:"Preview only") == nil)
        guard let run = restarted.claimBot(now:due,mode:"Automatic",policy:"Ask first") else { preconditionFailure("missing bot") }
        precondition(run.operation == "botRun" && run.network_allowed == false && run.permissions == "Bot read only")
        precondition(restarted.claimBot(now:due,mode:"Automatic",policy:"Auto") == nil)
        restarted.finishBot(run,EditResult(answer:"Note"),automatic:true)
        middle.loadBots()
        precondition(middle.bots.first?.messages.last?.answer == "Note")
        bot.paused = true
        precondition(middle.storeBot(bot))
        precondition(middle.claimBot(now:due,mode:"Automatic",policy:"Auto") == nil)
        precondition(middle.saveBots([]))
        print("Mid-sentence scheduling, bot persistence, scoped permissions and pause passed.")
        let sample = WorkbenchState(history:folder.appendingPathComponent("timer-test.json"))
        sample.start(root:"")
        let chat = sample.session
        let prompt = "schedule a task here every 5 minutes to say Hello World"
        precondition(sample.timerTool(prompt, now:now)?.contains("Scheduled in this chat") == true)
        precondition(sample.timerTool(prompt, now:now)?.contains("Already") == true)
        precondition(sample.claimScheduled(at:now.addingTimeInterval(299),mode:"Automatic",roles:[]) == nil)
        let tick = sample.claimScheduled(at:now.addingTimeInterval(300),mode:"Automatic",roles:[])
        precondition(tick?.chat == chat && tick?.request.instruction == "say Hello World")
        precondition(sample.active?.schedules?.first?.next == now.addingTimeInterval(600))
        print("Chat timer confirmation, duplicate suppression, five-minute delivery and next interval passed.")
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
        guard case .add(1,"say hello world") = TimerCommand.parse("schedule a task to run every 1 minute, and says hello world"),
              case .add(5,"say Hello World") = TimerCommand.parse("schedule a task here every 5 minutes to say Hello World"),
              case .add(120,"review logs") = TimerCommand.parse("Could you create a recurring reminder in this thread every 2 hours to review logs"),
              case .add(30,"send a summary") = TimerCommand.parse("Set up a timer to send a summary here every 30 minutes"),
              case .help = TimerCommand.parse("Schedule a task here every 10 minutes"),
              case .help = TimerCommand.parse("Schedule a task here every 2 months to review files") else {
            preconditionFailure("Chat-scoped scheduling")
        }
        precondition(TimerCommand.parse("Explain how to create a reminder every hour") == nil)
        precondition(TimerCommand.parse("Do not schedule a task here every minute to send a ping") == nil)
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

    @MainActor static func checkPictures() throws {
        let fm = FileManager.default
        let folder = fm.temporaryDirectory.appendingPathComponent(UUID().uuidString)
        try fm.createDirectory(at:folder,withIntermediateDirectories:true)
        defer { try? fm.removeItem(at:folder) }
        let history = folder.appendingPathComponent("history.json")
        let original = folder.appendingPathComponent("original.png")
        let moved = folder.appendingPathComponent("moved.png")
        let destination = folder.appendingPathComponent("download.png")
        let image = CGContext(data:nil,width:600,height:300,bitsPerComponent:8,bytesPerRow:0,
            space:CGColorSpaceCreateDeviceRGB(),bitmapInfo:CGImageAlphaInfo.noneSkipLast.rawValue)!.makeImage()!
        let data = NSBitmapImageRep(cgImage:image).representation(using:.png,properties:[:])!
        try data.write(to:original)
        let evidence = VisualEvidence(text:"",labels:[],thumbnail:image,bytes:data,original:original,format:"png")
        let state = WorkbenchState(history:history)
        state.start(root:"")
        state.add(EditTurn(prompt:"Old text turn",path:""))
        let saved = try ChatPicture.save(evidence,beside:history)
        state.add(EditTurn(prompt:"Describe this",path:"",picture:saved))
        let rendered = EditTurn(prompt:"Try a different style",path:"")
        state.add(rendered)
        state.complete(rendered.id,with:EditResult(image_prompt:"ink landscape",image_seed:12,answer:"A hillside."))
        precondition(state.persist())
        let restored = WorkbenchState(history:history)
        restored.restore(root:"")
        let chat = restored.active!
        precondition(chat.turns.first?.picture == nil)
        precondition(chat.chatHistory.last?.image_prompt == "ink landscape")
        let picture = chat.turns[1].picture!
        precondition(picture.locate(history) == original)
        try fm.moveItem(at:original,to:moved)
        precondition(picture.locate(history) == picture.file(history))
        precondition(picture.load(history,large:false) != nil)
        precondition(picture.load(history,large:true)?.width == 600)
        let stored = ChatGallery.Item(url:picture.file(history),title:picture.title,root:folder.path)
        let other = ChatGallery.Item(url:moved,title:"Second",root:folder.path)
        var gallery = ChatGallery([stored,other,stored],selected:other.url)!
        precondition(gallery.items.count == 2 && gallery.index == 1)
        gallery.move(1)
        precondition(gallery.current.url == moved)
        gallery.move(-1)
        gallery.move(-1)
        precondition(gallery.current.decode()?.width == 600)
        precondition(ChatGallery([],selected:moved) == nil)
        precondition(!ChatGallery.Item(url:moved,title:"Outside",root:folder.appendingPathComponent("Pictures").path).available)
        try picture.export(history,to:destination)
        let copy = try Data(contentsOf:destination)
        precondition(copy == data)
        restored.delete(chat)
        precondition(!fm.fileExists(atPath:picture.file(history).path))
        precondition(fm.fileExists(atPath:moved.path) && fm.fileExists(atPath:destination.path))
        precondition(!stored.available && other.available)
        print("Chat picture persistence, preview, locate, export and cleanup passed")
    }

    @MainActor static func checkArtifacts() throws {
        let dir = FileManager.default.temporaryDirectory.appendingPathComponent(UUID().uuidString)
        defer { try? FileManager.default.removeItem(at:dir) }
        let path = dir.appendingPathComponent("history.json")
        let state = WorkbenchState(history:path)
        state.start(root:"")
        let owner = state.session
        try FileManager.default.createDirectory(at:dir,withIntermediateDirectories:true)
        let manifest=dir.appendingPathComponent("coding-model.json")
        precondition(!RuntimeCheckpoint.inventory(dir).contains { $0.id=="2B" })
        try #"{"2B":{"path":"model-q35/2B","sha256":{"vocab.json":"digest"}}}"#.write(to:manifest,atomically:true,encoding:.utf8)
        let row=RuntimeCheckpoint.inventory(dir).first { $0.id=="2B" }
        precondition(row?.files.contains("model-q35/2B/vocab.json")==true)
        precondition(row?.files.contains("model-q35/2B/model.safetensors")==true)
        try #"{"2B":{"path":"../2B","sha256":{}}}"#.write(to:manifest,atomically:true,encoding:.utf8)
        precondition(!RuntimeCheckpoint.inventory(dir).contains { $0.id=="2B" })
        let task=ProjectTask(title:"Validate layout",milestone:"Release")
        var dependent=ProjectTask(title:"Submit",milestone:"Release",prerequisite:task.id)
        var circular=task
        circular.prerequisite=dependent.id
        do { try ProjectTask.validate([circular,dependent]);preconditionFailure("Accepted cycle") } catch is MediaFailure {}
        dependent.status = .doing
        do { try ProjectTask.validate([task,dependent]);preconditionFailure("Accepted blocked task") } catch is MediaFailure {}
        var complete=task
        complete.status = .done
        try ProjectTask.validate([complete,dependent])
        try state.updateTask(in:owner,from:nil,to:task)
        state.start(root:"")
        precondition(state.projectChats.count==1 && state.projectChats[0].id != owner)
        state.select(state.sessions.first(where:{$0.id==owner})!)
        let taskStore=WorkbenchState(history:path)
        taskStore.restore(root:"")
        precondition(taskStore.active?.projectTasks==[task])
        var doing=task
        doing.status = .doing
        try state.updateTask(in:owner,from:task,to:doing)
        do {
            try state.updateTask(in:owner,from:task,to:nil)
            preconditionFailure("Stale task deleted")
        } catch is MediaFailure {}
        try state.updateTask(in:owner,from:doing,to:nil)
        precondition(state.active?.projectTasks==nil)
        let draft = ArtifactDraft(title:"Example",format:"html",source:"<p>one</p>")
        let id = try state.saveArtifact(draft,owner:owner,target:nil,base:nil,label:"First")
        let first = state.selectedArtifact!.versions[0]
        var change = draft
        change.source = "<p>two</p>"
        try state.saveArtifact(change,owner:owner,target:id,base:first.id,label:"Edit")
        let second = state.selectedArtifact!.versions[1]
        do {
            try state.saveArtifact(draft,owner:owner,target:id,base:first.id,label:"Stale")
            preconditionFailure("Stale revision accepted")
        } catch {}
        try state.saveArtifact(first.load(path),owner:owner,target:id,base:second.id,label:"Restore")
        let loaded = WorkbenchState(history:path)
        loaded.restore(root:"")
        let versions = loaded.selectedArtifact!.versions
        let contents = try versions.map { try $0.load(path).source }
        precondition(contents == [draft.source,change.source,draft.source])
        precondition(ArtifactDraft.kind("Build me a dashboard from this CSV.",table:true) == "dashboard")
        precondition(ArtifactDraft.revision("Make it dark, add a monthly breakdown and export a PDF."))
        precondition(ArtifactDraft.kind("How do I build an HTML page?") == nil)
        precondition(ArtifactDraft.kind("Create a React website in this project") == nil)
        precondition(ArtifactDraft.kind("Create a static HTML print with a cargo ship illustration") == "html")
        precondition(ArtifactDraft.kind("Build an HTML print viewer using Cargo") == nil)
        precondition(ArtifactDraft.kind("Create an HTML illustration then run cargo test") == nil)
        let folder = dir.appendingPathComponent("project")
        try FileManager.default.createDirectory(at:folder,withIntermediateDirectories:true)
        loaded.sessions[0].root = folder.path
        let taken = folder.appendingPathComponent("example.html")
        try draft.source.write(to:taken,atomically:true,encoding:.utf8)
        try loaded.saveArtifact(draft,owner:owner,target:id,base:versions.last!.id,label:"Legacy",folder:folder.path)
        let entry = loaded.selectedArtifact!
        precondition(entry.name == "example-2.html")
        let file = folder.appendingPathComponent(entry.name!)
        precondition(ProjectIndex.read(folder.path).files.contains(entry.name!))
        let createdDiff = try GitChanges.newFileDiff(folder.path,path:entry.name!)
        precondition(createdDiff.contains("+<p>one</p>"))
        let quote = ReviewQuote(text:"Trail map",rect:CGRect(x:0.1,y:0.2,width:0.3,height:0.1))
        precondition(ReviewQuote.nearest([quote],to:CGPoint(x:0.13,y:0.25)) == "Trail map")
        precondition(ReviewQuote.nearest([quote],to:CGPoint(x:0.78,y:0.85)) == nil)
        let capture = NSImage(size:NSSize(width:32,height:16),flipped:false) { rect in
            NSColor.blue.setFill(); rect.fill(); return true
        }
        let empty = DesignReview(version:entry.versions.last!.id,digest:DesignReview.hash(draft.source),width:640,height:320)
        var review = empty
        review.notes = [.init(x:0.25,y:0.5,text:"Increase title contrast"),
                        .init(x:0.5,y:0.75,text:"Remove old copy")]
        try loaded.changeReview(owner:owner,artifact:id,from:empty,to:review,image:capture)
        let reopened = WorkbenchState(history:path)
        reopened.restore(root:folder.path)
        precondition(reopened.selectedArtifact?.reviews == [review])
        precondition(NSImage(contentsOf:review.url(path)) != nil)
        let before = review
        review.notes[1].resolved = true
        try loaded.changeReview(owner:owner,artifact:id,from:before,to:review,image:capture)
        do {
            try loaded.changeReview(owner:owner,artifact:id,from:before,to:empty,image:capture)
            preconditionFailure("Stale review accepted")
        } catch {}
        loaded.instruction = "Keep this draft"
        do {
            try loaded.draftReview(review,owner:owner,artifact:id)
            preconditionFailure("Overwrote existing draft")
        } catch {}
        precondition(loaded.instruction == "Keep this draft")
        loaded.instruction = ""
        try loaded.draftReview(review,owner:owner,artifact:id)
        precondition(ArtifactDraft.revision(loaded.instruction))
        let bound = try loaded.checkedReviewTarget(review,artifact:id)
        precondition(bound.id == loaded.reviewDrafts[owner]?.artifact)
        do {
            _ = try loaded.checkedReviewTarget(review,artifact:UUID())
            preconditionFailure("Cross-file draft accepted")
        } catch {}
        precondition(loaded.instruction.contains("Increase title contrast") && !loaded.instruction.contains("Remove old copy"))
        loaded.instruction = ""
        let external = "<p>outside edit</p>"
        try external.write(to:file,atomically:true,encoding:.utf8)
        let disk = try entry.readFile(in:folder.path)
        precondition(disk.source == external)
        do {
            try loaded.draftReview(review,owner:owner,artifact:id)
            preconditionFailure("Drafted against external changes")
        } catch {}
        precondition(loaded.instruction.isEmpty)
        do {
            try loaded.saveArtifact(change,owner:owner,target:id,base:entry.versions.last!.id,label:"Stale",folder:folder.path,expected:draft.source)
            fatalError("Overwrote an external edit")
        } catch is MediaFailure {}
        try loaded.saveArtifact(change,owner:owner,target:id,base:entry.versions.last!.id,label:"Update",folder:folder.path,expected:external)
        let git = Process()
        git.executableURL = URL(fileURLWithPath:"/usr/bin/git")
        git.arguments = ["init","-q",folder.path]
        try git.run()
        git.waitUntilExit()
        let changes = try GitChanges.entries(folder.path,scope:"Working tree")
        precondition(changes.filter { $0.path == entry.name! && $0.status == "New" }.count == 1)
        let updatedDiff = try GitChanges.diff(folder.path,scope:"Working tree",path:entry.name!)
        precondition(updatedDiff.contains("+"+change.source))
        let backup = try loaded.selectedArtifact!.versions.dropLast().last!.load(path)
        let updated = try entry.readFile(in:folder.path)
        precondition(backup.source == external && updated.source == change.source)
        try FileManager.default.removeItem(at:file)
        try FileManager.default.createSymbolicLink(at:file,withDestinationURL:taken)
        do {
            _ = try entry.readFile(in:folder.path)
            fatalError("Followed a symlink")
        } catch is MediaFailure {}
        loaded.delete(loaded.active!)
        precondition(FileManager.default.fileExists(atPath:file.path))
        precondition(!FileManager.default.fileExists(atPath:first.url(path).path))
        precondition(!FileManager.default.fileExists(atPath:review.url(path).path))
        print("Artifact review, PNG, draft protection, history, persistence and restore passed")
    }

    @MainActor static func checkSessionFolders() throws {
        let fm = FileManager.default
        let temp = fm.temporaryDirectory.resolvingSymlinksInPath().appendingPathComponent(UUID().uuidString)
        defer { try? fm.removeItem(at:temp) }
        let state = WorkbenchState(history:temp.appendingPathComponent("history.json"))
        func folder(_ id:UUID) throws -> URL {
            let url = state.sessionFolders.appendingPathComponent(id.uuidString)
            try fm.createDirectory(at:url,withIntermediateDirectories:true)
            try "Tackhammer test".write(to:url.appendingPathComponent("test.txt"),atomically:true,encoding:.utf8)
            return url
        }
        let external = temp.appendingPathComponent("external")
        try fm.createDirectory(at:external,withIntermediateDirectories:true)
        let primary = EditSession(root:"",customTitle:"Private")
        let archived = EditSession(root:"",customTitle:"Archive")
        let project = EditSession(root:external.path,customTitle:"Project")
        let owned = try folder(primary.id)
        let kept = try folder(archived.id)
        let orphan = try folder(UUID())
        let shared = try folder(UUID())
        let linked = EditSession(root:"",customTitle:"Linked",archived:true,outputs:[shared.appendingPathComponent("test.txt").path])
        try fm.createSymbolicLink(at:state.sessionFolders.appendingPathComponent(UUID().uuidString),withDestinationURL:external)
        try fm.createDirectory(at:state.sessionFolders.appendingPathComponent("not-a-session"),withIntermediateDirectories:true)
        state.sessions = [primary,archived,project,linked]
        state.select(primary)
        state.archive(archived)
        let rows = try state.unusedFolders()
        precondition(rows.count == 1 && rows[0].url.path == orphan.path)
        let blocked = try state.unusedFolders(extra:[orphan.path])
        precondition(blocked.isEmpty)
        try "changed".write(to:orphan.appendingPathComponent("new.txt"),atomically:true,encoding:.utf8)
        do {
            try state.trashFolder(rows[0])
            fatalError("Stale selection accepted")
        } catch is MediaFailure {}
        state.delete(project)
        precondition(fm.fileExists(atPath:external.path))
        if ProcessInfo.processInfo.environment["TACKHAMMER_TRASH_SMOKE"] == "1" {
            state.delete(primary)
            precondition(!fm.fileExists(atPath:owned.path),state.error ?? "Folder was not trashed")
            let fresh = try state.unusedFolders()
            precondition(fresh.count == 1)
            try state.trashFolder(fresh[0])
            precondition(!fm.fileExists(atPath:orphan.path))
            let count = try WorkbenchState().unusedFolders().count
            print("Real Trash test passed with disposable folders. Local review candidates:",count)
        }
        precondition(fm.fileExists(atPath:kept.path) && fm.fileExists(atPath:shared.path))
        try Data("invalid".utf8).write(to:state.history)
        do {
            _ = try state.unusedFolders()
            fatalError("Unreadable history accepted")
        } catch is DecodingError {}
        print("Archive, project, shared files, stale selection and cleanup checks passed")
    }

    @MainActor static func checkJobRestart() throws {
        let scratch=FileManager.default.temporaryDirectory.appendingPathComponent(UUID().uuidString)
        defer { try? FileManager.default.removeItem(at:scratch) }
        let journal=scratch.appendingPathComponent("chat.json")
        let originalState=WorkbenchState(history:journal)
        originalState.start(root:"")
        let started=EditTurn(prompt:"Monitor the run",path:"")
        originalState.add(started)
        let receipt=["server":"tracker","workflow":"monitor","job_id":"test-13"]
        precondition(!originalState.checkpointJob(receipt,owner:UUID(),turn:started.id,side:false))
        precondition(originalState.checkpointJob(["server":"tracker","workflow":"submitting"],owner:originalState.session,turn:started.id,side:false))
        let uncertain=WorkbenchState(history:journal)
        uncertain.restore(root:"")
        precondition(uncertain.active?.turns.last?.result?.interruptedJob==false)
        precondition(originalState.checkpointJob(receipt,owner:originalState.session,turn:started.id,side:false))
        let afterRestart=WorkbenchState(history:journal)
        afterRestart.restore(root:"")
        precondition(afterRestart.active?.turns.last?.result?.interruptedJob==true)
        precondition(afterRestart.active?.turns.last?.result?.mcp_receipt==receipt)
        afterRestart.complete(started.id,with:EditResult(answer:"Finished",route:"MCP"))
        let finalState=WorkbenchState(history:journal)
        finalState.restore(root:"")
        precondition(finalState.active?.turns.last?.result?.interruptedJob==nil)
        print("Job checkpoint, uncertain submission, restart and terminal cleanup passed.")
    }

    @MainActor static func checkProjectBoard() throws {
        let path=FileManager.default.temporaryDirectory.appendingPathComponent(UUID().uuidString)
        defer { try? FileManager.default.removeItem(at:path) }
        let state=WorkbenchState(history:path)
        state.start(root:"/projects/first")
        let owner=state.session
        let task=ProjectTask(title:"Build",milestone:"Launch")
        let next=ProjectTask(title:"Verify",milestone:"Launch",prerequisite:task.id)
        try state.updateTask(in:owner,from:nil,to:task)
        try state.updateTask(in:owner,from:nil,to:next)
        state.start(root:"/projects/second")
        let second=state.session
        let independent=ProjectTask(title:"Research",milestone:"Next")
        try state.updateTask(in:second,from:nil,to:independent)
        var moving=next
        moving.status = .doing
        do {try state.updateTask(in:owner,from:next,to:moving,acrossProjects:true);fatalError()} catch is MediaFailure {}
        var done=task
        done.status = .done
        try state.updateTask(in:owner,from:task,to:done,acrossProjects:true)
        try state.updateTask(in:owner,from:next,to:moving,acrossProjects:true)
        let fresh=WorkbenchState(history:path)
        fresh.restore(root:"/projects/second")
        precondition(fresh.sessions.first(where:{$0.id==owner})?.projectTasks==[moving,done])
        precondition(fresh.sessions.first(where:{$0.id==second})?.projectTasks==[independent])
    }

    @MainActor static func checkQueueUndo() throws {
        _ = NSApplication.shared
        let folder = FileManager.default.temporaryDirectory.appendingPathComponent(UUID().uuidString)
        try FileManager.default.createDirectory(at:folder,withIntermediateDirectories:true)
        defer { try? FileManager.default.removeItem(at:folder) }
        let history = folder.appendingPathComponent("history.json")
        let state = WorkbenchState(history:history)
        state.start(root:"")
        let owner = state.session
        state.busy = true
        let editor = ComposerTextView(frame:NSRect(x:0,y:0,width:300,height:60))
        editor.bindQueue(state)
        func undo() {
            let key = NSEvent.keyEvent(with:.keyDown,location:.zero,modifierFlags:.control,
                timestamp:0,windowNumber:0,context:nil,characters:"\u{1a}",charactersIgnoringModifiers:"z",
                isARepeat:false,keyCode:6)!
            editor.keyDown(with:key)
        }
        let text = "Change the title 🪴\nKeep the body."
        state.enqueue(text,owner:owner,fromComposer:true)
        undo()
        precondition(state.queued.isEmpty && state.instruction == text && editor.string == text)
        precondition(editor.selectedRange().location == (text as NSString).length)
        state.instruction = "New draft"
        editor.string = state.instruction
        for value in ["first","second","third"] { state.enqueue(value,owner:owner,fromComposer:true) }
        let items = state.queued
        state.removeFollowUp(items[1])
        precondition(state.queued.map(\.text) == ["first","third"])
        undo()
        precondition(state.queued.map(\.id) == items.map(\.id) && state.instruction == "New draft")
        let saved = try JSONDecoder().decode([EditSession].self,from:Data(contentsOf:history))
        precondition(saved.first?.pendingPlan?.map(\.id) == items.map(\.id))
        state.removeFollowUp(items[2])
        state.start(root:"")
        precondition(!state.undoFollowUp())
        state.select(state.sessions.first { $0.id == owner }!)
        editor.bindQueue(state)
        state.busy = false
        undo()
        precondition(state.queued.map(\.id) == items.map(\.id) && state.nextMessage() == nil)
        undo()
        precondition(state.instruction == "third\nNew draft")
        state.steering = state.queued.removeLast()
        _ = state.dequeue(0)
        precondition(!state.undoFollowUp() && state.queued.isEmpty)
        print("Control-Z restored drafts, queue order and plan IDs without replaying dispatched work")
    }

    @MainActor static func main() throws {
        try checkQueueUndo()
        try checkProjectBoard()
        try checkJobRestart()
        try checkSessionFolders()
        try checkArtifacts()
        let links = WorkbenchState()
        var origin = EditSession(root:"/one")
        var target = EditSession(root:"/one")
        let unrelated = EditSession(root:"/two")
        target.turns = [EditTurn(prompt:"Which design?",path:"",result:EditResult(memory_sources:[origin.id,unrelated.id]))]
        let restoredTarget = try JSONDecoder().decode(EditSession.self,from:JSONEncoder().encode(target))
        links.sessions = [origin,restoredTarget,unrelated]
        links.select(restoredTarget)
        precondition(links.memoryLinks().map { $0.id } == [origin.id])
        links.select(origin)
        precondition(links.memoryLinks().map { $0.id } == [target.id])
        precondition(links.memoryLinks(sources:[]).isEmpty)
        links.select(restoredTarget)
        origin.archived = true
        links.sessions = [origin,restoredTarget,unrelated]
        precondition(links.memoryLinks().isEmpty)
        precondition(InferenceSample(stage:"Decoding",tps:21.37).liveRate == "21.4 tok/s")
        precondition(InferenceSample(stage:"Decoding").liveRate == nil)
        precondition(InferenceSample(stage:"Response ready",tps:21.37).liveRate == nil)
        precondition(InferenceSample(stage:"Validating patch",tps:21.37).liveRate == nil)
        try checkPictures()
        try checkSchedules()
        var inspected = EditSession(root:"/project")
        let refs = (1...5).map { SourceReference(path:"src/part\($0).py", start:1, end:2) }
        inspected.turns = [EditTurn(prompt:"Find the parser", path:"",
                                   result:EditResult(answer:"See parser", sources:refs))]
        let encoded = try JSONEncoder().encode(inspected.chatHistory)
        let pairs = try JSONSerialization.jsonObject(with:encoded) as? [[String:Any]]
        precondition((pairs?.first?["source_paths"] as? [String]) == refs.prefix(4).map { $0.path })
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
        let sample = InferenceSample(stage:"Decoding",tokens:3,usage_input:25,usage_output:8)
        let live = RequestTokens(sample:sample)
        precondition(live.total == 33)
        precondition(RequestTokens(sample:sample,response:EditResult(route:"Stopped")) == live)
        let finished = RequestTokens(sample:sample,response:EditResult(usage_input:25,usage_output:11))
        precondition(finished.total == 36 && RequestTokens(sample:nil).total == 0)
        precondition(restoredUsage.current(adding:live.total,at:sunday,calendar:calendar).day == 50)
        precondition(restoredUsage.current(adding:finished.total,at:sunday,calendar:calendar).lifetime == 53)
        print("Live, stopped and completed token accounting passed")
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
        for (event, title) in [
            ("Refining the reply · Qwen3.5 2B", "Revising the reply"),
            ("Checking the reply against your request", "Checking the reply"),
            ("Comparing results and tradeoffs", "Comparing results"),
            ("Searching Bing", "Searching the web"),
            ("Researching a long private query", "Researching"),
            ("Context automatically compacted", "Thinking"),
            ("Waiting for approval · file", "Waiting for approval"),
            ("Writing email and formatting the draft", "Drafting an email"),
            ("Tests skipped · missing runtime", "Tests skipped"),
            ("Looking at video frame 3 of 50", "Reviewing the video"),
            ("Transcribing · 00:45 of 03:30", "Transcribing audio"),
            ("Reading Git status", "Checking Git"),
            ("Unknown worker · technical payload", "Working")
        ] { precondition(ActivitySummary.current(event) == title) }
        precondition(ActivitySummary.current("Loading RE5 · 6-bit") == "Preparing the image")
        precondition(ActivitySummary.current("Drawing · 2 of 5") == "Creating the image")
        precondition(ActivitySummary.current("Reading PDF section 7 of 12") == "Reading the PDF")
        precondition(ActivitySummary.current("Executing in online VM").contains("Internet on"))
        precondition(ActivitySummary.current("Waiting for your answer") == "Waiting for your answer")
        precondition(ActivitySummary.current("Verification failed") == "Verification failed")
        precondition(ActivitySummary.describe([],result:EditResult(image_seed:42)).title == "Created your picture")
        precondition(ActivitySummary.current("Starting · chat") == "Thinking")
        precondition(ActivitySummary.current("Running cargo test · offline Apple VM") == "Running commands offline")
        let plan = ["Plan · Check Git and run tests", "Preview only"]
        precondition(ActivitySummary.describe(plan,result:EditResult()).title == "Prepared a plan")
        var consoleReceipt = EditResult(verified:true, answer:"Created main.js in /tmp/example.\n\nVerified `node main.js` in the offline VM. Output follows.\n\n    hello world", route:"Project agent",outputs:["main.js"],created:["main.js"])
        precondition(consoleReceipt.hasDetails && consoleReceipt.visibleAnswer!.contains("hello world") && !consoleReceipt.visibleAnswer!.contains("/tmp"))
        consoleReceipt.error = "Verification failed"
        precondition(consoleReceipt.visibleAnswer == consoleReceipt.answer)
        let done = ["Checked Git status","Checked Git diff","Read file","Command exited · 0"]
        precondition(ActivitySummary.describe(done,result:EditResult()).title == "Ran commands")
        precondition(ActivitySummary.describe(done,result:EditResult(route:"Stopped")).title == "Stopped")
        precondition(ActivitySummary.describe(["Command exited · 1"],result:EditResult(verified:false)).title == "Check failed")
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
