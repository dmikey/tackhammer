import SwiftUI
import AppKit
import CryptoKit

struct MCPResult: Codable, Sendable {
    struct Item: Codable, Sendable {
        let title, reference, subtitle, metadata, status:String
        let url:String?
        var destination:URL? {
            guard let url, let value=URL(string:url), value.scheme=="https",
                  value.host?.isEmpty==false, value.user==nil, value.password==nil else { return nil }
            return value
        }
    }
    let server, action, details:String
    let items:[Item]
    let remaining:Int
}

struct MCPResultCard: View {
    let result:MCPResult
    private final class Disclosure:ObservableObject {
        @Published var expanded=false
        var tested=false
        @MainActor static var didCheck=false
    }
    @StateObject private var disclosure=Disclosure()
    let canOpen:Bool
    let open:(URL)->Void
    var body:some View {
        VStack(alignment:.leading,spacing:0) {
            HStack(spacing:7) {
                Image(systemName:"square.stack.3d.up").foregroundStyle(TackPalette.action)
                Text(verbatim:result.server).fontWeight(.semibold)
                Text(verbatim:"·  "+result.action).foregroundStyle(.secondary).lineLimit(1)
            }.font(.callout).padding(.horizontal,14).padding(.vertical,10)
            ForEach(result.items.indices,id:\.self) { index in
                Divider()
                let item=result.items[index]
                if let url=item.destination {
                    Button { open(url) } label: { row(item) }
                        .buttonStyle(RecordButton()).disabled(!canOpen)
                        .help(canOpen ? "Open in Tackhammer · "+url.absoluteString : "Available when online and idle")
                        .accessibilityHint("Open in the side browser")
                        .contextMenu {
                            Button("Copy link") {
                                NSPasteboard.general.clearContents()
                                NSPasteboard.general.setString(url.absoluteString,forType:.string)
                            }
                        }
                } else {
                    Button { disclosure.expanded.toggle() } label: {
                        HStack { row(item); Spacer(); Image(systemName:disclosure.expanded ? "chevron.up":"chevron.down").padding(.trailing,14) }
                    }.buttonStyle(RecordButton()).accessibilityHint("Toggle technical details")
                }
            }
            Divider()
            DisclosureGroup(result.remaining>0 ? "Technical details · \(result.remaining) more" : "Technical details",isExpanded:$disclosure.expanded) {
                ScrollView {
                    Text(verbatim:result.details).onAppear {
                        if disclosure.tested { print("MCP disclosure rendered"); fflush(stdout) }
                    }.font(.system(.caption,design:.monospaced))
                        .textSelection(.enabled).fixedSize(horizontal:false,vertical:true)
                        .frame(maxWidth:.infinity,alignment:.leading)
                }.frame(maxHeight:220).fixedSize(horizontal:false,vertical:true).padding(.top,8)
            }.font(.callout).foregroundStyle(.secondary).padding(.horizontal,14).padding(.vertical,10)
        }.frame(maxWidth:560,alignment:.leading)
            .background(.primary.opacity(0.027),in:RoundedRectangle(cornerRadius:14))
            .overlay(RoundedRectangle(cornerRadius:14).strokeBorder(.primary.opacity(0.12)))
            .task(id:canOpen) {
                guard canOpen, CommandLine.arguments.contains("--verify-mcp-cards"),
                      !Disclosure.didCheck, !disclosure.tested, !disclosure.expanded, result.server=="Kody",
                      result.action=="Packages", !result.details.isEmpty,
                      let url=result.items.first?.destination, url.host=="kody.codes" else {return}
                Disclosure.didCheck=true
                disclosure.tested=true
                print("MCP card rendered · collapsed · link enabled"); fflush(stdout)
                disclosure.expanded=true
                try? await Task.sleep(for:.milliseconds(750))
                disclosure.expanded=false
                print("MCP disclosure collapsed"); fflush(stdout)
            }
    }
    private func row(_ item:MCPResult.Item)->some View {
        VStack(alignment:.leading,spacing:6) {
            if !item.reference.isEmpty || !item.status.isEmpty || item.destination != nil {
                HStack(spacing:8) {
                    if !item.reference.isEmpty {
                        Text(verbatim:item.reference).fontWeight(.semibold).lineLimit(1)
                    }
                    if !item.status.isEmpty {
                        Text(verbatim:item.status).lineLimit(1).padding(.horizontal,7).padding(.vertical,3)
                            .background(.primary.opacity(0.07),in:Capsule())
                    }
                    Spacer(minLength:0)
                    if let url=item.destination {
                        Text(verbatim:url.host ?? "").lineLimit(1).truncationMode(.middle)
                        Image(systemName:"arrow.up.right")
                    }
                }.font(.caption).foregroundStyle(.secondary)
            }
            Text(verbatim:item.title).font(.headline).lineLimit(2).fixedSize(horizontal:false,vertical:true)
            if !item.subtitle.isEmpty {
                Text(verbatim:item.subtitle).font(.callout).foregroundStyle(.secondary).lineLimit(2)
            }
            if !item.metadata.isEmpty {
                Text(verbatim:item.metadata).font(.caption).foregroundStyle(.secondary).lineLimit(1)
            }
        }.padding(14).frame(maxWidth:.infinity,alignment:.leading).contentShape(Rectangle())
    }
    private struct RecordButton:ButtonStyle {
        private final class Hover:ObservableObject { @Published var active=false }
        @StateObject private var hover=Hover()
        func makeBody(configuration:Configuration)->some View {
            configuration.label.background(TackPalette.action.opacity(configuration.isPressed ? 0.16 : hover.active ? 0.08 : 0))
                .onHover { hover.active=$0 }
        }
    }
}

struct MCPReview: Decodable, Sendable {
    struct Field: Decodable, Sendable { let label, value:String }
    let title, tool, details, target:String
    let fields:[Field]
    struct TaskScope: Decodable, Sendable {
        let checks:[String:String]
        let handle:String?
        let digest:String
    }
    let task:TaskScope?
    let repeatLabel:String?
}

// Session-specific tool permissions never go to disk.
private final class ChatGrants: @unchecked Sendable {
    static let shared = ChatGrants()
    private let lock = NSLock()
    private var grants:[String:Set<String>] = [:]
    func allowed(_ server:String, _ key:String, remember:Bool = false) -> Bool {
        lock.withLock {
            if remember { grants[server,default:[]].insert(key) }
            return grants[server]?.contains(key) == true
        }
    }
    func clear(_ session:UUID) {
        lock.withLock {
            for server in Array(grants.keys) {
                grants[server] = grants[server]?.filter { !$0.hasPrefix(session.uuidString+".") }
            }
        }
    }
    func reset(_ server:String) {
        lock.withLock { grants[server] = nil }
    }
}

// Constructed once per foreground worker invocation. No grants on disk or in prompts.
// A reviewed workflow can survive one interruption. Consume the recovery copy
// before executing any more steps. Never store a reusable server grant.
actor FindingsPermit {
    struct Plan:Codable,Sendable {
        let destination,team,title,timing,writer:String
        let digests:[String:String]
    }
    struct Stored:Codable {
        let expires:Date
        let record:[String:String]
        let plan:Plan
    }
    struct Call:Decodable {
        let name,digest:String
        let findingsPlan:Plan?
        let verifiedFindings:Bool?
    }
    private var proposal:Plan?
    private var active:Stored?
    private var checked=false
    private var answered=false
    private let thread:String
    private let key:String
    init(thread:String, restore:[String:String]?) {
        self.thread=thread
        key="tackhammer.findings."+thread
        if let ref=restore, ref["thread"]==thread,["metrics","monitor"].contains(ref["workflow"]),
           let raw=UserDefaults.standard.data(forKey:key),
           let stored=try? JSONDecoder().decode(Stored.self,from:raw),
           stored.record==ref,stored.expires>Date() {
            active=stored
            UserDefaults.standard.removeObject(forKey:key)
            UserDefaults.standard.synchronize()
        }
    }
    func clear() {
        guard active != nil || proposal != nil else {return}
        proposal=nil
        active=nil
        UserDefaults.standard.removeObject(forKey:key)
    }
    func bind(_ record:[String:String]) {
        guard let plan=proposal, record["thread"]==thread,["metrics","monitor"].contains(record["workflow"]),
              (record["workflow"]=="monitor" || record["session_id"] != nil),record["destination"]==plan.destination else {return}
        proposal=nil
        let stored=Stored(expires:Date().addingTimeInterval(900),record:record,plan:plan)
        active=stored
        UserDefaults.standard.set(try? JSONEncoder().encode(stored),forKey:key)
        UserDefaults.standard.synchronize()
    }
    func approve(_ plan:Plan) { proposal=plan }
    func allows(_ raw:String, server:String, tool:String) -> Bool {
        guard let grant=active, grant.expires>Date(),
              let call=try? JSONDecoder().decode(Call.self,from:Data(raw.utf8)),call.name==tool,
              let obj=try? JSONSerialization.jsonObject(with:Data(raw.utf8)) as? [String:Any],
              let args=obj["arguments"] as? [String:Any] else {return false}
        let plan=grant.plan
        let generic=grant.record["workflow"]=="monitor"
        let prefix=generic ? "Verified job result — "+(grant.record["target"] ?? "")+"\n\nI confirmed completion and checked the saved result. " :
            "Prediction target — "+(grant.record["target"] ?? "")+"\n\nTraining finished. I matched the held-out score to the saved metrics."
        if server==plan.destination,tool==plan.writer,call.digest==plan.digests["writer"],
           call.verifiedFindings==true,(generic || checked),args.count==3,
           args["team"] as? String==plan.team,args["title"] as? String==plan.title,
           let body=args["description"] as? String,body.count<2400,
           body.hasPrefix(prefix),
           body.range(of:"Tackhammer ref: th-[a-f0-9]+-0$",options:.regularExpression) != nil {
            clear()
            UserDefaults.standard.synchronize()
            return true
        }
        guard server==grant.record["server"],let sid=grant.record["session_id"],
              args["session_id"] as? String==sid,let role=plan.digests.first(where:{$0.value==call.digest})?.key else {return false}
        switch role {
        case "wait","status":
            return args.count==2 && [1,20].contains(args["max_wait_seconds"] as? Int ?? -1)
        case "metrics":
            guard args.count==4,args["filename"] as? String=="metrics.json",
                  args["include_metadata"] as? Bool==true,args["include_previews"] as? Bool==false else {return false}
            checked=true
            return true
        case "question":return args.count==1
        case "answer":
            guard !answered, args.count==3,!plan.timing.isEmpty,args["response"] as? String==plan.timing,
                  let fp=args["expected_decision_fingerprint"] as? String,
                  fp.range(of:"^[a-f0-9]{64}$",options:.regularExpression) != nil else {return false}
            answered=true
            return true
        default:return false
        }
    }
}

