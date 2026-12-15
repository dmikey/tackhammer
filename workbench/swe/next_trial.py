"""Run from swe. Freeze both arms before evaluating either."""
import trial,sys,json,hashlib
from pathlib import Path
from next_suite import tasks
from cohort import cohort

def digest(p):
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()

def run(stage,name,dev,layered):
    db=cohort() if dev else tasks()
    adapter_files=['../lora-'+x+'/adapter/adapters.safetensors' for x in ('intent','line')]
    files=['next_suite.py','next_trial.py','ablate.py','../../run.py','../../inference/adapter_bank.py']
    if layered:files+=['layers.py','specialist_data.py','router.json']+adapter_files
    original=trial.fingerprint
    def fingerprint():
        return {**original(),**{p:digest(p) for p in files}}
    if stage=='predict':
        import solve,ablate
        ablate.adapted=True
        solve.complete=ablate.only_small
        if layered:
            import layers
            solve.operate=layers.select
            solve.propose=layers.propose
        trial.predict(name,db=db,manifest=fingerprint())
        Path(name+'-predictions.sha256').write_text(digest(name+'-predictions.jsonl'))
    elif stage=='check':
        assert digest(name+'-predictions.jsonl')==Path(name+'-predictions.sha256').read_text()
        trial.check(name,db=db,manifest=fingerprint(),baseline='frozen-base.jsonl' if dev else 'next-base.jsonl')
if __name__=='__main__':
    stage,name,suite,arm=sys.argv[1:]
    assert suite in ('dev','fresh') and arm in ('light','layers')
    run(stage,name,suite=='dev',arm=='layers')
