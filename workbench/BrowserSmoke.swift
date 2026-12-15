import SwiftUI
import WebKit

@MainActor final class FixtureBrowser: Browser {
    override func approve(_ detail: String) -> Bool {
        (detail.hasPrefix("Open http://127.0.0.1:") || detail.hasPrefix("http://127.0.0.1:")) && !detail.contains("Cancel test")
    }
}
@main
struct BrowserSmoke {
    @MainActor static func main() {
        let app = NSApplication.shared
        Task { @MainActor in
            do { try await run(); exit(0) }
            catch { print(error); exit(1) }
        }
        app.run()
    }
    @MainActor static func run() async throws {
        setbuf(stdout,nil)
        let browser = FixtureBrowser()
        browser.shown = true
        let window = NSWindow(contentRect:NSRect(x:0,y:0,width:620,height:480), styleMask:[.titled],backing:.buffered,defer:false)
        window.contentView = browser.web
        window.orderFront(nil)
        let runtime = URL(fileURLWithPath:FileManager.default.currentDirectoryPath).deletingLastPathComponent()
        func ask(_ prompt:String) async throws -> String {
            let request = EditRequest(root:"",relative:"",instruction:prompt,mode:"Automatic",needle:"",replacement:"",operation:"browser",network_allowed:true,permissions:"Ask first")
            let answer = try await Worker.shared.run(request,id:UUID(),runtime:runtime,telemetry:runtime.appendingPathComponent("workbench/browser-test.json"),browser:browser,interaction:{ _ in nil },progress:{ _ in })
            print(answer.answer ?? answer.error ?? "Empty")
            print("Status",browser.status,browser.address)
            return answer.answer ?? answer.error ?? ""
        }
        let prompt = "Can you open the browser and navigate to " + CommandLine.arguments[1]
        let request = EditRequest(root:"",relative:"",instruction:prompt,mode:"Automatic",needle:"",replacement:"",operation:"chat",browser_page:false,network_allowed:true,permissions:"Ask first")
        let routed = try await Worker.shared.run(request,id:UUID(),runtime:runtime,telemetry:FileManager.default.temporaryDirectory.appendingPathComponent("th-browser-test.json"),browser:nil,interaction:{ _ in nil },progress:{ _ in })
        guard let goal = routed.browser_goal, goal == CommandLine.arguments[1] else {
            print("Route mismatch",routed.browser_goal ?? routed.answer ?? routed.error ?? "unknown")
            throw CocoaError(.fileReadCorruptFile)
        }
        print("Chat routed to browser",goal)
        let body = try await ask(goal)
        guard body.contains("Toggle test"), !body.contains("hiddenPassword") else { throw CocoaError(.fileReadCorruptFile) }
        let original = browser.web
        browser.shown = false
        browser.shown = true
        guard browser.hasPage, browser.web === original else { throw CocoaError(.fileReadCorruptFile) }
        let click = try await ask("click Toggle test")
        guard click.contains("Changed successfully") else { throw CocoaError(.fileReadCorruptFile) }
        let cancel = try await ask("click Cancel test")
        guard cancel.contains("cancelled") else { throw CocoaError(.fileReadCorruptFile) }
        let hover = try await ask("hover Toggle test")
        guard hover.contains("Hover") else { throw CocoaError(.fileReadCorruptFile) }
        _ = try await ask("inspect")
        _ = try await browser.invoke("browser_type",["id":3,"text":"sample"])
        let text = try await browser.web.evaluateJavaScript("document.querySelector('input').value") as? String
        guard text=="sample" else { throw CocoaError(.fileReadCorruptFile) }
        let again = try await ask(CommandLine.arguments[1])
        guard again.contains("Initial view") else { throw CocoaError(.fileReadCorruptFile) }
        let decision = try await ask("Press the Toggle test button once, then tell me what happened.")
        print("Agent decision",decision)
        let final = try await ask("inspect")
        guard decision.components(separatedBy:"Click ·").count == 2, final.contains("Changed successfully") else { throw CocoaError(.fileReadCorruptFile) }
        print("MCP, WebKit and the local worker passed.")
        browser.close()
    }
}