actor TaskReads {
    private struct Grant: Codable {
        let server,handle:String
        let checks:[String:String]
        let expires:Date
        func matches(_ record:[String:String]) -> Bool {
            guard record["server"]==server, let split=handle.firstIndex(of:":"),
                  ["metrics","monitor"].contains(record["workflow"]) else { return false }
            return record[String(handle[..<split])]==String(handle[handle.index(after:split)...])
        }
    }
    private struct Saved:Codable {
        let record:[String:String]
        let grant:Grant
    }
    private let key:String?
    private var pending:MCPReview.TaskScope?
    private var grant:Grant?
    private var restored=false
    private var persisted=false
    init(thread:String?,restore:[String:String]?) {
        key=thread.flatMap { $0.isEmpty ? nil : "tackhammer.taskReads."+$0 }
        // Only the serial foreground chat worker can consume a checkpoint.
        if let key,let restore,let raw=UserDefaults.standard.data(forKey:key),
           let saved=try? JSONDecoder().decode(Saved.self,from:raw), saved.record==restore {
            UserDefaults.standard.removeObject(forKey:key)
            UserDefaults.standard.synchronize()
            restored=true
            if saved.grant.expires>Date(),saved.grant.matches(restore) {grant=saved.grant}
        }
    }
    func reset() {
        if persisted, let key { UserDefaults.standard.removeObject(forKey:key) }
        grant=nil; pending=nil; persisted=false
    }
    func approve(_ scope:MCPReview.TaskScope) { reset();pending=scope }
    func bind(_ server:String, _ result:String) {
        guard let scope=pending else { return }
        pending=nil
        guard let data=try? JSONSerialization.jsonObject(with:Data(result.utf8)) as? [String:Any],
              data["failed"] as? Bool == false, let handle=data["taskHandle"] as? String,
              scope.handle == nil || scope.handle == handle else { return }
        grant=Grant(server:server,handle:handle,checks:scope.checks,expires:Date().addingTimeInterval(900))
    }
    func checkpoint(_ record:[String:String]) {
        guard !restored,let key,let grant,grant.matches(record),grant.expires>Date(),
              let data=try? JSONEncoder().encode(Saved(record:record,grant:grant)) else {return}
        UserDefaults.standard.set(data,forKey:key)
        persisted=true
        UserDefaults.standard.synchronize()
    }
    func covers(_ server:String, _ review:MCPReview) -> Bool {
        guard let grant,let scope=review.task else {return false}
        return grant.server==server && scope.handle==grant.handle &&
            grant.checks[review.tool]==scope.digest && Date()<grant.expires
    }
}

struct MCPApprovalCard: View {
    let review:MCPReview
    let origin:String
    let workflow:String?
    let taskAllowed:Bool
    let rememberLabel:String?
    var sessionAllowed=false
    let reply:(String?)->Void
    private final class Selection:ObservableObject {
        @Published var remember=false
    }
    @StateObject private var selection=Selection()

    var body:some View {
        VStack(alignment:.leading,spacing:12) {
            HStack(spacing:8) {
                Image(systemName:"checkmark.shield").foregroundStyle(TackPalette.action)
                Text(verbatim:review.title).font(.headline)
                Spacer()
                Text(verbatim:origin).font(.callout).foregroundStyle(.secondary).lineLimit(1)
                    .truncationMode(.middle).help(review.target)
            }
            Divider()
            ScrollView {
                VStack(alignment:.leading,spacing:10) {
                    ForEach(review.fields.indices,id:\.self) { index in
                        let field=review.fields[index]
                        HStack(alignment:.firstTextBaseline,spacing:12) {
                            Text(verbatim:field.label).foregroundStyle(.secondary)
                                .frame(width:88,alignment:.leading)
                            Text(verbatim:field.value)
                                .fontWeight(field.label=="Title" ? .semibold : .regular)
                                .fixedSize(horizontal:false,vertical:true)
                                .frame(maxWidth:.infinity,alignment:.leading)
                        }
                    }
                    DisclosureGroup("Technical details") {
                        VStack(alignment:.leading,spacing:5) {
                            Text(verbatim:review.target)
                            Text(verbatim:review.details)
                        }.font(.system(.caption,design:.monospaced))
                            .frame(maxWidth:.infinity,alignment:.leading)
                    }.font(.callout).foregroundStyle(.secondary)
                }.textSelection(.enabled).padding(.trailing,6)
            }.frame(maxHeight:192).fixedSize(horizontal:false,vertical:true).scrollBounceBehavior(.basedOnSize)
            if let workflow {
                Text(verbatim:workflow).font(.callout).fixedSize(horizontal:false,vertical:true)
            }
            if taskAllowed, let scope=review.task {
                DisclosureGroup("Monitor this job for 15 minutes, including one restart") {
                    Text(verbatim:scope.checks.keys.sorted().joined(separator:", ")).font(.caption)
                }.font(.callout)
            }
            if sessionAllowed && !selection.remember {
                Button(ServerBookmark.sessionOption) { reply(ServerBookmark.sessionOption) }
                    .help(review.repeatLabel ?? "Allow this operation on this connection in this chat until Tackhammer quits. Reset in Permissions.")
            }
            if let rememberLabel {
                Toggle(WebPermissions.everywhere + " · " + rememberLabel,isOn:$selection.remember).toggleStyle(.checkbox).font(.callout)
                    .help("Reset approvals in Settings → MCP Servers → Installed.")
            }
            HStack {
                Spacer()
                Button("Cancel") { reply(nil) }.keyboardShortcut(.cancelAction)
                if workflow != nil && !selection.remember {
                    Button("Approve task") { reply("Approve task") }
                }
                if taskAllowed && !selection.remember {
                    Button("Allow and monitor") { reply("Allow and monitor") }
                }
                Button(confirmation) { reply(selection.remember && rememberLabel != nil ? "Always allow" : "Allow once") }
                    .buttonStyle(.borderedProminent)
            }
        }.padding(16).frame(maxWidth:.infinity)
            .background(.regularMaterial,in:RoundedRectangle(cornerRadius:18))
            .overlay(RoundedRectangle(cornerRadius:18).strokeBorder(.primary.opacity(0.12)))
    }
    private var confirmation:String {
        if review.title=="Create issue" || review.title=="Update issue" { return review.title }
        return selection.remember ? "Allow" : "Allow once"
    }
}

struct ServerBookmark: Codable, Identifiable {
    var id = UUID()
    var name: String
    var address: String
    var local: Bool
    var arguments: [String]

    static func decode(_ data:Data?) -> [ServerBookmark] {
        (try? JSONDecoder().decode([ServerBookmark].self,from:data ?? Data())) ?? []
    }

    // Privileges follow the saved identity and exact transport, never a display name.
    func matchesCommand(_ text:String) -> Bool {
        let parts = text.split(separator:" ",maxSplits:3)
        guard parts.count >= 3, parts[0] == "/mcp", (try? command()) != nil else { return false }
        if !local { return parts[1] == address }
        struct Launch: Decodable { let command:String; let args:[String]; let request:String }
        guard parts[1] == "stdio", parts.count == 4,
              let config = try? JSONDecoder().decode(Launch.self,from:Data(parts[3].utf8)) else { return false }
        guard config.command == address && config.args == arguments else { return false }
        let data = try? JSONSerialization.data(withJSONObject:["command":address,"args":arguments,"request":config.request] as [String:Any],options:[.withoutEscapingSlashes,.sortedKeys])
        return data == Data(parts[3].utf8)
    }

