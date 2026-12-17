import Foundation
import ImageIO

@main struct Bench {
    static func main() throws {
        print("image,size,median_us,red,green,blue,contrast")
        for path in CommandLine.arguments.dropFirst() {
            try autoreleasepool {
                let file = URL(fileURLWithPath:path)
                guard let source = CGImageSourceCreateWithURL(file as CFURL,nil),
                      let image = CGImageSourceCreateImageAtIndex(source,0,nil) else {
                    throw CocoaError(.fileReadCorruptFile)
                }
                for side in [16,32,64,256] {
                    var times:[UInt64] = []
                    var result:[Int] = []
                    for _ in 0..<11 {
                        let t = DispatchTime.now().uptimeNanoseconds
                        result = Palette.summary(image,side:side)
                        times.append(DispatchTime.now().uptimeNanoseconds - t)
                    }
                    print(([file.deletingPathExtension().lastPathComponent,String(side),String(Double(times.sorted()[5])/1000)] + result.map(String.init)).joined(separator:","))
                }
            }
        }
    }
}
