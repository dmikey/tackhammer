"""Static local embeddings with bounded memory and no model server."""
from functools import lru_cache
from pathlib import Path

ASSETS=Path(__file__).with_name('embedding')

class StaticVectors:
    def __init__(self):
        import numpy as np
        import json
        from tokenizers import Tokenizer

        self.np=np
        self.tokenizer=Tokenizer.from_file(str(ASSETS/'tokenizer.json'))
        self.tokenizer.enable_truncation(max_length=256)
        # Map the pinned single F32 tensor. Touch only rows for requested tokens.
        file=ASSETS/'model.safetensors'
        with file.open('rb') as f:
            length=int.from_bytes(f.read(8),'little')
            if not 0<length<=65536: raise ValueError('Invalid vector header')
            info=json.loads(f.read(length))['embeddings']
        if info!={'dtype':'F32','shape':[29528,256],'data_offsets':[0,30236672]}:
            raise ValueError('Unexpected embedding layout')
        self.table=np.memmap(file,dtype='<f4',mode='r',offset=length+8,shape=(29528,256))
        self.unknown=self.tokenizer.token_to_id('[UNK]')

    def encode(self,texts):
        np=self.np
        result=np.zeros((len(texts),self.table.shape[1]),dtype=np.float32)
        for out,encoding in zip(result,self.tokenizer.encode_batch(texts,add_special_tokens=False)):
            ids=[i for i in encoding.ids if i!=self.unknown]
            if ids:
                out[:]=self.table[ids].astype(np.float16).mean(axis=0,dtype=np.float32)
                length=np.linalg.norm(out)
                if length: out/=length
        return result

@lru_cache(maxsize=1)
def encoder():
    if all((ASSETS/name).is_file() for name in ('tokenizer.json','model.safetensors')):
        return StaticVectors()
    return None