    var contextKey:String {
        let transport = (try? command()) ?? ""
        return id.uuidString + "." + Data(SHA256.hash(data:Data(transport.utf8))).base64EncodedString()
    }
    private var grantKey:String { "tackhammer.mcp.grants." + id.uuidString }
    func grant(_ scope:String, remember:Bool = false) -> Bool {
        guard let transport = try? command() else { return false }
        let key = Data(SHA256.hash(data:Data((transport+"\n"+scope).utf8))).base64EncodedString()
        var grants = UserDefaults.standard.stringArray(forKey:grantKey) ?? []
        if grants.contains(key) { return true }
        if remember {
            grants.append(key)
            UserDefaults.standard.set(grants,forKey:grantKey)
        }
        return remember
    }
    static let sessionOption="Always allow for this session"
    static func clearSession(_ id:UUID) { ChatGrants.shared.clear(id) }
    static func sessionKey(_ request:EditRequest, scope:String, repeatable:Bool) -> String? {
        guard request.operation=="mcp", request.scheduled_delivery != true,
              request.network_allowed==true, ["Auto","Ask first"].contains(request.permissions ?? ""),
              let session=request.session_id.flatMap(UUID.init(uuidString:)) else { return nil }
        let read=scope=="discovery" || scope.hasPrefix("read:") || scope.hasPrefix("review:")
        let create=request.mcp_agent != nil && scope.hasPrefix("create:") && repeatable && request.permissions=="Auto"
        guard read || create else { return nil }
        return session.uuidString+"."+scope
    }
    func chatGrant(_ key:String,remember:Bool=false) -> Bool {
        ChatGrants.shared.allowed(contextKey,key,remember:remember)
    }
    func resetChatGrants() { ChatGrants.shared.reset(contextKey) }
    func revoke() {
        UserDefaults.standard.set(UUID().uuidString,forKey:"bot.epoch."+id.uuidString)
        resetChatGrants()
        UserDefaults.standard.removeObject(forKey:grantKey)
    }

    func command(tool: String = "", input: String = "{}") throws -> String {
        guard !name.isEmpty else { throw Problem("Give the server a name.") }
        var request = ""
        if !tool.isEmpty {
            guard !tool.contains(where: { $0.isWhitespace }),
                  let object = try JSONSerialization.jsonObject(with:Data(input.utf8)) as? [String:Any] else {
                throw Problem("Enter a tool name and a JSON object.")
            }
            request = tool + " " + String(decoding:try JSONSerialization.data(withJSONObject:object),as:UTF8.self)
        }
        let action = tool.isEmpty ? "tools" : "call"
        if local {
            guard address.hasPrefix("/"), FileManager.default.isExecutableFile(atPath:address),
                  (try? URL(fileURLWithPath:address).resourceValues(forKeys:[.isRegularFileKey]).isRegularFile) == true
            else { throw Problem("Select an executable file on this Mac.") }
            let config: [String:Any] = ["command":address,"args":arguments,"request":request]
            let data = try JSONSerialization.data(withJSONObject:config,options:[.withoutEscapingSlashes,.sortedKeys])
            return "/mcp stdio " + action + " " + String(decoding:data,as:UTF8.self)
        }
        guard let url = URLComponents(string:address), let host = url.host, !host.isEmpty,
              url.user == nil, url.password == nil, url.fragment == nil,
              url.query == nil || address.wholeMatch(of: #/https:\/\/kody\.codes\/mcp\?org=[a-z0-9][a-z0-9-]{0,63}/#) != nil,
              !address.contains(where: { $0.isWhitespace || $0.isNewline }),
              url.scheme == "https" || (url.scheme == "http" && ["localhost","127.0.0.1","[::1]"].contains(host))
        else { throw Problem("Use HTTPS or local HTTP. Leave out credentials, queries and fragments.") }
        return "/mcp " + address + " " + action + (request.isEmpty ? "" : " " + request)
    }

    struct Problem: LocalizedError {
        let errorDescription:String?
        init(_ text:String) { errorDescription = text }
    }
}

// The shipped catalog is separate from user bookmarks. A display name alone
// cannot confer official status on an arbitrary server.
struct MCPRegistry: Decodable {
    struct Report: Decodable { let status:String; let tools:[String]; let skillSummary:String? }
    struct Skill: Decodable { let name:String }
    struct Entry: Decodable, Identifiable {
        let skills:[Skill]?
        let id, name, icon, summary, address: String
        let requiredTools: [String]
        var bookmark: ServerBookmark { ServerBookmark(name:name,address:address,local:false,arguments:[]) }
        var skillCount: Int { skills?.count ?? 0 }
        var updateCommand: String { "/mcp " + address + " update-skills " + id }
        var testCommand: String { "/mcp " + address + " test " + id }
        func matches(_ server:ServerBookmark) -> Bool {
            !server.local && address == server.address
        }
        func searchable(_ search:String) -> Bool {
            search.isEmpty || [name,summary,address].joined(separator:" ").localizedCaseInsensitiveContains(search)
        }
    }
    let version:Int
    let servers:[Entry]

    static func read(_ runtime:URL) throws -> [Entry] {
        let file=runtime.appendingPathComponent("workbench/mcp-registry.json")
        let catalog=try JSONDecoder().decode(Self.self,from:Data(contentsOf:file))
        guard catalog.version==1, !catalog.servers.isEmpty,
              Set(catalog.servers.map(\.id)).count==catalog.servers.count,
              Set(catalog.servers.map(\.address)).count==catalog.servers.count else {
            throw ServerBookmark.Problem("Invalid MCP registry.")
        }
        for entry in catalog.servers {
            guard entry.address.hasPrefix("https://"), !entry.requiredTools.isEmpty,
                  entry.id.range(of:"^[a-z0-9-]+$",options:.regularExpression) != nil else {
                throw ServerBookmark.Problem("Invalid official MCP server.")
            }
            _ = try entry.bookmark.command()
        }
        return catalog.servers
    }
}

// The public directory supplies untrusted metadata only. Never launch packages,
// substitute URL templates, collect custom headers or inherit official skills.
enum MCPDirectory {
    struct Page: Decodable {
        struct Metadata: Decodable { let nextCursor:String? }
        struct Listing: Decodable {
            struct Status: Decodable { let status:String; let isLatest:Bool }
            struct Server: Decodable {
                struct Remote: Decodable { let type:String; let url:String; let headers:[Header]?
                    struct Header: Decodable { let isRequired:Bool? }
                }
                let name:String
                let description:String?
                let remotes:[Remote]?
            }
            let server:Server
            let _meta:[String:Status]
        }
        let servers:[Listing]
        let metadata:Metadata
    }
    struct Result:Identifiable {
        let name:String, summary:String, address:String
        var id:String { address }
        var bookmark:ServerBookmark { ServerBookmark(name:name,address:address,local:false,arguments:[]) }
    }
    static func decode(_ data:Data) throws -> ([Result],String?) {
        let page=try JSONDecoder().decode(Page.self,from:data)
        var items=[Result]()
        var seen=Set<String>()
        for entry in page.servers {
            guard let info=entry._meta["io.modelcontextprotocol.registry/official"],
                  info.status=="active", info.isLatest,
                  entry.server.name.range(of:"^[A-Za-z0-9._-]+/[A-Za-z0-9._-]+$",options:.regularExpression) != nil else { continue }
            for remote in entry.server.remotes ?? [] {
                let url=remote.url
                guard remote.type=="streamable-http", !(remote.headers ?? []).contains(where:{$0.isRequired == true}),
                      url.count<=1024, url.hasPrefix("https://"), !url.contains("{"), !url.contains("}"), !url.contains("\\"),
                      let host=URLComponents(string:url)?.host?.lowercased(),
                      host.range(of:"^[a-z0-9-]+(\\.[a-z0-9-]+)*\\.[a-z]{2,}$",options:.regularExpression) != nil,
                      !host.hasSuffix(".local"), !host.hasSuffix(".localhost"), seen.insert(url).inserted else { continue }
                let item=Result(name:entry.server.name,summary:String((entry.server.description ?? "").prefix(200)),address:url)
                if (try? item.bookmark.command()) != nil { items.append(item) }
            }
        }
        return (items,page.metadata.nextCursor)
    }
    static func search(_ query:String,cursor:String?) async throws -> ([Result],String?) {
        var parts=URLComponents(string:"https://registry.modelcontextprotocol.io/v0.1/servers")!
        var fields=[URLQueryItem(name:"version",value:"latest"),URLQueryItem(name:"limit",value:"40")]
        if !query.isEmpty { fields.append(URLQueryItem(name:"search",value:query)) }
        if let cursor { fields.append(URLQueryItem(name:"cursor",value:cursor)) }
        parts.queryItems=fields
        var request=URLRequest(url:parts.url!,timeoutInterval:15)
        request.setValue("application/json",forHTTPHeaderField:"Accept")
        let session=URLSession(configuration:.ephemeral)
        defer { session.invalidateAndCancel() }
        let (stream,response)=try await session.bytes(for:request)
        guard let http=response as? HTTPURLResponse, http.statusCode==200,
              http.url?.host==parts.host, http.url?.scheme=="https" else { throw URLError(.badServerResponse) }
        var data=Data()
        for try await byte in stream {
            guard data.count<2_000_000 else { throw URLError(.dataLengthExceedsMaximum) }
            data.append(byte)
        }
        return try decode(data)
    }
}

final class ExtensionForm: ObservableObject {
    @Published var tools:[String:[String]] = [:]
    @Published var receipts:[String:String] = [:]
    @Published var catalog:[MCPRegistry.Entry] = []
    @Published var tab="Official"
    @Published var query=""
    var lastQuery=""
    @Published var results=[MCPDirectory.Result]()
    @Published var review:MCPDirectory.Result?
    @Published var cursor:String?
    @Published var directoryMessage:String?
    @Published var loading=false
    var fetch:Task<Void,Never>?
    @Published var search = ""
    @Published var adding = false
    @Published var name = ""
    @Published var address = ""
    @Published var local = false
    @Published var arguments = ""
    @Published var selected: UUID?
    @Published var tool = ""
    @Published var input = "{}"
    @Published var error = ""
    @Published var profiles: [URL] = []

