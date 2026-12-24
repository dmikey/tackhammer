// Compile alongside LocalMedia.swift. Pass a local spoken "project" audio fixture.
import AppKit
import WebKit

@main struct LocalMediaSmoke {
    @MainActor static func main() {
        let app = NSApplication.shared
        Task { @MainActor in
            do { try await run(); exit(0) }
            catch { print(error); exit(1) }
        }
        app.run()
    }
    @MainActor static func run() async throws {
        var gate = VoiceGate()
        for _ in 0..<30 { precondition(!gate.sample(-65)) }
        precondition(!gate.sample(-20))
        for _ in 0..<12 { precondition(!gate.sample(-65)) }
        precondition(!gate.heard)
        for _ in 0..<6 { precondition(!gate.sample(-22)) }
        for _ in 0..<9 { precondition(!gate.sample(-65)) }
        precondition(gate.sample(-65))
        let media = LocalMedia()
        let window = NSWindow(contentRect:NSRect(x:0,y:0,width:700,height:280), styleMask:[.titled], backing:.buffered,defer:false)
        let page = WKWebView(frame:window.contentView!.bounds)
        window.contentView = page
        window.orderFront(nil)
        defer { window.orderOut(nil) }
        page.loadHTMLString("<body style='font:42px Helvetica;background:white;color:black'>Build passed 42</body>",baseURL:nil)
        for _ in 0..<100 where page.isLoading { try await Task.sleep(for:.milliseconds(100)) }
        for expected in ["Build passed 42","Tests failed 37"] {
            try await page.evaluateJavaScript("document.body.textContent = '\(expected)'; void 0")
            try await Task.sleep(for:.milliseconds(250))
            media.inspect(page:page)
            for _ in 0..<300 where !media.status.isEmpty { try await Task.sleep(for:.milliseconds(100)) }
            guard let result = media.evidence else { throw MediaFailure(media.error ?? "Capture timed out") }
            print(result.text)
            precondition(result.contains(expected.uppercased()) && !result.contains(" ") && !result.contains("Tests passed"))
            if expected.hasPrefix("Tests") { precondition(!result.contains("Build passed 42")) }
            media.reset()
        }
        if #available(macOS 26, *) {
            let text = try await OfflineSpeech.transcribe(URL(fileURLWithPath:CommandLine.arguments[1]), locale:OfflineSpeech.locale())
            print(text)
            precondition(text.lowercased().contains("project"))
        }
    }
}
