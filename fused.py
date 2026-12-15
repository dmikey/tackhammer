"""Qwen3 4-bit affine MLX projection fusion and optional custom Metal activation."""
import mlx.core as mx
import mlx.nn as nn
from mlx_lm.models.activations import swiglu

activate=mx.fast.metal_kernel(name="gateUp",input_names=["both"],output_names=["out"],source="""
    uint i = thread_position_in_grid.x;
    uint j = (i / W) * (2 * W) + i % W;
    float x = float(both[j]);
    out[i] = T((x / (1.0f + metal::exp(-x))) * float(both[j+W]));
""")

class FusedMLP(nn.Module):
    def __init__(self,original):
        super().__init__()
        self.down=original.down_proj
        self.width=original.gate_proj.weight.shape[0]
        self.metal=True
        for field in ('weight','scales','biases'):
            arrays=[getattr(layer,field) for layer in (original.gate_proj,original.up_proj)]
            setattr(self,field,mx.concatenate(arrays,axis=0))
        mx.eval(self.parameters())

    def __call__(self,x):
        both=mx.quantized_matmul(x,self.weight,scales=self.scales,biases=self.biases,
                                 transpose=True,group_size=64,bits=4)
        if self.metal:
            h=activate(inputs=[both],template=[("T",both.dtype),("W",self.width)],
                       grid=(both.size//2,1,1),threadgroup=(256,1,1),
                       output_shapes=[(*x.shape[:-1],self.width)],output_dtypes=[both.dtype])[0]
        else:
            h=swiglu(*mx.split(both,2,axis=-1))
        return self.down(h)

def fuse(model):
    for layer in model.layers:
        assert layer.mlp.gate_proj.bits==4 and layer.mlp.gate_proj.group_size==64
        layer.mlp=FusedMLP(layer.mlp)
    mx.clear_cache()