    func reload() {
        let base = FileManager.default.homeDirectoryForCurrentUser.appendingPathComponent("Library/Application Support/Tackhammer")
        var found: [URL] = []
        for kind in ["skills","agents"] {
            let folder = base.appendingPathComponent(kind)
            guard folder.resolvingSymlinksInPath().path == folder.path else { continue }
            let files = (try? FileManager.default.contentsOfDirectory(at:folder,includingPropertiesForKeys:nil,options:.skipsHiddenFiles)) ?? []
            for entry in files {
                let path = kind == "skills" ? entry.appendingPathComponent("SKILL.md") : entry
                if kind == "agents" && !["toml","toml.disabled"].contains(where:{ entry.lastPathComponent.hasSuffix("."+$0) }) { continue }
                for file in kind == "skills" ? [path,path.appendingPathExtension("disabled")] : [path] {
                    if file.resolvingSymlinksInPath().path == file.path,
                       (try? file.resourceValues(forKeys:[.isRegularFileKey]).isRegularFile) == true { found.append(file) }
                }
            }
        }
        profiles = found
    }

    func toggle(_ file:URL) {
        let next = file.pathExtension == "disabled" ? file.deletingPathExtension() : file.appendingPathExtension("disabled")
        do {
            guard file.resolvingSymlinksInPath().path == file.path else { throw CocoaError(.fileReadNoPermission) }
            try FileManager.default.moveItem(at:file,to:next)
            error = ""
            reload()
        } catch { self.error = error.localizedDescription }
    }
}

// Presentation only. A matching command name grants no provider privileges.
private struct SkillFamily: Identifiable {
    let id: String
    let title: String
    var files: [URL]

    static func isSkill(_ file: URL) -> Bool {
        file.lastPathComponent == "SKILL.md" || file.lastPathComponent == "SKILL.md.disabled"
    }

    static func command(_ file: URL) -> String {
        if isSkill(file) {
            return "/" + file.deletingLastPathComponent().lastPathComponent
        }
        let base = file.pathExtension == "disabled" ? file.deletingPathExtension() : file
        return "@" + base.deletingPathExtension().lastPathComponent
    }

    static func grouped(_ profiles: [URL], catalog: [MCPRegistry.Entry]) -> (commands: [URL], agents: [URL], groups: [SkillFamily]) {
        var providers: [String:MCPRegistry.Entry] = [:]
        for entry in catalog {
            for skill in entry.skills ?? [] { providers[skill.name] = entry }
        }
        var agents: [URL] = []
        var result: [SkillFamily] = []
        var indices: [String:Int] = [:]
        let ordered = profiles.sorted { lhs, rhs in
            let a = command(lhs), b = command(rhs)
            let order = a.localizedStandardCompare(b)
            return order == .orderedSame ? lhs.path < rhs.path : order == .orderedAscending
        }
        for file in ordered {
            guard isSkill(file) else { agents.append(file); continue }
            var key = file.path
            var title = ""
            let name = file.deletingLastPathComponent().lastPathComponent
            if let entry = providers[name] {
                key = "catalog:" + entry.id
                title = entry.name
            } else if let split = name.firstIndex(where: { "-_.".contains($0) }),
                      split != name.startIndex, name.index(after: split) != name.endIndex {
                let prefix = String(name[..<split])
                key = "prefix:" + prefix.lowercased()
                title = prefix.prefix(1).uppercased() + String(prefix.dropFirst())
            }
            if let index = indices[key] {
                result[index].files.append(file)
            } else {
                indices[key] = result.count
                result.append(SkillFamily(id: key, title: title, files: [file]))
            }
        }
        let commands = result.compactMap { $0.files.count == 1 ? $0.files.first : nil }
        let groups = result.filter { $0.files.count > 1 }.sorted {
            let order = $0.title.localizedStandardCompare($1.title)
            return order == .orderedSame ? $0.id < $1.id : order == .orderedAscending
        }
        return (commands, agents, groups)
    }
}

enum StarterSkills {
    static func installMissing(_ runtime: URL) {
        let bundle = runtime.appendingPathComponent("workbench/basic-skills.json")
        guard let data = try? Data(contentsOf: bundle),
              let entries = try? JSONDecoder().decode([String:String].self,from:data) else { return }
        let fm = FileManager.default
        let base = fm.homeDirectoryForCurrentUser.appendingPathComponent("Library/Application Support/Tackhammer/skills")
        guard base.resolvingSymlinksInPath().path == base.path else { return }
        for (name,text) in entries {
            guard name.range(of:"^[a-z][a-z0-9-]{0,63}$",options:.regularExpression) != nil else { continue }
            let dir = base.appendingPathComponent(name)
            guard dir.resolvingSymlinksInPath().path == dir.path,
                  !fm.fileExists(atPath:dir.path) else { continue }
            do {
                try fm.createDirectory(at:dir,withIntermediateDirectories:true)
                guard dir.resolvingSymlinksInPath().path == dir.path else { continue }
                try Data(text.utf8).write(to:dir.appendingPathComponent("SKILL.md"),options:.withoutOverwriting)
            } catch { continue } // A concurrent launch or existing file wins.
        }
    }
}

struct ExtensionSettings: View {
    let canManageSkills: Bool
    let section: String
    let canUseTools: Bool
    let runtime: URL
    let install: () -> Void
    let connect: (String) -> Void
    @Binding var excluded: String
    var inspect: (String,@escaping (String)->Void)->Void = { _,done in done("Unavailable") }
    @AppStorage("tackhammer.servers.v1") private var saved = Data()
    @StateObject private var form = ExtensionForm()

    private var filtered:[ServerBookmark] {
        servers.filter { item in
            !form.catalog.contains(where:{ $0.matches(item) }) &&
            (form.search.isEmpty || item.name.localizedCaseInsensitiveContains(form.search) || item.address.localizedCaseInsensitiveContains(form.search))
        }
    }
    var servers:[ServerBookmark] {
        ServerBookmark.decode(saved)
    }

    var body: some View {
        ScrollView {
            VStack(alignment:.leading,spacing:13) {
                if section == "Skills" { skills }
                else if section == "Specialists" { roles }
                else { plugins }
                if !canUseTools && section != "Specialists" && section != "Skills" { Text("Managing tools requires network access and permission to run actions.").foregroundStyle(.secondary) }
                if !form.error.isEmpty { Text(form.error).foregroundStyle(.orange) }
            }.frame(maxWidth:.infinity,alignment:.leading).padding(3)
        }.onAppear { form.reload(); form.catalog = (try? MCPRegistry.read(runtime)) ?? [] }
        .onDisappear { form.fetch?.cancel() }
        .onChange(of:canUseTools) { _,enabled in if !enabled { form.fetch?.cancel() } }
        .alert(item:$form.review) { item in
            Alert(title:Text("Connect to "+item.name+"?"),
                  message:Text(verbatim:item.address+"\n\nThis third-party server will be saved and asked for its tools. Only continue if you trust the address."),
                  primaryButton:.default(Text("Connect")) { addAndConnect(item.bookmark) },
                  secondaryButton:.cancel())
        }
        .onChange(of:section) { _,_ in form.error = ""; form.reload() }
    }

    private var skills: some View {
        Group {
            Label("Skills and agent profiles",systemImage:"wand.and.stars").font(.headline)
            Text("Use /name or $name for a skill and @name for an agent.").foregroundStyle(.secondary)
            Button("Install a skill or agent…", action: install)
                .disabled(!canManageSkills)
                .help("Import instructions from a SKILL.md folder or an agent TOML file.")
            Divider()
            let installed = SkillFamily.grouped(form.profiles, catalog: form.catalog)
            if form.profiles.isEmpty { Text("No profiles installed yet.").foregroundStyle(.secondary) }
            if !installed.commands.isEmpty {
                Text("Skills").font(.headline)
                ForEach(installed.commands, id: \.self) { file in profileRow(file) }
            }
            if !installed.agents.isEmpty {
                if !installed.commands.isEmpty { Divider().padding(.vertical, 4) }
                Text("Agents").font(.headline)
                ForEach(installed.agents, id: \.self) { file in profileRow(file) }
            }
            if !installed.groups.isEmpty {
                if !installed.commands.isEmpty || !installed.agents.isEmpty { Divider().padding(.vertical, 4) }
                Text("Skill groups").font(.headline)
                ForEach(installed.groups) { family in
                    DisclosureGroup {
                        VStack(spacing: 10) {
                            ForEach(family.files, id: \.self) { file in profileRow(file) }
                        }.padding(.top, 8)
                    } label: {
                        HStack {
                            Text(family.title).fontWeight(.medium)
                            Spacer()
                            let enabled = family.files.filter { $0.pathExtension != "disabled" }.count
                            Text("\(enabled) of \(family.files.count) enabled")
                                .font(.callout).foregroundStyle(.secondary).monospacedDigit()
                        }.contentShape(Rectangle())
                    }
                }
            }
            Text("Available in all projects. Type /skills in chat to browse commands.").font(.caption).foregroundStyle(.secondary)
        }
    }

