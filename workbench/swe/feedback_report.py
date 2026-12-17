"""Check all batch seals and pair grades by original candidate identity."""
from collections import Counter
from pathlib import Path
import argparse
import json
from lite300 import sha, read, outcome
from feedback_batch import recovered

def report(old,current,root,first,out):
    out.mkdir(parents=True,exist_ok=True)
    original={r['id']:r['patch'] for r in recovered(old,current)}
    rows={}
    def load(folder):
        digest=sha(folder/'batch.json')
        if digest!=read(folder/'seal.json')['batch']:raise ValueError(folder)
        batch=read(folder/'batch.json')
        if batch['source']!=sha(current/'manifest.json'):raise ValueError(folder)
        for item in batch['rows']:
            key=item['id']
            if not item['patch']:continue
            filename=key+'.json'
            grade=folder/filename
            if folder.name.startswith('base') and (root/'startup_retry'/filename).exists():
                grade=root/'startup_retry'/filename
            result=read(grade)
            if result['batch']!=digest:raise ValueError(grade)
            if folder==first:
                yield item,dict(status=result['pair'][1],seal=digest)
                continue
            if result['id']!=key or outcome(result['base'],item,result['receipt'])!=result['status']:
                raise ValueError(grade)
            receipt=result['receipt']
            diagnostic=root/'diagnostics'/filename
            if folder.name.startswith('v2-') and diagnostic.exists():
                extra=read(diagnostic)
                if extra['batch']!=digest:raise ValueError(diagnostic)
                receipt=extra['receipt']
            evidence=dict(status=result['status'],seal=digest,base=bool(result['base'].get('baseline')),
                          resolved=bool(receipt.get('resolved') and receipt.get('status')==0),
                          collected=receipt.get('n'),regressions=receipt.get('regression'),
                          metadata=item.get('meta',{}))
            yield item,evidence
    for folder in [first,*sorted(root.glob('base[0-9]*'))]:
        for item,evidence in load(folder):
            key=item['id']
            if key in rows or item['patch']!=original[key]:raise ValueError(key)
            rows[key]={'original':evidence}
    if rows.keys()!=original.keys():raise ValueError('Incomplete coverage')
    for name,pattern in [('first','fix[0-9]*'),('refined','v2-[0-9]*')]:
        seen=set()
        for folder in sorted(root.glob(pattern)):
            seen.update(r['id'] for r in read(folder/'batch.json')['rows'])
            for item,evidence in load(folder):
                key=item['id']
                rows[key][name]=evidence
                if evidence['status']=='verified':
                    (out/(key+'.patch')).write_text(item['patch'])
        if seen!=rows.keys():raise ValueError('Missing batch')
    counts={stage:dict(Counter(r[stage]['status'] for r in rows.values() if stage in r))
            for stage in ('original','first','refined')}
    (out/'results.json').write_text(json.dumps(dict(counts=counts,rows=rows),indent=2))
    print(counts)

if __name__=='__main__':
    parser=argparse.ArgumentParser()
    for key in ('old','current','root','first','out'):parser.add_argument(key,type=Path)
    report(**vars(parser.parse_args()))
