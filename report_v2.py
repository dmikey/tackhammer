"""Print Markdown from the local timed runs."""
import json,statistics,collections
from pathlib import Path
def summarize(path,title):
    rows=list(map(json.loads,Path(path).read_text().splitlines()))
    modes=list(dict.fromkeys(r['mode'] for r in rows))
    refs={(r['trial'],r['case']):r for r in rows if r['mode']=='margin'}
    assert len(refs)==(6 if path.startswith('confirm') else 7)*(2 if 'small' in path else 1)
    print('### '+title+'\n')
    print('| Mode | Decode tok/s | Median TTFT ms | Total s per round | Peak MB | Mean live MB | Mean KV MB | Same IDs |')
    print('|---|---:|---:|---:|---:|---:|---:|---:|')
    for m in modes:
        group=[r for r in rows if r['mode']==m]
        assert {(r['trial'],r['case']) for r in group}==set(refs)
        same=sum(r['ids']==refs[r['trial'],r['case']]['ids'] for r in group)
        tests=[r for r in group if r['case']!='retrieve']
        ttft=statistics.median(r['ttft_ms'] for r in tests)
        total=sum(r['seconds'] for r in tests)
        tps=sum(len(r['ids'])-1 for r in tests)/(total-sum(r['ttft_ms']/1000 for r in tests))
        peak=max(r['peak'] for r in group)/1e6
        live,kv=[statistics.mean(r[k] for r in group)/1e6 for k in ('live','kv')]
        print(f'| {m} | {tps:.2f} | {ttft:.0f} | {total/(len(tests)/6):.2f} | {peak:.1f} | {live:.1f} | {kv:.1f} | {same}/{len(group)} |')
    print()
    if not path.startswith('confirm'):
        print('The expected retrieval value was 3272. The following responses contained it.\n')
        for m in modes:
            checks=[r for r in rows if r['mode']==m and r['case']=='retrieve']
            print(f"- {m} — {sum('3272' in r['text'] for r in checks)}/{len(checks)}")
        print()
    print('Draft lengths and request formats used by the learned modes\n')
    for m in modes:
        if m not in ('boost','joint','compact','stream'): continue
        group=[r for r in rows if r['mode']==m]
        configs=collections.Counter(('FP16' if r['fp'] else 'BF16')+f"/KV{r['bits']}" for r in group)
        counts={i:sum(c) for i,c in enumerate(zip(*(r['lengths'] for r in group))) if sum(c)}
        print(f'- {m} — '+', '.join(f'{v} × {k}' for k,v in configs.items())+'. Draft counts by length '+str(counts))
    print()
print("""# M1 precision and cache results

Warm local inference. Each six-prompt suite contains chat, fiction, code, data, edits and copying. Decode throughput pools generated tokens after the first, excluding prefill. TTFT includes tokenization, planning, precision changes and prefill. Total includes these plus decode. Timing excludes the separate retrieval probe. Memory and exact token comparisons include it when present. Peak is the largest per-request MLX allocation peak, live is active MLX memory at the end of generation, and KV is allocated cache capacity. These are decimal MB, not process RSS. The baseline is the previous margin launcher. All new modes share bounded prefill and smaller cache allocation steps.

## Original suite, 64 tokens plus retrieval
""")
for name,size in [('small','0.6B, two rounds'),('large','4B, one round')]:
    summarize('v2-'+name+'.jsonl',size)
print('## Fresh prompts, 48 tokens\n')
for name,size in [('small','0.6B, two rounds'),('large','4B, one round')]:
    summarize('confirm-'+name+'.jsonl',size)
print('## Memory-first comparison, 48 tokens plus retrieval\n')
for name,size in [('small','0.6B, two rounds'),('large','4B, one round')]:
    summarize('memory-'+name+'.jsonl',size)