    private func profileRow(_ file: URL) -> some View {
        let enabled = file.pathExtension != "disabled"
        let name = SkillFamily.command(file)
        return HStack {
            Text(verbatim: name)
            Spacer()
            Button { NSWorkspace.shared.activateFileViewerSelecting([file]) } label:{ Image(systemName:"folder") }.help("Reveal in Finder")
                .accessibilityLabel("Reveal \(name) in Finder")
            Toggle("Enable \(name)",isOn:Binding(get:{ enabled },set:{ _ in form.toggle(file) }))
                .toggleStyle(.switch).labelsHidden().disabled(!canManageSkills)
        }
    }

    private func roleRow(_ role:String, _ icon:String, _ color:Color, _ detail:String) -> some View {
        let enabled = Binding<Bool>(get:{
            !excluded.split(separator:",").contains(Substring(role))
        },set:{ on in
            var names = Set(excluded.split(separator:",").map(String.init))
            if on { names.remove(role) } else { names.insert(role) }
            excluded = names.sorted().joined(separator:",")
        })
        return HStack(spacing:12) {
            Image(systemName:icon).font(.system(size:14,weight:.medium))
                .foregroundStyle(enabled.wrappedValue ? color : Color.secondary)
                .frame(width:30,height:30)
                .background((enabled.wrappedValue ? color : Color.secondary).opacity(0.12),in:RoundedRectangle(cornerRadius:8))
            VStack(alignment:.leading,spacing:3) {
                Text(role).fontWeight(.medium)
                Text(detail).font(.callout).foregroundStyle(.secondary)
            }
            Spacer(minLength:6)
            Toggle(role,isOn:enabled).labelsHidden().toggleStyle(.switch)
                .controlSize(.small).tint(TackPalette.action)
                .accessibilityLabel(role).accessibilityHint(detail)
        }.padding(.horizontal,14).padding(.vertical,11)
    }

    @AppStorage("creativeLayersEnabled") private var creativeEnabled=true
    private var roles: some View {
        VStack(alignment:.leading,spacing:12) {
            SpecialistLibrary(runtime:runtime)
            DisclosureGroup("Advanced settings") {
            Toggle("Conversation and creative writing",isOn:$creativeEnabled).toggleStyle(.switch).controlSize(.small).padding(12)
            VStack(spacing:0) {
                roleRow("Implementation","chevron.left.forwardslash.chevron.right",.indigo,"Finds the code behind a feature.")
                Divider().padding(.leading,56)
                roleRow("Tests","checkmark.seal",.teal,"Finds relevant tests and suggests checks.")
                Divider().padding(.leading,56)
                roleRow("Review","eye",.orange,"Flags edge cases and possible regressions.")
            }
            .background(Color.primary.opacity(0.04),in:RoundedRectangle(cornerRadius:12))
            .overlay(RoundedRectangle(cornerRadius:12).strokeBorder(Color.primary.opacity(0.08)))
            }.padding(.top,8)
        }
    }

    @ViewBuilder private var discover: some View {
        Text("Search the public MCP Registry for hosted servers. Listings are provided by publishers. Check the address before connecting. Search terms go to registry.modelcontextprotocol.io.")
            .font(.callout).foregroundStyle(.secondary).fixedSize(horizontal:false,vertical:true)
        HStack {
            TextField("Search the public registry",text:$form.query).textFieldStyle(.roundedBorder)
                .onSubmit { browse() }
            Button(form.query.isEmpty ? "Browse" : "Search") { browse() }.disabled(!canUseTools || form.loading)
            if form.loading { ProgressView().controlSize(.small) }
        }
        if let message=form.directoryMessage { Text(message).foregroundStyle(.secondary) }
        ForEach(form.results) { item in
            Divider()
            HStack {
                VStack(alignment:.leading,spacing:4) {
                    Text(verbatim:item.name).fontWeight(.medium)
                    Text(verbatim:item.summary).foregroundStyle(.secondary).lineLimit(3)
                    Text(verbatim:item.address).font(.caption.monospaced()).textSelection(.enabled)
                }
                Spacer()
                if let entry=form.catalog.first(where:{$0.address==item.address}) {
                    Button("View official") { form.search=entry.name; form.tab="Official" }
                } else if let savedItem=servers.first(where:{!$0.local && $0.address==item.address}) {
                    Button("Manage") { form.search=savedItem.name; form.tab="Installed" }
                } else {
                    Button("Connect…") { form.review=item }.disabled(!canUseTools)
                }
            }
        }
        if let cursor=form.cursor {
            Button("Load more") { browse(cursor) }.disabled(!canUseTools || form.loading)
        }
    }

    private func browse(_ cursor:String?=nil) {
        guard canUseTools,!form.loading else { return }
        let term=cursor==nil ? String(form.query.trimmingCharacters(in:.whitespacesAndNewlines).prefix(120)) : form.lastQuery
        if cursor==nil { form.results=[]; form.cursor=nil }
        form.loading=true
        form.directoryMessage=nil
        form.lastQuery=term
        form.fetch=Task { @MainActor in
            defer { form.loading=false }
            do {
                let (items,next)=try await MCPDirectory.search(term,cursor:cursor)
                try Task.checkCancellation()
                let seen=Set(form.results.map(\.address))
                form.results += items.filter { !seen.contains($0.address) }
                form.cursor=next==cursor ? nil : next
                if form.results.isEmpty { form.directoryMessage="No compatible HTTPS servers found on this page." }
            } catch {
                if !Task.isCancelled { form.directoryMessage="Couldn’t load the public registry. Try again or use Official or Installed." }
            }
        }
    }

    private func addAndConnect(_ item:ServerBookmark,command:String?=nil) {
        guard canUseTools else { return }
        do {
            _ = try item.command()
            guard !servers.contains(where:{ $0.address==item.address || $0.name.caseInsensitiveCompare(item.name) == .orderedSame }) else {
                throw ServerBookmark.Problem("A server with this name or address is already saved. Check Installed.")
            }
            saved=try JSONEncoder().encode(servers+[item])
            form.error=""
            form.search=""
            form.tab="Installed"
            refresh(item,command:command)
        } catch { form.error=error.localizedDescription }
    }


    private var visibleOfficial:[MCPRegistry.Entry] {
        form.catalog.filter { entry in
            entry.searchable(form.search) && (form.tab=="Official" || servers.contains(where:entry.matches))
        }
    }

    private var plugins: some View {
        Group {
            HStack {
                Picker("Servers",selection:$form.tab) {
                    ForEach(["Official","Discover","Installed"],id:\.self) { Text($0).tag($0) }
                }.labelsHidden().pickerStyle(.segmented).fixedSize()
                Spacer()
                if form.tab != "Discover" {
                    TextField("Search MCP servers",text:$form.search).textFieldStyle(.roundedBorder).frame(maxWidth:210)
                }
                Button(form.adding ? "Cancel" : "Add custom…") { form.adding.toggle(); form.error = "" }.disabled(!canUseTools)
            }
            if form.adding { addForm }
            if form.tab=="Discover" {
                discover
            } else {
            if form.catalog.isEmpty {
                Text("The official registry couldn’t be loaded. Saved servers are still available.").foregroundStyle(.secondary)
            }
            ForEach(visibleOfficial) { entry in
                officialRow(entry)
            }
            if form.tab=="Installed" && !filtered.isEmpty {
                Text("Custom servers").font(.headline).padding(.top,14)
                ForEach(filtered) { item in
                    Divider()
                    HStack {
                        VStack(alignment:.leading) {
                            Text(item.name).fontWeight(.medium)
                            Text((item.local ? "Local executable" : "HTTP") + " · " + item.address).font(.callout).lineLimit(1).truncationMode(.middle).foregroundStyle(.secondary)
                        }
                        Spacer()
                        Button("Refresh") { refresh(item) }
                        Button("Call…") { selectTool(item) }
                        Button("Reset approvals") { resetApprovals(item) }
                        Button { forget(item) } label: { Image(systemName:"minus.circle") }.help("Forget saved connection")
                    }.disabled(!canUseTools)
                    receipt(item)
                    callForm(item)
                }
            } else if form.tab=="Installed" && servers.isEmpty {
                Text("Connect a server from Official or Discover to get started.").foregroundStyle(.secondary)
            } else if !form.search.isEmpty && visibleOfficial.isEmpty {
                Text("No matching servers.").foregroundStyle(.secondary)
            }
            }
            Text("Tackhammer maintains the official registry. Refresh checks tool availability and may open a browser for sign-in. Auto checks saved servers and runs low-risk reads. Reset approvals clears remembered choices.")
                .font(.callout).foregroundStyle(.secondary).fixedSize(horizontal:false,vertical:true)
        }
    }

