"""Compare two local Lite runs. Never imported by the prediction process."""
import argparse
from collections import Counter
import json
from pathlib import Path
from lite300 import load_prediction,outcome,sha

def compare(before,after):
    def read(p):
        return json.loads(p.read_bytes())
    def run(root):
        manifest=root/'manifest.json'
        return (read(manifest),sha(manifest),read(root/'sealed.json') if (root/'sealed.json').exists() else {})
    a,ar,old=run(before)
    b,br,new=run(after)
    if any(a[field]!=b[field] for field in ('ids','dataset','archives','small')):
        raise ValueError('Different cohorts or mode')
    if any('../../coding-model.json' not in m['files'] for m in (a,b)):raise ValueError('Medium required')
    if not old:raise ValueError('No sealed baseline')
    def load(root,key,digest,seal):
        path=root/'predictions'/(key+'.json')
        pred=load_prediction(path,key,digest)
        if seal and sha(path)!=seal[key]:raise ValueError('Seal mismatch')
        return pred
    def grade(root,key,pred,seal):
        path=root/'grades'/(key+'.json')
        if path.exists():
            record=read(path)
            if record['prediction']!=seal[key] or record['id']!=key:raise ValueError('Wrong grade')
            return outcome(record['base'],pred,record['receipt'])
    counts=Counter()
    calls=Counter()
    roles=Counter()
    transitions=Counter()
    recovered=Counter()
    errors=[]
    for key in a['ids']:
        if not (after/'predictions'/(key+'.json')).exists():continue
        x=load(before,key,ar,old)
        y=load(after,key,br,new)
        counts['predictions']+=1
        if y.get('error'):errors.append(y['error'][:120])
        trace=y.get('trace',{})
        metrics=trace.get('inference',[])
        active={m['adapter'] for m in metrics if m.get('adapter')}
        calls.update(m['adapter'] for m in metrics if m.get('adapter'))
        if active:counts['adapter_cases']+=1
        if trace.get('files'):counts['multi_file_attempts']+=1
        if trace.get('files') and y['patch']:counts['multi_file_patches']+=1
        if trace.get('recovery'):roles.update([trace['recovery'].get('role') or 'abstained'])
        if y['patch']:counts['patches']+=1
        if not x['patch']:
            counts['prior_no_patch']+=1
            if y['patch']:counts['new_candidates']+=1
        elif not y['patch']: counts['lost_candidates']+=1
        elif y['patch']!=x['patch']:counts['changed_candidates']+=1
        if new:
            result=grade(after,key,y,new)
            if result:
                counts['graded']+=1
                previous=grade(before,key,x,old)
                transitions[f'{previous} -> {result}']+=1
                if result=='verified':counts['verified']+=1
                if not x['patch'] and y['patch']:recovered[result]+=1
                if result=='verified' and previous!='verified':counts['gains']+=1
                if result!='verified' and previous=='verified':counts['regressions']+=1
                if result=='verified' and 'role-implementation' in active:counts['verified_with_implementation']+=1
    return dict(before=ar,after=br,sealed=bool(new),counts=counts,adapter_calls=calls,focus=roles,
                outcomes_on_new_candidates=recovered,grade_changes=transitions,errors=errors)
if __name__=='__main__':
    cli=argparse.ArgumentParser()
    cli.add_argument('before',type=Path)
    cli.add_argument('after',type=Path)
    args=cli.parse_args()
    print(json.dumps(compare(args.before,args.after),indent=2))
