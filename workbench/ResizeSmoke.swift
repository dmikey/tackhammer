// Run with resize-smoke.sh. Uses an offscreen window and an isolated session.
import AppKit
import SwiftUI

@main @MainActor
struct ResizeSmoke {
    static let pages = SessionBrowsers()
    static let state = WorkbenchState(history:FileManager.default.temporaryDirectory
        .appendingPathComponent(UUID().uuidString).appendingPathComponent("sessions.json"))

    static func checkWidths() {
        for preferred:CGFloat in [0,195,221,285,900] {
            for width in stride(from:430,through:1400,by:0.5) {
                for visible in [false,true] {
                    for drawer in [false,true] {
                        let layout = ChatLayout(width:width,preferred:preferred,sidebar:visible,drawer:drawer)
                        precondition(layout.chat >= 430)
                        precondition(layout.chat + (layout.docked ? layout.rail : 0) == width)
                        precondition(layout.overlay == (drawer && width < 430 + layout.rail))
                        precondition(layout.docked == (visible && width >= 430 + layout.rail))
                        if layout.docked {
                            precondition(layout.resizedRail(900) <= width - 430)
                            precondition(layout.resizedRail(-50) == 195)
                        }
                    }
                }
            }
        }
    }

    static func split(in view:NSView) -> NSSplitView? {
        if let s = view as? NSSplitView { return s }
        for child in view.subviews {
            if let s = split(in:child) { return s }
        }
        return nil
    }

    static func main() {
        checkWidths()
        print("Width sweep passed")
        _ = NSApplication.shared
        let page = pages.page(state.session)
        let window = NSWindow(contentRect:NSRect(x:0,y:0,width:1200,height:680),
                              styleMask:[.borderless,.resizable],backing:.buffered,defer:false)
        let host = NSHostingView(rootView:Workbench().frame(minWidth:790,minHeight:590))
        window.contentView = host
        func flush() {
            RunLoop.main.run(until:Date(timeIntervalSinceNow:0.04))
            host.layoutSubtreeIfNeeded()
        }
        state.instruction = "Keep this draft"
        for tab:PaneTab? in [nil,.launcher,.web,nil,.files,.terminal] {
            let shown = tab != nil
            if let tab { state.openTab(tab) }
            page.shown = shown
            for w:CGFloat in [1280,968,950,810,790,811,1000,1400] {
                window.setContentSize(NSSize(width:w,height:680))
                flush()
                guard let split = split(in:host) else { fatalError("No workspace split") }
                let panes = split.arrangedSubviews
                precondition(abs(host.bounds.width-w)<1 && abs(split.bounds.width-w)<1,"Split overflow at \(w)")
                precondition(panes.count == (shown ? 2 : 1))
                if shown {
                    split.setPosition(430,ofDividerAt:0)
                    flush()
                    state.narrowSidebar = true
                    flush()
                    precondition(abs(panes[0].frame.width - 430) <= 1 && panes[1].frame.width >= 330)
                    precondition(state.narrowSidebar && state.tab == tab)
                    precondition(panes[1].frame.maxX <= w+1)
                    split.setPosition(w-331,ofDividerAt:0)
                    flush()
                    if w >= 1100 { precondition(!state.narrowSidebar && state.sidebar) }
                }
            }
            if shown {
                page.expanded = true
                flush()
                precondition(split(in:host)?.arrangedSubviews.count == 1)
                page.expanded = false
                flush()
                precondition(split(in:host)?.arrangedSubviews.count == 2)
                precondition(state.tab == tab && state.instruction == "Keep this draft")
            }
        }
        print("Workspace resize passed")
    }
}
