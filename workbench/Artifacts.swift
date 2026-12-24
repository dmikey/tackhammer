import SwiftUI
import WebKit
import Vision
import CryptoKit
import UniformTypeIdentifiers

struct ArtifactDraft: Codable, Sendable {
    static let inlineFormats: Set<String> = ["svg","mmd","html","dashboard"]
    var title:String
    var format:String
    var source:String
    var ext:String {
        switch format {
        case "dashboard": return "html"
        case "slides": return "md"
        case "project": return "json"
        case "code": return "txt"
        default: return format
        }
    }
    static func portableFormat(_ text:String) -> String? {
        let q = text.folding(options:[.diacriticInsensitive,.caseInsensitive], locale:Locale(identifier:"en_US"))
        func has(_ pattern:String) -> Bool { q.range(of:pattern,options:.regularExpression) != nil }
        guard has(#"^\s*(?:(?:please|can you|could you|would you|will you|i need|i want|i.d like|let.s|help me|now|also)\s+)*(?:write|generate|give me|draft|create|produce|make|design|compose|prepare|build|put together|export|save|format|turn)\b"#),
              !has(#"\b(?:don.t|never|do not|explain|instructions|tutorial|how to|plan only|existing|attached|instead of|without|script|function|parser|program|application|api|server|mcp|ticket|upload|email it|send it)\b"#) else { return nil }
        let word=has(#"\b(?:docx|word (?:file|doc(?:ument)?|format)|(?:in|as|to|for) (?:a |an )?(?:ms |microsoft )?word)\b"#)
        let pdf=has(#"\bpdf\b"#)
        if word != pdf { return word ? "docx" : "pdf" }
        if has(#"\b(?:resume|cv|cover letter|memo|business letter)\b"#) && !has(#"\b(?:resume the|resume my|resume this|html|markdown|csv)\b"#) { return "md" }
        return nil
    }

    @MainActor func portableFile() throws -> URL {
        guard ["docx","pdf"].contains(format) else { throw CocoaError(.fileWriteUnknown) }
        let data = try ResponseDocument.data(source,word:format=="docx")
        let fm = FileManager.default
        let dir = fm.temporaryDirectory.appendingPathComponent("Tackhammer-"+UUID().uuidString)
        try fm.createDirectory(at:dir,withIntermediateDirectories:false,attributes:[.posixPermissions:0o700])
        let path = dir.appendingPathComponent("Document."+format)
        try data.write(to:path,options:.withoutOverwriting)
        return path
    }

    static func kind(_ text:String, table:Bool = false) -> String? {
        // Quoted values are content, not requests for a file format.
        let intent = text.replacingOccurrences(
            of: #"(?<![\w])(?:'[^'\n]*'|"[^"\n]*"|‘[^’\n]*’|“[^”\n]*”|`[^`\n]*`)(?![\w])"#,
            with:" ", options:.regularExpression)
        let q = intent.lowercased()
        func matches(_ pattern:String) -> Bool { q.range(of:pattern,options:.regularExpression) != nil }
        if matches(#"\b(don't|do not|how (can|do|would) i|explain how|what is)\b"#) { return nil }
        if table {
            return matches(#"\b(dashboard|visuali[sz]e|chart|graph|plot)\b"#) ? "dashboard" : nil
        }
        // The deliverable can be a name for a document rather than a document.
        if matches(#"^(?:please |could you |can you )?(?:give me|suggest|propose|write|draft|come up with) (?:a |an |one |some )?(?:[a-z-]+ ){0,2}(?:titles?|names?|taglines?|slogans?|headlines?|captions?) (?:for|about|of)\b"#),
           !matches(#"\b(?:save|export|download|attach|file|create|publish|then|and write|and draft)\b"#) { return nil }
        if let portable = portableFormat(intent) { return portable }
        guard matches(#"\b(build|create|draw|generate|design|make|draft|write|give me|compose)\b"#) || q.hasPrefix("/artifact ") else { return nil }
        // A playable standalone request belongs in the offline preview. Keep
        // project builds, writing about games and tool requests on their own routes.
        if matches(#"\b(?:games?|playable|platformer|arcade|shooter|racer|endless runner|3[ -]?d (?:runner|jumper|rail shooter|platform game)|side.scrolling runner|puzzler|side.scroller|breakout|(?:kinetic|interactive) sculpture|three[ .-]?js|webgl|3[ -]?d (?:scene|demo|simulation|visuali[sz]ation|animation|viewer))\b"#),
           !matches(#"\b(?:repo|project|existing|golang|in go|using go|with go|go game|go module|ebiten|ebitengine|cargo|bevy|wasm|module[s]?|multi-file|react|next\.?js|node\.?js|tanstack|vite|npm|typescript|unity|godot|unreal|swift|python|rust|server|backend|multiplayer|ios|android|mcp|ticket|issues?|story|script|rules|essay|poem|ideas?|proposal|tutorial|explain|readme|slides|pitch|document|plan|roadmap|assets?|logo|image|picture|illustration|poster|website|landing page|tracker|scoreboard|schedule|review|game design|card game rules)\b"#),
           !matches(#"\b(?:how to|should i|can i|do i|don’t|never|without (?:a )?game)\b"#) {
            return "game"
        }
        if matches(#"\bmermaid\b"#) { return "mmd" }
        if matches(#"\bsvg\b"#) { return "svg" }
        if matches(#"\b(flowchart|flow chart|sequence diagram|state diagram|tree diagram|process diagram|org chart)\b"#) { return "mmd" }
        if matches(#"\b(bar chart|line chart|pie chart|line graph|bar graph|piano diagram|keyboard diagram|cycle diagram|timeline diagram)\b"#) { return "svg" }
        if matches(#"\b(?:poster|postcard|greeting card|invitation card|flyer|business card|event card)\b"#),
           !matches(#"\b(?:copy|wording|ideas|headlines?|captions?|text only|repo|project)\b"#) { return "html" }
        if matches(#"\b(slides|slideshow|slide deck|presentation|pitch deck)\b"#) { return "slides" }
        if matches(#"\b(spreadsheet|csv)\b"#) { return "csv" }
        // Ambiguous nouns in a visual brief need a tool or project signal.
        let cargoTool = matches(#"\bcargo\b"#) && (
            !matches(#"\b(?:illustration|poster|print|artwork|graphic|drawing|portrait|illustrated)\b"#) ||
            matches(#"\b(?:using|via|run|invoke|install|with)\s+cargo\b|\bcargo(?:\.toml|\.lock|\s+(?:build|run|new|init|add|check|test|fmt|doc|clippy|install|update|package|workspace|crate|toolchain))\b"#))
        if matches(#"\b(html|website|web page|landing page|dashboard|interactive chart)\b"#) &&
            !cargoTool && !matches(#"\b(repo|project|golang|in go|using go|with go|rust|react|next[. -]?js|node[. -]?js|tanstack|vite|npm|full[ -]?stack|back[ -]?end|server[ -]?side|django|flask|fastapi|fastify|express[. -]?js|rails|laravel)\b"#) { return "html" }
        if matches(#"\b(markdown document|report|document|proposal|briefing|essay)\b"#) { return "md" }
        return q.hasPrefix("/artifact ") ? "md" : nil
    }
    static func wantsNodeServer(_ text:String) -> Bool {
        let q=text.lowercased()
        func has(_ pattern:String)->Bool { q.range(of:pattern,options:.regularExpression) != nil }
        return has(#"\bnode(?:\.?js|\s+js)?\b"#)
            && has(#"\b(?:backend|back.end|server|serve|powered|api)\b"#)
            && has(#"\b(?:make|build|create|add|use|give|convert|serve|power|run|connect|wire|switch|turn|move|port)\b"#)
            && has(#"\b(?:this|it|that|dashboard|page|html|artifact|site|backend|back.end)\b"#)
            && !has(#"\b(?:explain|how|why|example|instead of|not|never|without|don.t|avoid|compare|ticket|issue|mcp|plan)\b"#)
    }
    static func revision(_ text:String) -> Bool {
        let q = text.lowercased()
        return q.range(of:#"^(?:(?:can you|could you|please|now|and|then)\s+)*(?:make (?:it|this|that|the)|edit|update|change|revise|switch|add|remove|rewrite|shorten|expand|recolor|show (?:it|me a monthly)|group|break (?:it|this) down|export|save (?:it|as)|use (?:a )?(?:dark|light))\b"#,options:.regularExpression) != nil
    }
}

struct ArtifactVersion: Codable, Identifiable, Sendable {
    var id = UUID()
    var date = Date()
    var label:String
    func url(_ history:URL) -> URL {
        history.deletingLastPathComponent().appendingPathComponent("Artifacts").appendingPathComponent(id.uuidString+".json")
    }
    func load(_ history:URL) throws -> ArtifactDraft {
        try JSONDecoder().decode(ArtifactDraft.self,from:Data(contentsOf:url(history)))
    }
}

struct StudioArtifact: Codable, Identifiable, Sendable {
    var id = UUID()
    var title:String
    var format:String
    var versions:[ArtifactVersion] = []
    var reviews:[DesignReview]?
    var folder:String?
    var name:String?
    func readFile(in root:String) throws -> ArtifactDraft {
        guard let name, folder == root, !root.isEmpty, !name.contains("/"), !name.hasPrefix(".") else {
            throw MediaFailure("Open the original workspace to view this file.")
        }
        let url = URL(fileURLWithPath:root).appendingPathComponent(name)
        let attrs = try url.resourceValues(forKeys:[.isSymbolicLinkKey,.isRegularFileKey,.fileSizeKey])
        guard attrs.isRegularFile == true, attrs.isSymbolicLink != true, (attrs.fileSize ?? Int.max) <= 2_000_000,
              ProjectFiles.inside(url,root:root) else { throw MediaFailure("File unavailable or larger than 2 MB.") }
        return ArtifactDraft(title:title,format:format,source:try String(contentsOf:url,encoding:.utf8))
    }
    static func filename(_ draft:ArtifactDraft,in root:String) throws -> String {
        var title = draft.title
        if draft.format == "html", let range = draft.source.range(of:#"(?i)(?<=<title>)[^<]{1,100}(?=</title>)"#,options:.regularExpression) {
            title = String(draft.source[range])
        } else if draft.format == "html" && title.lowercased().contains("dashboard") { title = "dashboard" }
        let words = title.lowercased().split { !$0.isLetter && !$0.isNumber }.prefix(6)
        let stem = String(words.joined(separator:"-").prefix(48))
        let base = stem.isEmpty || stem.utf8.count > 150 ? "document" : stem
        for n in 1...999 {
            let name = base+(n == 1 ? "" : "-\(n)")+"."+draft.ext
            let url = URL(fileURLWithPath:root).appendingPathComponent(name)
            if !FileManager.default.fileExists(atPath:url.path), (try? FileManager.default.destinationOfSymbolicLink(atPath:url.path)) == nil { return name }
        }
        throw MediaFailure("Choose another filename.")
    }
    var icon:String {
        switch format {
        case "dashboard": return "chart.bar"
        case "html": return "globe"
        case "mmd": return "point.3.connected.trianglepath.dotted"
        case "svg": return "paintbrush"
        case "slides": return "rectangle.on.rectangle"
        case "csv": return "tablecells"
        case "code": return "chevron.left.forwardslash.chevron.right"
        default: return "doc.text"
        }
    }
}

extension WorkbenchState {
    var selectedArtifact:StudioArtifact? {
        active?.artifacts?.first(where:{ $0.id == artifactID }) ?? active?.artifacts?.last
    }

    @discardableResult
    func saveArtifact(_ draft:ArtifactDraft,owner:UUID,target:UUID?,base:UUID?,label:String,folder:String? = nil,expected:String? = nil) throws -> UUID {
        guard let i = sessions.firstIndex(where:{ $0.id == owner }), draft.source.utf8.count <= 2_000_000 else {
            throw MediaFailure("Choose an artifact under 2 MB in an existing chat.")
        }
        let old = sessions[i].artifacts
        var all = old ?? []
        let index = all.firstIndex { $0.id == target } ?? all.endIndex
        if target == nil { all.append(StudioArtifact(title:draft.title,format:draft.format)) }
        guard index < all.count, all[index].versions.last?.id == base else {
            throw MediaFailure("A newer version exists. Reopen it before editing.")
        }
        let original = sessions[i]
        var snapshots = [URL]()
        var destination:URL?
        var previous:Data?
        func snapshot(_ value:ArtifactDraft,_ note:String) throws {
            let version = ArtifactVersion(label:String(note.prefix(80)))
            let path = version.url(history)
            try FileManager.default.createDirectory(at:path.deletingLastPathComponent(),withIntermediateDirectories:true,attributes:[.posixPermissions:0o700])
            try JSONEncoder().encode(value).write(to:path,options:.atomic)
            snapshots.append(path)
            all[index].versions.append(version)
        }
        do {
            if let folder {
                let sandbox = EditSession.sandbox(for:owner)
                guard !folder.isEmpty, folder == original.workspacePath || (original.workspacePath.isEmpty && folder == sandbox) else {
                    throw MediaFailure("The workspace changed. Reopen the file.")
                }
                if folder == sandbox {
                    try FileManager.default.createDirectory(atPath:folder,withIntermediateDirectories:true)
                    guard (try URL(fileURLWithPath:folder).resourceValues(forKeys:[.isSymbolicLinkKey])).isSymbolicLink != true else { throw MediaFailure("Invalid session folder.") }
                }
                if all[index].name != nil {
                    let current = try all[index].readFile(in:folder)
                    guard current.source.utf8.elementsEqual((expected ?? "").utf8), expected != nil else {
                        throw MediaFailure("The file changed on disk. Refresh before trying again.")
                    }
                    previous = Data(current.source.utf8)
                    if let last = all[index].versions.last, try last.load(history).source != current.source {
                        try snapshot(current,"Previous file contents")
                    }
                } else {
                    all[index].name = try StudioArtifact.filename(draft,in:folder)
                    all[index].folder = folder
                }
                destination = URL(fileURLWithPath:folder).appendingPathComponent(all[index].name!)
            } else if all[index].name != nil { throw MediaFailure("File remains unchanged.") }
            try snapshot(draft,label)
            all[index].title = draft.title
            if let url = destination {
                guard let folder, ProjectFiles.inside(url,root:folder) else { throw MediaFailure("Invalid destination.") }
                let bytes = Data(draft.source.utf8)
                if previous == nil { try bytes.write(to:url,options:.withoutOverwriting) }
                else { try bytes.write(to:url,options:.atomic) }
                sessions[i].outputs = [url.path] + (original.outputs ?? []).filter { $0 != url.path }
                var events = original.fileEvents ?? [:]
                if events[url.path] != .created { events[url.path] = previous == nil ? .created : .modified }
                sessions[i].fileEvents = events
            }
            sessions[i].artifacts = all
            guard persist() else {
                if let url = destination, (try? Data(contentsOf:url)) == Data(draft.source.utf8) {
                    if let previous { try previous.write(to:url,options:.atomic) }
                    else { try FileManager.default.removeItem(at:url) }
                }
                throw MediaFailure("Couldn’t save file history.")
            }
        } catch {
            sessions[i] = original
            for path in snapshots { try? FileManager.default.removeItem(at:path) }
            throw error
        }
        if session == owner { artifactID = all[index].id }
        return all[index].id
    }
}

private extension String {
    var markupEscaped:String {
        replacingOccurrences(of:"&",with:"&amp;").replacingOccurrences(of:"<",with:"&lt;")
            .replacingOccurrences(of:">",with:"&gt;").replacingOccurrences(of:"\"",with:"&quot;")
    }
}

extension ArtifactDraft {
    func markup(mermaid:URL?) throws -> String {
        let css = "<style>body{font:16px/1.55 system-ui;margin:0;padding:24px;color:#1d2829;background:#fff;overflow-wrap:anywhere}pre{white-space:pre-wrap}article{padding:5%;margin-bottom:18px;border:1px solid #dce4e0;border-radius:14px;break-after:page}h1{line-height:1.1}svg{max-width:100%;height:auto}</style>"
        func document(_ text:String) -> String {
            text.components(separatedBy:"\n").map { line in
                let tag = line.hasPrefix("### ") ? "h3" : line.hasPrefix("## ") ? "h2" : line.hasPrefix("# ") ? "h1" : "p"
                let body = tag == "p" ? line : String(line.drop(while: { $0 == "#" }))
                return "<"+tag+">"+body.markupEscaped+"</"+tag+">"
            }.joined()
        }
        switch format {
        case "html","dashboard": return source
        case "svg": return css+source
        case "slides": return css+source.components(separatedBy:"\n---\n").map { "<article>"+document($0)+"</article>" }.joined()
        case "md": return css+document(source)
        case "project":
            guard let files = try? JSONDecoder().decode([String:String].self,from:Data(source.utf8)) else {
                return css+"<p>Use a JSON object with a filename and text for each file.</p>"
            }
            return css+files.keys.sorted().map { name in
                "<details open><summary>"+name.markupEscaped+"</summary><pre>"+(files[name] ?? "").markupEscaped+"</pre></details>"
            }.joined()
        case "csv":
            return css+"<textarea hidden>"+source.markupEscaped+"</textarea>"+#"""
            <style>table{width:100%;border-collapse:collapse;font-size:14px;font-variant-numeric:tabular-nums}
            td,th{border:1px solid #dee6ea;text-align:left;padding:6px 10px;white-space:pre-wrap}
            th{background:#ebf4f2}tr:nth-child(odd){background:#f7f9fa}</style>
            <table></table><script>
            const text=document.querySelector('textarea').value,table=document.querySelector('table');
            let quoted=false,field='',row=[],count=0;
            function flush(){
              row.push(field);field='';
              const tr=table.insertRow();
              for(const value of row.slice(0,128)){
                const cell=document.createElement(count?'td':'th');cell.textContent=value;tr.append(cell)
              }
              row=[];count++
            }
            for(let i=0;i<text.length;i++){
              const c=text[i];
              if(c==='"'&&quoted&&text[i+1]==='"'){field+='"';i++}
              else if(c==='"')quoted=!quoted;
              else if(!quoted&&c===','){row.push(field);field=''}
              else if(!quoted&&c==='\n'){flush();if(count>=500)break}
              else field+=c
            }
            if(row.length||field)flush();
            table.createCaption().textContent='Preview · up to 500 rows and 128 columns';
            </script>
            """#

        case "mmd":
            guard let mermaid else { throw MediaFailure("Mermaid is missing from this build.") }
            let script = try String(contentsOf:mermaid,encoding:.utf8).replacingOccurrences(of:"</script",with:"<\\/script",options:.caseInsensitive)
            return css+"<pre class='mermaid'>"+source.markupEscaped+"</pre><script>"+script+"</script><script>mermaid.initialize({startOnLoad:false,securityLevel:'strict'});window.diagramReady=mermaid.run().catch(()=>{document.body.textContent='Check the diagram source.'})</script>"
        default: return css+"<pre>"+source.markupEscaped+"</pre>"
        }
    }

    func isolatedPage(mermaid:URL?) throws -> String {
        let content = try markup(mermaid:mermaid)
        // Opaque origin: scripts may update their own DOM, never navigate the studio or load remote assets.
        let policy = "default-src 'none'; script-src 'unsafe-inline'; style-src 'unsafe-inline'; img-src data: blob:; font-src data:; frame-src 'none'; connect-src 'none'; base-uri 'none'; form-action 'none'"
        let inner = "<!doctype html><meta http-equiv='x-dns-prefetch-control' content='off'><meta http-equiv='Content-Security-Policy' content=\""+policy+"\">"+content+"""
        <script>addEventListener('load',async()=>{await window.diagramReady;
        if(window.diagramReady && !document.querySelector('pre.mermaid svg')){parent.postMessage({invalidDiagram:true},'*');return}
        const measure=()=>parent.postMessage({height:document.documentElement.scrollHeight},'*');
        measure();new ResizeObserver(measure).observe(document.body)})</script>
        """
        return """
        <!doctype html><style>*{margin:0;border:0}iframe{width:100%;min-height:100vh;display:block}</style>
        <script>addEventListener('message',e=>{let f=document.querySelector('iframe');if(e.source!==f.contentWindow)return;
        if(e.data?.invalidDiagram){document.title='Invalid diagram';return}let h=Number(e.data?.height);if(Number.isFinite(h)&&h>0){f.dataset.height=h;f.style.height=Math.min(h,24000)+'px';document.title='Ready'}})</script>
        <iframe sandbox="allow-scripts" srcdoc="\(inner.markupEscaped)"></iframe>
        """
    }
}

@MainActor final class ArtifactPreview:NSObject,ObservableObject,WKNavigationDelegate {
    let web:WKWebView
    static var verifiedGame = false
    @Published var ready = false
    @Published var error:String?
    private var generation = UUID()
    override init() {
        let config = WKWebViewConfiguration()
        config.websiteDataStore = .nonPersistent()
        config.preferences.javaScriptCanOpenWindowsAutomatically = false
        web = WKWebView(frame:.zero,configuration:config)
        super.init()
        web.navigationDelegate = self
    }
    func webView(_ view:WKWebView,decidePolicyFor action:WKNavigationAction,decisionHandler:@escaping (WKNavigationActionPolicy)->Void) {
        let location = action.request.url?.absoluteString ?? ""
        decisionHandler(["about:blank","about:srcdoc"].contains(location) ? .allow : .cancel)
    }
    func webViewWebContentProcessDidTerminate(_ webView:WKWebView) {
        ready = false
        error = "Preview stopped. Reopen the artifact to try again."
    }
    func render(_ draft:ArtifactDraft,mermaid:URL? = Bundle.main.url(forResource:"mermaid.min",withExtension:"js",subdirectory:"Mermaid")) async {
        let key = UUID()
        generation = key
        ready = false
        error = nil
        web.stopLoading()
        do {
            let html = try await Task.detached { try draft.isolatedPage(mermaid:mermaid) }.value
            guard key == generation, !Task.isCancelled else { return }
            web.loadHTMLString(html,baseURL:nil)
            for _ in 0..<160 {
                try await Task.sleep(for:.milliseconds(100))
                guard key == generation else { return }
                if web.title == "Invalid diagram" { error = "Check the Mermaid source."; return }
                if !web.isLoading && web.title == "Ready" {
                    ready = true
                    if CommandLine.arguments.contains("--verify-draft-stream"), draft.source.contains("<script data-three=") {
                        Self.verifiedGame = true
                    }
                    return
                }
            }
            error = "Preview didn’t finish. Check the source file."
        } catch { if key == generation && !Task.isCancelled { self.error = error.localizedDescription } }
    }
    func capture() async throws -> NSImage {
        let key = generation, rect = web.bounds
        guard ready, rect.width > 1, rect.height > 1 else { throw MediaFailure("Wait for the preview to finish.") }
        let config = WKSnapshotConfiguration()
        config.rect = rect
        config.snapshotWidth = NSNumber(value:Double(rect.width * min(1, 1400 / max(rect.width,rect.height))))
        let image = try await web.takeSnapshot(configuration:config)
        guard generation == key, ready, web.bounds == rect else { throw MediaFailure("The preview changed. Try again.") }
        return image
    }

    func pdf() async throws -> Data {
        guard ready else { throw MediaFailure("Wait for the preview to finish.") }
        let key = generation
        let height = try await web.evaluateJavaScript("Math.max(Number(document.querySelector('iframe').dataset.height), document.documentElement.scrollHeight)") as? Double ?? 0
        guard height > 0, height <= 24000, web.bounds.width > 0, key == generation else { throw MediaFailure("This preview cannot fit in a PDF.") }
        let config = WKPDFConfiguration()
        config.rect = CGRect(x:0,y:0,width:web.bounds.width,height:height)
        let bytes = try await web.pdf(configuration:config)
        guard key == generation, bytes.starts(with:Data("%PDF".utf8)) else { throw MediaFailure("The preview changed. Try exporting again.") }
        return bytes
    }
}

struct ArtifactWeb:NSViewRepresentable {
    let preview:ArtifactPreview
    func makeNSView(context:Context) -> WKWebView { preview.web }
    func updateNSView(_ nsView:WKWebView,context:Context) {}
}

struct ArtifactPanel:View {
    @ObservedObject var state:WorkbenchState
    @StateObject private var preview = ArtifactPreview()
    @StateObject private var ui = ArtifactPanelState()
    let item:StudioArtifact
    let root:String
    let restore:(ArtifactDraft,String)->Void
    let editText:(StudioArtifact,DesignReview,String,String,[String:String])throws->Void
    private var version:ArtifactVersion? { item.versions.first { $0.id == ui.inspecting } ?? item.versions.last }
    private var historical:Bool { version?.id != item.versions.last?.id }

    var body:some View {
        VStack(spacing:0) {
            if let version {
                HStack(spacing:10) {
                    if historical {
                        Button("Restore") {
                            if let value = ui.shown, let current = ui.current { restore(value,current) }
                        }.disabled(state.busy || ui.shown == nil || ui.current == nil)
                    }
                    Menu {
                        ForEach(Array(item.versions.enumerated().reversed()),id:\.element.id) { index,v in
                            Button("v\(index+1) · \(v.label) · \(v.date.formatted())") { ui.inspecting = v.id == item.versions.last?.id ? nil : v.id }
                        }
                    } label: {
                        Label("v\((item.versions.firstIndex { $0.id == version.id } ?? 0)+1)",systemImage:"clock.arrow.circlepath")
                    }.fixedSize().help("Version history")
                    Spacer()
                    Menu {
                        Button("Review visible area…") {
                            Task { await capture(version,export:false) }
                        }.disabled(!preview.ready || ui.loadedID != version.id || ui.capturing)
                        if let reviews = item.reviews, !reviews.isEmpty {
                            Divider()
                            ForEach(reviews.reversed()) { review in
                                Button(review.label(item)) {
                                    if let image = NSImage(contentsOf:review.url(state.history)) {
                                        ui.review = ReviewCapture(data:review,image:image)
                                    } else { ui.notice = "Couldn’t load the saved review image." }
                                }
                            }
                        }
                    } label: {
                        Label("Review",systemImage:"bubble.left.and.text.bubble.right")
                    }.fixedSize().help("Pin feedback on a preview or reopen a review")
                    Button { if let shown = ui.shown { NSPasteboard.general.clearContents(); NSPasteboard.general.setString(shown.source,forType:.string); ui.notice = "Source copied" } } label: {
                        Image(systemName:"doc.on.doc")
                    }.help("Copy source").disabled(ui.shown == nil)
                    Menu {
                        Button("Save source…") { export(false) }
                        Button("Save visible area as PNG…") {
                            Task { await capture(version,export:true) }
                        }.disabled(!preview.ready || ui.loadedID != version.id || ui.capturing)
                        Button("Export PDF…") { export(true) }.disabled(!preview.ready)
                    } label: { Label("Export",systemImage:"square.and.arrow.up") }.fixedSize().disabled(ui.shown == nil)
                }.controlSize(.small).padding(.horizontal,10).frame(height:32)
                Divider()
                if historical { Text("Previous version · Restore to make it current").font(.caption).padding(7) }
                if !ui.notice.isEmpty { Text(verbatim:ui.notice).font(.caption).padding(7).textSelection(.enabled) }
                if let error = preview.error { Text(verbatim:error).foregroundStyle(.orange).padding(7) }
                ZStack {
                    ArtifactWeb(preview:preview).opacity(ui.shown != nil && preview.ready ? 1:0)
                    if !preview.ready && preview.error == nil && ui.notice.isEmpty { ProgressView("Preparing preview…") }
                }.task(id:version.id) {
                    ui.notice = ""
                    ui.shown = nil; ui.loadedID = nil
                    preview.ready = false
                    preview.error = nil
                    let history = state.history
                    do {
                        let latest = !historical
                        let entry = item, folder = root
                        let loaded = try await Task.detached {
                            if latest && entry.name != nil { return try entry.readFile(in:folder) }
                            return try version.load(history)
                        }.value
                        guard !Task.isCancelled else { return }
                        ui.shown = loaded
                        if latest { ui.current = loaded.source }
                        await preview.render(loaded)
                        if !Task.isCancelled { ui.loadedID = version.id }
                        if !Task.isCancelled, state.checkingReview, preview.ready {
                            try await Task.sleep(for:.milliseconds(350))
                            if item.versions.count == 1 && item.reviews == nil {
                                await capture(version,export:false)
                            } else if item.versions.count == 2 {
                                let page = try await preview.capture()
                                try ReviewCapture.png(page).write(to:history.deletingLastPathComponent().appendingPathComponent("after.png"))
                                state.reviewRepainted=true
                                try await Task.sleep(for:.milliseconds(1200))
                                await capture(version,export:false)
                            } else if item.versions.count == 3 {
                                let page=try await preview.capture()
                                try ReviewCapture.png(page).write(to:history.deletingLastPathComponent().appendingPathComponent("direct.png"))
                                state.directRepainted=true
                            }
                        }
                        if !Task.isCancelled && state.artifactPDF == version.id && preview.ready {
                            state.artifactPDF = nil
                            export(true)
                        }
                    } catch { if !Task.isCancelled { ui.notice = error.localizedDescription } }
                }
            }
        }
        .sheet(item:$ui.review) { capture in
            ReviewSheet(state:state,owner:state.session,item:item,capture:capture,editText:editText)
        }
        .onChange(of:item.versions.last?.id) { _,_ in ui.inspecting = nil }
        .onChange(of:state.artifactPDF) { _,id in
            guard let id, id == item.versions.last?.id else { return }
            if historical { ui.inspecting = nil; return }
            if preview.ready && ui.loadedID == id { state.artifactPDF = nil; export(true) }
        }
    }
    @MainActor private func capture(_ version:ArtifactVersion,export:Bool) async {
        guard !ui.capturing, ui.loadedID == version.id, let draft = ui.shown else { return }
        ui.capturing = true
        defer { ui.capturing = false }
        do {
            let size = preview.web.bounds.size
            let image = try await preview.capture()
            guard ui.loadedID == version.id else { return }
            if export {
                let panel = NSSavePanel()
                panel.nameFieldStringValue = ((item.name ?? "Preview") as NSString).deletingPathExtension+".png"
                panel.allowedContentTypes = [.png]
                guard panel.runModal() == .OK, let url = panel.url else { return }
                try ReviewCapture.png(image).write(to:url,options:.atomic)
            } else {
                let review = DesignReview(version:version.id,digest:DesignReview.hash(draft.source),
                                          width:Int(size.width),height:Int(size.height))
                ui.review = ReviewCapture(data:review,image:image)
            }
        } catch { ui.notice = error.localizedDescription }
    }

    private func export(_ asPDF:Bool) {
        guard let shown = ui.shown else { return }
        let panel = NSSavePanel()
        let ext = asPDF ? "pdf" : shown.ext
        let stem = item.name.map { ($0 as NSString).deletingPathExtension } ?? shown.title.replacingOccurrences(of:"/",with:"-")
        panel.nameFieldStringValue = stem+"."+ext
        panel.allowedContentTypes = [UTType(filenameExtension:ext) ?? .data]
        guard panel.runModal() == .OK, let file = panel.url else { ui.notice = "Export cancelled"; return }
        Task { @MainActor in
            do {
                let bytes = asPDF ? try await preview.pdf() : Data(shown.source.utf8)
                try bytes.write(to:file,options:.atomic)
                ui.notice = "Saved "+file.lastPathComponent
            } catch { ui.notice = error.localizedDescription }
        }
    }
}

extension ArtifactDraft {
    static func imported(picture:ChatPicture?,recording:Recording?,result:EditResult?,history:URL,root:String) throws -> Self {
        if let recording {
            let text = try recording.cues(history).map { "[\($0.stamp)] \($0.text)" }.joined(separator:"\n")
            return Self(title:recording.name+" · Transcript",format:"txt",source:text)
        }
        if let picture, !picture.isPDF {
            let data = try Data(contentsOf:picture.file(history),options:.mappedIfSafe)
            guard data.count < 1_480_000 else { throw MediaFailure("Use a smaller image for an editable copy.") }
            let mime = UTType(filenameExtension:picture.format)?.preferredMIMEType ?? "image/png"
            return Self(title:picture.title,format:"svg",source:"<svg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 512 512'><image width='512' height='512' href='data:\(mime);base64,\(data.base64EncodedString())'/></svg>")
        }
        if let paths = result?.created, !paths.isEmpty {
            guard !root.isEmpty else { throw MediaFailure("Open the project folder to import its files.") }
            var contents = [String:String]()
            var total = 0
            for name in paths.prefix(40) {
                let url = URL(fileURLWithPath:root).appendingPathComponent(name)
                guard ProjectFiles.inside(url,root:root),
                      let size = try? url.resourceValues(forKeys:[.fileSizeKey]).fileSize,
                      size <= 1_500_000-total, let text = try? String(contentsOf:url,encoding:.utf8) else { continue }
                total += text.utf8.count
                contents[name] = text
            }
            guard contents.count == paths.count else { throw MediaFailure("This project could not be saved as a complete text snapshot. Check the files in the project folder.") }
            let data = try JSONSerialization.data(withJSONObject:contents,options:[.prettyPrinted,.sortedKeys,.withoutEscapingSlashes])
            return Self(title:"Project · "+URL(fileURLWithPath:root).lastPathComponent,format:"project",source:String(decoding:data,as:UTF8.self))
        }
        guard let answer = result?.visibleAnswer else { throw MediaFailure("There is no content to import.") }
        return Self(title:"Chat document",format:"md",source:answer)
    }
}

@MainActor final class ArtifactPanelState:ObservableObject {
    @Published var capturing = false
    @Published var review:ReviewCapture?
    @Published var loadedID:UUID?
    @Published var inspecting:UUID?
    @Published var shown:ArtifactDraft?
    @Published var current:String?
    @Published var notice = ""
}

// A review is a frozen viewport. Pins never drift when the live page reflows.
struct DesignReview: Identifiable, Codable, Sendable, Equatable {
    struct Note: Identifiable, Codable, Sendable, Equatable {
        var id = UUID()
        let x:Double
        let y:Double
        var text:String
        var resolved = false
    }
    var id = UUID()
    let version:UUID
    let digest:Data
    let width:Int
    let height:Int
    var notes:[Note] = []
    var open:[Note] { notes.filter { !$0.resolved } }
    static func hash(_ source:String) -> Data { Data(SHA256.hash(data:Data(source.utf8))) }
    func url(_ history:URL) -> URL {
        history.deletingLastPathComponent().appendingPathComponent("Artifacts").appendingPathComponent(id.uuidString+".png")
    }
    func label(_ item:StudioArtifact) -> String {
        let number = item.versions.firstIndex { $0.id == version }.map { "v"+String($0+1) } ?? "Earlier version"
        return "\(number) · \(open.count) open · " + String((notes.first?.text ?? "New review").prefix(40))
    }
    func brief(_ name:String) -> String {
        let lines = notes.enumerated().compactMap { index,note -> String? in
            guard !note.resolved else { return nil }
            return "Pin \(index+1). At \(Int((note.x*100).rounded()))% across, \(Int((note.y*100).rounded()))% down the visible area: \(note.text)"
        }
        return (["Revise this file (\(name)) using these review notes from a \(width) × \(height) viewport. Preserve unrelated content and behavior."] + lines).joined(separator:"\n")
    }
}

struct ReviewCapture:Identifiable {
    let data:DesignReview
    let image:NSImage
    var id:UUID { data.id }

    static func png(_ image:NSImage) throws -> Data {
        guard let tiff = image.tiffRepresentation, let bitmap = NSBitmapImageRep(data:tiff),
              let png = bitmap.representation(using:.png,properties:[:]) else {
            throw MediaFailure("Couldn’t encode the preview image.")
        }
        return png
    }
}

extension WorkbenchState {
    func removeUnusedReview(_ review:DesignReview) {
        guard !sessions.contains(where:{ chat in
            chat.artifacts?.contains { $0.reviews?.contains(where: { $0.id == review.id }) == true } == true
        }) else { return }
        try? FileManager.default.removeItem(at:review.url(history))
    }

    // Persist the image once, outside the JSON transcript. Never send pixels to a model.
    @MainActor func changeReview(owner:UUID,artifact:UUID,from old:DesignReview,to next:DesignReview,image:NSImage) throws {
        guard owner == session, let i = sessions.firstIndex(where:{ $0.id == owner }),
              var all = sessions[i].artifacts, let j = all.firstIndex(where:{ $0.id == artifact }),
              all[j].versions.contains(where:{ $0.id == old.version }), old.id == next.id,
              next.version == old.version, next.digest == old.digest else { throw MediaFailure("Reopen the original file.") }
        var reviews = all[j].reviews ?? []
        let index = reviews.firstIndex { $0.id == old.id }
        guard index.map({ reviews[$0] == old }) ?? old.notes.isEmpty else { throw MediaFailure("The review changed. Reopen it.") }
        let url = next.url(history)
        if let index {
            if next.notes.isEmpty { reviews.remove(at:index) } else { reviews[index] = next }
        } else {
            guard !next.notes.isEmpty else { return }
            try ReviewCapture.png(image).write(to:url,options:.withoutOverwriting)
            reviews.append(next)
        }
        let original = sessions[i].artifacts
        all[j].reviews = reviews.isEmpty ? nil : reviews
        sessions[i].artifacts = all
        guard persist() else {
            sessions[i].artifacts = original
            if index == nil { try? FileManager.default.removeItem(at:url) }
            throw MediaFailure("Couldn’t save this review.")
        }
        if next.notes.isEmpty { removeUnusedReview(next) }
    }

    @MainActor func draftReview(_ review:DesignReview,owner:UUID,artifact:UUID) throws {
        guard session == owner, !busy, mode != "Literal", instruction.isEmpty, relative.isEmpty, active?.turns.last?.result?.pending_tool == nil else {
            throw MediaFailure("Finish your current draft or file edit before preparing a revision.")
        }
        let item = try checkedReviewTarget(review,artifact:artifact)
        instruction = review.brief(item.name ?? item.title)
        reviewDrafts[session] = (artifact,review,String(instruction.prefix { $0 != "\n" }))
    }

    func checkedReviewTarget(_ review:DesignReview,artifact:UUID) throws -> StudioArtifact {
        guard let item = active?.artifacts?.first(where:{ $0.id == artifact }), item.name != nil,
              let folder=item.folder, item.versions.last?.id == review.version, item.reviews?.contains(review) == true,
              !review.open.isEmpty, DesignReview.hash(try item.readFile(in:folder).source) == review.digest else {
            throw MediaFailure("The file or version changed. Copy the notes or review the current version.")
        }
        return item
    }
}

// Only suggest text seen both in the image and verbatim in the source.
// A suggested quote enters a revision only if the user chooses it.
struct ReviewQuote:Sendable {
    let text:String
    let rect:CGRect
    static func scan(_ pixels:Data,source:String) -> [Self] {
        let request=VNRecognizeTextRequest()
        request.recognitionLevel = .accurate
        request.usesLanguageCorrection = false
        guard (try? VNImageRequestHandler(data:pixels,options:[:]).perform([request])) != nil else { return [] }
        return (request.results ?? []).prefix(128).compactMap { observation in
            guard let match=observation.topCandidates(1).first,match.confidence>=0.6 else { return nil }
            let text=match.string.trimmingCharacters(in:.whitespacesAndNewlines)
            guard (3...120).contains(text.count),source.contains(text) else { return nil }
            let box=observation.boundingBox
            return Self(text:text,rect:CGRect(x:box.minX,y:1-box.maxY,width:box.width,height:box.height))
        }
    }
    static func nearest(_ quotes:[Self],to point:CGPoint) -> String? {
        func distance(_ rect:CGRect) -> CGFloat {
            let dx=max(rect.minX-point.x,0,point.x-rect.maxX)
            let dy=max(rect.minY-point.y,0,point.y-rect.maxY)
            return dx*dx+dy*dy
        }
        guard let best=quotes.min(by:{distance($0.rect)<distance($1.rect)}), distance(best.rect)<0.0025 else { return nil }
        return best.text
    }
}

private final class ReviewEditor:ObservableObject {
    @Published var editing=false
    @Published var fontSize=0
    @Published var weight=0
    @Published var ink=Color.primary
    @Published var changeInk=false
    var style:[String:String] {
        var value=[String:String]()
        if fontSize>0 { value["font-size"]="\(fontSize)px" }
        if weight>0 { value["font-weight"]=String(weight) }
        if changeInk,let rgb=NSColor(ink).usingColorSpace(.sRGB) {
            let parts=[rgb.redComponent,rgb.greenComponent,rgb.blueComponent].map { Int((min(1,max(0,$0))*255).rounded()) }
            value["color"]=String(format:"#%02X%02X%02X",parts[0],parts[1],parts[2])
        }
        return value
    }
    @Published var before=""
    @Published var after=""
    @Published var quotes:[ReviewQuote]?
    @Published var review:DesignReview
    @Published var point:CGPoint?
    @Published var note = ""
    @Published var selected:UUID?
    @Published var error = ""
    init(_ data:DesignReview) { review = data }
}

private struct ReviewSheet:View {
    @ObservedObject var state:WorkbenchState
    let owner:UUID
    let item:StudioArtifact
    let capture:ReviewCapture
    @StateObject private var editor:ReviewEditor
    @Environment(\.dismiss) private var dismiss
    @FocusState private var writing:Bool
    let editText:(StudioArtifact,DesignReview,String,String,[String:String])throws->Void
    init(state:WorkbenchState,owner:UUID,item:StudioArtifact,capture:ReviewCapture,editText:@escaping(StudioArtifact,DesignReview,String,String,[String:String])throws->Void) {
        self.editText=editText
        self.state=state; self.owner=owner; self.item=item; self.capture=capture
        _editor=StateObject(wrappedValue:ReviewEditor(capture.data))
    }
    private var review:DesignReview { editor.review }
    private var name:String { item.name ?? item.title }
    private var accent:Color { TackPalette.action }

    var body:some View {
        VStack(spacing:0) {
            HStack(spacing:10) {
                Image(systemName:"bubble.left.and.text.bubble.right").foregroundStyle(.secondary)
                Text(verbatim:name).font(.headline).lineLimit(1)
                Text("\(review.width) × \(review.height)").font(.caption).foregroundStyle(.secondary)
                Spacer()
                Button("Done") { dismiss() }.disabled(!editor.note.isEmpty || editor.editing)
            }.padding(16)
            Divider()
            HStack(spacing:0) {
                VStack(spacing:12) {
                    canvas
                    Text("Click the preview to pin feedback. The first note saves this image locally.")
                        .font(.caption).foregroundStyle(.secondary).multilineTextAlignment(.center)
                }.padding(20).frame(maxWidth:.infinity,maxHeight:.infinity)
                    .background(Color.secondary.opacity(0.08))
                Divider()
                sidebar.frame(width:284)
            }
        }.frame(minWidth:690,idealWidth:920,maxWidth:1350,minHeight:420,idealHeight:580,maxHeight:940)
            .interactiveDismissDisabled(!editor.note.isEmpty || editor.editing)
            .task {
                guard state.checkingReview, review.notes.isEmpty else { return }
                if item.versions.count==2 {
                    editor.point=CGPoint(x:0.26,y:0.45)
                    editor.editing=true
                    editor.before="North gate"
                    editor.after="East & west"
                    editor.fontSize=24;editor.weight=700
                    applyCopy()
                    return
                }
                editor.point=CGPoint(x:0.31,y:0.15)
                editor.note="Replace the heading “Forest walks” with “Cedar trails”. Keep all other text, styles and links unchanged."
                add()
                editor.point=CGPoint(x:0.25,y:0.45)
                editor.note="Rename the gate"
                add()
                guard review.notes.count==2 else { return }
                var changed=review
                changed.notes[1].resolved=true
                guard save(changed) else { return }
                prepareRevision()
            }
            .task(id:editor.point != nil) {
                guard editor.point != nil,editor.quotes == nil,
                      let version=item.versions.first(where:{$0.id == review.version}),
                      let pixels=capture.image.tiffRepresentation else { return }
                let url=state.history, digest=review.digest
                let quotes=await Task.detached(priority:.utility) {
                    guard let source=try? version.load(url).source, DesignReview.hash(source)==digest else { return [ReviewQuote]() }
                    return ReviewQuote.scan(pixels,source:source)
                }.value
                if !Task.isCancelled { editor.quotes=quotes }
            }
    }

    private var canvas:some View {
        Image(nsImage:capture.image).resizable().aspectRatio(contentMode:.fit)
            .shadow(color:.black.opacity(0.11),radius:8,y:3)
            .overlay {
                GeometryReader { proxy in
                    let w=proxy.size.width, h=proxy.size.height
                    Color.clear.contentShape(Rectangle()).onTapGesture { p in
                        guard w>0,h>0,!editor.editing else { return }
                        editor.point=CGPoint(x:p.x/w,y:p.y/h)
                        editor.selected=nil; writing=true
                    }
                    ForEach(Array(review.notes.enumerated()),id:\.element.id) { i,n in
                        Button {
                            editor.selected=n.id
                            if editor.note.isEmpty && !editor.editing { editor.point=nil }
                        } label: {
                            Text("\(i+1)").font(.caption.bold()).frame(width:25,height:25)
                                .foregroundStyle(.white).background(n.resolved ? Color.gray : accent,in:Circle())
                                .overlay(Circle().stroke(.white,lineWidth:editor.selected == n.id ? 3 : 1))
                                .shadow(radius:2)
                        }.buttonStyle(.plain).help(n.text).accessibilityLabel(n.text)
                            .position(x:min(max(13,n.x*w),w-13),y:min(max(13,n.y*h),h-13))
                    }
                    if let p=editor.point {
                        Image(systemName:"plus.circle.fill").font(.title).foregroundStyle(.white,accent)
                            .position(x:p.x*w,y:p.y*h).allowsHitTesting(false)
                    }
                }
            }
    }

    private var sidebar:some View {
        VStack(alignment:.leading,spacing:12) {
            HStack {
                Text("Review").font(.title3.bold())
                Spacer()
                Text("\(review.open.count) open").foregroundStyle(.secondary)
            }
            if editor.editing {
                textEditor
            } else if let point=editor.point {
                if item.format=="html",item.versions.last?.id==review.version,editor.note.isEmpty {
                    Button {
                        editor.before=ReviewQuote.nearest(editor.quotes ?? [],to:point) ?? ""
                        editor.weight=0;editor.fontSize=0;editor.changeInk=false
                        editor.editing=true
                        editor.error=""
                    } label: { Label("Edit text",systemImage:"character.cursor.ibeam") }
                }
                if let quote=ReviewQuote.nearest(editor.quotes ?? [],to:point),!editor.note.contains(quote) {
                    Button {
                        editor.note = "“" + quote + "” — " + editor.note
                        writing=true
                    } label: {
                        Label("Quote “" + quote + "”",systemImage:"text.quote").lineLimit(1)
                    }.controlSize(.small).help(quote)
                }
                TextField("What needs to change?",text:$editor.note,axis:.vertical)
                    .textFieldStyle(.roundedBorder).lineLimit(2...5).focused($writing)
                HStack {
                    Button("Cancel") { editor.point=nil;editor.note="";editor.error="" }
                    Spacer()
                    Button("Pin note") { add() }.buttonStyle(.borderedProminent).tint(accent)
                        .disabled(editor.note.trimmingCharacters(in:.whitespacesAndNewlines).isEmpty)
                }
            }
            Divider()
            ScrollViewReader { proxy in
                ScrollView {
                    if review.notes.isEmpty {
                        Text("Point to a detail and describe the change you want. Mention the text or element by name so Qwen can find it.")
                            .foregroundStyle(.secondary).frame(maxWidth:.infinity,alignment:.leading)
                    }
                    ForEach(Array(review.notes.enumerated()),id:\.element.id) { i,n in
                        HStack(alignment:.top,spacing:8) {
                            Button { editor.selected=n.id } label: {
                                HStack(alignment:.top) {
                                    Text("\(i+1)").font(.caption.bold()).frame(width:20,height:20)
                                        .background(.secondary.opacity(0.13),in:Circle())
                                    Text(verbatim:n.text).multilineTextAlignment(.leading)
                                        .fixedSize(horizontal:false,vertical:true).frame(maxWidth:.infinity,alignment:.leading)
                                }
                            }.buttonStyle(.plain).foregroundStyle(n.resolved ? .secondary : .primary)
                            Button {
                                var changed=review
                                changed.notes[i].resolved.toggle()
                                save(changed)
                            } label: {
                                Image(systemName:n.resolved ? "checkmark.circle.fill" : "circle")
                                    .foregroundStyle(n.resolved ? accent : Color.secondary)
                            }.buttonStyle(.plain).help(n.resolved ? "Reopen" : "Resolve")
                                .accessibilityLabel(n.resolved ? "Reopen" : "Resolve")
                        }.padding(8).background(accent.opacity(editor.selected == n.id ? 0.12 : 0),in:RoundedRectangle(cornerRadius:9))
                            .id(n.id)
                            .contextMenu {
                                Button("Copy note") { copy(n.text) }
                                Button("Delete note",role:.destructive) {
                                    var changed=review
                                    changed.notes.removeAll { $0.id == n.id }
                                    save(changed)
                                }
                            }
                    }
                }.onChange(of:editor.selected) { _,id in if let id { proxy.scrollTo(id) } }
            }
            if !editor.error.isEmpty { Text(verbatim:editor.error).font(.caption).foregroundStyle(.orange) }
            Divider()
            Text(item.versions.last?.id == review.version
                 ? "Only open notes go into the draft. You review it before sending."
                 : "Earlier version. Copy the brief or start a review on the current version.").font(.caption).foregroundStyle(.secondary)
            HStack {
                Button("Copy brief") { copy(review.brief(name)) }
                Spacer()
                Button("Draft revision") { prepareRevision() }.disabled(editor.editing).buttonStyle(.borderedProminent).tint(accent)
                    .disabled(item.name == nil || review.version != item.versions.last?.id)
            }.disabled(review.open.isEmpty || !editor.note.isEmpty)
        }.padding(16)
    }

    private func copy(_ value:String) {
        NSPasteboard.general.clearContents()
        NSPasteboard.general.setString(value,forType:.string)
    }
    private var textEditor:some View {
        VStack(alignment:.leading,spacing:8) {
            Text("Edit text").font(.headline)
            Text("Use a unique label. Leave the new text blank to adjust only its style.").font(.caption).foregroundStyle(.secondary)
            TextField("Current text",text:$editor.before)
            TextField("New text",text:$editor.after,axis:.vertical).lineLimit(1...3)
            HStack {
                Picker("Size",selection:$editor.fontSize) {
                    Text("Original").tag(0)
                    ForEach([12,14,16,18,20,24,28,32,36,42,48,56,64,72],id:\.self) { n in Text("\(n) px").tag(n) }
                }
                Picker("Weight",selection:$editor.weight) {
                    Text("Original").tag(0)
                    Text("Regular").tag(400)
                    Text("Medium").tag(500)
                    Text("Bold").tag(700)
                }
            }.controlSize(.small)
            HStack {
                Toggle("Text color",isOn:$editor.changeInk)
                ColorPicker("Color",selection:$editor.ink,supportsOpacity:false).labelsHidden()
                    .onChange(of:editor.ink) { _,_ in editor.changeInk=true }
            }
            HStack {
                Button("Cancel") { editor.editing=false;editor.after="";editor.error="" }
                Spacer()
                Button("Save version") { applyCopy() }.buttonStyle(.borderedProminent).tint(accent)
                    .disabled(state.busy || editor.before.isEmpty || (editor.style.isEmpty && (editor.after.isEmpty || editor.before==editor.after)))
            }
        }.textFieldStyle(.roundedBorder)
    }
    private func applyCopy() {
        do {
            guard owner==state.session else { throw MediaFailure("Reopen this review in its original chat.") }
            try editText(item,review,editor.before,editor.after.isEmpty ? editor.before : editor.after,editor.style)
            dismiss()
        } catch { editor.error=error.localizedDescription }
    }
    private func prepareRevision() {
        do { try state.draftReview(review,owner:owner,artifact:item.id); dismiss() }
        catch { editor.error=error.localizedDescription }
    }
    private func add() {
        guard let p=editor.point else { return }
        var changed=review
        let text=editor.note.trimmingCharacters(in:.whitespacesAndNewlines)
        let n=DesignReview.Note(x:p.x,y:p.y,text:text)
        changed.notes.append(n)
        if save(changed) { editor.note=""; editor.point=nil; editor.selected=n.id }
    }
    @discardableResult private func save(_ changed:DesignReview) -> Bool {
        do {
            try state.changeReview(owner:owner,artifact:item.id,from:review,to:changed,image:capture.image)
            editor.review=changed; editor.error=""; return true
        } catch { editor.error=error.localizedDescription; return false }
    }
}

// Tasks belong to their originating chat. Project views combine live chats
// with the same project folder and reference the existing review records.
struct ProjectTask: Identifiable, Codable, Equatable {
    enum Status: String, Codable, CaseIterable {
        case todo = "To do", doing = "In progress", done = "Done"
    }
    var id=UUID()
    var title:String
    var milestone:String
    var status:Status = .todo
    var file:UUID?
    var prerequisite:UUID?
    var teamOwner:UUID?
    var planningBot:UUID?
    var reportingBot:UUID?
    var assignedBot:UUID?
    var assignmentReceipt:String?
    var featureKey:String?
    var featureBrief:String?
    var codingScope:String?
    var codingCheck:String?
    var codingPhase:String?
    var codingID:String { id.uuidString.lowercased().replacingOccurrences(of:"-",with:"") }
    static func validate(_ tasks:[Self]) throws {
        let index=Dictionary(tasks.map { ($0.id,$0) },uniquingKeysWith:{ a,_ in a })
        guard index.count==tasks.count else { throw MediaFailure("Duplicate task.") }
        var checked=Set<UUID>()
        for task in tasks {
            var path=Set<UUID>()
            var cursor=task
            while !checked.contains(cursor.id),let id=cursor.prerequisite {
                guard path.insert(cursor.id).inserted else { throw MediaFailure("A task cannot depend on itself, even indirectly.") }
                guard let prior=index[id] else { throw MediaFailure("Unlink the dependent task first.") }
                guard cursor.status == .todo || prior.status == .done else {
                    throw MediaFailure("Complete “"+prior.title+"” before starting “"+cursor.title+"”.")
                }
                cursor=prior
            }
            checked.formUnion(path)
        }
    }
}

extension WorkbenchState {
    var projectChats:[EditSession] {
        guard let current=active,current.archived != true else { return [] }
        if current.root.isEmpty { return [current] }
        return sessions.filter { $0.root==current.root && $0.archived != true }
    }

    func updateTask(in owner:UUID,from original:ProjectTask?,to replacement:ProjectTask?, acrossProjects:Bool=false,scheduler:Bool=false) throws {
        guard projectChats.contains(where:{$0.id==owner}) ||
              (acrossProjects && original != nil && sessions.contains { $0.id==owner && !$0.root.isEmpty && $0.archived != true }),
              let index=sessions.firstIndex(where:{$0.id==owner}) else { throw MediaFailure("Reopen the original project.") }
        let previous=sessions[index].projectTasks
        var tasks=previous ?? []
        if let original {
            guard let i=tasks.firstIndex(of:original),replacement==nil || replacement?.id==original.id else {
                throw MediaFailure("This task changed. Reopen it to edit.")
            }
            tasks.remove(at:i)
        }
        if var next=replacement {
            next.title=next.title.trimmingCharacters(in:.whitespacesAndNewlines)
            if next.codingPhase != nil {
                guard next.title.utf8.count <= 2000 else { throw MediaFailure("Split this coding task into smaller steps (2,000 bytes maximum).") }
            } else { next.title=String(next.title.prefix(240)) }
            next.milestone=String(next.milestone.trimmingCharacters(in:.whitespacesAndNewlines).prefix(80))
            guard !next.title.isEmpty,!tasks.contains(where:{$0.id==next.id}),
                  next.file==nil || sessions[index].artifacts?.contains(where:{$0.id==next.file})==true else {
                throw MediaFailure("Check the task title and linked file.")
            }
            let position=original.flatMap { previous?.firstIndex(of:$0) } ?? 0
            tasks.insert(next,at:position)
        }
        if let original,original.codingPhase != nil && original.codingPhase != "Queued" && !scheduler {
            throw MediaFailure("Manage this job through Coding tasks.")
        }
        let graph=sessions.filter { $0.id != owner }.flatMap { $0.projectTasks ?? [] } + tasks
        try ProjectTask.validate(graph)
        sessions[index].projectTasks=tasks.isEmpty ? nil : tasks
        guard persist() else {
            sessions[index].projectTasks=previous
            throw MediaFailure("Couldn’t save the task. The previous version is intact.")
        }
    }
}

private final class ProjectWorkEditor:ObservableObject {
    @Published var draft=ProjectTask(title:"",milestone:"")
    @Published var original:ProjectTask?
    @Published var owner:UUID?
    @Published var boardKey=""
    @Published var across=false
    @Published var search=""
    @Published var blockedOnly=false
    @Published var milestone=""
    @Published var error=""
    func reset() { draft=ProjectTask(title:"",milestone:"");owner=nil;original=nil;error="" }
}

struct ProjectWork:View {
    @ObservedObject var state:WorkbenchState
    let openTask:(EditSession,ProjectTask)->Void
    let open:(EditSession,UUID?)->Void
    @StateObject private var editor=ProjectWorkEditor()
    @FocusState private var typing:Bool

    private var boardTasks:[ProjectTask] { state.sessions.filter{$0.archived != true}.flatMap{$0.projectTasks ?? []} }
    private var visibleChats:[EditSession] {
        editor.across ? state.sessions.filter { $0.archived != true && !$0.root.isEmpty } : state.projectChats
    }

    private func lane(_ status:ProjectTask.Status,_ chats:[EditSession],_ milestone:String) -> some View {
        let cards=chats.flatMap { chat in
            (chat.projectTasks ?? []).filter { task in
                let blocked=task.prerequisite.map { id in !boardTasks.contains { $0.id==id && $0.status == .done } } ?? false
                return task.status==status && (!editor.blockedOnly || blocked) &&
                    (milestone.isEmpty || task.milestone==milestone) &&
                    (editor.search.isEmpty || [task.title,task.milestone,chat.root,chat.title].contains { $0.localizedCaseInsensitiveContains(editor.search) })
            }.map { (chat,$0) }
        }
        return VStack(alignment:.leading,spacing:10) {
            HStack {
                Circle().fill(status == .done ? TackPalette.success : status == .doing ? TackPalette.action : Color.secondary).frame(width:8,height:8)
                Text(status.rawValue).font(.headline)
                Spacer()
                Text(String(cards.count)).monospacedDigit().foregroundStyle(.secondary)
            }.padding(.horizontal,6)
            ScrollView {
                LazyVStack(spacing:8) {
                    ForEach(cards,id:\.1.id) { pair in
                        taskRow(pair.1,pair.0)
                            .padding(7).background(.background,in:RoundedRectangle(cornerRadius:8))
                            .draggable(pair.1.id.uuidString)
                    }
                    if cards.isEmpty { Text("No tasks").font(.callout).foregroundStyle(.secondary).padding() }
                }
            }
        }.padding(10).frame(minWidth:235,maxWidth:.infinity,maxHeight:.infinity,alignment:.topLeading)
            .background(.quaternary.opacity(0.55),in:RoundedRectangle(cornerRadius:14))
            .dropDestination(for:String.self) { values,_ in
                guard values.count==1,let id=UUID(uuidString:values[0]) else { return false }
                for chat in chats {
                    if var task=chat.projectTasks?.first(where:{$0.id==id}) {
                        let prior=task
                        task.status=status
                        save(chat.id,prior,task)
                        return editor.error.isEmpty
                    }
                }
                return false
            }
    }

    private var folder:String {
        guard let root=state.active?.root,!root.isEmpty else { return "This chat" }
        return URL(fileURLWithPath:root).lastPathComponent
    }
    private func save(_ owner:UUID,_ old:ProjectTask?,_ next:ProjectTask?,reset:Bool=false) {
        do {
            if let next, next.codingPhase != nil {
                guard next.status == .todo, next.codingScope?.isEmpty==false,next.codingCheck?.isEmpty==false else {
                    throw MediaFailure("Queue a To do card with files and an offline check.")
                }
            }
            var card=next
            if old==nil,!editor.boardKey.isEmpty {
                guard let plan=visibleChats.flatMap({$0.projectTasks ?? []}).first(where:{$0.featureKey==editor.boardKey}) else {
                    throw MediaFailure("Reopen the board before adding a task.")
                }
                card?.featureKey=plan.featureKey
                card?.featureBrief=plan.featureBrief
            }
            try state.updateTask(in:owner,from:old,to:card,acrossProjects:editor.across)
            editor.error=""
            if reset || (old != nil && editor.original?.id==old?.id) { editor.reset() }
        } catch { editor.error=error.localizedDescription }
    }
    private var owner:UUID { editor.owner ?? state.session }
    private func projectLabel(_ task:ProjectTask)->String {
        guard let chat=state.sessions.first(where:{$0.projectTasks?.contains(task)==true}) else {return ""}
        return chat.root.isEmpty ? chat.title : URL(fileURLWithPath:chat.root).lastPathComponent
    }
    private var composer:some View {
        VStack(alignment:.leading,spacing:10) {
            let prior=boardTasks.filter { $0.id != editor.draft.id }
            if !prior.isEmpty {
                Picker("Depends on",selection:$editor.draft.prerequisite) {
                    Text("No prerequisite").tag(nil as UUID?)
                    ForEach(prior) { t in Text(verbatim:projectLabel(t)+" · "+t.title).lineLimit(1).tag(Optional(t.id)) }
                }.controlSize(.small)
            }
            if editor.draft.codingPhase != nil {
                TextField("Tracked files or folder/",text:Binding(get:{editor.draft.codingScope ?? ""},set:{editor.draft.codingScope=$0}))
                TextField("Offline verification command",text:Binding(get:{editor.draft.codingCheck ?? ""},set:{editor.draft.codingCheck=$0}))
                Text("Qwen starts when dependencies are done. Review before applying.").font(.caption).foregroundStyle(.secondary)
            }
            TextField("What needs doing?",text:$editor.draft.title).focused($typing)
                .font(.body).onSubmit { save(owner,editor.original,editor.draft,reset:true) }
            HStack {
                Toggle("Run with Qwen",isOn:Binding(get:{editor.draft.codingPhase != nil},set:{ on in
                    editor.draft.codingPhase=on ? "Queued" : nil
                    if !on { editor.draft.codingScope=nil; editor.draft.codingCheck=nil }
                })).toggleStyle(.checkbox).disabled(state.active?.root.isEmpty != false)
                TextField("Milestone",text:$editor.draft.milestone)
                let files=visibleChats.first(where:{$0.id==owner})?.artifacts ?? []
                if !files.isEmpty {
                    Picker("File",selection:$editor.draft.file) {
                        Text("No file").tag(nil as UUID?)
                        ForEach(files.filter { $0.name != nil }) { file in
                            Text(verbatim:file.name ?? file.title).tag(Optional(file.id))
                        }
                    }.labelsHidden().frame(maxWidth:155)
                }
                if editor.original != nil { Button("Cancel") { editor.reset() } }
                Button(editor.original==nil ? "Add task" : "Save") { save(owner,editor.original,editor.draft,reset:true) }
                    .buttonStyle(.borderedProminent).disabled(editor.draft.title.trimmingCharacters(in:.whitespacesAndNewlines).isEmpty)
            }
        }.textFieldStyle(.plain).padding(14).background(Color.secondary.opacity(0.08),in:RoundedRectangle(cornerRadius:14))
    }

    private func taskRow(_ task:ProjectTask,_ chat:EditSession) -> some View {
        HStack(alignment:.top,spacing:6) {
            Button {
                var changed=task
                changed.status=task.status == .done ? .todo : .done
                save(chat.id,task,changed)
            } label: {
                Image(systemName:task.status == .done ? "checkmark.circle.fill" : "circle")
            }.disabled(task.codingPhase != nil).buttonStyle(.plain).accessibilityLabel(task.status == .done ? "Reopen task" : "Complete task")
            VStack(alignment:.leading,spacing:3) {
                Text(verbatim:task.title).font(.callout).strikethrough(task.status == .done)
                    .lineLimit(2).fixedSize(horizontal:false,vertical:true).help(task.title)
                HStack(spacing:5) {
                    if let id=task.prerequisite,let prior=boardTasks.first(where:{$0.id==id}),prior.status != .done {
                        Image(systemName:"lock").foregroundStyle(.secondary).help("Waiting for "+prior.title).accessibilityLabel("Waiting for "+prior.title)
                    }
                    if let id=task.assignedBot,let member=state.bots.first(where:{$0.id==id}) {
                        Label(member.plan.name,systemImage:"person").lineLimit(1).help(member.plan.task)
                    }
                    if let phase=task.codingPhase {
                        Button {
                            openTask(chat,task)
                        } label: { Label(phase,systemImage:"chevron.left.forwardslash.chevron.right").font(.caption) }
                        .buttonStyle(.link).disabled(!state.canBrowseChats).help("Open task in session")
                    }
                    let file=chat.artifacts?.first(where:{$0.id==task.file})
                    Button { open(chat,file?.id) } label: {
                        Text(verbatim:[editor.across ? "" : task.milestone,file?.name ?? (editor.across ? URL(fileURLWithPath:chat.root).lastPathComponent : chat.title)].filter{!$0.isEmpty}.joined(separator:" · "))
                            .font(.caption).foregroundStyle(.secondary).lineLimit(1)
                    }.buttonStyle(.plain).disabled(!state.canBrowseChats)
                }.font(.caption).lineLimit(1)
            }.frame(maxWidth:.infinity,alignment:.leading)
            if task.codingPhase==nil || task.codingPhase=="Queued" { Menu {
                ForEach(ProjectTask.Status.allCases,id:\.rawValue) { status in
                    Button(status.rawValue) {
                        var changed=task
                        changed.status=status
                        save(chat.id,task,changed)
                    }
                }
                Divider()
                Button("Edit task") {
                    editor.owner=chat.id;editor.original=task;editor.draft=task;typing=true
                }
                Button("Delete task",role:.destructive) { save(chat.id,task,nil) }
            } label: { Image(systemName:"ellipsis") }.menuStyle(.borderlessButton).fixedSize().accessibilityLabel("Change task") }
        }
    }

    private func reviewButton(_ chat: EditSession, _ file: StudioArtifact, _ review: DesignReview) -> some View {
        Button { open(chat,file.id) } label: {
            VStack(alignment:.leading,spacing:6) {
                Label((file.name ?? file.title)+" · "+review.label(file),systemImage:"bubble.left")
                    .font(.caption).foregroundStyle(.secondary)
                ForEach(review.open) { pin in
                    Text(verbatim:pin.text).multilineTextAlignment(.leading).lineLimit(3)
                }
            }.frame(maxWidth:.infinity,alignment:.leading).contentShape(Rectangle())
        }.buttonStyle(.plain).padding(.vertical,12).disabled(!state.canBrowseChats).help("Open reviewed file")
    }

    private struct PendingReview: Identifiable {
        let chat: EditSession
        let file: StudioArtifact
        let review: DesignReview
        var id: [UUID] { [chat.id, file.id, review.id] }
    }

    private func reviewRows(_ chats: [EditSession]) -> [PendingReview] {
        var rows: [PendingReview] = []
        for chat in chats {
            for file in chat.artifacts ?? [] {
                for review in file.reviews ?? [] where !review.open.isEmpty {
                    rows.append(PendingReview(chat: chat, file: file, review: review))
                }
            }
        }
        return rows
    }

    @ViewBuilder private func pendingReviews(_ chats: [EditSession]) -> some View {
        let rows = reviewRows(chats)
        if !rows.isEmpty {
            ScrollView {
                LazyVStack(alignment: .leading, spacing: 0) {
                    ForEach(rows) { row in
                        reviewButton(row.chat, row.file, row.review)
                        Divider()
                    }
                }
            }
            .frame(maxHeight: 115)
        }
    }

    var body:some View {
        let available=visibleChats
        let keys=Set(available.flatMap { $0.projectTasks ?? [] }.compactMap { $0.featureKey }).sorted()
        let chats=available.map { chat -> EditSession in
            var copy=chat
            if keys.contains(editor.boardKey) {copy.projectTasks=chat.projectTasks?.filter{$0.featureKey==editor.boardKey}}
            return copy
        }
        let all=chats.flatMap { $0.projectTasks ?? [] }
        let milestones=Set(all.map(\.milestone).filter{!$0.isEmpty}).sorted()
        let filtered=milestones.contains(editor.milestone) ? editor.milestone : ""
        let shown=all.filter{filtered.isEmpty || $0.milestone==filtered}
        let remaining=shown.filter{$0.status != .done}.count
        VStack(alignment:.leading,spacing:16) {
            HStack {
                VStack(alignment:.leading,spacing:4) {
                    Text("Project work").font(.title.bold())
                    Text(verbatim:(editor.across ? "All projects" : folder)+" · \(remaining) open · \(shown.count-remaining) done").foregroundStyle(.secondary)
                }
                Spacer()
                Picker("Scope",selection:$editor.across) {
                    Text("This project").tag(false)
                    Text("All projects").tag(true)
                }.labelsHidden().pickerStyle(.segmented).fixedSize().onChange(of:editor.across) { _,_ in editor.reset();editor.milestone="";editor.boardKey="" }
                if state.active?.root.isEmpty == false { Button("Coding tasks…") { state.showingCodingTasks=true } }
                Button { state.panel=nil } label: { Image(systemName:"xmark") }.buttonStyle(.plain).help("Back to chat")
            }
            if !keys.isEmpty {
                Picker("Board",selection:$editor.boardKey) {
                    Text("All boards").tag("")
                    ForEach(keys.indices,id: \.self) { index in
                        Text(verbatim:"\(index+1) · "+String(keys[index].prefix(70)).components(separatedBy:.newlines)[0]).tag(keys[index])
                    }
                }.onChange(of:editor.boardKey) { _,_ in editor.reset();editor.milestone="" }
            }
            if !milestones.isEmpty {
                HStack {
                    Picker("Milestone",selection:$editor.milestone) {
                        Text("All milestones").tag("")
                        ForEach(milestones,id:\.self) { m in Text(verbatim:m).tag(m) }
                    }.fixedSize()
                    if !shown.isEmpty {
                        ProgressView(value:Double(shown.count-remaining),total:Double(shown.count)).frame(maxWidth:170)
                    }
                }.onChange(of:milestones) { _,values in
                    if !values.contains(editor.milestone) { editor.milestone="" }
                }
            }
            composer
            if !editor.error.isEmpty { Text(verbatim:editor.error).foregroundStyle(.orange) }
            HStack {
                TextField("Filter tasks, projects or milestones",text:$editor.search)
                Toggle("Blocked only",isOn:$editor.blockedOnly).toggleStyle(.checkbox)
                if editor.across { Text("New tasks go to "+folder).font(.caption).foregroundStyle(.secondary) }
            }
            GeometryReader { bounds in
                ScrollView(.horizontal) {
                    let count=CGFloat(ProjectTask.Status.allCases.count)
                    let width=max(235,floor((bounds.size.width-8*(count-1))/count))
                    HStack(spacing:8) {
                        ForEach(ProjectTask.Status.allCases,id:\.self) { status in
                            lane(status,chats,filtered).frame(width:width)
                        }
                    }.frame(minWidth:bounds.size.width).frame(height:bounds.size.height)
                }
            }.frame(minHeight:180)
            pendingReviews(chats)
        }.padding(20).frame(maxWidth:1300).onExitCommand { state.panel=nil }
            .task {
                guard state.checkingReview,let chat=state.active,let file=chat.artifacts?.first else { return }
                editor.draft=ProjectTask(title:"Check the updated trail map",milestone:"Opening",file:file.id)
                save(chat.id,nil,editor.draft,reset:true)
                guard let task=state.active?.projectTasks?.first else { return }
                var active=task
                active.status = .doing
                save(chat.id,task,active)
                try? await Task.sleep(for:.milliseconds(600))
                open(chat,task.file)
            }
    }
}

// Keep only bounded snapshots in history views. One isolated renderer at a time.
@MainActor final class DiagramThumbnails {
    // Verification observes the mounted image, not a cache that macOS can evict.
    private var displayed = Set<UUID>()
    func contains(_ id:UUID) -> Bool { displayed.contains(id) }
    func didDisplay(_ id: UUID, size: NSSize) {
        guard CommandLine.arguments.contains("--verify-diagrams"),
              size.width > 1, size.height > 1, displayed.insert(id).inserted else { return }
        print("Inline diagram",id,Int(size.width),Int(size.height)); fflush(stdout)
    }
    static let shared = DiagramThumbnails()
    private let cache = NSCache<NSUUID, NSImage>()
    private var busy = false
    init() { cache.totalCostLimit = 16 * 1024 * 1024 }
    func image(_ version: ArtifactVersion, history: URL) async -> NSImage? {
        while busy {
            if Task.isCancelled { return nil }
            try? await Task.sleep(for: .milliseconds(80))
        }
        let key = version.id as NSUUID
        if let image = cache.object(forKey: key) { return image }
        guard !Task.isCancelled else { return nil }
        busy = true
        defer { busy = false }
        guard let draft = try? await Task.detached(operation: { try version.load(history) }).value,
              ArtifactDraft.inlineFormats.contains(draft.format), !Task.isCancelled else { return nil }
        let preview = ArtifactPreview()
        let page = ["html","dashboard"].contains(draft.format)
        preview.web.setFrameSize(NSSize(width:768,height:page ? 540 : 40))
        await preview.render(draft)
        guard preview.ready, !Task.isCancelled,
              let height = try? await preview.web.evaluateJavaScript("Number(document.querySelector('iframe').dataset.height)") as? Double,
              height.isFinite, height > 0, (page || height <= 2400) else { return nil }
        preview.web.setFrameSize(NSSize(width:768,height:page ? min(760,ceil(height)) : ceil(height)))
        do { try await Task.sleep(for:.milliseconds(100)) } catch { return nil }
        guard let image = try? await preview.capture() else { return nil }
        let cost = image.representations.reduce(0) { $0 + $1.pixelsWide * $1.pixelsHigh * 4 }
        cache.setObject(image,forKey:key,cost:max(cost,1))
        return image
    }
}

struct ChatDiagramCard: View {
    let version: ArtifactVersion
    let history: URL
    let title: String
    let open: () -> Void
    private final class Snapshot: ObservableObject {
        var versionID: UUID?
        @Published var finished = false
        @Published var image: NSImage?
    }
    @StateObject private var ui = Snapshot()
    var body: some View {
        Button(action:open) {
            VStack(alignment:.leading,spacing:7) {
                if ui.image == nil && !ui.finished {
                    ProgressView().controlSize(.small).frame(maxWidth:620,minHeight:80)
                }
                if let image = ui.image {
                    Image(nsImage:image).resizable().scaledToFit()
                        .frame(maxWidth:620,maxHeight:420)
                        .background(Color.white).clipShape(RoundedRectangle(cornerRadius:12))
                        .accessibilityHidden(true)
                        .onAppear { DiagramThumbnails.shared.didDisplay(version.id,size:image.size) }
                }
                Label(title,systemImage:"arrow.up.right").font(.callout)
                    .lineLimit(1).truncationMode(.middle).foregroundStyle(.secondary)
            }
        }.buttonStyle(.plain).help("Open latest version in editor")
        .accessibilityLabel("Preview of " + version.label)
        .accessibilityHint("Opens the latest version in the editor")
        .task(id:version.id) {
            if ui.image != nil && ui.versionID == version.id { return }
            ui.versionID = version.id
            ui.finished = false
            ui.image = nil
            let snapshot = await DiagramThumbnails.shared.image(version,history:history)
            if !Task.isCancelled { ui.image = snapshot; ui.finished = true }
        }
    }
}
