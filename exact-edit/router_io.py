"""Serialize real paired outcomes and evaluate the exported Impulse policy."""
import argparse
import csv
import json
import statistics
from pathlib import Path

ROOT = Path(__file__).resolve().parent

def rows(name):
    with (ROOT/f'{name}.jsonl').open() as file:
        return {item['case']:item for item in map(json.loads,file)}

def paired(split, models):
    items=rows(split)
    measured=[rows(f'{split}-{mode}') for mode in models]
    for case in sorted(set.intersection(*[set(d) for d in measured])):
        yield items[case], [data[case] for data in measured]

def fallback(features, path=ROOT/'route-schema.json'):
    spec=json.loads(path.read_text())
    node=spec['policy']['tree']
    while 'feature' in node:
        name=node['feature']
        node=node['le' if features[name]<=node['threshold'] else 'gt']
    return node['value'] > spec['policy']['fallback_threshold']

def build():
    examples=[]
    for item,(adapter,large) in paired('router', ('adapter','large')):
        gain=int(large['exact'])-int(adapter['exact'])
        examples.append(dict(**item['features'],gain=gain))
    if len(examples)<48:
        raise ValueError(f'Expected 48 paired outcomes, got {len(examples)}')
    with (ROOT/'routes.csv').open('w') as file:
        writer=csv.DictWriter(file,fieldnames=list(examples[0]))
        writer.writeheader()
        writer.writerows(examples)
    print('route targets', {g:sum(x['gain']==g for x in examples) for g in (-1,0,1)})

def report():
    results={name:[] for name in ('small','adapter','large','routed','best-of-two')}
    for item,outcomes in paired('heldout', ('small','adapter','large')):
        for name,row in zip(('small','adapter','large'),outcomes):
            results[name].append(row)
        small,adapter,large=outcomes
        results['best-of-two'].append(adapter if adapter['exact'] else large)
        if (ROOT/'route-schema.json').is_file():
            results['routed'].append(large if fallback(item['features']) else adapter)
    for name,data in results.items():
        if data:
            print(name,dict(exact=sum(r['exact'] for r in data),n=len(data),
                 decode_tps=round(statistics.median(r['tps'] for r in data),2),
                 elapsed_s=round(statistics.median(r['seconds'] for r in data),3),
                 first_ms=round(statistics.median(r['ttft_ms'] for r in data),1),
                 worst_peak_mb=round(max(r['peak'] for r in data)/1e6,1),
                 median_peak_mb=round(statistics.median(r['peak'] for r in data)/1e6,1),
                 used_4b=sum(r['peak']>1e9 for r in data)))
if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('action',choices=['build','report'])
    opts=parser.parse_args()
    (build if opts.action=='build' else report)()
