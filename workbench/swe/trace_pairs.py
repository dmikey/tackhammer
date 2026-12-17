"""Supplemental full-suite comparison, never changes a strict benchmark receipt."""
from pathlib import Path
import hashlib
import json
import sys
import harness
import unseen
from paired_django import execute
from lite300 import read, sha, freeze, encode


def compare(targets, before, after):
    if not targets or before.get('status') != 1 or after.get('status') not in (0,1):
        return 'inconclusive'
    a,b=before['cases'],after['cases']
    if a.keys()!=b.keys() or not all(a.get(k)=='failed' and b.get(k)=='passed' for k in targets):
        return 'target or coverage mismatch'
    if any(b[k]!=v for k,v in a.items() if k not in targets):
        return 'other results changed'
    return 'targets repaired with identical non-target results'


def run(current, batches):
    harness.DATA=unseen.DATA=current/'data'
    db=unseen.rows()
    manifest=read(current/'manifest.json')
    if hashlib.sha256(encode(db)).hexdigest()!=manifest['dataset']:
        raise ValueError('Changed dataset')
    for folder in batches:
        key=sha(folder/'batch.json')
        batch=read(folder/'batch.json')
        if key!=read(folder/'seal.json')['batch'] or batch['source']!=sha(current/'manifest.json'):
            raise ValueError('Invalid seal')
        for item in batch['rows']:
            name=item['id']
            if not item['patch']: continue
            row=db[name]
            if sha(harness.DATA/(name+'.tgz'))!=manifest['archives'][name]:
                raise ValueError('Invalid archive')
            results=[]
            for label,diff in [('before',''),('after',item['patch'])]:
                result=execute(row,diff,False)
                results.append(result)
                print(name,label,result.get('status'),result.get('n'),result.get('fail'),result.get('error','')[-160:],flush=True)
            verdict=compare(set(json.loads(row['FAIL_TO_PASS'])),*results)
            print(name,verdict,flush=True)
            freeze(folder/('comparison-'+name+'.json'),dict(batch=key,verdict=verdict,runs=results))

if __name__=='__main__':
    run(Path(sys.argv[1]),list(map(Path,sys.argv[2:])))
