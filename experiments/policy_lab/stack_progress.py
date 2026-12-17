"""Read immutable Lite predictions and count actual model and adapter calls."""
import argparse, hashlib, json
from collections import Counter
from pathlib import Path

def digest(data):
    return hashlib.sha256(data).hexdigest()

def report(folder):
    manifest=(folder/'manifest.json').read_bytes()
    ids=json.loads(manifest)['ids']
    status=Counter()
    calls=Counter()
    predicted=patches=tokens=peak=0
    for key in ids:
        path=folder/'predictions'/(key+'.json')
        if not path.exists(): continue
        record=json.loads(path.read_bytes())
        row=record['value']
        if row['id']!=key or row['run']!=digest(manifest) or digest(json.dumps(row,sort_keys=True,allow_nan=False).encode())!=record['digest']:
            raise ValueError('Prediction integrity failed for '+key)
        predicted+=1
        patches+=int(bool(row['patch']))
        trace=row.get('trace',{})
        status[trace.get('status','error' if 'error' in row else 'other')]+=1
        peak=max(peak,row.get('mlx_peak_bytes',0))
        for metric in trace.get('inference',[]):
            calls[metric.get('adapter') or metric.get('model') or 'other']+=1
            tokens+=metric.get('generated',0)
    return dict(total=len(ids),predicted=predicted,candidates=patches,remaining=len(ids)-predicted,
                status=status,calls=calls,generated=tokens,peak_mlx_bytes=peak,
                sealed=(folder/'sealed.json').is_file(),graded=len(list((folder/'grades').glob('*.json'))))
if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('folder',type=Path)
    print(json.dumps(report(p.parse_args().folder),indent=2))
