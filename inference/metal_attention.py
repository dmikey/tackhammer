"""Experimental single-token GQA directly from Packed's affine int8 buffers.
Enabled only in the experimental chat mode. No global MLX overrides.
"""
import mlx.core as mx

partial=mx.fast.metal_kernel(name="partialKV8",
 input_names=["query","data","scales","biases","length"],output_names=["parts"],source="""
    uint lane = thread_position_in_grid.x;
    uint head = thread_position_in_grid.y;
    uint tile = thread_position_in_grid.z;
    uint kv = head / GROUP;
    uint capacity = data_shape[2];
    uint dst = (head * SPLITS + tile) * 132;
    float4 q;
    for (uint j=0;j<4;j++) q[j] = float(query[head*128 + lane*4 + j]) * 0.0883883476483f;
    float4 acc = float4(0.0f);
    float peak = -1e30f, total = 0.0f;
    for (uint t=tile; t<uint(length[0]); t+=SPLITS) {
        uint k = kv * capacity + t;
        uint v = k + 8 * capacity;
        uint kc = k * 2 + lane / 16;
        uint vc = v * 2 + lane / 16;
        float4 key = float4(as_type<uchar4>(data[k*32 + lane])) * float(scales[kc]) + float(biases[kc]);
        float4 val = float4(as_type<uchar4>(data[v*32 + lane])) * float(scales[vc]) + float(biases[vc]);
        float score = simd_sum(dot(q,key));
        float m = max(peak,score);
        float old = fast::exp(peak-m), add = fast::exp(score-m);
        acc = acc*old + val*add;
        total = total*old + add;
        peak = m;
    }
    for (uint j=0;j<4;j++) parts[dst+lane*4+j] = acc[j];
    if (lane==0) { parts[dst+128]=peak; parts[dst+129]=total; }
""")
merge=mx.fast.metal_kernel(name="mergeKV8",input_names=["parts"],output_names=["out"],source="""
    uint col = thread_position_in_grid.x;
    uint head = thread_position_in_grid.y;
    uint base = head * SPLITS * 132;
    float peak=-1e30f;
    for(uint i=0;i<SPLITS;i++) peak=max(peak,parts[base+i*132+128]);
    float acc=0.0f, total=0.0f;
    for(uint i=0;i<SPLITS;i++) {
        uint src=base+i*132;
        float factor=fast::exp(parts[src+128]-peak);
        acc+=parts[src+col]*factor;
        total+=parts[src+129]*factor;
    }
    out[head*128+col]=T(acc/total);
""")

def attend(query,data,n,splits=32):
    heads=query.shape[1]
    if query.shape!=(1,heads,1,128) or heads not in (16,32) or not 0<n<=data[0].shape[2]:
        raise ValueError('Only single-token Qwen3 GQA supported')
    cap=data[0].shape[2]
    if [x.shape for x in data]!=[(1,16,cap,d) for d in (32,2,2)] or data[0].dtype!=mx.uint32:
        raise ValueError('Expected Packed 8-bit affine layout')
    parts=partial(inputs=[query,*data,mx.array([n])],template=[('GROUP',heads//8),('SPLITS',splits)],
        grid=(32,heads,splits),threadgroup=(32,1,1),output_shapes=[(heads,splits,132)],output_dtypes=[mx.float32])[0]
    return merge(inputs=[parts],template=[('SPLITS',splits),('T',query.dtype)],grid=(128,heads,1),
        threadgroup=(128,1,1),output_shapes=[query.shape],output_dtypes=[query.dtype])[0]

if __name__=='__main__':
    import statistics,time,json
    mx.random.seed(96)
    for heads in [16,32]:
        for n in [127,511,2047,4095]:
            q=mx.random.normal((1,heads,1,128)).astype(mx.float16)
            data=mx.quantize(mx.random.normal((1,16,n+1,128)).astype(mx.float16),group_size=64,bits=8)
            def reference():
                pair=mx.dequantize(*(x[:,:,:n,:] for x in data),group_size=64,bits=8)
                return mx.fast.scaled_dot_product_attention(q,*mx.split(pair,2,axis=1),scale=128**-0.5)
            options={'mlx':reference,**{str(s):lambda s=s:attend(q,data,n,s) for s in (8,16,32,64)}}
            ref=reference()
            mx.eval(ref)
            for name,fn in options.items():
                delta=mx.max(mx.abs(fn()-ref)).item()
                assert delta<0.002,(n,name,delta)
                times=[]
                for i in range(12):
                    t=time.perf_counter()
                    mx.eval([fn() for _ in range(12)])
                    times.append((time.perf_counter()-t)*1e6/12)
                print(json.dumps(dict(heads=heads,n=n,kernel=name,us=statistics.median(times[2:]),error=delta)),flush=True)

from mlx_lm.models.qwen3 import Attention
from inference.packed import Packed

class DirectAttention(Attention):
    """Retain upstream attention for prefill, draft verification, masks and other layouts."""
    def __call__(self,x,mask=None,cache=None):
        if (not isinstance(cache,Packed) or cache.storage_bits!=8 or mask is not None
                or x.shape[:2]!=(1,1) or self.n_kv_heads!=8 or self.n_heads not in (16,32)
                or self.scale!=128**-0.5 or x.dtype!=mx.float16 or cache.offset<128):
            return super().__call__(x,mask,cache)
        q=self.q_norm(self.q_proj(x).reshape(1,self.n_heads,1,128))
        k=self.k_norm(self.k_proj(x).reshape(1,8,1,128))
        v=self.v_proj(x).reshape(1,8,1,128)
        q=self.rope(q,offset=cache.offset)
        k=self.rope(k,offset=cache.offset)
        cache.append(k,v)
        out=attend(q,cache.data,cache.offset,16)
        return self.o_proj(out.reshape(1,1,-1))

def enable(model,active):
    # Switch only per-instance dispatch, preserving projection names and LoRA references.
    for layer in model.layers:
        if type(layer.self_attn) in (Attention,DirectAttention):
            object.__setattr__(layer.self_attn,'__class__',DirectAttention if active else Attention)
