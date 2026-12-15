"""Pack K and V as one affine byte matrix. Expand only the current layer for SDPA."""
import mlx.core as mx

class Packed:
    storage_bits=8

    def __init__(self,c):
        self.offset=c.offset
        self.step=32
        self.data=mx.quantize(mx.concatenate([c.keys,c.values],axis=1),group_size=64,bits=self.storage_bits)

    def append(self,keys,values):
        pos=self.offset
        self.offset+=keys.shape[2]
        pair=mx.concatenate([keys,values],axis=1)
        q=mx.quantize(pair,group_size=64,bits=self.storage_bits)
        if self.offset>self.data[0].shape[2]:
            extra=self.offset-self.data[0].shape[2]
            grow=((extra+self.step-1)//self.step)*self.step
            if pos>=512 and pos==self.data[0].shape[2]:
                # Include the new quantized rows in the allocation directly.
                padding=grow-extra
                def extend(x,block):
                    parts=[x,block]
                    if padding:
                        parts.append(mx.zeros((*x.shape[:2],padding,x.shape[-1]),dtype=x.dtype))
                    return mx.concatenate(parts,axis=2)
                self.data=tuple(map(extend,self.data,q))
                return
            self.data=tuple(mx.concatenate([x,mx.zeros((*x.shape[:2],grow,x.shape[-1]),dtype=x.dtype)],axis=2) for x in self.data)
        for v,block in zip(self.data,q):
            v[:,:,pos:self.offset,:]=block

    def update_and_fetch(self,keys,values):
        self.append(keys,values)
        full=mx.dequantize(*(v[:,:,:self.offset,:] for v in self.data),group_size=64,bits=self.storage_bits)
        return mx.split(full,2,axis=1)

    def make_mask(self,*args,**kwargs):
        from mlx_lm.models.cache import create_attention_mask
        return create_attention_mask(*args,offset=self.offset,**kwargs)

    def is_trimmable(self): return True
    def trim(self,n):
        dropped=min(self.offset,n)
        self.offset-=dropped
        return dropped

    @property
    def nbytes(self): return sum(t.nbytes for t in self.data)
