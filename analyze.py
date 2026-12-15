import sys,json,statistics
from collections import defaultdict
for path in sys.argv[1:]:
    groups=defaultdict(list)
    refs={}
    rows=list(map(json.loads,open(path)))
    for r in rows:
        if r['mode']=='serial': refs[r['case'],r['trial']]=r['ids']
    for r in rows: groups[r['mode']].append(r)
    print(path)
    for mode,data in groups.items():
        def throughput(batch):
            return sum(len(r['ids'])-1 for r in batch)/sum(r['seconds']-r['ttft_ms']/1000 for r in batch)
        paired=[r for r in data if (r['case'],r['trial']) in refs]
        mismatches=[r['case'] for r in paired if r['ids']!=refs[r['case'],r['trial']]]
        print(mode,'aggregate',round(throughput(data),2),'median TTFT',round(statistics.median(r['ttft_ms'] for r in data)),
              'matched',len(paired)-len(mismatches),'/',len(paired),'mismatches',mismatches)
        for case in sorted(set(r['case'] for r in data)):
            sub=[r for r in data if r['case']==case]
            print(case, round(throughput(sub),2),end='  ')
        print()
