from pathlib import Path
import json
import sys
import numpy as np
from repair_selector import Selector,calibrate,evaluate_groups,mix,read

if __name__=='__main__':
    src,extra,out=map(Path,sys.argv[1:4])
    rows=mix(read(src/'intent/data/train.jsonl')+read(extra/'intent/data/train.jsonl'))
    threshold=calibrate(rows)
    model=Selector.fit(rows)
    with out.open('xb') as f:
        np.savez_compressed(f,weights=model.weights,labels=model.labels,threshold=threshold or float('inf'))
    print(len(rows),'unique rows',threshold,'minimum margin',out.stat().st_size,'bytes')
    evaluate_groups(src,src/'intent',model,threshold)
