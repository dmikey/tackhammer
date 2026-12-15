import SwiftUI

@main
struct TranscriptSmoke {
    @MainActor static func main() throws {
        let json = "{\n  \"name\": \"impulse\"\n}"
        let sample = "Here is **your** `package.json`.\n\n```json\n" + json + "\n```\n\n- Run `npm start`\n- [Guide](https://example.org)"
        precondition(ChatBlock.parse(sample)[1] == .code("json", json, true))
        precondition(ChatBlock.parse("```py\n  pass") == [.code("py", "  pass", false)])
        precondition(ChatBlock.parse("![Chart](a b.png)") == [.media("Chart","a b.png")])
        let dir = FileManager.default.temporaryDirectory.appendingPathComponent(UUID().uuidString)
        try FileManager.default.createDirectory(at: dir, withIntermediateDirectories: false)
        defer { try? FileManager.default.removeItem(at: dir) }
        try Data().write(to: dir.appendingPathComponent("a b.png"))
        try FileManager.default.createSymbolicLink(atPath: dir.appendingPathComponent("bad.png").path, withDestinationPath: "/etc/hosts")
        precondition(ProjectFiles.media("a b.png", root:dir.path) != nil)
        for path in ["../x.png","https://example.com/a.png","bad.png","/etc/passwd"] {
            precondition(ProjectFiles.media(path,root:dir.path) == nil)
        }
        precondition(ProjectFiles.inside(dir.appendingPathComponent("package.json"),root:dir.path))
        precondition(!ProjectFiles.inside(dir.appendingPathComponent(".git/config"),root:dir.path))
        print("Fences, streamed code, image links, scope and save paths passed.")
    }
}
