import statistics,json
from pathlib import Path
from collections import defaultdict

def report(path,name):
    rows=[json.loads(line) for line in Path(path).read_text().splitlines()]
    assert len(rows)==(48 if 'fast' in path else 24)
    base={(r['case'],r['trial']):r['ids'] for r in rows if r['mode']=='serial'}
    def rate(group):
        return sum(len(r['ids'])-1 for r in group)/sum(r['seconds']-r['ttft_ms']/1000 for r in group)
    print('##',name,'\n')
    print('| Mode | Aggregate tok/s | Median first token (ms) | Exact matches | Chat | Story | Code | Data | Edit | Copy |')
    print('|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|')
    for mode in ('serial','adaptive','margin','rule'):
        group=[r for r in rows if r['mode']==mode]
        matches=sum(r['ids']==base[r['case'],r['trial']] for r in group)
        cells=[mode,round(rate(group),2),round(statistics.median(r['ttft_ms'] for r in group)),f'{matches}/{len(group)}']
        cells.extend(round(rate([r for r in group if r['case']==case]),2) for case in ('chat','story','code','data','edit','copy'))
        print('| '+' | '.join(map(str,cells))+' |')
    print()
print('# Apple M1 · 16 GB · Qwen3 4-bit\n')
print('Warm greedy decode, up to 64 generated tokens. Each case column is tokens per second after the first token. Aggregate divides total decoded tokens by total decode time. Exact matches compare full generated token sequences against serial in the same round. Small timing differences can reflect machine load.\n')
report('policy.jsonl','4B Instruct · one round')
report('fast-policy.jsonl','0.6B · two rounds')
print('The default margin is a local change to the Impulse tree threshold. Adaptive is the original zero cutoff and verifies every available draft. Impulse reported a failed delivery check. See README.md for the recovered artifacts, training data split, and caveats.')
