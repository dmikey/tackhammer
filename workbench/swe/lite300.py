"""Resumable local Lite experiment. Run from swe with the packaged Python."""
import argparse
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor
import hashlib
import json
from pathlib import Path
import re
import tempfile
import time

import cohort
import harness
import unseen
from next_suite import tasks
from regrade import check


def yield_for_chat(slot, unload):
    """Yield between complete repair phases, never midway through a decode."""
    if slot.foreground_waiting():
        unload()
        slot.release()
        slot.acquire()


class CooperativeTurn:
    """Measure every acquisition, including reacquisition after VM checks."""
    def __init__(self, slot, unload, quantum=12, clock=time.monotonic):
        self.slot, self.unload, self.quantum, self.clock = slot, unload, quantum, clock
        self.vm_seconds = 0.
        self.wait_seconds = 0.
        self.started = None
        self.handoffs = 0

    @property
    def active(self):
        return self.slot.active

    def acquire(self, **kwargs):
        if self.active is not None:
            return
        start = self.clock()
        self.slot.acquire(**kwargs)
        self.started = self.clock()
        self.wait_seconds += self.started-start

    def release(self):
        self.slot.release()

    def pending(self):
        return (self.slot.foreground_waiting() or
                (self.started is not None and self.clock()-self.started >= self.quantum
                 and self.slot.waiting()))

    def __call__(self):
        if self.pending():
            self.unload()
            self.release()
            self.handoffs += 1
            self.acquire()

    def active_time(self):
        return self.clock()-self.wait_seconds

    def metrics(self):
        return dict(queue_seconds=round(self.wait_seconds,3),vm_seconds=round(self.vm_seconds,3),handoffs=self.handoffs)


def sha(path):
    with path.open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def encode(value):
    return json.dumps(value, sort_keys=True, allow_nan=False).encode()


def freeze(path, value):
    payload = encode(value)
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as f:
        f.write(payload)
    tmp = Path(f.name)
    try:
        path.hardlink_to(tmp)
    except FileExistsError:
        if path.read_bytes() != payload:
            raise ValueError(f'Frozen evidence changed: {path}')
    finally:
        tmp.unlink()


def read(path):
    return json.loads(path.read_bytes())


def ordered(db):
    groups = defaultdict(list)
    for key, row in sorted(db.items()):
        if (not re.fullmatch(r'[\w.-]+__[\w.-]+-\d+', key)
                or not re.fullmatch(r'[\w.-]+/[\w.-]+', row['repo'])
                or not re.fullmatch('[a-f0-9]{40}', row['base_commit'])):
            raise ValueError(key)
        groups[row['repo']].append(key)
    if len(db) != 300 or len(groups) != 12:
        raise ValueError('Expected all 300 Lite cases from 12 repositories')
    return [keys[i] for i in range(max(map(len, groups.values())))
            for keys in groups.values() if i < len(keys)]


def outcome(base, pred, receipt):
    if not base.get('baseline'):
        return 'blocked'
    if 'error' in pred:
        return 'prediction_error'
    if not pred['patch']:
        return 'no_patch'
    if receipt.get('resolved') and receipt.get('status') == 0:
        return 'verified'
    return 'check_error' if 'error' in receipt else 'failed'


def load_prediction(path, key, run):
    record = read(path)
    value = record["value"]
    if value['id'] != key or value['run'] != run or hashlib.sha256(encode(value)).hexdigest() != record['digest']:
        raise ValueError(f'Invalid prediction: {key}')
    return value


def recheck_directory(out, digest):
    if not re.fullmatch('[0-9a-f]{64}', digest):
        raise ValueError('Supply the full SHA-256 verifier digest')
    directory = out/'rechecks'/digest
    if sha(directory/'verifier.json') != digest:
        raise ValueError('Recheck verifier manifest changed')
    return directory