    @ViewBuilder private func officialRow(_ entry:MCPRegistry.Entry) -> some View {
        let existing=servers.first(where:entry.matches)
        HStack(spacing:12) {
            Image(systemName:entry.icon).font(.system(size:20,weight:.medium)).foregroundStyle(TackPalette.action)
                .frame(width:40,height:40).background(TackPalette.action.opacity(0.09),in:RoundedRectangle(cornerRadius:11))
            VStack(alignment:.leading,spacing:4) {
                HStack {
                    Text(entry.name).fontWeight(.medium)
                    if existing != nil { Text("Added").font(.caption).foregroundStyle(.secondary) }
                    if entry.skillCount > 0 {
                        Text(entry.skillCount == 1 ? "1 skill" : "\(entry.skillCount) skills")
                            .font(.caption.weight(.medium)).foregroundStyle(TackPalette.action)
                            .padding(.horizontal,7).padding(.vertical,2)
                            .background(TackPalette.action.opacity(0.11),in:Capsule())
                            .fixedSize()
                            .help("Verified slash commands install on connection or refresh. Manage them in Skills.")
                    }
                }
                Text(entry.summary).foregroundStyle(.secondary).fixedSize(horizontal:false,vertical:true)
                Text(entry.address).font(.caption).foregroundStyle(.secondary).lineLimit(1).truncationMode(.middle)
            }
            Spacer()
            Button {
                if let existing { refresh(existing,command:entry.testCommand) }
                else { addAndConnect(entry.bookmark,command:entry.testCommand) }
            } label:{
                Label(existing == nil ? "Connect" : "Refresh",systemImage:existing == nil ? "link" : "arrow.clockwise")
            }.help("Check the latest tools without running them")
            if let item=existing {
                Menu {
                    officialActions(entry,item)
                } label: { Image(systemName:"ellipsis") }
                .menuStyle(.borderlessButton).menuIndicator(.hidden).fixedSize().accessibilityLabel("Manage " + entry.name)
            }
        }.padding(12).background(Color.primary.opacity(0.04),in:RoundedRectangle(cornerRadius:14)).disabled(!canUseTools)
        .contextMenu {
            if let item=existing, canUseTools { officialActions(entry,item) }
        }
        receipt(existing ?? entry.bookmark)
        if let item=existing { callForm(item) }
    }

    @ViewBuilder private func officialActions(_ entry:MCPRegistry.Entry,_ item:ServerBookmark) -> some View {
        Button("Refresh tools") { refresh(item,command:entry.testCommand) }
        if entry.skillCount > 0 {
            Button("Update skills") { refresh(item,command:entry.updateCommand) }
        }
        Button("Call a tool…") { selectTool(item) }
        Divider()
        Button("Reset approvals") { resetApprovals(item) }
        Button("Remove server",role:.destructive) { forget(item) }
    }

    private func refresh(_ item:ServerBookmark,command:String?=nil) {
        do {
            let request = try command ?? item.command()
            let parts=request.split(separator:" ",maxSplits:3)
            let action=command == nil ? (["/mcp",String(parts[1]),"refresh"] + parts.dropFirst(3).map(String.init)).joined(separator:" ") : request
            let key=item.address
            form.receipts[key]=action.contains(" update-skills ") ? "Updating skills…" : "Checking…"
            form.tools[key]=[]
            form.tool=""
            inspect(action) { answer in
                if let report=try? JSONDecoder().decode(MCPRegistry.Report.self,from:Data(answer.utf8)) {
                    form.tools[key]=report.tools
                    form.receipts[key]=(report.status=="verified" ? "Verified" : "Required tools missing") + " · " + String(report.tools.count) + " tools · " + Date().formatted(date:.omitted,time:.shortened)
                    if let summary=report.skillSummary {
                        form.receipts[key,default:""] += " · " + summary
                        form.reload()
                    }
                } else { form.receipts[key]=answer }
            }
        } catch { form.error=error.localizedDescription }
    }

    @ViewBuilder private func receipt(_ item:ServerBookmark) -> some View {
        if let message=form.receipts[item.address] {
            Text(verbatim:message).font(.callout).foregroundStyle(message.hasPrefix("Verified") ? TackPalette.success : Color.secondary).textSelection(.enabled)
            if let names=form.tools[item.address], !names.isEmpty {
                DisclosureGroup("Available tools") {
                    Text(verbatim:names.joined(separator:" · ")).font(.caption.monospaced()).textSelection(.enabled)
                }
            }
        }
    }

    private func selectTool(_ item:ServerBookmark) {
        form.selected = form.selected == item.id ? nil : item.id
        form.tool = ""; form.input = "{}"
    }

    @ViewBuilder private func callForm(_ item:ServerBookmark) -> some View {
        if form.selected == item.id {
            if let tools=form.tools[item.address], !tools.isEmpty {
                Picker("Tool",selection:$form.tool) {
                    Text("Choose a tool").tag("")
                    ForEach(tools,id:\.self) { Text(verbatim:$0).tag($0) }
                }
            } else { TextField("Tool name",text:$form.tool) }
            TextField("JSON arguments",text:$form.input)
            Button("Review call") { invoke(item,call:true) }.disabled(!canUseTools || form.tool.isEmpty)
        }
    }

    private var addForm: some View {
        VStack(alignment:.leading,spacing:12) {
            Divider()
            Picker("Transport",selection:$form.local) {
                Text("Streamable HTTP").tag(false)
                Text("Local executable").tag(true)
            }.pickerStyle(.segmented).labelsHidden().onChange(of:form.local) { _,_ in form.address = ""; form.arguments = "" }
            TextField("Connection name",text:$form.name)
            if form.local {
                HStack {
                    TextField("Absolute executable path",text:$form.address)
                    Button("Choose…") {
                        let panel = NSOpenPanel()
                        if panel.runModal() == .OK, let url = panel.url { form.address = url.path }
                    }
                }
                TextField("Arguments, one per line",text:$form.arguments,axis:.vertical).lineLimit(1...4)
                Text("Local servers run on your Mac outside the VM. Choose an already installed program you trust.").foregroundStyle(.orange)
            } else { TextField("https://example.org/mcp",text:$form.address) }
            Text("Connection details are saved as plain text. Leave out passwords and tokens.").foregroundStyle(.secondary).font(.caption)
            Button("Add server") {
                let entry = ServerBookmark(name:form.name.trimmingCharacters(in:.whitespaces),address:form.address,
                                           local:form.local,arguments:form.arguments.split(separator:"\n").map(String.init))
                do {
                    _ = try entry.command()
                    guard !form.catalog.contains(where:{ $0.matches(entry) }) else { throw ServerBookmark.Problem("Use the official registry above to add this server.") }
                    guard !servers.contains(where:{ $0.name.caseInsensitiveCompare(entry.name) == .orderedSame || (!$0.local && $0.address==entry.address) }) else { throw ServerBookmark.Problem("Choose a unique name and server address.") }
                    saved = try JSONEncoder().encode(servers + [entry])
                    form.adding = false; form.search = ""; form.name = ""; form.address = ""; form.arguments = ""; form.error = ""
                } catch { form.error = error.localizedDescription }
            }.disabled(!canUseTools || form.name.isEmpty || form.address.isEmpty)
        }
    }

    private func resetApprovals(_ item:ServerBookmark) {
        item.revoke()
        form.receipts[item.address]="Remembered approvals cleared"
    }

    private func forget(_ item:ServerBookmark) {
        item.revoke()
        do {
            saved = try JSONEncoder().encode(servers.filter { $0.id != item.id })
            form.receipts[item.address]=nil; form.tools[item.address]=nil
            if !item.local { inspect("/mcp " + item.address + " disconnect") { _ in } }
        } catch { form.error = error.localizedDescription }
    }

    private func invoke(_ item:ServerBookmark,call:Bool = false) {
        do { connect(try item.command(tool:call ? form.tool : "",input:form.input)) }
        catch { form.error = error.localizedDescription }
    }
}

struct SpecialistGroup: Identifiable {
    struct Layer: Identifiable {
        let id:String
        let model:String
        let bytes:Int
        let rank:Int?
        let depth:Int?
        let note:String
    }
    let title:String
    let icon:String
    let summary:String
    let layers:[Layer]
    var id:String { title }
    var models:[String] { layers.reduce(into:[String]()) { if !$0.contains($1.model) { $0.append($1.model) } } }
    var bytes:Int { layers.reduce(0) { $0+$1.bytes } }

