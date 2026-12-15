import SwiftUI
import Foundation

@MainActor
final class TerminalSession: ObservableObject {
    @Published var transcript = ""
    @Published var ready = false
    @Published var running = false
    @Published var draft = ""
    private var process: Process?
    private var input: FileHandle?
    private var boot = ""
    private var pending = ""
    private var epoch = UUID()

    func end(clear: Bool = true) {
        epoch = UUID()
        if let process, process.isRunning { process.terminate() }
        input?.closeFile()
        input = nil
        process = nil
        running = false
        ready = false
        pending = ""
        boot = ""
        if clear { transcript = ""; draft = "" }
    }

    func send(_ command: String, runtime: URL, project: String, online: Bool, shared: String? = nil) {
        guard command.utf8.count <= 4000, !command.contains("\0") else {
            transcript += "Enter a command of up to 4 KB.\n"
            return
        }
        if running {
            if ready { write(command) }
            return
        }
        let token = UUID()
        epoch = token
        let directory = FileManager.default.temporaryDirectory.appendingPathComponent(token.uuidString)
        let task = Process(), reader = Pipe(), writer = Pipe()
        task.currentDirectoryURL = runtime
        task.executableURL = runtime.appendingPathComponent(".venv/bin/python")
        task.arguments = ["-B","workbench/terminal_session.py",directory.path,project,online ? "online" : "offline"] + (shared.map { [$0] } ?? [])
        task.environment = ["PATH":"/usr/bin:/bin","PYTHONNOUSERSITE":"1",
            "TACKHAMMER_GUEST":Bundle.main.bundleURL.appendingPathComponent("Contents/MacOS/ImpulseGuest").path]
        task.standardInput = writer
        task.standardOutput = reader
        task.standardError = reader
        do {
            try FileManager.default.createDirectory(at:directory,withIntermediateDirectories:false,attributes:[.posixPermissions:0o700])
            try task.run()
        } catch {
            try? FileManager.default.removeItem(at:directory)
            transcript += error.localizedDescription + "\n"
            return
        }
        running = true
        process = task
        input = writer.fileHandleForWriting
        pending = command
        draft = ""
        Task.detached(priority:.utility) { [weak self] in
            defer { try? FileManager.default.removeItem(at:directory) }
            let output = reader.fileHandleForReading
            while true {
                let data = output.availableData
                if data.isEmpty { break }
                await self?.receive(String(decoding:data,as:UTF8.self), token:token)
            }
            task.waitUntilExit()
            await self?.finished(token)
        }
    }

    private func receive(_ text:String, token:UUID) {
        guard token == epoch else { return }
        var chunk = text.replacingOccurrences(of:"\r",with:"")
        if !ready {
            boot = String((boot + chunk).suffix(4096))
            guard let range = boot.range(of:"TACK_READY\n") else { return }
            chunk = String(boot[range.upperBound...])
            boot = ""
            ready = true
            write(pending)
            pending = ""
        }
        transcript = String((transcript + chunk).suffix(32768))
    }

    private func write(_ command:String) {
        do {
            try input?.write(contentsOf:Data((command+"\n").utf8))
            draft = ""
            transcript = String((transcript + "➜  " + command + "\n").suffix(32768))
        } catch {
            transcript += "Shell disconnected.\n"
            end(clear:false)
        }
    }

    private func finished(_ token:UUID) {
        guard token == epoch else { return }
        if !ready { draft = pending }
        transcript += boot + "\nSession ended.\n"
        end(clear:false)
    }
}

struct ProjectIndex: Sendable {
    var files = [String]()
    var changed = [String]()
    var branch = ""
    var limited = false

