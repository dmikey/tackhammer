"""Post-seal analysis only. Reference diffs never enter planning or prediction."""
from collections import Counter
import json
from pathlib import Path
import re
from lite300 import load_prediction, read, sha, outcome
import unseen

def spans(patch):
    # Inclusive old-file hunk spans, including diff context.
    result={}
    file=None
    for line in patch.splitlines():
        if line.startswith('diff --git '):
            file=None
        if line.startswith('+++ b/'):
            file=line[6:].split('\t')[0]
            result.setdefault(file,[])
        if file and (m:=re.match(r'^@@ -(\d+)(?:,(\d+))? ',line)):
            lo=int(m[1])
            result[file].append((lo,lo+max(1,int(m[2] or '1'))-1))
    return result

def scope(candidate,reference):
    a,b=spans(candidate),spans(reference)
    if not a or not b:return 'unknown'
    if not a.keys()&b.keys():return 'different files'
    if any(i<=n and m<=j for file in a.keys()&b.keys() for i,j in a[file] for m,n in b[file]):
        return 'overlapping hunks'
    return 'same file, disjoint hunks'

def audit(before,after):
    inputs=[]
    for d in [before,after]:
        seal=read(d/'sealed.json')
        run=sha(d/'manifest.json')
        manifest=read(d/'manifest.json')
        if set(seal)!=set(manifest['ids']):raise ValueError('Incomplete seal')
        inputs.append((d,seal,run,manifest))
    if any(inputs[0][3][k]!=inputs[1][3][k] for k in ('dataset','ids','archives')):
        raise ValueError('Different inputs')
    unseen.DATA=after/'data'
    db=unseen.rows()
    results={key:Counter() for key in ('scope_new','new_outcome','new_checks','all_checks','transitions','retry_outcomes','timing_s','levels')}
    for key in inputs[0][3]['ids']:
        pair=[]
        for d,seal,run,_ in inputs:
            f=d/'predictions'/(key+'.json')
            if sha(f)!=seal[key]:raise ValueError('Seal mismatch')
            x=load_prediction(f,key,run)
            g=read(d/'grades'/f.name)
            if g['prediction']!=seal[key] or g['id']!=key:raise ValueError('Invalid grade')
            pair.append((x,outcome(g['base'],x,g['receipt'])))
        (old,prev),(new,status)=pair
        results['transitions'][prev+' -> '+status]+=1
        t=new.get('trace',{})
        events=t.get('checkout_checks',[])
        results['all_checks'].update(e['status'] for e in events)
        results['levels'][str(t.get('retrieval',{}).get('level','other'))]+=1
        failed=next((i for i,e in enumerate(events) if e['status']=='failed'),None)
        if failed is not None:
            results['retry_outcomes'][status]+=1
            if any(e['status']=='passed' for e in events[failed+1:]):results['retry_outcomes']['passed after failure']+=1
        for i in t.get('inference',[]):
            results['timing_s'][i.get('model') or i.get('adapter','other')]+=i['seconds']
        if new['patch'] and not old['patch']:
            results['scope_new'][scope(new['patch'],db[key]['patch'])]+=1
            results['new_checks']['observed' if t.get('example_checks') or events else 'none']+=1
            results['new_outcome']['regression' if status=='failed' and g['receipt'].get('regression') else status]+=1
    return results

if __name__=='__main__':
    import sys
    print(json.dumps(audit(*map(Path,sys.argv[1:])),indent=2))
