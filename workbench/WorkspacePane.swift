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

    func send(_ command: String, runtime: URL, project: String, online: Bool) {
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
        task.arguments = ["-B","workbench/terminal_session.py",directory.path,project,online ? "online" : "offline"]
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
    case launcher, side, terminal, files, web, page(UUID)
}

struct WikiPage: Codable, Identifiable {
    var id = UUID()
    var title = ""
    var body = ""
    var label:String { title.isEmpty ? "Untitled page" : title }
}

struct WikiEditor: View {
    @Binding var page: WikiPage
    @Binding var preview: Bool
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
