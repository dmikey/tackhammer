import SwiftUI
import AppKit

struct ServerBookmark: Codable, Identifiable {
    var id = UUID()
    var name: String
    var address: String
    var local: Bool
    var arguments: [String]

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
              url.user == nil, url.password == nil, url.query == nil, url.fragment == nil,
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

final class ExtensionForm: ObservableObject {
    @Published var name = ""
    @Published var address = ""
    @Published var local = false
    @Published var arguments = ""
    @Published var selected: UUID?
    @Published var tool = ""
    @Published var input = "{}"
    @Published var error = ""
    @Published var showWeights = false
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
        profiles = found.sorted { $0.path < $1.path }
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

struct ExtensionSettings: View {
    let section: String
    let canUseTools: Bool
    let runtime: URL
    let install: () -> Void
    let connect: (String) -> Void
    @Binding var excluded: String
    @AppStorage("tackhammer.servers.v1") private var saved = Data()
    @StateObject private var form = ExtensionForm()

    var servers:[ServerBookmark] {
        (try? JSONDecoder().decode([ServerBookmark].self,from:saved)) ?? []
    }

    var body: some View {
        ScrollView {
            VStack(alignment:.leading,spacing:13) {
                if section == "Skills" { skills }
                else if section == "Specialists" { roles }
                else { plugins }
                if !canUseTools && section != "Specialists" { Text("Leave Preview only to manage tools.").foregroundStyle(.secondary) }
                if !form.error.isEmpty { Text(form.error).foregroundStyle(.orange) }
            }.frame(maxWidth:.infinity,alignment:.leading).padding(3)
        }.onAppear { form.reload() }
        .onChange(of:section) { _,_ in form.error = ""; form.reload() }
    }

    private var skills: some View {
        Group {
            Label("Skills and agent profiles",systemImage:"wand.and.stars").font(.headline)
            Text("Import a SKILL.md folder or agent TOML. Use $name for a skill and @name for an agent. Only instructions are imported.").foregroundStyle(.secondary)
            Button("Install a skill or agent…",action:install).disabled(!canUseTools)
            Divider()
            Text("Installed for all projects").font(.headline)
            if form.profiles.isEmpty { Text("No profiles installed yet.").foregroundStyle(.secondary) }
            ForEach(form.profiles,id:\.self) { file in
                let skill = file.lastPathComponent.hasPrefix("SKILL.md")
                let enabled = file.pathExtension != "disabled"
                let base = enabled ? file : file.deletingPathExtension()
                HStack {
                    Text(skill ? "$" + base.deletingLastPathComponent().lastPathComponent : "@" + base.deletingPathExtension().lastPathComponent)
                    Spacer()
                    Button { NSWorkspace.shared.activateFileViewerSelecting([file]) } label:{ Image(systemName:"folder") }.help("Reveal in Finder")
                    Toggle("Enabled",isOn:Binding(get:{ enabled },set:{ _ in form.toggle(file) }))
                        .toggleStyle(.switch).labelsHidden().disabled(!canUseTools)
                }
            }
            Text("Project profiles stay in their folders. Use /skills or /agents in chat to list them.").font(.caption).foregroundStyle(.secondary)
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
                .controlSize(.small).tint(Color(red:0.12,green:0.60,blue:0.46))
                .accessibilityLabel(role).accessibilityHint(detail)
        }.padding(.horizontal,14).padding(.vertical,11)
    }

    private var roles: some View {
        VStack(alignment:.leading,spacing:12) {
            Text("Tackhammer brings in these specialists as needed.").font(.callout).foregroundStyle(.secondary)
            VStack(spacing:0) {
                roleRow("Implementation","chevron.left.forwardslash.chevron.right",.indigo,"Finds the code behind a feature.")
                Divider().padding(.leading,56)
                roleRow("Tests","checkmark.seal",.teal,"Finds relevant tests and suggests checks.")
                Divider().padding(.leading,56)
                roleRow("Review","eye",.orange,"Flags edge cases and possible regressions.")
            }
            .background(Color.primary.opacity(0.04),in:RoundedRectangle(cornerRadius:12))
            .overlay(RoundedRectangle(cornerRadius:12).strokeBorder(Color.primary.opacity(0.08)))
            DisclosureGroup(isExpanded:$form.showWeights) {
                VStack(spacing:8) {
                    ForEach(["exact-edit","chat","code","code-v2","intent","line","repair","tools","tools-v2","web","4b-web","4b-tools"],id:\.self) { name in
                        let folder = name == "exact-edit" ? name : "workbench/lora-" + name
                        let path = runtime.appendingPathComponent(folder + "/adapter/adapters.safetensors")
                        if let bytes = try? path.resourceValues(forKeys:[.fileSizeKey]).fileSize {
                            HStack {
                                Text(["web":"Web · 0.6B","4b-web":"Web · 4B","4b-tools":"Tool selection · 4B","chat":"Chat and subagents · 0.6B"][name] ?? name)
                                Spacer()
                                Text(ByteCountFormatter.string(fromByteCount:Int64(bytes),countStyle:.file)).monospacedDigit()
                            }
                        }
                    }
                }.padding(.top,9).padding(.leading,20).font(.callout)
            } label: {
                Label("Bundled LoRA adapters",systemImage:"cpu").font(.callout.weight(.medium))
            }.foregroundStyle(.secondary).padding(.horizontal,5).padding(.top,3)
        }
    }

    private var plugins: some View {
        Group {
            Label("MCP servers",systemImage:"puzzlepiece.extension").font(.headline)
            Text("Save a connection, then choose Tools to discover what it offers. Each connection asks for approval.").foregroundStyle(.secondary)
            ForEach(servers) { item in
                HStack {
                    VStack(alignment:.leading) {
                        Text(item.name).fontWeight(.medium)
                        Text(item.address).font(.caption).lineLimit(1).truncationMode(.middle).foregroundStyle(.secondary)
                    }
                    Spacer()
                    Button("Tools") { invoke(item) }
                    Button("Call…") { form.selected = item.id; form.tool = ""; form.input = "{}" }
                    Button { forget(item) } label: { Image(systemName:"minus.circle") }.help("Forget saved connection")
                }.disabled(!canUseTools)
                if form.selected == item.id {
                    TextField("Tool name",text:$form.tool)
                    TextField("JSON arguments",text:$form.input)
                    Button("Review call") { invoke(item,call:true) }.disabled(!canUseTools || form.tool.isEmpty)
                }
            }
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
                    guard !servers.contains(where:{ $0.name == entry.name }) else { throw ServerBookmark.Problem("Choose a unique name.") }
                    saved = try JSONEncoder().encode(servers + [entry])
                    form.name = ""; form.address = ""; form.arguments = ""; form.error = ""
                } catch { form.error = error.localizedDescription }
            }.disabled(!canUseTools || form.name.isEmpty || form.address.isEmpty)
        }
    }

    private func forget(_ item:ServerBookmark) {
        do {
            saved = try JSONEncoder().encode(servers.filter { $0.id != item.id })
            if !item.local { connect("/mcp " + item.address + " disconnect") }
        } catch { form.error = error.localizedDescription }
    }

    private func invoke(_ item:ServerBookmark,call:Bool = false) {
        do { connect(try item.command(tool:call ? form.tool : "",input:form.input)) }
        catch { form.error = error.localizedDescription }
    }
}
