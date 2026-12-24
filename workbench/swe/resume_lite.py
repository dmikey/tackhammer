"""Run a frozen Lite cohort in bounded processes, retaining every signed prediction."""
import fcntl
import json
import os
from pathlib import Path
import subprocess
import sys
import time
from contextlib import contextmanager


@contextmanager
def admission(stage):
    """Give legacy workers a turn in the same queue without editing frozen code."""
    if stage != 'predict':
        yield
        return
    from model_slot import ModelSlot
    gate = ModelSlot()
    with gate._open('batch') as ticket, gate._open('waiting') as waiting:
        fcntl.flock(waiting, fcntl.LOCK_SH)
        fcntl.flock(ticket, fcntl.LOCK_EX)
        while gate.foreground_waiting() or gate.occupied():
            time.sleep(.04)
        fcntl.flock(waiting, fcntl.LOCK_UN)
    # A current child takes this same batch ticket during ModelSlot.acquire.
    # Release the parent's reservation before waiting on the child.
    yield


def resume(folder):
    out = Path(folder).resolve()
    with (out/'resume.lock').open('a') as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        _run(out)


def verifier_environment(out, work):
    env = dict(os.environ, PYTHONPATH='..:../..:../../inference:.', HF_HUB_OFFLINE='1')
    cache = out/'vmcache'
    cache.mkdir(mode=0o700, exist_ok=True)
    info = cache.stat()
    if cache.is_symlink() or info.st_uid != os.getuid() or info.st_mode & 0o077:
        # The verifier creates a private process-local layer when unset.
        env.pop('TACKHAMMER_VM_CACHE', None)
    else:
        env['TACKHAMMER_VM_CACHE'] = str(cache)
    for root in (work, out, Path(__file__).resolve().parent):
        packages = root/'data'/'wheels'
        if packages.is_dir():
            env.setdefault('TACKHAMMER_WHEEL_CACHE', str(packages))
            break
    return env


def _run(out):
    runtime = out / 'frozen/runtime'
    work = runtime / 'workbench/swe'
    env = verifier_environment(out, work)
    command = [str(runtime/'.venv/bin/python'), '-Bu', 'lite300.py']
    # Only start a worker included in this snapshot. Older runs retain their
    # original checker and seal protocol.
    worker = None
    for stage, key in [('predict','predicted'), ('check','graded')]:
        failures = 0
        previous = -1
        while True:
            report = subprocess.check_output(command+['report',str(out)], env=env,cwd=work)
            counts = json.loads(report)['progress']
            print(time.ctime(), counts, flush=True)
            done = counts.get(key, 0)
            if done == counts['total']:
                break
            if done <= previous:
                failures += 1
                if failures >= 3:
                    raise RuntimeError(f'{stage} failed to advance after three attempts')
                time.sleep(15)
            else:
                failures = 0
            previous = done
            if (out/'pause').exists():
                return
            if (stage == 'predict' and worker is None and (work/'rolling_grades.py').is_file()
                    and (out/'manifest.json').is_file()):
                live = out/'live'
                live.mkdir(exist_ok=True)
                grade_env = verifier_environment(live,work)
                if 'TACKHAMMER_WHEEL_CACHE' in env:
                    grade_env['TACKHAMMER_WHEEL_CACHE'] = env['TACKHAMMER_WHEEL_CACHE']
                with (live/'rolling.log').open('ab') as log:
                    worker = subprocess.Popen([command[0], '-Bu', 'rolling_grades.py',
                        str(out), '--watch', '--parent', str(os.getpid())], cwd=work,
                        env=grade_env, stdout=log, stderr=subprocess.STDOUT)
            if worker and worker.poll() is not None:
                if worker.returncode:
                    print('Rolling grader stopped; see live/rolling.log. Final checks will cover gaps.',flush=True)
                worker = False
            args = ['--limit','1'] if stage == 'predict' else []
            with admission(stage):
                if (out/'pause').exists():
                    return
                ret = subprocess.run(command+[stage,str(out),'--medium']+args, env=env,cwd=work)
            print(stage, 'exit', ret.returncode, flush=True)


if __name__ == '__main__':
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
    resume(sys.argv[1])
