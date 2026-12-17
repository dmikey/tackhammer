"""Feature-only Impulse training export. Accept only generated, out-of-fold scores."""
import csv,json,sys
from pathlib import Path
import numpy as np
from vectors import encoder

def export(source,dest):
    rows=[json.loads(line)['messages'] for line in source.read_text().splitlines()]
    x=[q['content'].splitlines()[-1].removeprefix('Now: ') for q,a in rows]
    y=np.array([[int(a['content']!='CHAT' and c in a['content']) for c in 'ITR'] for q,a in rows])
    model=encoder()
    z=np.concatenate([model.encode(x[i:i+128]) for i in range(0,len(x),128)])
    z=np.column_stack([z,np.ones(len(x))])
    # Keep the same normalized utterance in one fold. No evaluation files are read.
    import hashlib
    groups=[hashlib.sha256(' '.join(t.lower().split()).encode()).hexdigest()[:16] for t in x]
    folds=np.array([int(k,16)%5 for k in groups])
    with dest.open('w',newline='') as f:
        writer=csv.writer(f)
        writer.writerow(['fold','words','implementation','tests','review','margin','exact_set'])
        for fold in range(5):
            idx=folds!=fold
            w=np.linalg.solve(z[idx].T@z[idx]+np.eye(z.shape[1]),z[idx].T@y[idx])
            for i,v in zip(np.flatnonzero(~idx),z[~idx]@w):
                writer.writerow([fold,len(x[i].split()),*v.round(5),round(float(min(abs(v-.5))),5),int(np.all((v>=.5)==y[i]))])
    print(len(rows),'OOF predictions')
if __name__=='__main__':export(*map(Path,sys.argv[1:]))
