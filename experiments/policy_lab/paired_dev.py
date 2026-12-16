"""Run from workbench/swe. Freeze both arms before evaluating any development patch."""
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import time

from dev_controller import Adaptive
import agent_replay
import harness
from lite300 import freeze, sha
from run import mx


def predict(directory, row, arm):
    log=[]
    with TemporaryDirectory() as tmp:
        root=Path(tmp).resolve()
        harness.extract(row,root)
        mx.reset_peak_memory()
        start=time.monotonic()
        factory = (lambda:Adaptive(log)) if arm=='adaptive' else None
        patch,meta=agent_replay.propose(root,row['problem_statement'],'mini-SWE-agent',None,
                                       medium=True,policy_factory=factory)
        record=dict(patch=patch,trace=meta,decisions=log,seconds=time.monotonic()-start,peak=mx.get_peak_memory())
        freeze(directory/arm/(row['instance_id']+'.json'),record)
        return record


def check(row,patch):
    with TemporaryDirectory() as tmp:
        root=Path(tmp).resolve()
        harness.extract(row,root)
        return harness.evaluate(row,root,patch)


def main(directory):
    lab=Path(__file__).resolve().parent
    rows={r['instance_id']:r for r in harness.rows() if r['instance_id'] in harness.DEV}
    if set(rows)!=set(harness.DEV):
        raise ValueError('Incomplete development set')
    inputs=[lab/n for n in ('dev_controller.py','policies.py','paired_dev.py')]
    inputs += [Path(n) for n in ('agent_replay.py','issue_feedback.py','router.json','locate.py','../swe_agent.py',
                                   '../chat-route.json','../engine.py','harness.py','dev.json')]
    inputs += [harness.DATA/(k+'.tgz') for k in rows]
    freeze(directory/'inputs.json',{p.name:sha(p) for p in inputs})
    arms=('control','adaptive')
    for i,k in enumerate(sorted(rows)):
        clean={key:rows[k][key] for key in ('base_commit','problem_statement','instance_id')}
        for arm in arms[::1 if i%2 else -1]:
            rec=predict(directory,clean,arm)
            print(k,arm,rec['trace']['status'],flush=True)
    files={f'{arm}/{k}.json':sha(directory/arm/(k+'.json')) for arm in arms for k in rows}
    freeze(directory/'seal.json',files)
    report=[]
    for k,row in rows.items():
        base=check(row,'')
        freeze(directory/'baseline'/(k+'.json'),base)
        for arm in arms:
            name=f'{arm}/{k}.json'
            if sha(directory/name)!=files[name]:
                raise ValueError('Prediction changed')
            rec=json.loads((directory/name).read_bytes())
            trace=rec['trace']
            calls=trace['inference']
            receipt=check(row,rec['patch']) if base['baseline'] and rec['patch'] else {}
            freeze(directory/'checks'/name,receipt)
            models=[c.get('model') or c.get('adapter') for c in calls]
            report.append(dict(id=k,arm=arm,baseline=base['baseline'],patch=bool(rec['patch']),
                   passed=bool(receipt.get('resolved') and receipt.get('status')==0),models=models,
                   decisions=rec['decisions'],peak=rec['peak'],seconds=rec['seconds'],attempts=trace['attempts'],
                   ttft_ms=[c['ttft_ms'] for c in calls if 'ttft_ms' in c],
                   switches=sum(a!=b for a,b in zip(models,models[1:])),
                   **{field:sum(c.get(field,0) for c in calls) for field in ('prompt','generated','prefix_reused')}))
        print(k,'verified',flush=True)
    freeze(directory/'report.json',report)


if __name__=='__main__':
    import sys
    main(Path(sys.argv[1]).resolve())
