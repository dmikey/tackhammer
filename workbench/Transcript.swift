import SwiftUI
import QuickLook
import WebKit
import UniformTypeIdentifiers
import ImageIO

enum ChatBlock: Equatable {
    case prose(String), code(String, String, Bool), media(String, String)

    static func parse(_ text: String) -> [Self] {
        var parts = [Self](), lines = [String](), fence = "", language = ""
        func flush(_ complete: Bool) {
            let body = lines.joined(separator: "\n")
            if !fence.isEmpty { parts.append(.code(language, body, complete)) }
            else if !body.isEmpty { parts.append(.prose(body)) }
            lines.removeAll()
        }
        for line in text.replacingOccurrences(of: "\r\n", with: "\n").components(separatedBy: "\n") {
            let s = line.trimmingCharacters(in: .whitespaces)
            if !fence.isEmpty {
                if s == fence { flush(true); fence = "" }
                else { lines.append(line) }
            } else if s.hasPrefix("```") || s.hasPrefix("~~~") {
                flush(true)
                fence = String(s.prefix(while: { $0 == s.first }))
                language = String(s.dropFirst(fence.count).prefix(36)).trimmingCharacters(in: .whitespaces)
            } else if s.hasPrefix("!["), let split = s.range(of: "]("), s.hasSuffix(")") {
                flush(true)
                parts.append(.media(String(s[..<split.lowerBound].dropFirst(2)), String(s[split.upperBound...].dropLast())))
            } else if s.isEmpty { flush(true) }
            else { lines.append(line) }
        }
        flush(false)
        return parts
    }
}

enum ProjectFiles {
    static func inside(_ url: URL, root: String) -> Bool {
        guard !root.isEmpty else { return false }
        let folder = URL(fileURLWithPath: root).standardizedFileURL.resolvingSymlinksInPath().path
        let path = url.standardizedFileURL.resolvingSymlinksInPath().path
        return path.hasPrefix(folder == "/" ? "/" : folder + "/") &&
            !path.dropFirst(folder.count).split(separator: "/").contains(where: { $0.hasPrefix(".") })
    }
    static func media(_ path: String, root: String) -> URL? {
        guard !root.isEmpty, !path.hasPrefix("/"), !path.contains(":"), !path.split(separator:"/").contains("..") else { return nil }
        let url = URL(fileURLWithPath: root).appendingPathComponent(path).resolvingSymlinksInPath()
        guard inside(url, root: root),
              ["png","jpg","jpeg","gif","heic","webp","mov","mp4","m4a","mp3","wav","pdf"].contains(url.pathExtension.lowercased()),
              (try? url.resourceValues(forKeys: [.isRegularFileKey]))?.isRegularFile == true else { return nil }
        return url
    }
}

private struct GalleryKey: EnvironmentKey {
    static let defaultValue: (@MainActor (ChatGallery) -> Void)? = nil
}
extension EnvironmentValues {
    var presentGallery: (@MainActor (ChatGallery) -> Void)? {
        get { self[GalleryKey.self] }
        set { self[GalleryKey.self] = newValue }
    }
}

struct ProjectPreview: View {
    var openImage:(() -> Void)? = nil
    let url: URL
    class MediaState: ObservableObject {
        @Published var preview: URL?
        @Published var thumbnail: NSImage?
    }
    @StateObject private var media = MediaState()
    var body: some View {
        Button { if let openImage { openImage() } else { media.preview = url } } label: {
            VStack(alignment: .leading) {
                if let thumbnail = media.thumbnail {
                    Image(nsImage: thumbnail).resizable().scaledToFit().frame(maxHeight: 260).clipShape(RoundedRectangle(cornerRadius: 9))
                }
                Label(url.lastPathComponent, systemImage: "eye").font(.callout)
            }
        }.buttonStyle(.plain).quickLookPreview($media.preview)
        .task(id: url) {
            media.thumbnail = nil
            let file = url
            guard ["png","jpg","jpeg","gif","heic","webp"].contains(file.pathExtension.lowercased()) else { return }
            let image = await Task.detached(priority: .utility) { () -> CGImage? in
                guard let source = CGImageSourceCreateWithURL(file as CFURL, nil) else { return nil }
                return CGImageSourceCreateThumbnailAtIndex(source, 0, [
                    kCGImageSourceCreateThumbnailFromImageAlways:true,
                    kCGImageSourceCreateThumbnailWithTransform:true,
                    kCGImageSourceThumbnailMaxPixelSize:900] as CFDictionary)
            }.value
            if let image, !Task.isCancelled { media.thumbnail = NSImage(cgImage: image, size: .zero) }
        }
    }
}

