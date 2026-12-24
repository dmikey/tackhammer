"""Read-only postgrading diagnostics. Keep all outputs out of the solver's input."""
from collections import Counter
import hashlib
import json
from pathlib import Path


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def audit(root):
    seal=json.loads((root/'sealed.json').read_text())
    totals=Counter()
    adapters=Counter()
    groups=Counter()
    for key,sha in seal.items():
        if Path(key).name!=key:
            raise ValueError('Invalid case ID')
        prediction=root/'predictions'/(key+'.json')
        if digest(prediction)!=sha:
            raise ValueError('Changed prediction: '+key)
        row=json.loads(prediction.read_text())['value']
        if row['id']!=key:
            raise ValueError('Wrong prediction: '+key)
        trace=row.get('trace') or {}
        totals['predicted']+=1
        totals['patches']+=bool(row.get('patch'))
        active={m['adapter'] for m in trace.get('inference',[]) if m.get('adapter')}
        adapters.update(active)
        totals['adapter_observed']+=bool(active)
        if not row.get('patch'):
            failure=trace.get('failure') or trace.get('status') or 'unknown'
            group=next((short for prefix,short in (
                ('No change','unchanged'),('Use EDIT','format'),('unexpected indent','indent'),
                ('unmatched','unmatched delimiter'),('READ those','outside read set'),
                ('invalid syntax','syntax')) if failure.startswith(prefix)),'other')
            groups[group]+=1
        grade=root/'grades'/prediction.name
        if not grade.exists():
            totals['ungraded']+=1
            continue
        record=json.loads(grade.read_text())
        if record['id']!=key or record['prediction']!=sha:
            raise ValueError('Grade does not match prediction: '+key)
        totals['grade_receipts']+=1
        if not record['base'].get('baseline'):
            totals['blocked']+=1
            continue
        totals['usable_baselines']+=1
        receipt=record.get('receipt') or {}
        totals['patch_receipts']+=bool(receipt)
        totals['verified']+=bool(row.get('patch') and receipt.get('resolved') and receipt.get('status')==0)
    return dict(totals=totals,empty_patch_reasons=groups,cases_with_recorded_adapter=adapters)


if __name__=='__main__':
    import sys
    print(json.dumps(audit(Path(sys.argv[1])),indent=2,sort_keys=True))
