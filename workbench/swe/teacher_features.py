"""Collect additional teacher observations without modifying a frozen cache."""
import sys
from pathlib import Path
import numpy as np
import engine
from residual_head import LABELS,extract
import threshold_teacher

def main(runtime,adapter,out):
    engine.HOME=runtime
    model,tok=engine.resident(True)
    engine.active_bank.select(adapter)
    for split in ('train','dev'):
        rows=list(threshold_teacher.examples(split))
        x=np.stack([extract(model,tok,q) for _,q in rows])
        np.savez(out/(split+'.npz'),h=x[:,:-5],logits=x[:,-5:],y=[LABELS.index(l) for l,_ in rows])
        print(split,len(x),flush=True)

if __name__=='__main__':main(*map(Path,sys.argv[1:]))