    static func branchName(_ root:String) -> String {
        guard !root.isEmpty else { return "" }
        let git = Process(), pipe = Pipe()
        git.executableURL = URL(fileURLWithPath:"/usr/bin/git")
        git.arguments = ["-C",root,"symbolic-ref","--short","HEAD"]
        git.standardOutput = pipe
        git.standardError = FileHandle.nullDevice
        guard (try? git.run()) != nil else { return "" }
        let data = pipe.fileHandleForReading.readDataToEndOfFile()
        git.waitUntilExit()
        return String(decoding:data,as:UTF8.self).trimmingCharacters(in:.newlines)
    }

    static func read(_ root:String) -> ProjectIndex {
        var index = ProjectIndex()
        guard !root.isEmpty else { return index }
        let base = URL(fileURLWithPath:root).standardizedFileURL.resolvingSymlinksInPath()
        let excluded:Set<String> = [".git","node_modules","target","__pycache__",".venv",".build",".next","dist","build"]
        if let walker = FileManager.default.enumerator(at:base,includingPropertiesForKeys:[.isDirectoryKey,.isSymbolicLinkKey,.isRegularFileKey],options:[.skipsPackageDescendants]) {
            for case let file as URL in walker {
                if Task.isCancelled { break }
                guard let attrs = try? file.resourceValues(forKeys:[.isDirectoryKey,.isSymbolicLinkKey,.isRegularFileKey]),
                      attrs.isSymbolicLink != true, !excluded.contains(file.lastPathComponent) else {
                    walker.skipDescendants()
                    continue
                }
                if attrs.isRegularFile == true {
                    index.files.append(String(file.path.dropFirst(base.path.count + 1)))
                    if index.files.count >= 10000 { index.limited = true; break }
                }
            }
        }
        index.files.sort()
        // Read branch and changes once. Never invoke repository-configured fsmonitor.
        let git = Process(), pipe = Pipe()
        git.executableURL = URL(fileURLWithPath:"/usr/bin/git")
        git.arguments = ["--no-optional-locks","-c","core.fsmonitor=false","-C",base.path,"status","--porcelain=v1","-b","-z","--no-renames","--untracked-files=normal","--ignore-submodules=all","--","."]
        git.standardOutput = pipe
        git.standardError = FileHandle.nullDevice
        guard (try? git.run()) != nil else { return index }
        let data = pipe.fileHandleForReading.readDataToEndOfFile()
        git.waitUntilExit()
        guard git.terminationStatus == 0 else { return index }
        for record in String(decoding:data,as:UTF8.self).split(separator:"\0") {
            if record.hasPrefix("## ") {
                index.branch = String(record.dropFirst(3)).components(separatedBy:"...")[0].replacingOccurrences(of:"No commits yet on ",with:"")
            } else {
                let path = String(record.dropFirst(3))
                if path.hasSuffix("/") { index.changed += index.files.filter { $0.hasPrefix(path) } }
                else { index.changed.append(path) }
            }
        }
        return index
    }

    func rows(expanded:Set<String>, filter:String) -> [String] {
        if !filter.isEmpty { return files.filter { $0.localizedStandardContains(filter) } }
        var result = [String](), visited = Set<String>()
        for file in files {
            let parts = file.split(separator:"/")
            var prefix = ""
            for part in parts.dropLast() {
                prefix += part + "/"
                if visited.insert(prefix).inserted { result.append(prefix) }
                if !expanded.contains(prefix) { break }
            }
            if prefix.isEmpty || (expanded.contains(prefix) && file == prefix + (parts.last ?? "")) { result.append(file) }
        }
        return result
    }
}

struct ProjectBrowser: View {
    let root:String
    let outputs:[String]
    let attach:(String)->Void
    final class BrowserState: ObservableObject {
    func reset() {
        index = ProjectIndex()
        filter = ""; expanded = []; changesOpen = false; allOpen = true
        tree = true; selected = ""; preview = ""; revision = UUID()
    }
    @Published var index = ProjectIndex()
    @Published var filter = ""
    @Published var expanded = Set<String>()
    @Published var changesOpen = false
    @Published var allOpen = true
    @Published var tree = true
    @Published var selected = ""
    @Published var preview = ""
    @Published var revision = UUID()
    }
    @ObservedObject var view: BrowserState
    @FocusState private var searching:Bool

