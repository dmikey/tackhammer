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


def cross_summary(folder, name, lock='evidence/unseen-12.json'):
    def rows(kind):
        return [json.loads(line) for line in (folder/f'{name}-{kind}.jsonl').read_text().splitlines()]
    freeze = json.loads((folder/f'{name}-freeze.json').read_text())
    digest = hashlib.sha256((folder/f'{name}-predictions.jsonl').read_bytes()).hexdigest()
    if digest != (folder/f'{name}-predictions.sha256').read_text().strip():
        raise ValueError('Prediction fingerprint changed')
    keys = list(json.loads((HERE/lock).read_text()))
    trace, checks, base, predictions = map(rows, ('trace','checks','base','predictions'))
    if freeze['cases'] != keys or any([r['id'] for r in records] != keys for records in (trace,checks,base)) or [r['instance_id'] for r in predictions] != keys:
        raise ValueError('Incomplete or reordered cross-repository cohort')
    outcomes = []
    for attempt,check,original,prediction in zip(trace,checks,base,predictions):
        eligible = bool(original.get('baseline'))
        submitted = bool(prediction['model_patch'])
        result = check['receipt']
        if check['strict'] != eligible or check['patch'] != submitted or 'error' in attempt:
            raise ValueError('Invalid prediction or receipt')
        verified = eligible and submitted and result.get('status') == 0 and result.get('resolved')
        if bool(verified) != check['passed']:
            raise ValueError('Invalid pass flag')
        outcome = ('no patch' if not submitted else 'baseline unavailable' if not eligible else
                   'verification error' if 'error' in result else 'verified' if verified else 'failed')
        outcomes.append(dict(id=check['id'],baseline=eligible,submitted=submitted,outcome=outcome))
    return dict(scope='SWE-bench Lite cross-repository sample, local VM checks only',
                predictions_sha256=digest,manifest=freeze, prediction_s=trace[-1]['wall_s'],
                verification_s=checks[-1]['wall_s'],mlx_GB=max(r['mlx_GB'] for r in trace),
                prediction_rss_GB=max(r['rss_GB'] for r in trace),
                passed=sum(r['passed'] for r in checks),outcomes=outcomes)


def replay(app, *, agent=False, small=False, parallel=False, compact=False, unseen=False, replication=False):
    unseen = unseen or replication
    lock = 'evidence/replication-12.json' if replication else 'evidence/unseen-12.json'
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
            for module in ('metal_next_prefix.py','lookup.py','planner.py','packed.py'):
                shutil.copyfile(HERE.parent.parent/'inference'/module,root/'inference'/module)
        if unseen:
            (folder/'evidence').mkdir()
            shutil.copyfile(HERE/'unseen.py',folder/'unseen.py')
            shutil.copyfile(HERE/lock,folder/'evidence/unseen-12.json')
        for item in ('guest_profiles.py','linux-packages.json'):
            shutil.copyfile(HERE/item,folder/item)
        (folder/'data').symlink_to(HERE/'data')
        for file in [*(x+'.py' for x in FILES), 'focus-tree.json', 'router.json', 'next-base.jsonl']:
            shutil.copyfile(HERE/file,folder/file)
        env = dict(os.environ, PYTHONDONTWRITEBYTECODE='1', PYTHONNOUSERSITE='1',
                   HF_HUB_OFFLINE='1', TRANSFORMERS_OFFLINE='1')
        env.pop('PYTHONPATH',None)
        options = (['--small'] if small else []) + (['--compact'] if compact else ['--parallel'] if parallel else [])
        if unseen: options.append('--unseen')
        for stage in ('predict','check'):
            subprocess.run(['/usr/bin/sandbox-exec','-p',PROFILE,python,'agent_replay.py' if agent else 'diagnose.py',stage,'dev',*options],
                           cwd=folder,env=env,check=True)
            for item in folder.glob('dev-*'):
                shutil.copyfile(item,output/item.name)
        report = cross_summary(output,'dev',lock) if unseen else summary(output,'dev')
        (output/'report.json').write_text(json.dumps(report, indent=2)+'\n')
        if unseen:
            print(json.dumps(report['outcomes'],indent=2))
            return
        print(f"{report['passed']}/12 strict passes in {report['seconds']:.2f} s")


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--app',type=Path,default=Path.home()/'Applications/Tackhammer.app')
    parser.add_argument('--agent',action='store_true',help='Use the checkout mini-SWE-agent loop instead of the inspected operator baseline')
    parser.add_argument('--small',action='store_true',help='Run mini-SWE-agent with Qwen3 0.6B')
    parser.add_argument('--parallel',action='store_true',help='Use two 384 MiB verification VMs for agent replay')
    parser.add_argument('--compact',action='store_true',help='Use three offline 256 MiB verification VMs with the updated helper')
    parser.add_argument('--unseen',action='store_true',help='Replay the frozen cross-repository cohort')
    parser.add_argument('--replication',action='store_true',help='Use the second frozen twelve-repository cohort')
    args = parser.parse_args()
    if args.replication and (args.unseen or not (args.agent or args.small)):
        parser.error('Choose --replication with --agent or --small and omit --unseen')
    if args.unseen and not (args.agent or args.small):
        parser.error('--unseen requires --agent or --small')
    if args.compact and (args.parallel or not (args.small or args.agent)):
        parser.error('Use --compact with --agent or --small and omit --parallel')
    if args.parallel and not (args.small or args.agent):
        parser.error('--parallel requires --agent or --small')
    replay(args.app.resolve(),agent=args.agent or args.small,small=args.small,parallel=args.parallel,compact=args.compact,unseen=args.unseen,replication=args.replication)
