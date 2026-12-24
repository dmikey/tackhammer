import SwiftUI
import AVKit
@main struct PlaybackSmoke {
    @MainActor static func find(_ view:NSView) -> AVPlayerView? {
        if let p = view as? AVPlayerView { return p }
        for child in view.subviews { if let p = find(child) { return p } }
        return nil
    }
    @MainActor static func main() async throws {
        let app = NSApplication.shared
        app.setActivationPolicy(.accessory)
        app.finishLaunching()
        let dir = FileManager.default.temporaryDirectory.appendingPathComponent(UUID().uuidString)
        try FileManager.default.createDirectory(at:dir,withIntermediateDirectories:true)
        defer { try? FileManager.default.removeItem(at:dir) }
        guard CommandLine.arguments.count == 3 else {
            print("Supply a silent 36-second M4A and MP4 fixture.")
            exit(2)
        }
        let history = dir.appendingPathComponent("fixture.json")
        let cues = [0,10,18,29].map { MediaCue(second:Double($0),text:"Test sample") }
        for path in CommandLine.arguments.dropFirst() {
            let fixture = URL(fileURLWithPath:path)
            let ext = fixture.pathExtension
            let clip = Recording(id:UUID(),name:"test."+ext,duration:36,video:ext=="mp4",waveform:[0],count:4)
            try FileManager.default.createDirectory(at:clip.directory(history),withIntermediateDirectories:true)
            defer { clip.remove(history) }
            try FileManager.default.copyItem(at:fixture,to:clip.file(history))
            try JSONEncoder().encode(cues).write(to:clip.directory(history).appendingPathComponent("timeline.json"))
            for cue in cues {
                let source = Playback(clip:clip,second:cue.second)
                let host = NSHostingController(rootView:RecordingViewer(source:source,history:history))
                let win = NSWindow(contentViewController:host)
                win.isReleasedWhenClosed = false
                win.alphaValue = 0
                win.orderFront(nil)
                var ok = false
                for _ in 0..<100 {
                    try await Task.sleep(for:.milliseconds(50))
                    if let player = find(host.view)?.player, player.currentItem?.status == .readyToPlay,
                       player.rate > 0, abs(player.currentTime().seconds-cue.second) < 1 {
                        print("seek",ext,cue.second,player.currentTime().seconds)
                        player.pause()
                        ok = true
                        break
                    }
                }
                win.close()
                guard ok else { print("error: seek failed",ext,cue.second); exit(1) }
            }
        }
        print("Playback passed")
    }
}