    private func row(_ path:String) -> some View {
        let folder = path.hasSuffix("/")
        let depth = view.filter.isEmpty ? path.dropLast().filter { $0 == "/" }.count : 0
        return Button {
            if folder {
                if !view.expanded.insert(path).inserted { view.expanded.remove(path) }
            } else { view.selected = path }
        } label: {
            HStack(spacing:6) {
                Image(systemName:folder ? (view.expanded.contains(path) ? "chevron.down" : "chevron.right") : "doc")
                    .font(.caption).foregroundStyle(.secondary).frame(width:14)
                Text(view.filter.isEmpty ? String(path.split(separator:"/").last ?? "") : path)
                    .lineLimit(1).truncationMode(.middle)
            }.padding(.leading,CGFloat(min(depth,5))*12+5).frame(maxWidth:.infinity,minHeight:28,alignment:.leading)
                .contentShape(Rectangle()).background(view.selected == path ? Color.accentColor.opacity(0.15) : Color.clear,in:RoundedRectangle(cornerRadius:6))
        }.buttonStyle(.plain).help(path)
    }

    var body: some View {
        VStack(spacing:0) {
            HStack {
                Text(view.selected.isEmpty ? "/" : view.selected).lineLimit(1).truncationMode(.middle)
                Spacer()
                Button { view.revision = UUID() } label: { Image(systemName:"arrow.clockwise") }.help("Refresh files")
                Button { view.tree = true; searching = true } label: { Image(systemName:"doc.text.magnifyingglass") }.help("Find a file")
                Button { view.tree.toggle() } label: { Image(systemName:"folder").foregroundStyle(view.tree ? Color.accentColor : .secondary) }.help("Toggle file tree")
            }.buttonStyle(.plain).padding(14)
            Divider()
            GeometryReader { size in
                HStack(spacing:0) {
                    VStack(spacing:12) {
                        if view.selected.isEmpty {
                            Image(systemName:"folder").font(.title).foregroundStyle(.secondary)
                            Text("Open file").font(.headline)
                            Text("Select a file from the project tree.").foregroundStyle(.secondary).multilineTextAlignment(.center).padding(.horizontal,12)
                        } else {
                            if view.index.files.contains(view.selected) {
                                Button("Attach to chat") { attach(view.selected) }
                            }
                            ScrollView([.vertical,.horizontal]) {
                                Text(verbatim:view.preview).font(.system(.callout,design:.monospaced)).textSelection(.enabled)
                                    .fixedSize().padding(12)
                            }.frame(maxWidth:.infinity,maxHeight:.infinity,alignment:.topLeading)
                        }
                    }.frame(maxWidth:.infinity,maxHeight:.infinity).padding(.vertical,10)
                    if view.tree {
                        Divider()
                        VStack(spacing:10) {
                            HStack {
                                Image(systemName:"magnifyingglass")
                                TextField("Filter files…",text:$view.filter).textFieldStyle(.plain).focused($searching)
                            }.padding(8).overlay(Capsule().stroke(.secondary.opacity(0.3)))
                            ScrollView {
                                LazyVStack(alignment:.leading,spacing:4) {
                                    DisclosureGroup("Changed files",isExpanded:$view.changesOpen) {
                                        let paths = Set(view.index.changed + outputs.compactMap { $0.hasPrefix(root+"/") ? String($0.dropFirst(root.count+1)) : nil })
                                        if paths.isEmpty { Text("No changes").foregroundStyle(.secondary) }
                                        ForEach(paths.sorted().filter { view.filter.isEmpty || $0.localizedStandardContains(view.filter) },id:\.self) { row($0) }
                                    }
                                    Divider()
                                    DisclosureGroup("All files",isExpanded:$view.allOpen) {
                                        ForEach(view.index.rows(expanded:view.expanded,filter:view.filter),id:\.self) { row($0) }
                                        if view.index.limited { Text("First 10,000 files").font(.caption) }
                                    }
                                }
                            }
                        }.padding(10).frame(width:min(300,size.size.width*0.57))
                    }
                }
            }
        }.task(id:view.revision) {
            let project = root
            let result = await Task.detached(priority:.utility) { ProjectIndex.read(project) }.value
            if !Task.isCancelled { view.index = result }
        }.task(id:view.selected + view.revision.uuidString) {
            guard !view.selected.isEmpty else { return }
            view.preview = ""
            let path = view.selected
            let file = URL(fileURLWithPath:root).resolvingSymlinksInPath().appendingPathComponent(path)
            guard view.index.files.contains(path),file.resolvingSymlinksInPath().path == file.path else {
                view.preview = "File unavailable"; return
            }
            let text = await Task.detached(priority:.utility) {
                guard let handle = try? FileHandle(forReadingFrom:file) else { return "Unable to open file" }
                defer { try? handle.close() }
                guard let data = try? handle.read(upToCount:65536), !data.contains(0) else { return "Empty or binary file" }
                return String(decoding:data,as:UTF8.self) + (data.count==65536 ? "\n… Preview limited to 64 KB" : "")
            }.value
            if !Task.isCancelled { view.preview = text }
        }
    }
}

