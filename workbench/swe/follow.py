"""Verify each immutable prediction once, without sending observations to the solver."""
import hashlib
import sys
import time
from pathlib import Path

import lite300 as lite


def follow(folder):
    data = folder/'data'
    lite.harness.DATA = lite.unseen.DATA = lite.cohort.DATA = data
    db = lite.unseen.rows()
    manifest = lite.read(folder/'manifest.json')
    run = lite.sha(folder/'manifest.json')
    ids = manifest['ids']
    if len(set(ids)) != len(ids) or manifest['dataset'] != hashlib.sha256(lite.encode(db)).hexdigest():
        raise ValueError('Invalid membership or changed dataset')
    files = ('harness.py','guest_profiles.py','linux-packages.json','lite300.py',
             '../guest_check.py','regrade.py','follow.py')
    verifier = {p:lite.sha(Path(p)) for p in files}
    verifier['runtime'] = lite.sha(data/'runtime2.tar')
    target = folder/'rechecks'/hashlib.sha256(lite.encode(verifier)).hexdigest()
    lite.freeze(target/'verifier.json',verifier)
    print(target,flush=True)
    sealed = {}
    for key in ids:
        if key not in db or key != db[key]['instance_id'] or Path(key).name!=key:
            raise ValueError('Unknown case')
        prediction = folder/'predictions'/(key+'.json')
        deadline = time.monotonic()+600
        while not prediction.is_file():
            if time.monotonic()>deadline:
                raise TimeoutError(key)
            time.sleep(2)
        digest = lite.sha(prediction)
        pred = lite.load_prediction(prediction,key,run)
        if lite.sha(prediction)!=digest or lite.sha(data/(key+'.tgz'))!=manifest['archives'][key]:
            raise ValueError('Changed input')
        lite.freeze(folder/'locks'/(key+'.json'),dict(run=run,prediction=digest))
        sealed[key]=digest
        grade = target/prediction.name
        if not pred['patch'] or grade.exists():
            continue
        start = time.monotonic()
        base = lite.check(db[key],'')
        receipt = lite.check(db[key],pred['patch']) if base.get('baseline') else {}
        lite.freeze(grade,dict(id=key,prediction=digest,base=base,receipt=receipt,
                               seconds=time.monotonic()-start))
        print(key,'checked',flush=True)
    for key in ids:
        if lite.sha(folder/'predictions'/(key+'.json'))!=sealed[key]:
            raise ValueError('Prediction changed during verification')
    lite.freeze(folder/'sealed.json',sealed)


if __name__=='__main__':
    follow(Path(sys.argv[1]).resolve())
