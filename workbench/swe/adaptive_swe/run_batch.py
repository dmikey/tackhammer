"""Run from swe with packaged Python and feedback_batch's cached sources."""
import json,sys,tempfile,hashlib
from pathlib import Path
import harness,unseen,cohort
from lite300 import load_prediction,sha,read,freeze,encode
from feedback_batch import recovered
from adaptive_swe.operators import proposals,render


def prepare(root,keys,output,solver):
    old,current=root/'stacked.SCim3Q',root/'recovery.YBgzn2'
    harness.DATA=unseen.DATA=cohort.DATA=current/'data'
    catalog=unseen.rows()
    manifest=read(current/'manifest.json')
    assert hashlib.sha256(encode(catalog)).hexdigest()==manifest['dataset']
    failed={r['id']:r['patch'] for r in recovered(old,current)}
    from adaptive_swe.routing import SPECIALISTS
    dependencies={name:{f:sha(path/f) for f in ('adapters.safetensors','adapter_config.json')}
                  for name,path in SPECIALISTS.items()}
    dependencies['ranker']=sha(Path(__file__).resolve().parents[1]/'router.json')
    rows=[]
    assert 0<len(keys)<=4 and len(set(keys))==len(keys)
    for key in keys:
        if key in failed:
            prior=failed[key]
        else:
            prediction=old/'predictions'/(key+'.json')
            grade=read(old/'grades'/(key+'.json'))
            assert grade['id']==key and grade['prediction']==sha(prediction)
            assert grade['base']['baseline'] and grade['receipt'].get('resolved') is False
            prior=load_prediction(prediction,key,sha(old/'manifest.json'))['patch']
            assert prior
        clean={k:catalog[key][k] for k in ('instance_id','repo','base_commit','problem_statement')}
        assert sha(harness.DATA/(key+'.tgz'))==manifest['archives'][key]
        with tempfile.TemporaryDirectory() as scratch:
            tree=Path(scratch)
            harness.extract(clean,tree)
            issue=clean['problem_statement']
            options=proposals(tree,issue)
            patch,meta=solver(tree,issue,prior,options)
            assert not patch or patch!=prior
            print(key,len(options),bool(patch),meta,flush=True)
            rows.append(dict(id=key,patch=patch,meta=meta,prior_sha=hashlib.sha256(prior.encode()).hexdigest()))
    freeze(output/'batch.json',dict(rows=rows,dependencies=dependencies,source=sha(current/'manifest.json'),
             files={f.name:sha(f) for f in Path(__file__).parent.glob('*.py')}))
    freeze(output/'seal.json',dict(batch=sha(output/'batch.json')))


if __name__=='__main__':
    import engine
    engine.HOME=Path(sys.argv[1])
    from adaptive_swe.routing import Solver
    dest=Path(sys.argv[3])
    prepare(Path(sys.argv[2]),sys.argv[4:],dest,Solver(dest.parent))