enum PaneTab: Hashable {
    case launcher, side(UUID), terminal, files, web, changes, page(UUID)
}

struct WikiPage: Codable, Identifiable {
    var id = UUID()
    var title = ""
    var body = ""
    var label:String { title.isEmpty ? "Untitled page" : title }
}

struct PageMenu: View {
    let remove: () -> Void

    var body: some View {
        Menu {
            Button("Delete Page…",role:.destructive,action:remove)
        } label: {
            Image(systemName:"ellipsis").frame(width:26,height:26).contentShape(Rectangle())
        }.menuStyle(.borderlessButton).menuIndicator(.hidden).fixedSize()
            .help("Page options").accessibilityLabel("Page options")
    }
}

struct WikiEditor: View {
    @Binding var page: WikiPage
    @Binding var preview: Bool
    let remove: () -> Void
    private let templates = [
        ("To-do list","checklist","- [ ] First task\n- [ ] Next task"),
        ("Project tracker","square.grid.2x2","## In progress\n\n- \n\n## Blocked\n\n- \n\n## Done\n\n- "),
        ("Weekly update","calendar","## This week\n\n\n## Next week\n\n\n## Questions\n\n"),
        ("Feedback tracker","bubble.left","## Feedback\n\n\n## Next steps\n\n- [ ] ")
    ]
    var body: some View {
        VStack(alignment:.leading,spacing:14) {
            HStack {
                Label("Saved with chat",systemImage:"doc.text").foregroundStyle(.secondary)
                Spacer()
                Button(preview ? "Edit" : "Preview") { preview.toggle() }
                PageMenu(remove:remove)
            }
            TextField("Untitled page",text:$page.title).font(.system(size:28,weight:.bold)).textFieldStyle(.plain)
            if preview {
                ScrollView {
                    TranscriptText(text:page.body,root:"",canSave:false).frame(maxWidth:.infinity,alignment:.leading)
                }
            } else {
                if page.body.isEmpty {
                    ForEach(templates,id:\.0) { template in
                        Button {
                            if page.title.isEmpty { page.title = template.0 }
                            page.body = template.2
                        } label: {
                            Label(template.0,systemImage:template.1).padding(.horizontal,12).padding(.vertical,7)
                                .overlay(Capsule().stroke(Color.secondary.opacity(0.25)))
                        }.buttonStyle(.plain)
                    }
                }
                TextEditor(text:$page.body).scrollContentBackground(.hidden).modifier(ReadingStyle())
                    .accessibilityLabel("Page text")
            }
        }.padding(20).frame(maxWidth:.infinity,maxHeight:.infinity,alignment:.topLeading)
    }
}