    static func installed(_ root:URL) -> [Self] {
        let lite="Qwen3 · 0.6B", legacy="Qwen3 · 4B", small="Qwen3.5 · 0.8B", large="Qwen3.5 · 4B"
        guard let data=try? Data(contentsOf:root.appendingPathComponent("adapter-inventory.json")),
              let inventory=try? JSONDecoder().decode([String].self,from:data) else { return [] }
        var remaining=Set(inventory)
        var groups:[Self]=[]
        func group(_ title:String,_ icon:String,_ summary:String,_ entries:[(String,String,String)]) {
            let rows=entries.compactMap { key,model,note -> Layer? in
                guard remaining.remove(key) != nil else { return nil }
                let path=key.hasPrefix("creative-v1/") ? key : (key == "edit" ? "exact-edit/adapter" : "workbench/lora-"+key+"/adapter")
                let folder=root.appendingPathComponent(path)
                let file=folder.appendingPathComponent("adapters.safetensors")
                guard let size=try? file.resourceValues(forKeys:[.fileSizeKey]).fileSize,size>0,
                      let data=try? Data(contentsOf:folder.appendingPathComponent("adapter_config.json")),
                      let cfg=try? JSONSerialization.jsonObject(with:data) as? [String:Any] else { return nil }
                let params=cfg["lora_parameters"] as? [String:Any]
                return Layer(id:key,model:model,bytes:size,rank:params?["rank"] as? Int,depth:cfg["num_layers"] as? Int,note:note)
            }
            if !rows.isEmpty {
                groups.append(Self(title:title,icon:icon,summary:summary,layers:rows))
            }
        }
        group("Writing & conversation","bubble.left.and.bubble.right","Draft replies, shape stories and match your tone.",[
            ("chat",lite,"Delegated tasks and legacy chat"),
            ("response",lite,"Response selection"),
            ("creative-v1/lite",lite,"Everyday conversation and follow-ups"),
            ("creative-v1/conversation",small,"Everyday conversation and understated humor"),
            ("creative-v1/medium",small,"Additional voice layer for palette descriptions."),
            ("creative-v1/heavy",large,"Conversation, poetry, stories and jokes"),
            ("dialogue",small,"Experimental conversation adapter"),
            ("dialogue4",large,"Experimental conversation adapter"),
        ])
        group("Software engineering","chevron.left.forwardslash.chevron.right","Find bugs, revise code and check edge cases.",[
            ("developer",lite,"Developer questions and technical context"),
            ("edit",lite,"Literal replacement"),
            ("code",lite,"Earlier version · retained for compatibility"),
            ("code-v2",lite,"Current token editor"),
            ("line",lite,"Python · Repairs a localized bug after checking its type."),
            ("repair",lite,"Copy and sort checks"),
            ("repair10",lite,"Ten-language operator repair · Requires a specific line or quoted statement and checks the replacement."),
            ("intent",lite,"Python repair intent · empty inputs, bounds and collection handling"),
            ("diagnose",lite,"Ten languages · classifies compiler errors, crashes, test failures, profiling and debugger requests. Advice only."),
            ("polyglot",lite,"Earlier version · Rust, Go, TypeScript, JavaScript and Solidity · Changes one arithmetic or comparison operator on a line you specify."),
            ("sequence",lite,"Empty input repairs"),
            ("repair-focus",lite,"Locate the part of a program that needs repair"),
            ("repair-strategy",lite,"Choose how to approach a repair"),
            ("q35-collections",small,"Collection repair after a rejected edit"),
            ("q35-bounds",small,"Boundary repair after a rejected edit"),
            ("coding",lite,"Experimental coding specialist"),
        ])
        group("Design","paintpalette","Explore color palettes and refine web interfaces.",[
            ("creative-v1/palette",small,"75% palette and 25% voice. Trained on measured image features. Does not render images."),
            ("web",lite,"Compact web editor"),
            ("4b-web",legacy,"Larger web editor"),
        ])
        group("Planning & review","checklist","Check plans, trace features and find relevant tests.",[
            ("plan-critic",lite,"Advisory critique only. Cannot authorize tools."),
            ("roles",lite,"Local evidence selection"),
            ("role-implementation",lite,"Local evidence selection"),
            ("role-tests",lite,"Local evidence selection"),
            ("role-review",lite,"Local evidence selection"),
        ])
        group("Automation","gearshape.2","Select tools, fill forms and diagnose server issues.",[
            ("tools",lite,"Supporting selector · 25%"),
            ("tools-v2",lite,"Primary selector · 75%"),
            ("4b-tools",legacy,"Larger selector for assisted tool requests"),
            ("bot-route",lite,"Local intent classifier"),
            ("web-form",lite,"Requires a matching field and your approval. Cannot submit autonomously."),
            ("server-ops",lite,"Shared diagnostic classifier"),
            ("bash",lite,"Shell scripting"),
            ("docker",lite,"Containers"),
            ("devops",lite,"Build and deployment"),
            ("sre",lite,"Reliability and diagnostics"),
        ])
        group("Email","envelope","Prepare newsletters and campaign drafts.",[
            ("mail",lite,"Drafting only · checks the supplied subject and details. Does not send mail."),
        ])
        let extra=remaining.sorted().filter { $0.range(of:#"^(creative-v1/)?[A-Za-z0-9_-]+$"#,options:.regularExpression) != nil }
        group("Additional specialists","square.stack","Other specialists included with this release.",extra.map { ($0,"Bundled",$0) })
        return groups
    }
}

struct SpecialistRelease: Decodable, Sendable {
    let active,available,root:String
    let previous:String?
    let automatic:Bool
    let stored:Int
    let versions:[String:String]
    let notice:String?

    static func validSignature()->Bool {
        let input=FileHandle.standardInput.readDataToEndOfFile()
        guard input.count<16384,
              let envelope=try? JSONDecoder().decode([String:String].self,from:input),
              let message=Data(base64Encoded:envelope["payload"] ?? ""),
              let signature=Data(base64Encoded:envelope["signature"] ?? ""),
              let raw=Data(base64Encoded:"513hNPv1lb+GRNCgoSTSyfD0k/GbDpVCPGrYpmZERYE="),
              let key=try? Curve25519.Signing.PublicKey(rawRepresentation:raw) else { return false }
        return key.isValidSignature(signature,for:message)
    }

    static func read(_ runtime:URL,_ action:String) throws -> Self {
        let p=Process(), pipe=Pipe()
        p.executableURL=runtime.appendingPathComponent(".venv/bin/python")
        p.arguments=["-I","-B",runtime.appendingPathComponent("workbench/specialist_releases.py").path,action]
        p.standardOutput=pipe
        try p.run()
        let data=pipe.fileHandleForReading.readDataToEndOfFile()
        p.waitUntilExit()
        guard p.terminationStatus==0 else { throw CocoaError(.fileReadCorruptFile) }
        return try JSONDecoder().decode(Self.self,from:data)
    }
}

struct SpecialistLibrary: View {
    let runtime:URL
    final class Library:ObservableObject {
        @Published var groups:[SpecialistGroup]=[]
        @Published var release:SpecialistRelease?
        @Published var busy=false
        @Published var message=""
        @Published var confirm=false
    }
    @StateObject private var library=Library()
    @AppStorage("workOffline") private var workOffline=false

    private var layers:[SpecialistGroup.Layer] { library.groups.flatMap(\.layers) }
    private func size(_ value:Int)->String { ByteCountFormatter.string(fromByteCount:Int64(value),countStyle:.file) }
    @MainActor private func refresh(_ action:String) async {
        guard !library.busy else { return }
        library.busy=true
        defer { library.busy=false }
        let url=runtime
        do {
            let command=workOffline && action=="check" ? "offline" : action
            let result=try await Task.detached(priority:.utility) { try SpecialistRelease.read(url,command) }.value
            let groups=SpecialistGroup.installed(URL(fileURLWithPath:result.root))
            guard Set(groups.flatMap(\.layers).map(\.id))==Set(result.versions.keys) else { throw CocoaError(.fileReadCorruptFile) }
            let changed=library.release.map { $0.active != result.active } ?? false
            library.release=result
            library.groups=groups
            library.message=changed ? "Restart Tackhammer to use the selected version." : result.notice ?? ""
            if CommandLine.arguments.contains("--verify-specialists") {
                print("Specialists",groups.count,layers.count,layers.reduce(0){$0+$1.bytes},result.active,layers.map(\.id).sorted())
                fflush(stdout)
            }
        } catch {
            if library.release==nil { library.groups=SpecialistGroup.installed(runtime) }
            library.message="Some specialist files could not be verified. Check storage and reinstall Tackhammer if this continues."
        }
    }
    private func change(_ action:String) { Task { await refresh(action) } }

    var body:some View {
        VStack(alignment:.leading,spacing:16) {
            HStack {
                if library.busy { ProgressView().controlSize(.small) }
                if !layers.isEmpty {
                    Text("\(layers.count) installed").fontWeight(.medium)
                    Text("·  "+size(layers.reduce(0){$0+$1.bytes})).foregroundStyle(.secondary)
                }
                Spacer()
                Button("Check for updates") { change("check") }.disabled(library.busy)
                    .help("Check for signed specialist updates on Hugging Face")
            }
            if !library.message.isEmpty { Text(library.message).font(.callout).foregroundStyle(.secondary) }
            VStack(spacing:0) {
                ForEach(library.groups) { group in
                    if group.id != library.groups.first?.id { Divider().padding(.leading,45) }
                    row(group)
                }
            }.padding(.horizontal,14)
                .background(Color.primary.opacity(0.035),in:RoundedRectangle(cornerRadius:12))
                .overlay(RoundedRectangle(cornerRadius:12).strokeBorder(Color.primary.opacity(0.08)))
            if let release=library.release { updates(release).disabled(library.busy) }
        }.task {
            await refresh("sync")
            if !workOffline && library.release?.automatic==true { await refresh("auto") }
        }
        .alert("Restore the previous specialists?",isPresented:$library.confirm) {
            Button("Restore") { change("rollback") }
            Button("Cancel",role:.cancel) {}
        } message: { Text("Automatic updates will pause. Restart Tackhammer after restoring. Your conversations and projects stay in place.") }
    }

    private func row(_ group:SpecialistGroup)->some View {
        DisclosureGroup {
            VStack(alignment:.leading,spacing:12) {
                ForEach(group.layers) { item in
                    VStack(alignment:.leading,spacing:3) {
                        Text(item.note).font(.callout)
                        Text([item.id,item.model,size(item.bytes),library.release?.versions[item.id].map { "Version "+String($0.prefix(8)) }].compactMap{$0}.joined(separator:"  ·  "))
                            .font(.caption).foregroundStyle(.secondary).textSelection(.enabled)
                    }
                }
            }.frame(maxWidth:.infinity,alignment:.leading).padding(.leading,38).padding(.vertical,10)
        } label: {
            HStack(spacing:12) {
                Image(systemName:group.icon).foregroundStyle(TackPalette.action).frame(width:24)
                VStack(alignment:.leading,spacing:3) {
                    Text(group.title).fontWeight(.medium)
                    Text(group.summary).font(.callout).foregroundStyle(.secondary).fixedSize(horizontal:false,vertical:true)
                }
                Spacer()
                Text(size(group.bytes)).font(.callout).foregroundStyle(.secondary)
            }.contentShape(Rectangle())
        }.padding(.vertical,13)
    }

    @ViewBuilder private func updates(_ r:SpecialistRelease)->some View {
        VStack(alignment:.leading,spacing:8) {
            HStack {
                Text("Automatic updates").fontWeight(.medium)
                Spacer()
                Toggle("Automatic updates",isOn:Binding(get:{r.automatic},set:{change($0 ? "enable":"disable")}))
                    .labelsHidden().toggleStyle(.switch).controlSize(.small)
            }
            Text("Verified updates from Hugging Face · Version "+String(r.active.prefix(8))+" · "+size(r.stored)+" in local snapshots")
                .font(.callout).foregroundStyle(.secondary)
            if r.active != r.available {
                Button("Use version "+String(r.available.prefix(8))) { change("apply") }
            } else if let previous=r.previous {
                Button("Restore version "+String(previous.prefix(8))+"…") { library.confirm=true }
            }
        }.padding(.horizontal,4)
    }
}

import CoreText
import UniformTypeIdentifiers

@MainActor enum ResponseDocument {
    static func format(_ text:String) -> NSAttributedString {
        let out=NSMutableAttributedString()
        var code=false
        for row in text.components(separatedBy:.newlines) {
            let raw=row.trimmingCharacters(in:.whitespaces)
            if raw.hasPrefix("```") { code.toggle(); continue }
            if raw.isEmpty && !code { continue }
            let level=code ? 0 : raw.prefix(while:{ $0=="#" }).count
            let heading=level>0 && raw.dropFirst(level).first==" "
            let title=heading && level==1 && out.length==0
            let list = !code && (raw.hasPrefix("- ") || raw.hasPrefix("* ") || raw.hasPrefix("• "))
            let style=NSMutableParagraphStyle()
            style.lineSpacing=code ? 1 : 2.5
            style.paragraphSpacing=code ? 1 : list ? 4 : 8
            style.paragraphSpacingBefore=heading && !title ? 9 : 0
            if list { style.headIndent=15 }
            let size:CGFloat=title ? 24 : heading ? 15 : code ? 10 : 11.5
            let font=code ? NSFont.monospacedSystemFont(ofSize:size,weight:.regular) :
                (NSFont(name:heading ? "HelveticaNeue-Bold" : "HelveticaNeue",size:size) ?? NSFont.systemFont(ofSize:size))
            let ink=heading ? NSColor(srgbRed:0.03,green:0.33,blue:0.29,alpha:1) : NSColor(white:0.12,alpha:1)
            let body=code ? row : heading ? String(raw.dropFirst(level+1)) : list ? "•  "+raw.dropFirst(2) : raw
            let pieces=body.components(separatedBy:"**")
            let spans = code || pieces.count % 2 == 0 ? [body] : pieces
            for (i,part) in spans.enumerated() {
                let face=i%2==1 ? NSFont.boldSystemFont(ofSize:size) : font
                out.append(NSAttributedString(string:part+(i==spans.count-1 ? "\n" : ""),attributes:[.font:face,.foregroundColor:ink,.paragraphStyle:style]))
            }
        }
        return out
    }

    static func data(_ text:String,word:Bool) throws -> Data {
        let doc=format(text)
        guard doc.length>0 else { throw CocoaError(.fileWriteUnknown) }
        if word {
            return try doc.data(from:NSRange(location:0,length:doc.length),documentAttributes:[.documentType:NSAttributedString.DocumentType.officeOpenXML])
        }
        let buffer=NSMutableData()
        var bounds=CGRect(x:0,y:0,width:612,height:792)
        guard let consumer=CGDataConsumer(data:buffer), let pdf=CGContext(consumer:consumer,mediaBox:&bounds,nil) else { throw CocoaError(.fileWriteUnknown) }
        let setter=CTFramesetterCreateWithAttributedString(doc)
        let path=CGPath(rect:bounds.insetBy(dx:54,dy:56),transform:nil)
        var start=0,page=1
        while start<doc.length {
            let frame=CTFramesetterCreateFrame(setter,CFRange(location:start,length:0),path,nil)
            let count=CTFrameGetVisibleStringRange(frame).length
            guard count>0 else { throw CocoaError(.fileWriteUnknown) }
            pdf.beginPDFPage(nil)
            pdf.textMatrix = .identity
            CTFrameDraw(frame,pdf)
            if start>0 || start+count<doc.length {
                pdf.textPosition=CGPoint(x:535,y:28)
                CTLineDraw(CTLineCreateWithAttributedString(NSAttributedString(string:String(page),attributes:[.font:NSFont.systemFont(ofSize:9),.foregroundColor:NSColor.gray])),pdf)
            }
            pdf.endPDFPage()
            start+=count; page+=1
        }
        pdf.closePDF()
        return buffer as Data
    }

    static func export(_ data:Data,ext:String) {
        let panel=NSSavePanel()
        if let type=UTType(filenameExtension:ext) { panel.allowedContentTypes=[type] }
        panel.nameFieldStringValue="Draft."+ext
        guard panel.runModal() == .OK, let url=panel.url else { return }
        do { try data.write(to:url,options:.atomic) }
        catch { NSAlert(error:error).runModal() }
    }
    static func save(_ text:String,word:Bool) {
        let panel=NSSavePanel()
        let ext=word ? "docx" : "pdf"
        if let type=UTType(filenameExtension:ext) { panel.allowedContentTypes=[type] }
        panel.nameFieldStringValue="Document."+ext
        guard panel.runModal() == .OK, let url=panel.url else { return }
        do { try data(text,word:word).write(to:url,options:.atomic) }
        catch { NSAlert(error:error).runModal() }
    }
}

private final class EmailFields: ObservableObject {
    @Published var format = "Gmail draft"
    @Published var subject = ""
    @Published var message: String
    @Published var link = ""
    init(_ initial: String) { message = initial }
}

struct EmailComposer: View {
    @Environment(\.dismiss) private var dismiss
    @StateObject private var form: EmailFields
    let submit: (String) -> Void

    init(initial: String, submit: @escaping (String) -> Void) {
        _form = StateObject(wrappedValue: EmailFields(initial))
        self.submit = submit
    }

    private var fields: [String] {
        [form.format, form.subject, form.message, form.link].map { $0.trimmingCharacters(in: .whitespacesAndNewlines) }
    }
    private var problem: String? {
        if fields.contains(where: { $0.contains("|") }) { return "Remove vertical bars from the draft." }
        if form.subject.count > 200 || form.message.count > 30000 { return "Limit the subject to 200 characters and the message to 30,000." }
        if !fields[3].isEmpty {
            guard let url = URL(string: fields[3]), url.scheme?.lowercased() == "https",
                  url.host?.isEmpty == false, url.user == nil, url.password == nil,
                  !fields[3].contains(where: { $0.isWhitespace }) else { return "Use an HTTPS link without spaces or credentials." }
        }
        return nil
    }

    var body: some View {
        VStack(alignment: .leading, spacing: 14) {
            Text("Format an email").font(.title2.bold())
            Text("Create a local draft with HTML and plain text. Nothing is sent.").foregroundStyle(.secondary)
            Picker("Format", selection: $form.format) {
                ForEach(["Gmail draft", "Newsletter", "News blast", "Campaign", "Event invitation", "Review"], id: \.self) { Text($0) }
            }
            TextField("Subject", text: $form.subject)
            TextEditor(text: $form.message).font(.body).padding(6).frame(minHeight: 175)
                .background(Color(nsColor: .textBackgroundColor), in: RoundedRectangle(cornerRadius: 7))
                .accessibilityLabel("Message")
            Text("Start a line with ## for a heading or - for a bullet.").font(.caption).foregroundStyle(.secondary)
            TextField("Optional HTTPS link", text: $form.link)
            if let problem { Text(problem).foregroundStyle(.red) }
            HStack {
                Spacer()
                Button("Cancel") { dismiss() }.keyboardShortcut(.cancelAction)
                Button("Create draft") {
                    let values = fields
                    dismiss()
                    submit("/email " + values.prefix(values[3].isEmpty ? 3 : 4).joined(separator: " | "))
                }.keyboardShortcut(.defaultAction).disabled(problem != nil || fields[1].isEmpty || fields[2].isEmpty)
            }
        }.padding(24).frame(width: 520)
    }
}
