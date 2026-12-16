import SwiftUI
import Foundation

@MainActor
final class TerminalSession: ObservableObject {
    @Published var transcript = ""
    @Published var gitStatus = ""
    @Published var ready = false
    @Published var running = false
    @Published var draft = ""
    private var process: Process?
    private var input: FileHandle?
    private(set) var workspace: String?
    @Published private(set) var location = ""
    @Published private(set) var completed = 0
    @Published private(set) var shellName = "Shell"
    private var fragment = ""
    private var boot = ""

    func directory(_ label:String) -> String {
        if location.isEmpty || location == "/shared" || location == "/project" { return label }
        if location == "/" { return "/" }
        return (location as NSString).lastPathComponent
    }

    static func styled(_ text: String) -> AttributedString {
        var result = AttributedString()
        var color:Color?
        var bold = false
        let colors:[Color] = [.primary,.red,.green,.orange,.blue,.purple,.cyan,.secondary]
        var cursor = text.startIndex
        func append(_ raw:Substring) {
            var part = AttributedString(String(raw))
            part.foregroundColor = color
            if bold { part.inlinePresentationIntent = .stronglyEmphasized }
            result.append(part)
        }
        for match in text.matches(of:#/\u{1b}\[([0-9;]*)([A-Za-z])/#) {
            append(text[cursor..<match.range.lowerBound])
            cursor = match.range.upperBound
            if match.2 != "m" { continue }
            for token in match.1.split(separator:";",omittingEmptySubsequences:false) {
                switch Int(token) ?? 0 {
                case 0: color=nil; bold=false
                case 1: bold=true
                case 22: bold=false
                case 39: color=nil
                case let n where (30...37).contains(n): color=colors[n-30]
                case let n where (90...97).contains(n): color=colors[n-90]
                default: break
                }
            }
        }
        append(text[cursor...])
        return result
    }
    private var pending = ""
    private var prompt = ""
    private var epoch = UUID()

    func end(clear: Bool = true) {
        epoch = UUID()
        if let process, process.isRunning { process.terminate() }
        input?.closeFile()
        input = nil
        process = nil
        location = ""; fragment = ""; shellName = "Shell"
        workspace = nil
        running = false
        ready = false
        pending = ""
        boot = ""
        if clear { transcript = ""; draft = "" }
    }

    func send(_ command: String, runtime: URL, project: String, online: Bool, shared: String? = nil, workspace: String? = nil, approval: String = "", prompt: String = "") {
        guard command.utf8.count <= 4000, !command.contains("\0") else {
            transcript += "Enter a command of up to 4 KB.\n"
            return
        }
        self.prompt = prompt
        if running {
            guard workspace == self.workspace else { end(); return }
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
        if let workspace { task.arguments?.append(contentsOf:["--workspace",workspace,approval]) }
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
        self.workspace = workspace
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
            if let line = boot.split(separator:"\n").first(where: { $0.hasPrefix("TACK_SHELL=") }) {
                shellName = String(line.dropFirst("TACK_SHELL=".count))
            }
            boot = ""
            ready = true
            write(pending)
            pending = ""
        }
        // Prompt records can straddle serial reads. They only affect display.
        chunk = fragment + chunk
        fragment = ""
        while let start = chunk.firstIndex(of:"\u{1e}") {
            guard let stop = chunk[start...].firstIndex(of:"\u{1f}") else {
                if chunk[start...].utf8.count < 4096 {
                    fragment = String(chunk[start...])
                    chunk.removeSubrange(start...)
                } else { chunk.remove(at:start); continue }
                break
            }
            location = String(chunk[chunk.index(after:start)..<stop].prefix(4096))
            chunk.removeSubrange(start...stop)
            completed &+= 1
        }
        transcript = String((transcript + chunk).suffix(32768))
    }