struct DiffLine: Identifiable {
    let id:Int
    let old:Int?
    let new:Int?
    let text:String

    static func parse(_ patch:String) -> [DiffLine] {
        var left = 0, right = 0, inside = false
        var rows = [DiffLine]()
        for (id,line) in patch.components(separatedBy:"\n").prefix(4000).enumerated() {
            if line.hasPrefix("diff --git") { inside = false }
            if line.hasPrefix("@@ ") {
                let parts = line.split(separator:" ")
                guard parts.count >= 4, let a = Int(parts[1].dropFirst().prefix(while: { $0.isNumber })),
                      let b = Int(parts[2].dropFirst().prefix(while: { $0.isNumber })) else { continue }
                left = a; right = b; inside = true
            }
            let before = inside && (line.hasPrefix("-") || line.hasPrefix(" "))
            let after = inside && (line.hasPrefix("+") || line.hasPrefix(" "))
            rows.append(DiffLine(id:id,old:before ? left : nil,new:after ? right : nil,text:String(line.prefix(1200))))
            if before { left += 1 }
            if after { right += 1 }
        }
        return rows
    }
}

struct DiffBody: View {
    let patch:String
    var body: some View {
        let lines = DiffLine.parse(patch)
        VStack(alignment:.leading,spacing:8) {
            HStack {
                Text("+\(lines.filter { $0.old == nil && $0.new != nil }.count)").foregroundStyle(.green)
                Text("−\(lines.filter { $0.new == nil && $0.old != nil }.count)").foregroundStyle(.red)
                if lines.count == 4000 || lines.contains(where:{ $0.text.count == 1200 }) {
                    Text("Limited preview").foregroundStyle(.secondary)
                }
                Spacer()
                Button("Copy diff") {
                    NSPasteboard.general.clearContents()
                    NSPasteboard.general.setString(patch,forType:.string)
                }.buttonStyle(.borderless)
            }.font(.callout.monospacedDigit())
            GeometryReader { size in
                ScrollView([.horizontal,.vertical]) {
                    LazyVStack(alignment:.leading,spacing:0) {
                        ForEach(lines) { line in
                            let tint:Color = line.old == nil && line.new != nil ? .green : line.new == nil && line.old != nil ? .red : .clear
                            HStack(alignment:.top,spacing:6) {
                                Text(line.old.map(String.init) ?? "").frame(width:46,alignment:.trailing).foregroundStyle(.secondary)
                                Text(line.new.map(String.init) ?? "").frame(width:46,alignment:.trailing).foregroundStyle(.secondary)
                                Text(verbatim:line.text).fixedSize().textSelection(.enabled)
                            }.padding(.vertical,3).frame(minWidth:size.size.width,alignment:.leading)
                                .background(tint.opacity(0.14)).overlay(alignment:.leading) { tint.frame(width:3) }
                        }
                    }.font(.system(size:13,design:.monospaced))
                }
            }
        }
    }
}

struct GitChanges: View {
    let root:String
    final class Model:ObservableObject {
        @Published var paths = [String]()
        @Published var filter = ""
        @Published var path = ""
        @Published var scope = "Working tree"
        @Published var patch = ""
        @Published var status = ""
        @Published var revision = UUID()
    }
    @StateObject private var model = Model()

