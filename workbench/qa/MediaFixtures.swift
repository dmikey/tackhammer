import AppKit
let size=NSRect(x:0,y:0,width:1120,height:640)
let art=NSImage(size:size.size)
art.lockFocus()
NSColor.white.setFill()
size.fill()
for (n,line) in ["Cedar Night Market","Friday at 6 PM","West Dock","Free entry"].enumerated(){
 (line as NSString).draw(at:NSPoint(x:80,y:480-110*n),withAttributes:[.font:NSFont.systemFont(ofSize:66,weight:.bold),.foregroundColor:NSColor.black])
}
art.unlockFocus()
try NSBitmapImageRep(data:art.tiffRepresentation!)!.representation(using:.png,properties:[:])!.write(to:URL(fileURLWithPath:"poster.png"))
var box=size
let ctx=CGContext(URL(fileURLWithPath:"guide.pdf") as CFURL,mediaBox:&box,nil)!
for line in ["Orchard workshop. Doors open at 8 AM.","Bring gloves and a water bottle.","The shuttle leaves at 2 PM from the north gate."]{
 ctx.beginPDFPage(nil)
 NSGraphicsContext.saveGraphicsState()
 NSGraphicsContext.current=NSGraphicsContext(cgContext:ctx,flipped:false)
 (line as NSString).draw(at:NSPoint(x:40,y:310),withAttributes:[.font:NSFont.systemFont(ofSize:32)])
 NSGraphicsContext.restoreGraphicsState()
 ctx.endPDFPage()
}
ctx.closePDF()