    private func write(_ command:String) {
        do {
            try input?.write(contentsOf:Data((command+"\n").utf8))
            draft = ""
            transcript = String((transcript + (transcript.isEmpty ? "" : "\n") + prompt + "\n\u{1b}[32m➜\u{1b}[0m  " + command + "\n").suffix(32768))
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
    var states = [String:String]()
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
                    index.files.append(file.pathComponents.suffix(walker.level).joined(separator:"/"))
                    if index.files.count >= 10000 { index.limited = true; break }
                }
            }
        }
        index.files.sort()
        // Read branch and changes once. Never invoke repository-configured fsmonitor.
        let git = Process(), pipe = Pipe()
        git.executableURL = URL(fileURLWithPath:"/usr/bin/git")
        git.arguments = ["--no-optional-locks","-c","core.fsmonitor=false","-C",base.path,"status","--porcelain=v1","-b","-z","--no-renames","--untracked-files=all","--ignore-submodules=all","--","."]
        git.standardOutput = pipe
        git.standardError = FileHandle.nullDevice
        guard (try? git.run()) != nil else { return index }
        let data = pipe.fileHandleForReading.readDataToEndOfFile()
        git.waitUntilExit()
        guard git.terminationStatus == 0 else { return index }
        guard let prefix = try? GitChanges.git(base.path,["rev-parse","--show-prefix"]).dropLast() else { return index }
        for record in String(decoding:data,as:UTF8.self).split(separator:"\0") {
            if record.hasPrefix("## ") {
                index.branch = String(record.dropFirst(3)).components(separatedBy:"...")[0].replacingOccurrences(of:"No commits yet on ",with:"")
            } else {
                let relative = record.dropFirst(3)
                guard relative.hasPrefix(prefix) else { continue }
                let path = String(relative.dropFirst(prefix.count))
                index.changed.append(path)
                index.states[path] = String(record.prefix(2))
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

struct FileBadge: View {
    let path:String
    static func kind(_ path:String) -> (String,Color) {
        switch (path as NSString).pathExtension.lowercased() {
        case "json","jsonl": return ("curlybraces",.orange)
        case "js","jsx","cjs","mjs": return ("JS",.orange)
        case "ts","tsx": return ("TS",.blue)
        case "py": return ("PY",.blue)
        case "swift": return ("swift",.orange)
        case "md","mdx": return ("text.document",.green)
        case "jpg","jpeg","png","svg","webp","gif": return ("photo.fill",.pink)
        case "tar","zip","gz": return ("doc.zipper",.orange)
        case "html","css","rs","go","sh": return ("chevron.left.forwardslash.chevron.right",.purple)
        default: return ("doc.fill",.secondary)
        }
    }
    var body: some View {
        let (mark,tint) = Self.kind(path)
        Group {
            if mark.count == 2 {
                Text(mark).font(.system(size:9,weight:.bold)).frame(width:16,height:15)
                    .background(tint.opacity(0.14),in:RoundedRectangle(cornerRadius:4))
            } else { Image(systemName:mark).font(.caption) }
        }.foregroundStyle(tint).frame(width:16).accessibilityHidden(true)
    }
}

struct SourcePreview: View {
    let text:String
    // Match only short, single-line tokens. Long or minified lines stay plain.
    private static let tokens = try! NSRegularExpression(pattern:#""(?:[^"\\]|\\.)*"|'(?:[^'\\]|\\.)*'|//.*|#.*|\b(?:true|false|null|nil|def|class|function|return|let|const|var|import|from|if|else|func|struct|async|await|[0-9]+)\b"#)
    static func highlight(_ line:String) -> AttributedString {
        var result = AttributedString(line)
        guard line.utf8.count < 1500 else { return result }
        for match in tokens.matches(in:line,range:NSRange(line.startIndex...,in:line)) {
            guard let span = Range(match.range,in:line),
                  let range = Range(span,in:result) else { continue }
            let token = line[span]
            let key = line[span.upperBound...].drop(while:{ $0.isWhitespace }).first == ":"
            let quoted = token.first == "\"" || token.first == "'"
            result[range].foregroundColor = quoted ? (key ? Color.red : Color.green) :
                token.hasPrefix("/") || token.hasPrefix("#") ? Color.secondary : Color.purple
        }
        return result
    }
    var body: some View {
        let lines = text.components(separatedBy:"\n")
        GeometryReader { size in
            ScrollView([.horizontal,.vertical]) {
                LazyVStack(alignment:.leading,spacing:0) {
                    ForEach(lines.indices,id:\.self) { i in
                        HStack(alignment:.top,spacing:14) {
                            Text(String(i+1)).foregroundStyle(.secondary).frame(width:48,alignment:.trailing)
                            Text(Self.highlight(lines[i])).fixedSize().textSelection(.enabled)
                        }.padding(.vertical,3)
                    }
                }.font(.system(size:13,design:.monospaced)).padding(.vertical,6)
                    .frame(minWidth:size.size.width,alignment:.leading)
            }
        }
    }
}


struct ProjectBrowser: View {
    let root:String
    let outputs:[String]
    let attach:(String)->Void
    final class BrowserState: ObservableObject {
    @Published var hovered:String?
    @Published var showingChanges = false
    @Published var scope = "Working tree"
    @Published var loadedRevision:UUID?
    func reset() {
        showingChanges = false; hovered = nil; scope = "Working tree"; loadedRevision = nil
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

    private var file:URL? {
        let path = view.selected
        let base = URL(fileURLWithPath:root).standardizedFileURL.resolvingSymlinksInPath()
        let url = base.appendingPathComponent(path)
        guard view.index.files.contains(path), url.resolvingSymlinksInPath().path == url.path else { return nil }
        return url
    }

    private func row(_ path:String, full:Bool = false) -> some View {
        let folder = path.hasSuffix("/")
        let flat = full || !view.filter.isEmpty
        let depth = flat ? 0 : path.dropLast().filter { $0 == "/" }.count
        let active = view.selected == path
        let state = view.index.states[path] ?? ""
        return Button {
            if folder {
                if !view.expanded.insert(path).inserted { view.expanded.remove(path) }
            } else {
                view.selected = path
                view.scope = state.last == " " ? "Staged" : "Working tree"
                view.showingChanges = full || state.contains("D")
                if state.isEmpty { view.showingChanges = false }
            }
        } label: {
            HStack(spacing:6) {
                if folder {
                    Image(systemName:view.expanded.contains(path) ? "chevron.down" : "chevron.right")
                        .font(.caption2).foregroundStyle(.secondary).frame(width:16)
                } else { FileBadge(path:path) }
                Text(flat ? path : (path as NSString).lastPathComponent)
                    .lineLimit(1).truncationMode(.middle)
                Spacer(minLength:0)
                if !state.isEmpty {
                    let status = state.contains("D") ? "Deleted" : state.contains("?") || state.contains("A") ? "New" : "Modified"
                    Text(status).font(.caption2).foregroundStyle(status == "New" ? Color.green : status == "Deleted" ? .red : .blue)
                }
            }.padding(.leading,CGFloat(min(depth,5))*12+5).padding(.trailing,5)
                .frame(maxWidth:.infinity,minHeight:29,alignment:.leading)
                .contentShape(Rectangle()).background(Color.accentColor.opacity(active ? 0.11 : view.hovered == path ? 0.06 : 0),in:RoundedRectangle(cornerRadius:6))
                .overlay(RoundedRectangle(cornerRadius:6).strokeBorder(Color.accentColor.opacity(active ? 0.8 : 0)))
        }.buttonStyle(.plain).help(path).onHover { view.hovered = $0 ? path : nil }
    }

    private func actions(compact:Bool) -> some View {
        HStack(spacing:8) {
            if !view.selected.isEmpty {
                Button { view.showingChanges.toggle() } label: {
                    HStack(spacing:5) {
                        Image(systemName:view.showingChanges ? "doc" : "plus.forwardslash.minus")
                        if !compact { Text(view.showingChanges ? "Show file" : "Show changes") }
                    }
                }.help(view.showingChanges ? "Show file" : "Show changes")
            }
            Button { view.tree = true; searching = true } label: { Image(systemName:"doc.text.magnifyingglass") }.help("Find a file")
            if let url = file {
                Menu {
                    Button("Attach to chat") { attach(view.selected) }
                    Button("Reveal in Finder") { NSWorkspace.shared.activateFileViewerSelecting([url]) }
                    if let app = NSWorkspace.shared.urlForApplication(withBundleIdentifier:"com.microsoft.VSCode") {
                        Button("Open in Visual Studio Code") {
                            NSWorkspace.shared.open([url],withApplicationAt:app,configuration:.init())
                        }
                    }
                } label: { Label("Open",systemImage:"arrow.up.forward.app") }.fixedSize()
            }
            Button { view.revision = UUID() } label: { Image(systemName:"arrow.clockwise") }.help("Refresh files")
            Button { view.tree.toggle() } label: {
                Image(systemName:view.tree ? "folder.fill" : "folder").foregroundStyle(view.tree ? Color.accentColor : .secondary)
            }.help("Toggle file tree")
        }.buttonStyle(.plain)
    }

    private var toolbar: some View {
        HStack(spacing:12) {
            let name = (view.selected as NSString).lastPathComponent
            let parent = (view.selected as NSString).deletingLastPathComponent
            HStack(spacing:5) {
                Text(parent.isEmpty ? "/" : "/ " + parent.replacingOccurrences(of:"/",with:" / ") + " /")
                    .foregroundStyle(.secondary).truncationMode(.head)
                Text(name).fontWeight(.medium).truncationMode(.middle).layoutPriority(1)
            }.lineLimit(1).help(view.selected)
            Spacer(minLength:0)
            ViewThatFits(in:.horizontal) {
                actions(compact:false).fixedSize()
                actions(compact:true).labelStyle(.iconOnly).fixedSize()
            }
        }.padding(.horizontal,12).frame(height:46)
    }


    var body: some View {
        VStack(spacing:0) {
            toolbar
            Divider()
            GeometryReader { size in
                HStack(spacing:0) {
                    VStack(spacing:12) {
                        if view.selected.isEmpty {
                            Image(systemName:"folder").font(.title).foregroundStyle(.secondary)
                            Text("Open file").font(.headline)
                            Text("Select a file from the project tree.").foregroundStyle(.secondary).multilineTextAlignment(.center).padding(.horizontal,12)
                        } else {
                            if view.showingChanges {
                                Picker("Compare",selection:$view.scope) {
                                    ForEach(["Working tree","Staged","Branch"],id:\.self) { Text($0) }
                                }.labelsHidden()
                                if view.preview.hasPrefix("diff ") || view.preview.hasPrefix("--- ") {
                                    DiffBody(patch:view.preview).padding(.horizontal,8)
                                } else { Text(view.preview).foregroundStyle(.secondary); Spacer() }
                            } else {
                                SourcePreview(text:view.preview).id(view.selected)
                            }
                        }
                    }.frame(maxWidth:.infinity,maxHeight:.infinity).padding(.vertical,10)
                    if view.tree {
                        Divider()
                        VStack(spacing:10) {
                            HStack {
                                Image(systemName:"magnifyingglass")
                                TextField("Filter files…",text:$view.filter).textFieldStyle(.plain).focused($searching)
                            }.padding(8).overlay(Capsule().strokeBorder(.secondary.opacity(0.3))).clipShape(Capsule())
                            ScrollView {
                                LazyVStack(alignment:.leading,spacing:1) {
                                    DisclosureGroup("Changed files",isExpanded:$view.changesOpen) {
                                        let paths = Set(view.index.changed + outputs.compactMap { $0.hasPrefix(root+"/") ? String($0.dropFirst(root.count+1)) : nil })
                                        if paths.isEmpty { Text("No changes").foregroundStyle(.secondary) }
                                        ForEach(paths.sorted().filter { view.filter.isEmpty || $0.localizedStandardContains(view.filter) },id:\.self) { row($0,full:true) }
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
        }.task(id:[root,view.revision.uuidString]) {
            let project = root
            let result = await Task.detached(priority:.utility) { ProjectIndex.read(project) }.value
            if !Task.isCancelled { view.index = result; view.loadedRevision = view.revision }
        }.task(id:[root,view.selected,view.loadedRevision?.uuidString ?? "",view.scope,view.showingChanges.description]) {
            let path = view.selected, project = root, comparison = view.scope, changes = view.showingChanges
            view.preview = ""
            guard !path.isEmpty, view.loadedRevision == view.revision else { return }
            let selectedFile = file
            let text = await Task.detached(priority:.utility) {
                if changes {
                    guard let patch = try? GitChanges.diff(project,scope:comparison,path:path) else { return "Comparison unavailable or larger than 1 MB." }
                    return patch.isEmpty ? "No changes in this comparison." : patch
                }
                guard let file = selectedFile else { return "File unavailable" }
                guard let handle = try? FileHandle(forReadingFrom:file) else { return "Unable to open file" }
                defer { try? handle.close() }
                guard let data = try? handle.read(upToCount:65536) else { return "Empty file" }
                guard !data.contains(0) else { return "Binary file" }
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
    let session:EditSession?
    struct Entry: Identifiable {
        let path:String
        let status:String
        var id:String { path }
        var color:Color {
            switch status {
            case "New": return .green
            case "Deleted", "Missing": return .orange
            case "Changed": return .blue
            default: return .secondary
            }
        }
    }
    final class Model:ObservableObject {
        @Published var entries = [Entry]()
        @Published var fallback = false
        @Published var filter = ""
        @Published var path = ""
        @Published var scope = "Working tree"
        @Published var patch = ""
        @Published var status = ""
        @Published var revision = UUID()
    }
    @StateObject private var model = Model()

    nonisolated static func git(_ root:String,_ args:[String], allowDiffExit:Bool = false) throws -> String {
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
        guard task.terminationStatus == 0 || (allowDiffExit && task.terminationStatus == 1) else { throw CocoaError(.fileReadUnknown) }
        return String(decoding:data,as:UTF8.self)
    }

    nonisolated static func arguments(_ scope:String) -> [String] {
        var args = ["diff","--no-color","--no-ext-diff","--no-textconv","--no-renames","--relative"]
        if scope == "Staged" { args.append("--cached") }
        if scope == "Branch" { args.append("@{upstream}...HEAD") }
        return args
    }

    nonisolated static func entries(_ root:String,scope:String) throws -> [Entry] {
        let raw = try git(root,arguments(scope)+["--name-status","-z","--","."])
        let fields = raw.split(separator:"\0").map(String.init)
        guard fields.count.isMultiple(of:2) else { throw CocoaError(.fileReadCorruptFile) }
        var rows = [Entry]()
        for i in stride(from:0,to:fields.count,by:2) {
            let label = ["A":"New","D":"Deleted","U":"Conflict","T":"Type changed"][fields[i]] ?? "Changed"
            rows.append(Entry(path:fields[i+1],status:label))
        }
        if scope == "Working tree" {
            let others = try git(root,["ls-files","--others","--exclude-standard","-z","--","."])
            rows += others.split(separator:"\0").map { Entry(path:String($0),status:"New") }
        }
        return rows
    }

    nonisolated static func diff(_ root:String,scope:String,path:String) throws -> String {
        let tracked = try git(root,arguments(scope)+["--",path])
        guard scope == "Working tree", tracked.isEmpty else { return tracked }
        let others = try git(root,["ls-files","--others","--exclude-standard","-z","--",path])
        guard others == path + "\0" else { return tracked }
        let base = URL(fileURLWithPath:root).standardizedFileURL.resolvingSymlinksInPath()
        let file = base.appendingPathComponent(path)
        guard file.resolvingSymlinksInPath().path == file.path,
              try file.resourceValues(forKeys:[.isRegularFileKey]).isRegularFile == true else { throw CocoaError(.fileReadUnknown) }
        return try git(root,["diff","--no-index","--no-color","--no-ext-diff","--no-textconv","--","/dev/null",path],allowDiffExit:true)
    }

    var body: some View {
        VStack(alignment:.leading,spacing:10) {
            HStack {
                Picker("Changes",selection:$model.scope) {
                    ForEach(["Working tree","Staged","Branch"],id:\.self) { Text($0) }
                }.labelsHidden().fixedSize().help("Branch compares HEAD with its upstream merge base")
                Spacer()
                Text("\(model.entries.count) files").foregroundStyle(.secondary)
                Button { model.revision = UUID() } label: { Image(systemName:"arrow.clockwise") }.help("Refresh changes")
            }
            if !model.status.isEmpty { Text(model.status).foregroundStyle(.secondary) }
            if !model.entries.isEmpty {
                TextField("Filter files…",text:$model.filter).textFieldStyle(.roundedBorder)
                ScrollView {
                    LazyVStack(alignment:.leading,spacing:3) {
                        ForEach(model.entries.filter { model.filter.isEmpty || $0.path.localizedStandardContains(model.filter) }) { entry in
                            let path = entry.path
                            let file = model.fallback ? URL(fileURLWithPath:path) : URL(fileURLWithPath:root).appendingPathComponent(path)
                            let missing = entry.status == "Missing" || entry.status == "Deleted"
                            HStack(spacing:6) {
                                Button { model.path = path } label: {
                                    HStack(spacing:6) {
                                        FileBadge(path:path)
                                        Text(model.fallback ? file.lastPathComponent : path).lineLimit(1).truncationMode(.middle)
                                        Spacer(minLength:0)
                                        Text(entry.status).font(.caption.weight(.medium)).fixedSize()
                                            .foregroundStyle(entry.color).padding(.horizontal,7).padding(.vertical,3)
                                            .background(entry.color.opacity(0.12),in:Capsule())
                                    }.frame(maxWidth:.infinity,alignment:.leading).contentShape(Rectangle())
                                }.buttonStyle(.plain).help(path)
                                Button {
                                    NSWorkspace.shared.activateFileViewerSelecting([missing ? file.deletingLastPathComponent() : file])
                                } label: {
                                    Image(systemName:"folder").frame(width:26,height:26).contentShape(Rectangle())
                                }.buttonStyle(.plain).foregroundStyle(.secondary)
                                    .help(missing ? "Show parent folder in Finder" : "Reveal in Finder")
                                    .accessibilityLabel("Show \(file.lastPathComponent) in Finder")
                            }.padding(.horizontal,6).frame(height:32)
                                .background(Color.accentColor.opacity(model.path == path ? 0.14 : 0),in:RoundedRectangle(cornerRadius:6))
                        }
                    }
                }.frame(height:min(160,CGFloat(model.entries.count)*35))
                Divider()
                if model.fallback {
                    if model.entries.contains(where: { $0.path == model.path && $0.status != "Missing" }) {
                        ProjectPreview(url:URL(fileURLWithPath:model.path)).id(model.path)
                    }
                } else {
                    DiffBody(patch:model.patch).id(model.path)
                }
            }
            Spacer(minLength:0)
        }.frame(maxWidth:.infinity,maxHeight:.infinity)
        .task(id:[root,model.scope,model.revision.uuidString] + (session?.outputs ?? [])) {
            let scope = model.scope, folder = root
            model.entries = []; model.patch = ""; model.status = ""
            let rows = await Task.detached(priority:.utility) {
                folder.isEmpty ? nil : try? Self.entries(folder,scope:scope)
            }.value
            guard !Task.isCancelled else { return }
            model.fallback = rows == nil && scope == "Working tree"
            if let rows {
                model.entries = rows
                if rows.isEmpty { model.status = "No changes." }
            } else if model.fallback, let session, let outputs = session.outputs, !outputs.isEmpty {
                model.entries = outputs.map { path in
                    let exists = FileManager.default.fileExists(atPath:path) && URL(fileURLWithPath:path).resolvingSymlinksInPath().path == path
                    return Entry(path:path,status:exists ? (session.fileEvents?[path] ?? .saved).rawValue : "Missing")
                }
                model.status = "Git comparison unavailable. Showing session files."
            } else {
                model.status = scope == "Branch" ? "No upstream comparison available." : "Open a Git project to compare files."
            }
            if !model.entries.contains(where: { $0.path == model.path }) { model.path = model.entries.first?.path ?? "" }
        }.task(id:[root,model.scope,model.path,model.revision.uuidString,model.fallback.description]) {
            let name = model.path, scope = model.scope, folder = root
            guard !model.fallback, !name.isEmpty, !folder.isEmpty else { return }
            model.patch = ""
            let text = await Task.detached(priority:.utility) { try? Self.diff(folder,scope:scope,path:name) }.value
            if !Task.isCancelled { model.patch = text ?? "Diff unavailable or larger than 1 MB." }
        }
    }
}