struct CodePanel: View {
    let language: String
    let code: String
    let root: String
    let complete: Bool
    var saved: (URL) -> Void = { _ in }
    class Feedback: ObservableObject { @Published var message = "" }
    @StateObject private var feedback = Feedback()
    var body: some View {
        VStack(alignment: .leading, spacing: 0) {
            HStack {
                Text(language.isEmpty ? "Code" : language).fontWeight(.semibold)
                Spacer()
                if !feedback.message.isEmpty { Text(feedback.message).lineLimit(1).help(feedback.message) }
                if complete {
                    Button(root.isEmpty ? "Save as…" : "Save to project…", systemImage: "square.and.arrow.down") { save() }
                }
                Button("Copy", systemImage: "doc.on.doc") {
                    NSPasteboard.general.clearContents()
                    NSPasteboard.general.setString(code, forType: .string)
                    feedback.message = "Copied"
                }
            }.font(.caption).buttonStyle(.borderless).padding(10).background(Color.secondary.opacity(0.06))
            Divider()
            ScrollView(.horizontal) {
                Text(verbatim: code).modifier(ReadingStyle(code:true))
                    .fixedSize().textSelection(.enabled).padding(13)
            }
        }.background(Color.secondary.opacity(0.055), in: RoundedRectangle(cornerRadius: 11))
         .overlay(RoundedRectangle(cornerRadius: 11).stroke(Color.secondary.opacity(0.18)))
    }
    private func save() {
        let panel = NSSavePanel()
        if !root.isEmpty { panel.directoryURL = URL(fileURLWithPath: root) }
        panel.title = "Create a new project file"
        panel.nameFieldStringValue = ["python":"main.py","json":"package.json","javascript":"index.js","swift":"main.swift"][language.lowercased()] ?? "snippet.txt"
        guard panel.runModal() == .OK, let file = panel.url else { return }
        guard ProjectFiles.inside(file, root: root.isEmpty ? file.deletingLastPathComponent().path : root) else { feedback.message = "Choose a visible path in this project"; return }
        do {
            try Data(code.utf8).write(to: file, options: .withoutOverwriting)
            saved(file)
            feedback.message = "Created " + file.lastPathComponent
        } catch { feedback.message = error.localizedDescription }
    }
}

struct TranscriptText: View {
    @Environment(\.presentGallery) private var presentGallery
    private func openImage(_ file:URL,_ blocks:[ChatBlock]) -> (() -> Void)? {
        let images = ["png","jpeg","jpg","webp","heic"]
        guard images.contains(file.pathExtension.lowercased()), let presentGallery else { return nil }
        return {
            let items = blocks.compactMap { block -> ChatGallery.Item? in
                guard case .media(_,let path) = block, let url = ProjectFiles.media(path,root:root),
                      images.contains(url.pathExtension.lowercased()) else { return nil }
                return ChatGallery.Item(url:url,title:url.lastPathComponent,root:root)
            }
            if let gallery = ChatGallery(items,selected:file) { presentGallery(gallery) }
        }
    }

