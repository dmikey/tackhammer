import Foundation
import Metal
let gpu = MTLCreateSystemDefaultDevice()!
let queue = gpu.makeCommandQueue()!
let rows = 9728, cols = 2560
func buffer(_ n:Int)-> MTLBuffer { gpu.makeBuffer(length:n,options:.storageModeShared)! }
let w = buffer(rows*cols/2), x = buffer(4*cols*2), y = buffer(4*rows*4)
arc4random_buf(w.contents(),w.length)
let input = x.contents().assumingMemoryBound(to:Float16.self)
for i in 0..<4*cols {input[i] = Float16((i*13)%31-15)/16}
var pipelines = [MTLComputePipelineState]()
for b in [1,2,4] {
let source = """
#include <metal_stdlib>
using namespace metal;
#define B \(b)
kernel void project(device const uint* w [[buffer(0)]], device const half* x [[buffer(1)]],
device float* y [[buffer(2)]], uint t [[thread_position_in_grid]]) {
 uint row=t/32, lane=t%32;
 float acc[B]={};
 for(uint i=lane;i<320;i+=32){
   uint pack=w[row*320+i];
   for(uint j=0;j<8;j++){
     float v=float(pack&15)-8; pack>>=4;
     for(uint k=0;k<B;k++) acc[k]+=v*float(x[k*2560+i*8+j]);
   }
 }
 for(uint k=0;k<B;k++){
   float s=simd_sum(acc[k]);
   if(lane==0) y[k*9728+row]=s;
 }
}
"""
let lib = try gpu.makeLibrary(source:source,options:nil)
let p = try gpu.makeComputePipelineState(function:lib.makeFunction(name:"project")!)
precondition(p.threadExecutionWidth==32)
pipelines.append(p)
}
print("round,positions,gpu_ms_per_projection")
for r in 0...15 {
 for offset in 0..<3 {
 let i=(r+offset)%3, b=1<<i
 let c=queue.makeCommandBuffer()!, e=c.makeComputeCommandEncoder()!
 e.setComputePipelineState(pipelines[i])
 for (j,buf) in [w,x,y].enumerated(){e.setBuffer(buf,offset:0,index:j)}
 for _ in 0..<24 {
 e.dispatchThreads(MTLSize(width:rows*32,height:1,depth:1),threadsPerThreadgroup:MTLSize(width:128,height:1,depth:1))
 }
 e.endEncoding(); c.commit(); c.waitUntilCompleted()
 precondition(c.status == .completed)
 if r==0 {
 let bytes=w.contents().assumingMemoryBound(to:UInt8.self)
 for row in [0,17,rows-1] { for k in 0..<b {
 var sum:Float=0
 for j in 0..<cols {
 let v=Int(bytes[(row*cols+j)/2] >> (4*(j%2))) & 15
 sum+=Float(v-8)*Float(input[k*cols+j])
 }
 precondition(sum==y.contents().assumingMemoryBound(to:Float.self)[k*rows+row])
 }}
 } else { print("\(r),\(b),\((c.gpuEndTime-c.gpuStartTime)*1000/24)") }
 }
}
