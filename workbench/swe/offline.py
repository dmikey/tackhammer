"""Run a cached Lite experiment on macOS without network access."""
import argparse,json,os,subprocess,sys,tempfile
from pathlib import Path
from harness import DATA,HERE,GUEST,DIGESTS,packages
from cohort import cohort
ROOT=HERE.parents[1]
PROFILE='(version 1)(allow default)(deny network*)'
def preflight(large=False):
    weights=['model-fast']+(['model'] if large else [])
    files=[ROOT/name/f for name in weights for f in ('config.json','model.safetensors','tokenizer.json')]
    files.extend(HERE.parent/'lora-repair/adapter'/f for f in ('adapter_config.json','adapters.safetensors'))
    files.extend(GUEST/name for name in DIGESTS)
    helper = ROOT/'Tackhammer.app/Contents/MacOS/ImpulseGuest'
    if not helper.exists():
        helper = Path.home()/'Applications/Tackhammer.app/Contents/MacOS/ImpulseGuest'
    files.extend([helper,HERE/'focus-tree.json'])
    files.extend(DATA/f'test{i}.json' for i in range(0,300,50))
    def require(paths):
        missing=[os.path.relpath(p, ROOT) for p in paths if not p.is_file() or not p.stat().st_size]
        if missing:raise SystemExit("Offline files missing. See workbench/swe/OPERATORS.md for setup.\n"+'\n'.join(missing))
    require(files)
    db=cohort()
    require(DATA/(k+'.tgz') for k in db)
    if not (DATA/'runtime2.tar').exists():
        require([DATA/'simplejson.tar.gz'])
        packages()
    print(f'{len(db)} cached issues · local models and guest files found',flush=True)
def run():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--fallback',action='store_true',help='Allow the local 4B checkpoint')
    parser.add_argument('--check',action='store_true',help='Only check local assets')
    args=parser.parse_args()
    preflight(args.fallback)
    if args.check:return
    os.environ.update(HF_HUB_OFFLINE='1',TRANSFORMERS_OFFLINE='1',HF_HUB_DISABLE_TELEMETRY='1')
    base=HERE/'runs'
    base.mkdir(exist_ok=True)
    folder=Path(tempfile.mkdtemp(prefix='local-',dir=base))
    print(folder,flush=True)
    def command(*args,out=None):
        subprocess.run(['/usr/bin/sandbox-exec','-p',PROFILE,sys.executable,*args],cwd=folder,stdout=out,check=True)
    command('-c',"""import socket,errno
try:socket.socket().bind(('127.0.0.1',0))
except OSError as e:assert e.errno in (errno.EACCES,errno.EPERM)
else:raise RuntimeError('Network restriction was not applied')""")
    solver=HERE/('trial.py' if args.fallback else 'ablate.py')
    arm='fresh' if args.fallback else 'light'
    print('Generating predictions offline',flush=True)
    command(solver,'predict',arm)
    print('Reproducing baseline failures inside offline VMs',flush=True)
    with (folder/'frozen-base.jsonl').open('x') as out:command(HERE/'cohort.py',out=out)
    print('Verifying candidate patches',flush=True)
    command(solver,'check',arm)
    with (folder/'results.json').open('x') as out:command(HERE/'report_trial.py',arm,out=out)
    summary=json.loads((folder/'results.json').read_text())[arm]
    print(f"{summary['solved']}/{summary['total']} solved · {summary['reproduced']} baselines · {summary['total_s']}s excluding baseline · {summary['peak_MLX_GB']} GB peak MLX")
if __name__=='__main__':run()