    let text: String
    let root: String
    var streaming = false
    var canSave = true
    var saved: (URL) -> Void = { _ in }
    var openPage: ((Int) -> Void)? = nil
    var body: some View {
        let blocks = ChatBlock.parse(text)
        VStack(alignment: .leading, spacing: 10) {
            ForEach(blocks.indices, id: \.self) { i in
                switch blocks[i] {
                case let .code(language, code, closed):
                    if !streaming && closed && ["mermaid","mmd"].contains(language.lowercased()) && code.utf8.count <= 16000 {
                        InlineDiagram(source:code,root:root,canSave:canSave,saved:saved).id(code)
                    } else {
                        CodePanel(language: language, code: code, root: root, complete: canSave && closed && !streaming, saved: saved)
                            .id(code.count)
                    }
                case let .media(_, path):
                    if !streaming, let file = ProjectFiles.media(path, root: root) {
                        ProjectPreview(openImage:openImage(file,blocks),url:file).id(file)
                    } else { Text(verbatim: path).foregroundStyle(.secondary).textSelection(.enabled) }
                case let .prose(body):
                    let heading = body.prefix(while: { $0 == "#" })
                    let title = (1...6).contains(heading.count) && body.dropFirst(heading.count).first == " "
                    let content = title ? String(body.dropFirst(heading.count + 1)) : body
                    let formatted = content.replacingOccurrences(of: #"(?m)^([ \t]*)[-*] "#, with: "$1• ", options: .regularExpression)
                    let rich = try? AttributedString(markdown: formatted, options: .init(interpretedSyntax: .inlineOnlyPreservingWhitespace))
                    Text(rich ?? AttributedString(formatted)).modifier(ReadingStyle(heading:title)).textSelection(.enabled).fixedSize(horizontal: false, vertical: true)
                }
            }
        }.environment(\.openURL, OpenURLAction { url in
            if url.scheme == "tackhammer-pdf", url.host == "page", let page = Int(url.lastPathComponent), let openPage {
                openPage(page)
                return .handled
            }
            return ["http","https"].contains(url.scheme?.lowercased() ?? "") ? .systemAction : .discarded
        })
    }
}

struct ReadingStyle: ViewModifier {
    @AppStorage("readingSize") var size = 15.0
    @AppStorage("readingSpacing") var spacing = 6.0
    @AppStorage("readingHeavy") var heavy = false
    var heading = false
    var code = false

    func body(content: Content) -> some View {
        content.font(.system(size:size + (heading ? 2 : code ? -1 : 0),
                             weight:heading ? .semibold : heavy ? .medium : .regular,
                             design:code ? .monospaced : .default))
            .lineSpacing(code ? spacing * 0.6 : spacing)
    }
}

struct ReadingSettings: View {
    @AppStorage("readingSize") var size = 15.0
    @AppStorage("readingSpacing") var spacing = 6.0
    @AppStorage("readingHeavy") var heavy = false

    var body: some View {
        ScrollView {
            VStack(alignment:.leading,spacing:18) {
                Text("Chat and pages").font(.headline)
                Stepper("Text size · \(Int(size)) pt",value:$size,in:13...24)
                Stepper("Line spacing · \(Int(spacing)) pt",value:$spacing,in:2...12)
                Toggle("Heavier text",isOn:$heavy)
                VStack(alignment:.leading,spacing:12) {
                    Text("The build finished. You can review the changes and run the tests.").modifier(ReadingStyle())
                    Text("cargo test").modifier(ReadingStyle(code:true))
                }.frame(maxWidth:.infinity,alignment:.leading).padding(16)
                    .background(Color.secondary.opacity(0.08),in:RoundedRectangle(cornerRadius:12))
                Button("Restore defaults") { size = 15; spacing = 6; heavy = false }
            }.padding(4)
        }
    }
}

struct ChatGallery {
    struct Item: Identifiable, Sendable {
        let url: URL
        let title: String
        let root: String
        var id: URL { url }

        var available: Bool {
            ProjectFiles.inside(url,root:root) &&
                url.standardizedFileURL.resolvingSymlinksInPath() == url.standardizedFileURL &&
                (try? URL(fileURLWithPath:url.path).resourceValues(forKeys:[.isRegularFileKey]))?.isRegularFile == true
        }

