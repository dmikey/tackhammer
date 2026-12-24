import Foundation
import CoreGraphics
@main struct RecordingSmoke {
    static func main() async throws {
        var sampler = SceneSampler()
        let ctx = CGContext(data:nil,width:32,height:32,bitsPerComponent:8,bytesPerRow:128,
            space:CGColorSpaceCreateDeviceRGB(),bitmapInfo:CGImageAlphaInfo.noneSkipLast.rawValue)!
        func scene(_ red:CGFloat) -> CGImage {
            ctx.setFillColor(red:red,green:0,blue:1-red,alpha:1)
            ctx.fill(CGRect(x:0,y:0,width:32,height:32))
            return ctx.makeImage()!
        }
        precondition(sampler.changed(scene(1)))
        for _ in 0..<5 { precondition(!sampler.changed(scene(1))) }
        precondition(sampler.changed(scene(1)) && sampler.periodicCheck)
        precondition(sampler.changed(scene(0)) && !sampler.periodicCheck)
        let folder = FileManager.default.temporaryDirectory.appendingPathComponent(UUID().uuidString)
        defer { try? FileManager.default.removeItem(at:folder) }
        let history = folder.appendingPathComponent("test.json")
        let paths = CommandLine.arguments.dropFirst().map { URL(fileURLWithPath:$0) }
        for path in paths.dropFirst() {
            let item = try await Recording.read(path,history:history,resources:paths[0],threads:4) { print($0) }
            let clip = try JSONDecoder().decode(Recording.self,from:JSONEncoder().encode(item))
            let cues = try clip.cues(history)
            print("WHISPER",cues)
            precondition(cues.contains { $0.text.lowercased().contains("country") })
            precondition(clip.waveform.contains { $0 > 0 })
            if clip.video { precondition(cues.contains { $0.frame != nil }) }
            let result = MediaMatch.find("What did they say about the country?",clips:[clip],history:history,recent:nil)
            precondition(result?.rows.isEmpty == false)
            precondition(MediaMatch.find("What is Python?",clips:[clip],history:history,recent:clip.id) == nil)
            precondition(MediaMatch.find("At 00:02?",clips:[clip],history:history,recent:clip.id) != nil)
            let links = MemoryLink.find("country",items:[],clips:[clip],history:history)
            precondition(links.first?.recording?.id == clip.id)
            precondition(MemoryLink.find("country",items:[],clips:[],history:history).isEmpty)
            precondition(MediaMatch.find("What is in this PDF?",clips:[clip],history:history,recent:clip.id) == nil)
            clip.remove(history)
            precondition(!FileManager.default.fileExists(atPath:clip.file(history).path))
        }
        print("Whisper and video passed")
    }
}
