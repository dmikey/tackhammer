import AppKit
import WebKit

@main
struct LivePaneSmoke {
    @MainActor static func main() {
        let app = NSApplication.shared
        Task { @MainActor in
            do { try await run(); exit(0) }
            catch { print(error); exit(1) }
        }
        app.run()
    }

    @MainActor static func run() async throws {
        let runtime = Bundle.main.bundleURL.appendingPathComponent("Contents/Resources/Runtime")
        let dir = FileManager.default.temporaryDirectory.resolvingSymlinksInPath().appendingPathComponent(UUID().uuidString)
        try FileManager.default.createDirectory(at:dir,withIntermediateDirectories:false)
        defer { try? FileManager.default.removeItem(at:dir) }
        guard let resolved = realpath(dir.path,nil) else { throw CocoaError(.fileReadNoSuchFile) }
        defer { free(resolved) }
        let workspace = String(cString:resolved)
        let browser = Browser()
        let shell = TerminalSession()
        defer { browser.close(); shell.end() }
        let window = NSWindow(contentRect:NSRect(x:0,y:0,width:600,height:400),styleMask:[.titled],backing:.buffered,defer:false)
        browser.shown = true
        window.contentView = browser.web
        window.orderFront(nil)
        browser.web.loadHTMLString("<title>Test</title><body>before</body>",baseURL:URL(string:"http://localhost/"))
        for _ in 0..<100 where browser.web.isLoading || browser.web.url == nil {
            try await Task.sleep(for:.milliseconds(100))
        }
        browser.hasPage = true
        let denied = await liveSnapshot("BROWSER",shell:shell,browser:browser,allowBrowser:false)
        precondition(denied == nil)
        let worker = Worker()
        func check(_ tool:String, _ marker:String) async throws {
            let history = [ChatPair(user:"Last check",assistant:"old",observation:tool)]
            let request = EditRequest(root:dir.path,relative:"",instruction:"Check again",mode:"Automatic",
                needle:"",replacement:"",operation:"chat",history:history,network_allowed:true,
                permissions:"Ask first",snapshot_bridge:true)
            let reply = try await worker.run(request,id:UUID(),runtime:runtime,telemetry:dir.appendingPathComponent("log"),
                browser:nil,snapshot:{ await liveSnapshot($0,shell:shell,browser:browser,allowBrowser:true) },
                interaction:{ _ in nil },progress:{ _ in })
            guard reply.observation == tool, reply.answer?.contains(marker) == true else {
                print(reply.error ?? reply.answer ?? "No answer")
                throw CocoaError(.fileReadCorruptFile)
            }
            print(tool,marker)
        }
        try await check("BROWSER","before")
        _ = try await browser.web.evaluateJavaScript("document.body.innerText='after'")
        try await check("BROWSER","after")
        for value in ["one","two"] {
            shell.send("printf '%s%s' live "+value,runtime:runtime,project:"",online:false,workspace:workspace,approval:"Auto")
            for _ in 0..<600 where shell.running && !shell.transcript.contains("live"+value) {
                try await Task.sleep(for:.milliseconds(100))
            }
            if !shell.ready { print(shell.transcript) }
            try await check("TERMINAL","live"+value)
        }
    }
}
