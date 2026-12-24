import SwiftUI

/// Only direct UUID directories managed by Tackhammer are eligible for Trash.
struct SessionFolder: Identifiable, Equatable {
    let id: UUID
    let url: URL
    let inode: UInt64
    let changed: Date
    let items: [String]

    static func inspect(_ id:UUID, in base:URL) throws -> Self? {
        let fm = FileManager.default
        let folder = base.appendingPathComponent(id.uuidString,isDirectory:true)
        guard fm.fileExists(atPath:folder.path) else { return nil }
        let attrs = try fm.attributesOfItem(atPath:folder.path)
        guard folder.resolvingSymlinksInPath().path == folder.path,
              attrs[.type] as? FileAttributeType == .typeDirectory,
              attrs[.systemNumber] as? NSNumber == (try fm.attributesOfItem(atPath:base.path)[.systemNumber] as? NSNumber),
              let inode = attrs[.systemFileNumber] as? NSNumber,
              let changed = attrs[.modificationDate] as? Date else { return nil }
        let items = try fm.contentsOfDirectory(atPath:folder.path).filter { $0 != ".DS_Store" }.sorted()
        return Self(id:id,url:folder,inode:inode.uint64Value,changed:changed,items:items)
    }

    func protected(by chats:[EditSession],extra:[String]) -> Bool {
        func overlaps(_ path:String) -> Bool {
            guard path.hasPrefix("/") else { return false }
            let resolved = URL(fileURLWithPath:path).standardizedFileURL.resolvingSymlinksInPath().path
            return resolved == url.path || resolved.hasPrefix(url.path+"/") || url.path.hasPrefix(resolved+"/")
        }
        if extra.contains(where:overlaps) { return true }
        return chats.contains { chat in
            if chat.id == id || overlaps(chat.root) { return true }
            if chat.outputs?.contains(where:overlaps) == true { return true }
            if chat.fileEvents?.keys.contains(where:overlaps) == true { return true }
            return chat.artifacts?.contains { overlaps($0.folder ?? "") } == true
        }
    }
}

extension WorkbenchState {
    func unusedFolders(extra:[String] = [], only:UUID? = nil) throws -> [SessionFolder] {
        let fm = FileManager.default
        guard fm.fileExists(atPath:sessionFolders.path) else { return [] }
        guard sessionFolders.resolvingSymlinksInPath().path == sessionFolders.path else {
            throw MediaFailure("The session folder location changed. No files were moved.")
        }
        // Refuse cleanup if saved history cannot be checked, even after a failed launch.
        let saved = try JSONDecoder().decode([EditSession].self,from:Data(contentsOf:history))
        let names = try only.map { [$0.uuidString] } ?? fm.contentsOfDirectory(atPath:sessionFolders.path)
        let protected = extra + [sharedFolder ?? ""]
        let chats = sessions + saved
        return try names.compactMap { name -> SessionFolder? in
            guard let id = UUID(uuidString:name), name == id.uuidString, id != session,
                  !chats.contains(where:{ $0.id == id }),
                  let entry = try SessionFolder.inspect(id,in:sessionFolders),
                  !entry.protected(by:chats,extra:protected) else { return nil }
            return entry
        }.sorted { $0.changed > $1.changed }
    }

    func trashFolder(_ entry:SessionFolder, extra:[String] = []) throws {
        guard !busy, !sideBusy, try unusedFolders(extra:extra,only:entry.id).first == entry else {
            throw MediaFailure("This folder changed or is now in use. Review it again.")
        }
        try FileManager.default.trashItem(at:entry.url,resultingItemURL:nil)
    }
}

private final class FolderReview:ObservableObject {
    @Published var folders:[SessionFolder] = []
    @Published var selected = Set<UUID>()
    @Published var open = false
    @Published var notice = ""
}

struct SessionCleanup:View {
    @ObservedObject var state:WorkbenchState
    let protected:[String]
    @StateObject private var review = FolderReview()

    private func scan() {
        review.selected.removeAll()
        review.folders = []
        do { review.folders = try state.unusedFolders(extra:protected) }
        catch { review.notice = "Couldn’t check saved sessions. " + error.localizedDescription }
    }

    var body:some View {
        HStack {
            Label("Unused session folders",systemImage:"folder.badge.minus")
            Spacer()
            Button("Review…") {
                review.notice = ""
                scan()
                review.open = true
            }.disabled(state.busy || state.sideBusy)
        }.sheet(isPresented:$review.open) {
            VStack(alignment:.leading,spacing:14) {
                Text("Unused session folders").font(.title2.bold())
                Text("Only folders outside saved and archived chats are listed. Review their contents in Finder before moving them to Trash.")
                    .foregroundStyle(.secondary).fixedSize(horizontal:false,vertical:true)
                if !review.notice.isEmpty { Text(review.notice).fixedSize(horizontal:false,vertical:true) }
                if review.folders.isEmpty {
                    if review.notice.isEmpty { Text("No unused folders found.") }
                    Spacer()
                } else {
                    HStack {
                        Text("\(review.folders.count) folders").foregroundStyle(.secondary)
                        Spacer()
                        Button(review.selected.count == review.folders.count ? "Deselect all" : "Select all") {
                            review.selected = review.selected.count == review.folders.count ? [] : Set(review.folders.map(\.id))
                        }.buttonStyle(.link)
                    }
                    ScrollView {
                        LazyVStack(spacing:10) {
                            ForEach(review.folders) { entry in
                                HStack(spacing:10) {
                                    Toggle(isOn:Binding(get:{ review.selected.contains(entry.id) },set:{ value in
                                        if value { review.selected.insert(entry.id) } else { review.selected.remove(entry.id) }
                                    })) {
                                        VStack(alignment:.leading,spacing:4) {
                                            Text(verbatim:entry.items.isEmpty ? "Empty folder" : entry.items.prefix(4).joined(separator:", ")).lineLimit(2)
                                            Text("\(entry.changed.formatted()) · \(entry.items.count) items · \(entry.id.uuidString.prefix(8))")
                                                .font(.caption).foregroundStyle(.secondary)
                                        }
                                    }.toggleStyle(.checkbox)
                                    Spacer()
                                    Button { NSWorkspace.shared.open(entry.url) } label:{ Image(systemName:"folder") }
                                        .help("Open folder in Finder")
                                }
                                Divider()
                            }
                        }
                    }
                }
                HStack {
                    Button("Done") { review.open = false }.keyboardShortcut(.cancelAction)
                    Spacer()
                    Button("Move \(review.selected.count) to Trash") {
                        var moved = 0
                        var issue:String?
                        for entry in review.folders where review.selected.contains(entry.id) {
                            do { try state.trashFolder(entry,extra:protected); moved += 1 }
                            catch { issue = error.localizedDescription; break }
                        }
                        review.notice = "Moved \(moved) to Trash." + (issue.map { " " + $0 } ?? "")
                        scan()
                    }.disabled(review.selected.isEmpty || state.busy || state.sideBusy)
                }
            }.padding(22).frame(width:510,height:470)
        }
    }
}