        func decode() -> CGImage? {
            guard available, let source = CGImageSourceCreateWithURL(url as CFURL,nil) else { return nil }
            return CGImageSourceCreateThumbnailAtIndex(source,0,[
                kCGImageSourceCreateThumbnailFromImageAlways:true,
                kCGImageSourceCreateThumbnailWithTransform:true,
                kCGImageSourceShouldCacheImmediately:true,
                kCGImageSourceThumbnailMaxPixelSize:4096
            ] as CFDictionary)
        }
    }
    let items:[Item]
    private(set) var index:Int
    var current:Item { items[index] }
    init?(_ candidates:[Item], selected:URL) {
        var seen = Set<URL>()
        items = candidates.filter { seen.insert($0.url).inserted }
        guard let position = items.firstIndex(where:{ $0.url == selected }) else { return nil }
        index = position
    }
    mutating func move(_ step:Int) {
        index = max(0,min(items.count-1,index+step))
    }
}

private struct GalleryButton: ButtonStyle {
    func makeBody(configuration:Configuration) -> some View {
        configuration.label.font(.system(size:16,weight:.medium))
            .foregroundStyle(.black).frame(width:40,height:40)
            .background(.white.opacity(configuration.isPressed ? 0.72 : 1),in:Circle())
            .contentShape(Circle()).shadow(color:.black.opacity(0.16),radius:4,y:1)
    }
}

struct GalleryOverlay: View {
    let gallery:ChatGallery
    let move:(Int)->Void
    let close:()->Void

    var body:some View {
        ZStack {
            Color.black.opacity(0.89).onTapGesture(perform:close)
            GalleryImage(item:gallery.current,close:close).id(gallery.current.id)
            if gallery.items.count > 1 {
                HStack {
                    if gallery.index > 0 {
                        Button { move(-1) } label: { Image(systemName:"arrow.left") }
                            .keyboardShortcut(.leftArrow,modifiers:[]).help("Previous image (←)").accessibilityLabel("Previous image")
                    }
                    Spacer()
                    if gallery.index + 1 < gallery.items.count {
                        Button { move(1) } label: { Image(systemName:"arrow.right") }
                            .keyboardShortcut(.rightArrow,modifiers:[]).help("Next image (→)").accessibilityLabel("Next image")
                    }
                }.padding(.horizontal,16).buttonStyle(GalleryButton())
                Text("\(gallery.index+1) / \(gallery.items.count)").font(.callout.monospacedDigit())
                    .foregroundStyle(.white.opacity(0.8)).padding(.top,28)
                    .frame(maxHeight:.infinity,alignment:.top).allowsHitTesting(false)
            }
        }.ignoresSafeArea().accessibilityAddTraits(.isModal)
    }
}

private struct GalleryImage: View {
    let item:ChatGallery.Item
    let close:()->Void
    final class Display:ObservableObject {
        @Published var image:CGImage?
        @Published var missing = false
        @Published var problem:String?
        @Published var zoom:CGFloat = 1
        func step(_ factor:CGFloat) { zoom = max(0.5,min(8,zoom*factor)) }
    }
    @StateObject private var display = Display()

    private func save() {
        let panel = NSSavePanel()
        panel.nameFieldStringValue = item.title
        panel.directoryURL = FileManager.default.urls(for:.downloadsDirectory,in:.userDomainMask).first
        if let type = UTType(filenameExtension:item.url.pathExtension) { panel.allowedContentTypes = [type] }
        guard panel.runModal() == .OK, let destination = panel.url else { return }
        do {
            guard item.available else { throw CocoaError(.fileReadNoSuchFile) }
            try Data(contentsOf:item.url,options:.mappedIfSafe).write(to:destination,options:.atomic)
        } catch { display.problem = error.localizedDescription }
    }

