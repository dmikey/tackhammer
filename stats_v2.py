from collections import Counter,defaultdict
import statistics,json,sys

def summarize(path):
    groups=defaultdict(list)
    for r in map(json.loads,open(path)):
        groups[r['mode']].append(r)
    baseline={(r['case'],r['trial']):r for r in groups.get('margin',[])}
    print(path)
    for mode,rows in groups.items():
        tests=[r for r in rows if r['case']!='retrieve']
        if not tests: continue
        tps=sum(len(r['ids'])-1 for r in tests)/sum(r['seconds']-r['ttft_ms']/1000 for r in tests)
        print(mode,'tps %.2f time %.3f ttft %.1f peak %.2f live %.2f kv %.2f'%(
            tps,sum(r['seconds'] for r in tests),statistics.median(r['ttft_ms'] for r in tests),
            max(r['peak'] for r in rows)/1e6,statistics.mean(r['live'] for r in rows)/1e6,
            statistics.mean(r['kv'] for r in rows)/1e6),
            dict(Counter((r['fp'],r['bits']) for r in rows)),
            [sum(ns) for ns in zip(*(r['lengths'] for r in rows))])
        if baseline:
            print('different', [r['case'] for r in tests if baseline.get((r['case'],r['trial']),{}).get('ids')!=r['ids']])
        for r in rows:
            if r['case']=='retrieve':print('retrieval',repr(r['text'][:68]))
if __name__=='__main__':
    for file in sys.argv[1:]:summarize(file)
