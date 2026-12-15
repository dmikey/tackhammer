"""Cross-run consistency. Checks generated token IDs, not semantic quality."""
import sys,json
from collections import defaultdict
ref={r['case']:r['ids'] for r in map(json.loads,open(sys.argv[1])) if r['mode']=='serial'}
for path in sys.argv[2:]:
    results=defaultdict(list)
    for r in map(json.loads,open(path)):
        ids=ref[r['case']]
        first=next((i for i,(a,b) in enumerate(zip(r['ids'],ids)) if a!=b),None)
        if first is None and len(ids)!=len(r['ids']): first=min(len(ids),len(r['ids']))
        results[r['mode']].append((r['case'],first))
    for mode,values in results.items():
        print(path,mode,'first divergence (zero-based)',[(k,i) for k,i in values if i is not None],'of',len(values))
