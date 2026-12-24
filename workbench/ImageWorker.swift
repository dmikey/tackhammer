import AppKit
import Vision
import CoreML
import CryptoKit

// One request at a time. The engine bounds the lifetime of the warm worker.
private struct Job: Decodable {
    let tokens: [[Int]]
    let seed: UInt64
}

private func stage(_ name:String) throws {
    guard getppid() != 1 else { throw CancellationError() }
    print(name)
    fflush(stdout)
}

private func buffer(_ shape:[Int], _ values:[Float], _ type:MLMultiArrayDataType = .float16) throws -> MLMultiArray {
    let data = try MLMultiArray(shape:shape.map { NSNumber(value:$0) },dataType:type)
    guard values.count == data.count else { throw MediaFailure("Unexpected input shape.") }
    data.withUnsafeMutableBytes { bytes,_ in
        if type == .float16 {
            let p = bytes.bindMemory(to:Float16.self)
            for i in values.indices { p[i] = Float16(values[i]) }
        } else { bytes.copyBytes(from:values.withUnsafeBytes { Data($0) }) }
    }
    return data
}

private func predict(_ model:MLModel, _ inputs:[String:MLMultiArray], _ key:String, count:Int) throws -> [Float] {
    try autoreleasepool {
        let prediction = try model.prediction(from:MLDictionaryFeatureProvider(dictionary:inputs))
        guard let result = prediction.featureValue(for:key)?.multiArrayValue, result.count == count else {
            throw MediaFailure("Incompatible model output: " + key)
        }
        // Core ML may pad each channel. Use logical indexing for strided outputs.
        var stride = 1, dense = true
        for (n,s) in zip(result.shape.reversed(),result.strides.reversed()) {
            if n.intValue > 1 && s.intValue != stride { dense = false }
            stride *= n.intValue
        }
        if dense && result.dataType == .float32 {
            return result.withUnsafeBytes { Array($0.bindMemory(to:Float.self).prefix(count)) }
        }
        let shape = result.shape.map { $0.intValue }
        return (0..<count).map { i in
            var offset = i
            let coords = shape.reversed().map { n -> NSNumber in
                defer { offset /= n }
                return NSNumber(value:offset % n)
            }
            return result[Array(coords.reversed())].floatValue
        }
    }
}

private struct Noise {
    var state: UInt64
    mutating func uniform() -> Double {
        state = state &* 6364136223846793005 &+ 1442695040888963407
        return (Double(state >> 32) + 0.5) / 4294967296
    }
    mutating func sample() -> [Float] {
        var out = [Float]()
        out.reserveCapacity(16384)
        for _ in 0..<8192 {
            let r = sqrt(-2 * log(uniform())), a = 2 * Double.pi * uniform()
            out.append(Float(r * cos(a)))
            out.append(Float(r * sin(a)))
        }
        return out
    }
}

private final class ModelBank {
    let root: URL
    private var models = [String:MLModel]()
    // Only the UNet queue touches this slot. Start loading while CLIP runs.
    private let denoiserQueue = DispatchQueue(label:"Tackhammer.RE5",qos:.userInitiated)
    private final class Slot: @unchecked Sendable {
        var result: Result<MLModel,Error>?
    }
    private let denoiser = Slot()
    init(root:URL) {
        self.root = root
        denoiserQueue.async { [denoiser] in
            denoiser.result = Result {
                let config = MLModelConfiguration()
                config.computeUnits = .cpuAndGPU
                return try MLModel(contentsOf:root.appendingPathComponent("Unet.mlmodelc"),configuration:config)
            }
        }
    }

    func unet() throws -> MLModel {
        try denoiserQueue.sync {
            guard let result = denoiser.result else { throw MediaFailure("Missing denoiser.") }
            return try result.get()
        }
    }

    func load(_ name:String) throws -> MLModel {
        if let cached = models[name] { return cached }
        let source = root.appendingPathComponent(name+".mlmodelc")
        let url = name == "TextEncoder" ? try preparedEncoder(source) : source
        let config = MLModelConfiguration()
        config.computeUnits = .cpuAndGPU
        let model = try MLModel(contentsOf:url,configuration:config)
        models[name] = model
        return model
    }

