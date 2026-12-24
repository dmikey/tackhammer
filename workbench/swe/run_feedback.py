"""Start an isolated development slice alongside an immutable SWE run."""
import argparse
import os
from pathlib import Path
import shutil
import subprocess
import tempfile

HERE = Path(__file__).resolve().parent


def overlay(runtime, trial):
    # Reuse large weights and packages without copying them or modifying the run.
    local = trial/'runtime'
    updates = {'workbench/'+name: HERE.parent/name for name in ('model_slot.py','swe_agent.py')}
    for name in ('flow_anchor','diagnosis_flow','anchored_retry','agent_replay','checkout_feedback','contrast_retry',
                 'lite300','harness','symbol_anchor','feedback_cycle','rolling_grades','replay_guard'):
        updates['workbench/swe/'+name+'.py'] = HERE/(name+'.py')
    for rel in ('', 'workbench', 'workbench/swe'):
        (local/rel).mkdir()
        for child in (runtime/rel).iterdir():
            name = child.relative_to(runtime)
            if str(name) in updates or str(name) in ('workbench','workbench/swe') or child.name=='__pycache__':
                continue
            (local/name).symlink_to(child)
    for rel, source in updates.items():
        shutil.copyfile(source,local/rel)
    return local


def launch(run, previous=None, limit=4, probe=False, rejected=False, argument_only=False, anchor_only=False):
    if probe and not previous:
        raise ValueError('Provide the previous results folder for source replay')
    if limit<1:
        raise ValueError('Choose at least one case')
    trial=Path(tempfile.mkdtemp(dir=run.parent,prefix='feedback.'))
    runtime=overlay(run/'frozen/runtime',trial)
    work=runtime/'workbench/swe'
    cache=trial/'vmcache'
    cache.mkdir(mode=0o700)
    env=dict(os.environ,PYTHONPATH='..:../..:../../inference:.',HF_HUB_OFFLINE='1',
             TACKHAMMER_VM_CACHE=str(cache))
    if not env.get('TACKHAMMER_WHEEL_CACHE') and (HERE/'data/wheels').is_dir():
        env['TACKHAMMER_WHEEL_CACHE']=str(HERE/'data/wheels')
    cmd=[str(runtime/'.venv/bin/python'),'-Bu','feedback_cycle.py',str(run)]
    if probe:
        cmd.extend([str(previous),'--probe'])
    else:
        cmd.extend([str(trial/'results'),'--limit',str(limit)])
        if previous:
            cmd.extend(['--match',str(previous)])
    if rejected:
        cmd.append('--rejected-only')
    if anchor_only:
        cmd.append('--anchor-only')
    if argument_only:
        cmd.append('--argument-only')
    print('Development directory',trial,flush=True)
    with (trial/'feedback.log').open('x') as log, subprocess.Popen(
            cmd,env=env,cwd=work,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,text=True) as child:
        for line in child.stdout:
            print(line,end='',flush=True)
            log.write(line)
            log.flush()
        return child.wait()


if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('run',type=Path)
    parser.add_argument('--match',type=Path,help='Path to a prior trial results directory')
    parser.add_argument('--limit',type=int,default=4)
    parser.add_argument('--probe',action='store_true',help='Only replay location and test discovery')
    parser.add_argument('--rejected-only',action='store_true',help='Retry only edits rejected by current static checks')
    parser.add_argument('--argument-only',action='store_true',help='Diagnostic replay of the coordinated edit alone')
    parser.add_argument('--anchor-only',action='store_true',help='Run only the source substitution step on prior abstentions')
    args = parser.parse_args()
    if args.anchor_only and (args.argument_only or args.probe or args.rejected_only):
        parser.error('Choose a single diagnostic mode')
    if args.rejected_only and (args.probe or not args.match):
        parser.error('Use --rejected-only with --match and without --probe')
    raise SystemExit(launch(args.run.resolve(),args.match.resolve() if args.match else None,
                            args.limit,args.probe,args.rejected_only,args.argument_only,args.anchor_only))