    var body:some View {
        ZStack {
            if let image = display.image {
                GeometryReader { frame in
                    let fit = min(frame.size.width / CGFloat(image.width),frame.size.height / CGFloat(image.height))
                    ScrollView([.horizontal,.vertical]) {
                        ZStack {
                            Color.clear.contentShape(Rectangle()).onTapGesture(perform:close)
                            Image(decorative:image,scale:1).resizable().interpolation(.high)
                                .frame(width:CGFloat(image.width)*fit*display.zoom,height:CGFloat(image.height)*fit*display.zoom)
                                .clipShape(RoundedRectangle(cornerRadius:14,style:.continuous))
                                .accessibilityLabel(item.title)
                                .onTapGesture(count:2) { display.zoom = display.zoom == 1 ? 2 : 1 }
                        }.frame(minWidth:frame.size.width,minHeight:frame.size.height)
                    }.defaultScrollAnchor(.center)
                }.padding(.horizontal,70).padding(.vertical,76)
                zoomBar.frame(maxHeight:.infinity,alignment:.bottom).padding(.bottom,16)
            } else if display.missing {
                Label("Image unavailable",systemImage:"photo").foregroundStyle(.white)
            } else {
                ProgressView().controlSize(.large).environment(\.colorScheme,.dark)
            }
            HStack(spacing:10) {
                Button(action:save) { Image(systemName:"arrow.down.to.line") }
                    .keyboardShortcut("s",modifiers:.command).help("Save original as… (⌘S)").accessibilityLabel("Save image as")
                    .disabled(display.image == nil).opacity(display.image == nil ? 0.45 : 1)
                Button(action:close) { Image(systemName:"xmark") }
                    .keyboardShortcut(.cancelAction).help("Close (Esc)").accessibilityLabel("Close preview")
            }.buttonStyle(GalleryButton()).padding(16).frame(maxWidth:.infinity,maxHeight:.infinity,alignment:.topTrailing)
        }
        .task {
            let source = item
            let image = await Task.detached(priority:.userInitiated) { source.decode() }.value
            guard !Task.isCancelled else { return }
            display.image = image
            display.missing = image == nil
        }
        .alert("Couldn’t save image",isPresented:Binding(get:{ display.problem != nil },set:{ if !$0 { display.problem = nil } })) {
            Button("OK") { display.problem = nil }
        } message: { Text(display.problem ?? "") }
    }

    private var zoomBar: some View {
        HStack(spacing:4) {
            Button { display.step(0.8) } label: { Image(systemName:"minus").frame(width:34,height:34).background(.black.opacity(0.07),in:Circle()) }
                .disabled(display.zoom <= 0.5).keyboardShortcut("-",modifiers:.command).help("Zoom out").accessibilityLabel("Zoom out")
            Button { display.zoom = 1 } label: {
                Text("\(Int((display.zoom*100).rounded()))%").monospacedDigit().frame(width:60,height:34)
            }.keyboardShortcut("0",modifiers:.command).help("Fit to window (⌘0)").accessibilityLabel("Fit to window")
            Button { display.step(1.25) } label: { Image(systemName:"plus").frame(width:34,height:34).background(.black.opacity(0.07),in:Circle()) }
                .disabled(display.zoom >= 8).keyboardShortcut("=",modifiers:.command).help("Zoom in").accessibilityLabel("Zoom in")
        }.buttonStyle(.plain).foregroundStyle(.black).padding(5).background(.white,in:Capsule())
    }
}

// Keep a lightweight image in the transcript. Release WebKit after rasterizing.
struct InlineDiagram: View {
    let source:String
    let root:String
    let canSave:Bool
    let saved:(URL)->Void
    private final class RenderState: ObservableObject {
        @Published var image:NSImage?
        @Published var failed=false
        @Published var expanded=false
    }
    @StateObject private var ui=RenderState()
    var body:some View {
        VStack(alignment:.leading,spacing:8) {
            if let image = ui.image {
                Image(nsImage:image).resizable().scaledToFit().accessibilityLabel("Mermaid diagram")
                    .clipShape(RoundedRectangle(cornerRadius:10))
            } else if !ui.failed {
                ProgressView("Rendering diagram…").controlSize(.small)
            }
            DisclosureGroup(ui.failed ? "Couldn’t render diagram · Source" : "Diagram source",isExpanded:$ui.expanded) {
                CodePanel(language:"mermaid",code:source,root:root,complete:canSave,saved:saved)
            }
        }.task {
            guard ui.image == nil, !ui.failed else { return }
            let result = await Self.snapshot(source)
            guard !Task.isCancelled else { return }
            ui.image = result
            if result == nil { ui.failed = true; ui.expanded = true }
        }
    }
    @MainActor static func snapshot(_ source:String) async -> NSImage? {
        let preview = ArtifactPreview()
        preview.web.frame = CGRect(x:0,y:0,width:820,height:120)
        await preview.render(ArtifactDraft(title:"Diagram",format:"mmd",source:source))
        guard preview.ready, !Task.isCancelled,
              let height = try? await preview.web.evaluateJavaScript("Number(document.querySelector('iframe').dataset.height)") as? Double,
              height > 0, height <= 4000 else { return nil }
        let config = WKSnapshotConfiguration()
        config.rect = CGRect(x:0,y:0,width:820,height:height)
        return try? await preview.web.takeSnapshot(configuration:config)
    }
}
