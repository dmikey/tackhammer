"""Fit multi-label engineering intent locally on development examples only."""
import json,sys,hashlib
from pathlib import Path
import numpy as np
from vectors import encoder

def fit(source,dest,reg=1):
    model=encoder()
    if not model:raise ValueError('Install pinned static embeddings first')
    data=[]
    for line in source.read_text().splitlines():
        q,a=json.loads(line)['messages']
        text=q['content'].split('\n')[-1].removeprefix('Now: ')
        label=a['content']
        data.append((text,[int(label!='CHAT' and k in label) for k in 'ITR']))
    x=np.concatenate([model.encode([r[0] for r in data[i:i+128]]) for i in range(0,len(data),128)])
    x=np.column_stack((x,np.ones(len(x))))
    y=np.asarray([row[1] for row in data])
    w=np.linalg.solve(x.T@x+reg*np.eye(x.shape[1]),x.T@y).T
    dest.write_text(json.dumps(dict(schema=1,regularization=reg,labels='ITR',samples=len(data),
        sha256=hashlib.sha256(source.read_bytes()).hexdigest(),weights=w.round(5).tolist()),separators=(',',':')))
    print(len(data),'examples',dest.stat().st_size,'bytes')

if __name__=='__main__':fit(*map(Path,sys.argv[1:]))
