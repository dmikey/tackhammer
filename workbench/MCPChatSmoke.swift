// Standalone test entry point. Build with the app sources excluding their @main.
import Foundation

@main struct MCPChatSmoke {
    static func checkFindingsPermit() async {
        let thread=UUID().uuidString
        let store=FindingsPermit(thread:thread,restore:nil)
        let ref=["thread":thread,"workflow":"metrics","session_id":"s1","server":"src","destination":"dst","target":"test"]
        await store.approve(.init(destination:"dst",team:"A",title:"Test",timing:"",writer:"create",digests:["writer":"v1","wait":"w","metrics":"m"]))
        await store.bind(ref)
        let restored=FindingsPermit(thread:thread,restore:ref)
        let again=FindingsPermit(thread:thread,restore:ref)
        let raw=#"{"name":"check","digest":"w","arguments":{"session_id":"s1","max_wait_seconds":20}}"#
        let ok=await restored.allows(raw,server:"src",tool:"check")
        let duplicate=await again.allows(raw,server:"src",tool:"check")
        let wrong=await restored.allows(raw.replacingOccurrences(of:"s1",with:"s2"),server:"src",tool:"check")
        let write=#"{"name":"create","verifiedFindings":true,"digest":"v1","arguments":{"team":"A","title":"Test","description":"Prediction target — test\n\nTraining finished. I matched the held-out score to the saved metrics.\n\nTackhammer ref: th-a1-0"}}"#
        let early=await restored.allows(write,server:"dst",tool:"create")
        let metrics=await restored.allows(#"{"name":"result","digest":"m","arguments":{"session_id":"s1","filename":"metrics.json","include_metadata":true,"include_previews":false}}"#,server:"src",tool:"result")
        let changed=await restored.allows(write.replacingOccurrences(of:"\"A\"",with:"\"B\""),server:"dst",tool:"create")
        let posted=await restored.allows(write,server:"dst",tool:"create")
        let replay=await restored.allows(write,server:"dst",tool:"create")
        precondition(ok && !duplicate && !wrong && !early && metrics && !changed && posted && !replay)
        print("Permit checks passed")
    }

    @MainActor static func main() async throws {
        await checkFindingsPermit()
        precondition(ArtifactDraft.wantsNodeServer("can make this powered by a nodejs backend?"))
        precondition(ArtifactDraft.wantsNodeServer("Serve this page with Node.js"))
        precondition(!ArtifactDraft.wantsNodeServer("Explain how to build a Node.js backend"))
        precondition(!ArtifactDraft.wantsNodeServer("Plan this Node backend and put it into Linear"))
        let runtime = Bundle.main.resourceURL!.appendingPathComponent("Runtime")
        let job = Bundle.main.bundleURL.deletingLastPathComponent()
        let fixture = job.appendingPathComponent("fixture.py").path
        let server = ServerBookmark(name:"Orchard",address:runtime.appendingPathComponent(".venv/bin/python").path,
                                    local:true,arguments:["-B",fixture])
        if CommandLine.arguments.contains("--restart-test") {
            let report=CommandLine.arguments.contains("--with-report")
            let tracker=ServerBookmark(name:"Atlas",address:server.address,local:true,arguments:["-B",fixture,"--tracker"])
            let journal=job.appendingPathComponent(report ? "report.json":"job.json")
            let restarting=FileManager.default.fileExists(atPath:journal.path)
            struct Saved:Codable {let tracker:ServerBookmark;let server:ServerBookmark;let ref:[String:String];let thread:String}
            let saved=restarting ? try JSONDecoder().decode(Saved.self,from:Data(contentsOf:journal)) : nil
            let thread=saved?.thread ?? UUID().uuidString
            var req=EditRequest(root:"",relative:"",instruction:restarting ? "Check status":(report ? "Call Orchard MCP queue_mosaic then create an Atlas ticket with the findings":"Call Orchard MCP queue_mosaic {}"),mode:"Automatic",needle:"",replacement:"",operation:"chat")
            req.session_id=thread
            req.permissions="Auto"
            req.network_allowed=true
            if let saved {
                req.recover_job=true
                req.mcp_context=saved.server.contextKey
                req.mcp_refs=[saved.ref]
                req.history=[ChatPair(user:"",assistant:"",response_state:"waiting")]
            }
            let response=try await Worker.shared.run(req,id:UUID(),runtime:runtime,telemetry:job.appendingPathComponent("metrics"),browser:nil,connections:[saved?.server ?? server, saved?.tracker ?? tracker],mcpAllowed:{true},checkpoint:{ ref in
                if ref["workflow"]=="monitor" {
                    let data=try! JSONEncoder().encode(Saved(tracker:tracker,server:saved?.server ?? server,ref:ref,thread:thread))
                    try! data.write(to:journal,options:.atomic)
                }
                return true
            },interaction:{ prompt in
                let choice=report ? "Approve task":"Allow and monitor"
                print(prompt.options)
                guard !restarting,prompt.mcp_review?.tool=="queue_mosaic",prompt.options.contains(choice) else {exit(24)}
                return choice
            },progress:{ event in
                print(event)
                if !restarting && event.hasPrefix("Monitoring the same run") {fflush(stdout);exit(77)}
            })
            print(response.answer ?? response.error ?? "missing")
            guard restarting,response.response_state=="verified",report || response.answer?.contains("Rendered 12 tiles.")==true else {exit(25)}
            print("Restart passed")
            return
        }
        let other = ServerBookmark(name:"Second",address:"https://unused.invalid",local:false,arguments:[])
        let scope="chat-a.create:sample"
        precondition(!server.chatGrant(scope))
        precondition(server.chatGrant(scope,remember:true))
        precondition(server.chatGrant(scope))
        precondition(!other.chatGrant(scope))
        precondition(!server.chatGrant("chat-b.create:sample"))
        server.revoke()
        precondition(!server.chatGrant(scope))
        let connections = ServerBookmark.decode(try JSONEncoder().encode([other,server]))
        final class Log { var prompts = [String]() }
        var subject: String?
        var records = [[String:String]]()
        func check(_ prompt:String, _ expected:String, _ count:Int, mode:String = "Ask first",
                   online:Bool = true, deny:Int = 0, side:Bool = false, remember:Bool = false) async throws {
            var request = EditRequest(root:"",relative:"",instruction:prompt,mode:"0.6B local",
                                      needle:"",replacement:"",operation:side ? "side":"chat")
            request.network_allowed = online
            request.permissions = mode
            request.mcp_context = side ? nil : subject
            request.mcp_refs = side ? [] : records
            let log = Log()
            let result = try await Worker.shared.run(request,id:UUID(),runtime:runtime,
                telemetry:job.appendingPathComponent("metrics"),browser:nil,connections:connections,
                mcpAllowed:{ true },checkpoint:{ _ in true },interaction:{ q in
                    log.prompts.append(q.question)
                    if q.question.contains("sum_fruit") {
                        guard let review=q.mcp_review, review.tool=="sum_fruit", review.fields.count==2,
                              !q.question.contains("{"), q.reviewID != nil else { exit(9) }
                    }
                    if prompt.contains("start_harvest") {
                        guard q.options.contains("Allow and monitor"),log.prompts.count==1 else { exit(12) }
                        return "Allow and monitor"
                    }
                    if remember {
                        guard q.options.contains("Always allow") else { exit(2) }
                        return "Always allow"
                    }
                    return log.prompts.count == deny ? nil : "Allow once"
                },progress:{ print($0) })
            let restored = try JSONDecoder().decode(EditResult.self,from:JSONEncoder().encode(result))
            if prompt.contains("open_job") {
                guard let card=restored.mcp_card, card.items.first?.destination?.host=="orchard.example",
                      card.items.first?.title=="Orchard run", card.details.contains("session_id"),
                      restored.answer?.contains("session_id")==false else { exit(10) }
            }
            if !side { subject = restored.mcp_context }
            if let record = restored.mcp_receipt { records.append(record) }
            let text = result.error ?? result.answer ?? ""
            print(prompt,log.prompts.count,text.prefix(350))
            guard log.prompts.count == count, text.contains(expected), !text.contains("TOOL_QUERY"),
                  count < 2 || log.prompts.last?.contains("sum_fruit") == true else { exit(1) }
        }
        try await check("Do you have access to the Orchard MCP/","Yes, I can use Orchard.",1)
        try await check("What tools can you use?","9 tools",1)
        try await check("List them all","sum_fruit",0,mode:"Auto")
        try await check("How many are there?","9 tools",0,mode:"Auto")
        try await check("List Orchard MCP tools","Skipped",1,deny:1)
        try await check("List Orchard MCP tools","disabled",0,mode:"Preview only")
        try await check("List Orchard MCP tools","disabled",0,online:false)
        let exact = #"Call Orchard MCP sum_fruit {"a":15,"b":18}"#
        try await check("can you use the Orchard mcp?","Yes, I can use Orchard.",0,mode:"Auto")
        try await check(exact,"Skipped",2,deny:2)
        try await check(exact,"33",0,mode:"Auto")
        try await check(exact,"33",2,remember:true)
        try await check(exact,"33",0)
        try await check(exact,"disabled",0,mode:"Preview only")
        server.revoke()
        try await check(exact,"33",2,side:true)
        try await check("Use Orchard MCP to add 15 and 18","33",2)
        try await check("Call Orchard MCP open_job {}","work-482",1,mode:"Auto")
        guard records.last?["session_id"] == "work-482" else { exit(3) }
        try await check("Call Orchard MCP job_status for that session","job found",1,mode:"Auto")
        try await check("Call Orchard MCP job_status {}","No tool ran",0,mode:"Auto",side:true)
        try await check("Call Orchard MCP start_harvest {}","Packed 37 crates",1,mode:"Auto")
        let steps=try String(contentsOf:job.appendingPathComponent("harvest"),encoding:.utf8)
        guard steps=="start\nwait\nwait\nresult\n" else { exit(13) }
        print("MCP chat smoke passed")
    }
}