def run_suite(args):
    medium = getattr(args, 'medium', False)
    out = args.folder.resolve()
    harness.DATA = unseen.DATA = cohort.DATA = out/'data'
    db = unseen.rows()
    ids = ordered(db)
    if args.additional:
        known = set(harness.TEST) | set(cohort.cohort()) | set(tasks(harness.DATA))
        for name in ('unseen-12', 'replication-12'):
            known.update(read(Path('evidence')/(name+'.json')))
        ids = [key for key in ids if key not in known]
        if len(ids)!=249:
            raise ValueError('Additional cohort changed')
    if args.stage == 'fetch':
        with ThreadPoolExecutor(3) as pool:
            for key in pool.map(cohort.download, ((k, db[k]) for k in ids)):
                print(key, flush=True)
        return
    lock = out/'manifest.json'
    if args.stage in ('predict', 'check'):
        known = set(harness.TEST) | set(cohort.cohort()) | set(tasks(harness.DATA))
        for name in ('unseen-12', 'replication-12'):
            known.update(read(Path('evidence')/(name+'.json')))
        model = Path('../../model-fast' if args.small or medium else '../../model')
        code = [p for root in (Path('.'), Path('..')) for p in root.glob('*.py') if not p.name.startswith('test')]
        code += [p for p in Path('../../inference').glob('*.py') if not p.name.startswith('baseline')] + [Path('../../run.py'), Path('router.json'),
                Path('linux-packages.json'), harness.DATA/'runtime2.tar']
        code += list(model.glob('*.safetensors')) + list(model.glob('*.json'))
        if medium:
            import engine
            from hybrid_specialists import DOMAINS, adapter_path
            for name in DOMAINS:
                if (Path('..')/('lora-q35-'+name)).exists():
                    adapter, _ = adapter_path(Path('../..'), name)
                    code.extend(adapter/f for f in ('adapter_config.json','adapters.safetensors'))
            config = Path('../../coding-model.json')
            code.append(config)
            for small in (True, False):
                directory = engine.coding_path(small)
                if not directory:
                    raise ValueError('Medium requires both verified Qwen3.5 checkpoints')
                code.extend(directory.iterdir())
        if args.small or medium:
            adapters = ['intent','line','repair'] if medium else ['intent','line']
            if medium:
                adapters.extend(('role-implementation','repair-focus','repair-strategy'))
            if Path('../lora-sequence/adapter/adapters.safetensors').is_file():
                adapters.append('sequence')
            for name in adapters:
                adapter = Path('..')/('lora-'+name)/'adapter'
                code.extend(adapter/f for f in ('adapter_config.json','adapters.safetensors'))
        code.extend(Path('../../inference')/f for f in ('length-schema.json','model-fast-cost.jsonl','model-cost.jsonl'))
        freeze(lock, dict(ids=ids, known=sorted(known.intersection(ids)), small=args.small,
               dataset=hashlib.sha256(encode(db)).hexdigest(),
               files={str(p):sha(p) for p in code},
               archives={k:sha(harness.DATA/(k+'.tgz')) for k in ids}))
    manifest = read(lock)
    if manifest['ids'] != ids:
        raise ValueError('Changed membership')
    run = sha(lock)
    predictions = out/'predictions'
    grades = out/'grades'
    previous = out/'grades'
    if args.remaining_from:
        if args.stage!='recheck' or not args.blocked_only:
            raise ValueError('Use --remaining-from with recheck --blocked-only')
        previous = recheck_directory(out,args.remaining_from)
    if (args.blocked_only or args.patches_only) and args.stage!='recheck':
        raise ValueError('Selection requires recheck')
    if args.verifier:
        if args.stage != 'report':
            raise ValueError('--verifier is for reporting a separate recheck')
        grades = recheck_directory(out, args.verifier)
    if args.stage == 'predict':
        # A verifier snapshot may also contain an older run.py.
        import sys
        sys.path.insert(0, str(Path('../..').resolve()))
        import agent_replay, engine, run as decoder
        if Path(decoder.__file__).resolve() != Path('../../run.py').resolve():
            raise RuntimeError('Prediction requires the frozen runtime decoder')
        from run import mx
        from model_slot import ModelSlot
        slot = ModelSlot()
    if args.stage in ('check','recheck'):
        if args.stage == 'recheck':
            if (not (out/'sealed.json').exists() or manifest['dataset'] != hashlib.sha256(encode(db)).hexdigest()
                    or any(sha(harness.DATA/(k+'.tgz')) != manifest['archives'][k] for k in ids)):
                raise ValueError('Recheck requires original sealed predictions and unchanged data')
            if args.repo and args.repo not in {r['repo'] for r in db.values()}:
                raise ValueError('Unknown repository')
            files = ['harness.py','guest_profiles.py','linux-packages.json','lite300.py',
                     '../guest_check.py','regrade.py']
            verifier = {p:sha(Path(p)) for p in files}
            verifier['runtime'] = sha(harness.DATA/'runtime2.tar')
            grades = out/'rechecks'/hashlib.sha256(encode(verifier)).hexdigest()
            freeze(grades/'verifier.json', verifier)
            print(grades, flush=True)
        sealed = {}
        for key in ids:
            path = predictions/(key+'.json')
            load_prediction(path, key, run)
            sealed[key] = sha(path)
        freeze(out/'sealed.json', sealed)
    counts = defaultdict(Counter)
    repos = defaultdict(Counter)
    progress = Counter(total=len(ids))
    peak = 0
    elapsed = dict(prediction_case_s=0., verification_case_s=0.)
    if getattr(args,'timeouts_only',False) and args.stage!='recheck':
        raise ValueError('Timeout selection requires recheck')
    if args.stage == 'report':
        if manifest['dataset'] != hashlib.sha256(encode(db)).hexdigest():
            raise ValueError('Dataset changed')
        sealed = read(out/'sealed.json') if (out/'sealed.json').exists() else None
        if sealed is not None and set(sealed) != set(ids):
            raise ValueError('Incomplete seal')
    done = 0
    for key in ids:
        if args.stage == 'recheck' and args.repo and db[key]['repo'] != args.repo:
            continue
        if args.stage=='recheck' and getattr(args,'timeouts_only',False):
            prior=read(previous/(key+'.json'))
            if prior['id']!=key or prior['prediction']!=sealed[key]:
                raise ValueError('Timeout receipt mismatch')
            if not any(re.search(r'Terminated|timed out',prior[k].get('error',''),re.I)
                       for k in ('base','receipt')):
                continue
        if args.stage=='recheck' and args.blocked_only:
            if args.remaining_from and not (previous/(key+'.json')).exists():
                continue
            original = read(previous/(key+'.json'))
            if original['id'] != key or original['prediction'] != sealed[key]:
                raise ValueError('Baseline receipt mismatch')
            if original['base'].get('baseline'):
                continue
        path = predictions/(key+'.json')
        grade = grades/path.name
        row = db[key]
        group = 'previous' if key in manifest['known'] else 'additional'
        start = time.monotonic()
        if args.stage == 'predict' and not path.exists():
            checkpoint=CooperativeTurn(slot,engine.release_model)
            checkpoint.acquire()
            clean = {k:row[k] for k in ('instance_id','base_commit','repo','problem_statement')}
            result = dict(id=key, run=run, patch='')
            try:
                with tempfile.TemporaryDirectory() as tmp, harness.prediction_owner(checkpoint,engine.release_model):
                    harness.extract(clean, Path(tmp))
                    result['patch'], result['trace'] = agent_replay.propose(
                        Path(tmp), clean['problem_statement'], 'mini-SWE-agent', None, small=args.small, medium=medium,
                        checkpoint=checkpoint)
            except Exception as exc:
                result['error'] = repr(exc)[:300]
            finally:
                if slot.waiting():
                    engine.release_model()
                    slot.release()
            result.update(seconds=time.monotonic()-start, mlx_peak_bytes=mx.get_peak_memory(), **checkpoint.metrics())
            freeze(path, dict(value=result, digest=hashlib.sha256(encode(result)).hexdigest()))
            print(key, result.get('error') or result.get('trace', {}).get('status'), flush=True)
            done += 1
        if not path.exists():
            if grade.exists() or (args.stage == 'report' and sealed is not None):
                raise ValueError(f'Missing prediction: {key}')
            counts[group]['pending'] += 1
            repos[row['repo']]['pending'] += 1
            continue
        pred = load_prediction(path, key, run)
        if args.stage=='recheck' and args.patches_only and not pred['patch']:
            continue
        if args.stage == 'report' and sealed is not None and sha(path) != sealed[key]:
            raise ValueError(f'Changed prediction: {key}')
        elapsed['prediction_case_s'] += pred['seconds']
        progress['predicted'] += 1
        progress['patches'] += int(bool(pred['patch']))
        progress['multi_file_attempts'] += int(bool(pred.get('trace', {}).get('files')))
        peak = max(peak, pred['mlx_peak_bytes'])
        if args.stage in ('check','recheck') and not grade.exists():
            record = None
            if args.stage == 'check':
                from rolling_grades import staged
                record = staged(out/'live', key, run, sealed[key])
            if record is None:
                base = check(row, '')
                receipt = check(row, pred['patch']) if (base.get('baseline') or base.get('supplemental')) and pred['patch'] else {}
                record = dict(id=key, prediction=sealed[key], base=base, receipt=receipt,
                              seconds=time.monotonic()-start)
            status = outcome(record['base'], pred, record['receipt'])
            freeze(grade, record)
            print(key, status, flush=True)
            done += 1
        status = 'ungraded'
        if grade.exists():
            if args.stage == 'report' and sealed is None:
                raise ValueError('Grades without prediction seal')
            progress['graded'] += 1
            record = read(grade)
            if record['prediction'] != sha(path) or record['id'] != key:
                raise ValueError(key)
            elapsed['verification_case_s'] += record['seconds']
            status = outcome(record['base'], pred, record['receipt'])
        counts[group][status] += 1
        repos[row['repo']][status] += 1
        if args.limit and done >= args.limit:
            if args.stage=='predict':
                engine.release_model()
                slot.release()
            return
    if args.stage=='predict':
        engine.release_model()
        slot.release()
    print(json.dumps(dict(progress=progress, peak_mlx_bytes=peak, elapsed=elapsed,
                          run=run, verifier=grades.name if grades.parent.name=='rechecks' else 'original',
                          groups=counts, repositories=repos), indent=2))


if __name__ == '__main__':
    cli = argparse.ArgumentParser()
    cli.add_argument('stage', choices=('fetch','predict','check','recheck','report'))
    cli.add_argument('folder', type=Path)
    cli.add_argument('--remaining-from', help='Restrict blocked selection to a previous recheck digest')
    cli.add_argument('--timeouts-only',action='store_true')
    cli.add_argument('--blocked-only',action='store_true')
    cli.add_argument('--patches-only',action='store_true')
    cli.add_argument('--additional', action='store_true')
    modes = cli.add_mutually_exclusive_group()
    modes.add_argument('--small', action='store_true')
    modes.add_argument('--medium', action='store_true', help='Studio 0.8B/4B policy with Qwen3 specialists')
    cli.add_argument('--verifier', help='Report only this recheck digest, with other cases ungraded')
    cli.add_argument('--repo', help='Restrict recheck to one repository')
    cli.add_argument('--limit', type=int)
    run_suite(cli.parse_args())
