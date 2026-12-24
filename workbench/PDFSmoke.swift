import AppKit
import PDFKit

@main struct PDFSmoke {
    @MainActor static func main() async throws {
        let folder = FileManager.default.temporaryDirectory.appendingPathComponent(UUID().uuidString)
        defer { try? FileManager.default.removeItem(at:folder) }
        try FileManager.default.createDirectory(at:folder,withIntermediateDirectories:true)
        let file = folder.appendingPathComponent("Example.pdf")
        var bounds = CGRect(x:0,y:0,width:612,height:792)
        let ctx = CGContext(file as CFURL,mediaBox:&bounds,nil)!
        ctx.beginPDFPage(nil)
        let sentence = "The library opens on Friday. Volunteers planted 24 trees in the garden."
        let line = CTLineCreateWithAttributedString(NSAttributedString(string:sentence,attributes:[.font:NSFont.systemFont(ofSize:15)]))
        ctx.textPosition = CGPoint(x:25,y:700)
        CTLineDraw(line,ctx)
        if CommandLine.arguments.count > 1 {
            let src = CGImageSourceCreateWithURL(URL(fileURLWithPath:CommandLine.arguments[1]) as CFURL,nil)!
            ctx.draw(CGImageSourceCreateImageAtIndex(src,0,nil)!,in:CGRect(x:40,y:100,width:460,height:460))
        }
        ctx.endPDFPage()
        ctx.beginPDFPage(nil)
        let scan = CGContext(data:nil,width:1100,height:500,bitsPerComponent:8,bytesPerRow:0,space:CGColorSpaceCreateDeviceRGB(),bitmapInfo:CGImageAlphaInfo.noneSkipLast.rawValue)!
        scan.setFillColor(gray:1,alpha:1)
        scan.fill(CGRect(x:0,y:0,width:1100,height:500))
        scan.setFillColor(gray:0,alpha:1)
        scan.textPosition = CGPoint(x:40,y:300)
        CTLineDraw(CTLineCreateWithAttributedString(NSAttributedString(string:"The budget is 350 dollars.",attributes:[.font:NSFont.systemFont(ofSize:65)])),scan)
        ctx.draw(scan.makeImage()!,in:CGRect(x:30,y:400,width:550,height:250))
        ctx.endPDFPage()
        ctx.closePDF()
        let bytes = try Data(contentsOf:file)
        let evidence = try await Task.detached {
            try VisualEvidence.pdf(bytes,file:file) { i,n in print(i,n) }
        }.value
        guard let pages = evidence.pdfPages else { throw MediaFailure("PDF evidence missing") }
        print(pages,evidence.labels)
        precondition(pages.count == 2 && pages[0].contains("24 trees") && pages[1].contains("350") && !pages[1].contains("1girl"))
        let history = folder.appendingPathComponent("history.json")
        let attachment = try ChatPicture.save(evidence,beside:history)
        precondition(attachment.pageCount == 2 && attachment.load(history,large:false) != nil)
        let copy = folder.appendingPathComponent("export.pdf")
        try attachment.export(history,to:copy)
        let same = try Data(contentsOf:copy) == bytes
        precondition(same && PDFDocument(url:copy)?.pageCount == 2)
        let restored = try JSONDecoder().decode(ChatPicture.self,from:JSONEncoder().encode(attachment))
        try FileManager.default.moveItem(at:file,to:folder.appendingPathComponent("Moved.pdf"))
        let cached = try restored.indexedPages(history)
        precondition(cached == pages)
        let hit = try PDFMatch.search("What was the budget?",documents:[restored],history:history,recent:nil,prior:[])
        precondition(hit?.selected == [2] && hit?.pages.last?.contains("350") == true)
        let next = try PDFMatch.search("How much was it?",documents:[restored],history:history,recent:restored.id,prior:[2])
        precondition(next?.selected == [2])
        let unrelated = try PDFMatch.search("What is Kubernetes?",documents:[restored],history:history,recent:restored.id,prior:[2])
        precondition(unrelated == nil)
        let explicit = try PDFMatch.search("Explain page 1",documents:[restored],history:history,recent:restored.id,prior:[2])
        precondition(explicit?.selected == [1])
        let other = try ChatPicture.save(evidence,beside:history)
        let sameName = try PDFMatch.search("How much is the budget?",documents:[other,restored],history:history,recent:restored.id,prior:[2])
        precondition(sameName?.document == restored.id)
        try other.remove(from:history)
        precondition(!FileManager.default.fileExists(atPath:other.file(history).deletingLastPathComponent().path))
        let links = PDFLinks(picture:restored,selected:[2])
        precondition(links.linked("Page 2 and page 99") == "[Page 2](tackhammer-pdf://page/2) and page 99")
        _ = NSApplication.shared
        let reader = PDFView(frame:NSRect(x:0,y:0,width:540,height:550))
        reader.document = PDFDocument(url:restored.file(history))
        reader.autoScales = true
        ChatPDFView.navigate(reader,to:2)
        precondition(reader.currentPage == reader.document?.page(at:1))
        try FileManager.default.removeItem(at:restored.file(history).deletingLastPathComponent().appendingPathComponent("pages-v1.json"))
        let rebuilt = try await Task.detached { try restored.indexedPages(history) }.value
        precondition(rebuilt == pages)
        print("Reopened PDF, followed citation, rebuilt missing index")
        if CommandLine.arguments.count > 2 {
            try JSONEncoder().encode(pages).write(to:URL(fileURLWithPath:CommandLine.arguments[2]))
        }
        do {
            _ = try VisualEvidence.pdf(Data(),file:file) { _,_ in }
            preconditionFailure("Bad PDF accepted")
        } catch is MediaFailure {}
    }
}
