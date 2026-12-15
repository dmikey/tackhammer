"""Replay the 12 development tasks using an installed Tackhammer runtime on macOS."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile

HERE = Path(__file__).resolve().parent
PROFILE = '(version 1)(allow default)(deny network*)'
FILES = ('cohort harness solve layers train_repairs trial diagnose next_suite next_trial '
         'ablate focus locate specialist_data mutations evidence_edits structural').split()


def summary(folder, name):
    def rows(key):
        return [json.loads(line) for line in (folder/f'{name}-{key}.jsonl').read_text().splitlines()]

    freeze = json.loads((folder/f'{name}-freeze.json').read_text())
    digest = hashlib.sha256((folder/f'{name}-predictions.jsonl').read_bytes()).hexdigest()
    if digest != (folder/f'{name}-predictions.sha256').read_text().strip():
        raise ValueError('Prediction fingerprint changed')
    trace, checks = rows('trace'), rows('checks')
    if any('error' in row for row in trace):
        raise ValueError('Prediction exception. Inspect the trace before scoring.')
    ids = freeze['cases']
    if len(set(ids)) != 12 or len(ids) != 12 or ids != [r['id'] for r in checks]:
        raise ValueError('Incomplete development cohort')
    if sorted(r['id'] for r in trace) != sorted(ids) or sorted(r['instance_id'] for r in rows('predictions')) != sorted(ids):
        raise ValueError('Missing prediction or trace')
    for row in checks:
        receipt = row['receipt']
        if not row['strict'] or 'error' in receipt:
            raise ValueError(f"Invalid baseline or guest error for {row['id']}")
        if row['passed'] != bool(row['patch'] and receipt.get('resolved') and receipt.get('status') == 0):
            raise ValueError('Unexpected pass flag')
    passed = sum(r['passed'] for r in checks)
    seconds = trace[-1]['wall_s'] + checks[-1]['wall_s']
    rss = max(r['rss_GB'] for r in trace)
    return dict(scope='Inspected SymPy development replay. Targeted upstream files only.',
                passed=passed, proposed=sum(r['patch'] for r in checks), seconds=seconds,
                prediction_rss_GB=rss, mlx_GB=max(r['mlx_GB'] for r in trace),
                repairs_per_second=passed/seconds, repairs_per_second_per_prediction_GB=passed/seconds/rss,
                predictions_sha256=digest, manifest=freeze, trace=trace, checks=checks)


def replay(app, *, agent=False, small=False, parallel=False, compact=False):
    runtime = app/'Contents/Resources/Runtime'
    python = runtime/'.venv/bin/python'
    if not python.is_file() or not (app/'Contents/MacOS/ImpulseGuest').is_file():
        raise SystemExit('Install the portable Tackhammer runtime with its VM helper first.')
    runs = HERE/'runs'
    runs.mkdir(exist_ok=True)
    output = Path(tempfile.mkdtemp(prefix='development-', dir=runs))
    print(output, flush=True)
    with tempfile.TemporaryDirectory() as temp:
        root = Path(temp)
        work = root/'workbench'
        folder = work/'swe'
        folder.mkdir(parents=True)
        (root/'Tackhammer.app').symlink_to(app)
        for item in [*runtime.glob('*.py'), runtime/'inference', runtime/'model-fast', runtime/'model']:
            (root/item.name).symlink_to(item)
        for item in (runtime/'workbench').iterdir():
            if item.name not in ('swe','guest_check.py'):
                (work/item.name).symlink_to(item)
        # Use the matching archive writer even when the installed app predates it.
        shutil.copyfile(HERE.parent/'guest_check.py',work/'guest_check.py')
        if agent:
            # Run current checkout code with the installed interpreter and local weights.
            for source in (HERE.parent/'swe_agent.py', HERE.parent/'repair_context.py', HERE.parent/'mini_bridge.py', HERE.parent/'engine.py',
                           HERE/'agent_replay.py', HERE.parent.parent/'run.py'):
                target = root/source.relative_to(HERE.parent.parent)
                if target.is_symlink():
                    target.unlink()
                shutil.copyfile(source, target)
            (root/'inference').unlink()
            shutil.copytree(runtime/'inference', root/'inference')
            shutil.copyfile(HERE.parent.parent/'inference/metal_next_prefix.py',root/'inference/metal_next_prefix.py')
        (folder/'data').symlink_to(HERE/'data')
        for file in [*(x+'.py' for x in FILES), 'focus-tree.json', 'router.json', 'next-base.jsonl']:
            shutil.copyfile(HERE/file,folder/file)
        env = dict(os.environ, PYTHONDONTWRITEBYTECODE='1', PYTHONNOUSERSITE='1',
                   HF_HUB_OFFLINE='1', TRANSFORMERS_OFFLINE='1')
        env.pop('PYTHONPATH',None)
        options = (['--small'] if small else []) + (['--compact'] if compact else ['--parallel'] if parallel else [])
        for stage in ('predict','check'):
            subprocess.run(['/usr/bin/sandbox-exec','-p',PROFILE,python,'agent_replay.py' if agent else 'diagnose.py',stage,'dev',*options],
                           cwd=folder,env=env,check=True)
            for item in folder.glob('dev-*'):
                shutil.copyfile(item,output/item.name)
        report = summary(output,'dev')
        (output/'report.json').write_text(json.dumps(report, indent=2)+'\n')
        print(f"{report['passed']}/12 strict passes in {report['seconds']:.2f} s")


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--app',type=Path,default=Path.home()/'Applications/Tackhammer.app')
    parser.add_argument('--agent',action='store_true',help='Use the checkout mini-SWE-agent loop instead of the inspected operator baseline')
    parser.add_argument('--small',action='store_true',help='Run mini-SWE-agent with Qwen3 0.6B')
    parser.add_argument('--parallel',action='store_true',help='Use two 384 MiB verification VMs for agent replay')
    parser.add_argument('--compact',action='store_true',help='Use three offline 256 MiB verification VMs with the updated helper')
    args = parser.parse_args()
    if args.compact and (args.parallel or not (args.small or args.agent)):
        parser.error('Use --compact with --agent or --small and omit --parallel')
    if args.parallel and not (args.small or args.agent):
        parser.error('--parallel requires --agent or --small')
    replay(args.app.resolve(),agent=args.agent or args.small,small=args.small,parallel=args.parallel,compact=args.compact)
