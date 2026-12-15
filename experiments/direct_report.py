import json,sys,statistics
for name in sys.argv[1:]:
    rows=list(map(json.loads,open(name)))
    pairs={}
    for r in rows:
        pairs.setdefault((r['trial'],r['idx']),{})[r['direct']]=r
    for key,p in pairs.items():
        if len(p)<2:continue
        print(name,key,p[False]['prompt'],p[True]['kernels'],p[False]['ids']==p[True]['ids'],*[round(p[b]['tps'],2) for b in (False,True)])
    for b in (False,True):
        group=[p[b] for p in pairs.values() if len(p)==2]
        if not group: continue
        print('direct',b,'tokens/sec',sum(len(r['ids'])-1 for r in group)/sum(r['seconds']-r['ttft_ms']/1000 for r in group),'total seconds',sum(r['seconds'] for r in group),'max peak',max(r['peak'] for r in group)/1e6)