    private func preparedEncoder(_ source:URL) throws -> URL {
        let fm = FileManager.default
        let graph = try Renderer.clipGraph(String(contentsOf:source.appendingPathComponent("model.mil"),encoding:.utf8))
        var key = source.path + graph
        for file in try fm.subpathsOfDirectory(atPath:source.path).sorted() {
            let attrs = try fm.attributesOfItem(atPath:source.appendingPathComponent(file).path)
            key += file + String(describing:attrs[.systemFileNumber]) + String(describing:attrs[.size])
            key += String((attrs[.modificationDate] as? Date)?.timeIntervalSince1970 ?? 0)
        }
        let digest = SHA256.hash(data:Data(key.utf8)).map { String(format:"%02x",$0) }.joined()
        let cache = try fm.url(for:.cachesDirectory,in:.userDomainMask,appropriateFor:nil,create:true)
            .appendingPathComponent("Tackhammer/CLIP")
        let target = cache.appendingPathComponent(digest+".mlmodelc")
        if fm.fileExists(atPath:target.path) { return target }
        try fm.createDirectory(at:cache,withIntermediateDirectories:true)
        let staging = cache.appendingPathComponent(UUID().uuidString+".mlmodelc")
        defer { try? fm.removeItem(at:staging) }
        try fm.copyItem(at:source,to:staging)
        try graph.write(to:staging.appendingPathComponent("model.mil"),atomically:true,encoding:.utf8)
        do { try fm.moveItem(at:staging,to:target) }
        catch { if !fm.fileExists(atPath:target.path) { throw error } }
        return target
    }
}

private struct Renderer {
    let bank: ModelBank
    let job: Job
    static let guidance: Float = 1
    static let clipSkip = 2
    static let steps = 5
    static let settings = "DPM++ SDE · Karras · \(steps) steps · CFG \(guidance) · CLIP skip \(clipSkip)"

    // RE5 exposes only the normalized last state. Feed the input to the selected
    // transformer block into the same final normalization on a private copy.
    static func clipGraph(_ graph: String) throws -> String {
        let norms = graph.components(separatedBy:"\n").filter { $0.contains(" = layer_norm(") }
        let block = 13 - clipSkip
        guard norms.count == 25, (0..<12).contains(block),
              norms[2*block].contains("_layers_\(block)_layer_norm1_"),
              norms[24].contains("_final_layer_norm_"),
              let start = norms[2*block].range(of:", x = "),
              let end = norms[2*block].range(of:")[name"),
              start.upperBound < end.lowerBound,
              let target = norms[24].range(of:", x = "),
              let stop = norms[24].range(of:")[name"),
              target.upperBound < stop.lowerBound else {
            throw MediaFailure("This RE5 encoder does not expose the layer needed for CLIP skip \(clipSkip).")
        }
        let input = norms[2*block][start.upperBound..<end.lowerBound]
        let final = norms[24].replacingCharacters(in:target.upperBound..<stop.lowerBound,with:input)
        return graph.replacingOccurrences(of:norms[24],with:final)
    }

