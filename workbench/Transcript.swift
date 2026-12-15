import SwiftUI
import QuickLook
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

struct ProjectPreview: View {
    let url: URL
    class MediaState: ObservableObject {
        @Published var preview: URL?
        @Published var thumbnail: NSImage?
    }
    @StateObject private var media = MediaState()
    var body: some View {
        Button { media.preview = url } label: {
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
    let text: String
    let root: String
    var streaming = false
    var canSave = true
    var saved: (URL) -> Void = { _ in }
    var body: some View {
        let blocks = ChatBlock.parse(text)
        VStack(alignment: .leading, spacing: 10) {
            ForEach(blocks.indices, id: \.self) { i in
                switch blocks[i] {
                case let .code(language, code, closed):
                    CodePanel(language: language, code: code, root: root, complete: canSave && closed && !streaming, saved: saved)
                        .id(code.count)
                case let .media(_, path):
                    if !streaming, let file = ProjectFiles.media(path, root: root) {
                        ProjectPreview(url: file).id(file)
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
            ["http","https"].contains(url.scheme?.lowercased() ?? "") ? .systemAction : .discarded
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
