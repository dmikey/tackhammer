// Compile alongside the registry models at the top of Extensions.swift.
import Foundation

@main struct DirectorySmoke {
    static func main() async throws {
        let runtime=URL(fileURLWithPath:FileManager.default.currentDirectoryPath).deletingLastPathComponent()
        let entries=try MCPRegistry.read(runtime)
        precondition(entries.map(\.id)==["impulse","kody","linear","notion","sentry"])
        for e in entries {
            precondition(e.bookmark.matchesCommand(e.testCommand))
        }
        let data=Data(#"""
        {"servers":[{"server":{"name":"com.example/demo","remotes":[
        {"type":"streamable-http","url":"https://tools.example/mcp"},
        {"type":"streamable-http","url":"https://tools.example/mcp"},
        {"type":"stdio","url":"https://bad.example/mcp"},
        {"type":"streamable-http","url":"https://bad.example/{id}"},
        {"type":"streamable-http","url":"http://localhost/"},
        {"type":"streamable-http","url":"https://127.0.0.1/"},
        {"type":"streamable-http","url":"https://secret@bad.example/"},
        {"type":"streamable-http","url":"https://bad.example/?token=test"},
        {"type":"streamable-http","url":"https://bad.example/","headers":[{"isRequired":true}]}]},
        "_meta":{"io.modelcontextprotocol.registry/official":{"status":"active","isLatest":true}}}],
        "metadata":{"nextCursor":"a/b"}}
        """#.utf8)
        let (items,next)=try MCPDirectory.decode(data)
        precondition(items.map(\.address)==["https://tools.example/mcp"] && next=="a/b")
        print("Catalog, identity, filtering and pagination passed")
        if CommandLine.arguments.contains("--live") {
            let (matches,_)=try await MCPDirectory.search("linear",cursor:nil)
            guard matches.contains(where:{$0.address=="https://mcp.linear.app/mcp"}) else { throw URLError(.cannotParseResponse) }
            let (first,cursor)=try await MCPDirectory.search("",cursor:nil)
            guard let cursor else { throw URLError(.zeroByteResource) }
            let (second,other)=try await MCPDirectory.search("",cursor:cursor)
            precondition(cursor != other)
            print("Live search found Linear. First two pages",first.count,second.count)
        }
    }
}