    func condition() throws -> MLMultiArray {
        try stage("Encoding prompt")
        let text = try bank.load("TextEncoder")
        var hidden = [Float](repeating:0,count:2*77*768)
        for (b,tokens) in job.tokens.enumerated() {
            let ids = try buffer([1,77],tokens.map(Float.init),.float32)
            let output = try predict(text,["input_ids":ids],"last_hidden_state",count:77*768)
            for i in 0..<77 {
                for c in 0..<768 { hidden[(b*768+c)*77+i] = output[i*768+c] }
            }
        }
        return try buffer([2,768,1,77],hidden)
    }
    func diffuse(_ condition:MLMultiArray) throws -> [Float] {
        try stage("Loading RE5 · 6-bit")
        let unet = try bank.unet()
        var product = 1.0
        let training = (0..<1000).map { i -> Double in
            let beta = sqrt(0.00085) + (sqrt(0.012)-sqrt(0.00085))*Double(i)/999
            product *= 1-beta*beta
            return sqrt((1-product)/product)
        }
        let high = pow(training[999],1.0/7), low = pow(training[0],1.0/7)
        let schedule = (0..<Self.steps).map { i -> Double in
            let fraction = Double(i)/Double(Self.steps-1)
            return pow(high+(low-high)*fraction,7)
        } + [0.0]
        func estimate(_ x:[Float], _ sigma:Double) throws -> [Float] {
            let index = training.indices.min { abs(log(training[$0]/sigma)) < abs(log(training[$1]/sigma)) }!
            let timestep = try buffer([2],[Float(index),Float(index)])
            let scale = Float(1/sqrt(1+sigma*sigma))
            let input = x.map { $0*scale }
            let sample = try buffer([2,4,64,64],input+input)
            let eps = try predict(unet,["sample":sample,"timestep":timestep,"encoder_hidden_states":condition],
                                  "noise_pred",count:x.count*2)
            // Negative prompt first, positive prompt second.
            let scaleSigma = Float(sigma)
            return x.indices.map { i in
                let direction = eps[i+x.count] - eps[i]
                return x[i] - scaleSigma * (eps[i] + Self.guidance * direction)
            }
        }
        var noise = Noise(state:job.seed)
        var x = noise.sample().map { $0*Float(schedule[0]) }
        for step in 0..<Self.steps {
            try stage("Drawing · \(step+1) of \(Self.steps)")
            let a = schedule[step], b = schedule[step+1]
            let clean = try estimate(x,a)
            if b == 0 { return clean }
            // DPM++ SDE with a shared Brownian increment for the two stages.
            let mid = sqrt(a*b)
            let first = noise.sample(), second = noise.sample()
            func advance(_ predicted:[Float], _ target:Double, _ z:[Float]) -> [Float] {
                let ratio = Float((target/a)*(target/a))
                let amplitude = Float(target)*sqrt(1-ratio)
                return x.indices.map { ratio*x[$0]+(1-ratio)*predicted[$0]+amplitude*z[$0] }
            }
            let half = advance(clean,mid,first)
            let correction = try estimate(half,mid)
            let left = Float(sqrt((a-mid)/(a-b))), right = Float(sqrt((mid-b)/(a-b)))
            let full = first.indices.map { first[$0]*left + second[$0]*right }
            x = advance(correction,b,full)
        }
        throw MediaFailure("Incomplete sample.")
    }
    func decode(_ latent:[Float]) throws -> CGImage {
        try stage("Rendering 512 × 512")
        let decoder = try bank.load("VAEDecoder")
        let z = try buffer([1,4,64,64],latent.map { $0/0.18215 })
        let plane = 512*512
        let image = try predict(decoder,["z":z],"image",count:3*plane)
        guard image.allSatisfy({ $0.isFinite }), image.max()! - image.min()! > 0.01 else {
            throw MediaFailure("The decoder returned an empty image.")
        }
        var rgb = Data(count:3*plane)
        for i in 0..<plane {
            for c in 0..<3 {
                let value = (image[c*plane+i]+1)*127.5
                rgb[3*i+c] = UInt8(min(255,max(0,value.rounded())))
            }
        }
        guard let provider = CGDataProvider(data:rgb as CFData),
              let result = CGImage(width:512,height:512,bitsPerComponent:8,bitsPerPixel:24,bytesPerRow:1536,
                   space:CGColorSpace(name:CGColorSpace.sRGB)!,bitmapInfo:[],provider:provider,decode:nil,
                   shouldInterpolate:true,intent:.defaultIntent) else { throw MediaFailure("Invalid pixel output.") }
        return result
    }
}

@main struct ImageWorker {
    static func main() {
        do {
            let serve = CommandLine.arguments.count == 4 && CommandLine.arguments[3] == "--serve"
            guard CommandLine.arguments.count == 3 || serve else { throw MediaFailure("Missing image request.") }
            lazy var bank = ModelBank(root:URL(fileURLWithPath:CommandLine.arguments[1]))
            while let line = readLine() {
                try autoreleasepool { try render(line,bank:bank) }
                fflush(stdout)
                if !serve { break }
            }
        } catch {
            print("Error: " + error.localizedDescription)
            exit(1)
        }
    }

    private static func render(_ line:String,bank:ModelBank) throws {
        let job = try JSONDecoder().decode(Job.self,from:Data(line.utf8))
        guard job.tokens.count == 2, job.tokens.allSatisfy({ $0.count == 77 && $0.allSatisfy { (0..<49408).contains($0) } }) else {
            throw MediaFailure("Invalid prompt tokens.")
        }
        let renderer = Renderer(bank:bank,job:job)
        let condition = try autoreleasepool { try renderer.condition() }
        let latent = try autoreleasepool { try renderer.diffuse(condition) }
        let image = try autoreleasepool { try renderer.decode(latent) }
        guard let png = NSBitmapImageRep(cgImage:image).representation(using:.png,properties:[:]) else {
            throw MediaFailure("Couldn’t save image.")
        }
        try png.write(to:URL(fileURLWithPath:CommandLine.arguments[2]),options:.atomic)
        try stage("Checking image · Danbooru")
        let available = FileManager.default.fileExists(atPath:PictureTags.location.path)
        let tags = available ? try? PictureTags.predict(image) : nil
        let classifier = VNClassifyImageRequest()
        try? VNImageRequestHandler(cgImage:image).perform([classifier])
        let labels = (classifier.results ?? []).prefix(12).filter { $0.confidence > 0.25 }
            .map { $0.identifier.replacingOccurrences(of:"_",with:" ") }
        var result: [String:[String]] = tags.map { ["tags":$0,"labels":labels] } ?? ["labels":labels]
        result["settings"] = [Renderer.settings]
        print(String(decoding:try JSONEncoder().encode(result),as:UTF8.self))
    }
}
