"""Verify receipt provenance and split totals for a retry experiment."""
from pathlib import Path
import json,sys
from lite300 import outcome,sha,read
from clean_eval import suites_for_eval

def scores(log):
    rows=[json.loads(line) for line in log.read_text().splitlines() if line.startswith('{"suite"')]
    suites=suites_for_eval()
    if len(rows)!=len(suites):raise ValueError('Incomplete evaluation')
    hits=[]
    for suite,row in zip(suites,rows):
        expected=[l for l,_ in suite('test')]
        if row['suite']!=suite.__module__+'.'+suite.__name__ or [a for a,b in row['predictions']]!=expected:
            raise ValueError('Suite order changed')
        hits.extend(a==b for a,b in row['predictions'])
    if len(hits)!=250:raise ValueError('Unexpected suite size')
    return [sum(hits[:230]),sum(hits[190:230]),sum(hits[230:])]

def verify(folder,package):
    digest=sha(folder/'batch.json')
    if digest!=read(folder/'seal.json')['batch']:raise ValueError('Unsealed retry')
    batch=read(folder/'batch.json')
    for key,filename in [('adapter','adapters.safetensors'),('repair_head','repair_head.npz'),
                         ('repair_head_classifier','classifier.json'),('repair_head_settings','observation.json')]:
        if batch.get(key)!=sha(package/filename):raise ValueError(f'Wrong package {filename}')
    item,=batch['rows']
    report=dict(batch=digest,adapter=batch['adapter'],status='no patch')
    if item['patch']:
        r=read(folder/(item['id']+'.json'))
        if r['batch']!=digest or r['id']!=item['id']:raise ValueError('Receipt mismatch')
        status=outcome(r['base'],item,r['receipt'])
        if status!=r['status']:raise ValueError('Grade mismatch')
        report.update(status=status,checks=r['receipt'].get('n'),target=r['receipt'].get('fail'),
                      preserved=r['receipt'].get('p'),regression=r['receipt'].get('regression'))
    return item['id'],report

if __name__=='__main__':
    root=Path(sys.argv[1])
    metrics={f.stem:scores(f) for f in sorted(root.glob('*.log')) if (root/f.stem/'adapters.safetensors').exists()}
    package=root/sys.argv[2]
    cases=dict(verify(root/d,package) for d in sys.argv[3:])
    if len(cases)!=len(sys.argv)-3:raise ValueError('Duplicate cases')
    print(json.dumps(dict(metrics=metrics,cases=cases,probes=read(root/'probes.json'),
                          package={f.name:sha(f) for f in package.iterdir() if f.is_file()}),indent=2))