    nonisolated static func git(_ root:String,_ args:[String]) throws -> String {
        let task = Process(), output = Pipe()
        task.executableURL = URL(fileURLWithPath:"/usr/bin/git")
        task.arguments = ["--no-pager","--literal-pathspecs","--no-optional-locks","-c","core.fsmonitor=false","-C",root] + args
        task.standardOutput = output
        task.standardError = FileHandle.nullDevice
        try task.run()
        var data = Data()
        while true {
            let chunk = output.fileHandleForReading.availableData
            if chunk.isEmpty { break }
            if data.count + chunk.count > 1024*1024 {
                task.terminate()
                output.fileHandleForReading.closeFile()
                throw CocoaError(.fileReadTooLarge)
            }
            data.append(chunk)
        }
        task.waitUntilExit()
        guard task.terminationStatus == 0 else { throw CocoaError(.fileReadUnknown) }
        return String(decoding:data,as:UTF8.self)
    }

    nonisolated static func diff(_ root:String,scope:String,path:String? = nil) throws -> String {
        var args = ["diff","--no-color","--no-ext-diff","--no-textconv","--no-renames","--relative"]
        if path == nil { args += ["--name-only","-z"] }
        if scope == "Staged" { args.append("--cached") }
        if scope == "Branch" { args.append("@{upstream}...HEAD") }
        return try git(root,args+["--",path ?? "."])
    }

    var body: some View {
        VStack(alignment:.leading,spacing:10) {
            HStack {
                Picker("Changes",selection:$model.scope) {
                    ForEach(["Working tree","Staged","Branch"],id:\.self) { Text($0) }
                }.labelsHidden().fixedSize().help("Branch compares HEAD with its upstream merge base")
                Spacer()
                Text("\(model.paths.count) files").foregroundStyle(.secondary)
                Button { model.revision = UUID() } label: { Image(systemName:"arrow.clockwise") }.help("Refresh changes")
            }
            if !model.status.isEmpty { Text(model.status).foregroundStyle(.secondary) }
            if !model.paths.isEmpty {
                TextField("Filter files…",text:$model.filter).textFieldStyle(.roundedBorder)
                ScrollView {
                    LazyVStack(alignment:.leading,spacing:3) {
                        ForEach(model.paths.filter { model.filter.isEmpty || $0.localizedStandardContains(model.filter) },id:\.self) { path in
                            Button { model.path = path } label: {
                                Label(path,systemImage:"doc").lineLimit(1).truncationMode(.middle).padding(5)
                                    .frame(maxWidth:.infinity,alignment:.leading).contentShape(Rectangle())
                                    .background(Color.accentColor.opacity(model.path == path ? 0.16 : 0),in:RoundedRectangle(cornerRadius:6))
                            }.buttonStyle(.plain).help(path)
                        }
                    }
                }.frame(height:min(140,CGFloat(model.paths.count)*30))
                Divider()
                DiffBody(patch:model.patch).id(model.path)
            }
            Spacer(minLength:0)
        }.frame(maxWidth:.infinity,maxHeight:.infinity)
        .task(id:[root,model.scope,model.revision.uuidString]) {
            let scope = model.scope, folder = root
            model.paths = []; model.patch = ""; model.status = ""
            guard !root.isEmpty else { model.status = "Open a Git project to compare files."; return }
            let names = await Task.detached(priority:.utility) { try? Self.diff(folder,scope:scope) }.value
            guard !Task.isCancelled else { return }
            guard let names else {
                model.status = scope == "Branch" ? "No upstream comparison available." : "Cannot load this Git comparison."
                return
            }
            model.paths = names.split(separator:"\0").map(String.init)
            model.status = model.paths.isEmpty ? "No tracked changes." : "Tracked changes · one file at a time"
            if !model.paths.contains(model.path) { model.path = model.paths.first ?? "" }
        }.task(id:[root,model.scope,model.path,model.revision.uuidString]) {
            let name = model.path, scope = model.scope, folder = root
            guard !name.isEmpty, !folder.isEmpty else { return }
            model.patch = ""
            let text = await Task.detached(priority:.utility) { try? Self.diff(folder,scope:scope,path:name) }.value
            if !Task.isCancelled { model.patch = text ?? "Diff unavailable or larger than 1 MB." }
        }
    }
}
