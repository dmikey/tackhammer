"""Release host only. Evaluate frozen weights against the signed feed before uploading."""
import argparse, hashlib, json, secrets, shutil, subprocess, sys, tempfile
from pathlib import Path
import publish_specialists as pub
from publish_specialists import sr

ACTIONS='status diff log search read files web bash chat'.split()


from specialist_trials import PROFILES,TOOLS,update_pack,run_trials,conversations,beats


def task_id(text):
    return hashlib.sha256(' '.join(text.casefold().split()).encode()).hexdigest()


def reserve(tasks, training, ledger):
    seen=set()
    for file in training:
        for line in file.read_text().splitlines():
            for turn in json.loads(line)['messages']:
                if turn['role']=='user':
                    seen.add(task_id(turn['content'].split('\n')[-1]))
    if not seen:raise ValueError("Missing training prompts")
    rows=[]
    for line in tasks.read_text().splitlines():
        label,text=line.split('|',1)
        key=task_id(text)
        if key in seen or not text.strip() or label not in ACTIONS:
            raise ValueError('Invalid, duplicate or training task')
        seen.add(key)
        rows.append((key,label,text))
    if min(sum(y==k for _,y,_ in rows) for k in ACTIONS)<6:
        raise ValueError('Need six fresh tasks per action')
    ledger.mkdir(parents=True,exist_ok=True)
    for key,_,_ in rows:
        (ledger/key).touch(exist_ok=False)
    return rows


def wins(rows):
    # Never accept a tie, malformed result, or a new shell/web false positive.
    if not rows or any(not {'id','expected','base','previous','candidate'}<=r.keys() for r in rows):
        return False
    for r in rows:
        if r['candidate'] not in r.get('choices',ACTIONS):return False
        if r['candidate']==r['expected']:continue
        if r['previous']==r['expected']:return False
        if r['candidate'] in ('bash','web') and r['previous']!=r['candidate']:
            return False
    correct=lambda name:sum(r[name]==r['expected'] for r in rows)
    return correct('candidate')>max(correct('base'),correct('previous'))


def evaluate(runtime,old,new,tasks,key):
    checkpoint,mix=PROFILES[key]
    import mlx.core as mx
    from inference.adapter_bank import AdapterBank
    from run import load,generate
    from specialist_output import decoded
    mx.set_cache_limit(128*1024**2)
    model,tok=load(str(runtime/checkpoint))
    bank=AdapterBank(model)
    bank.release=None  # All paths below are explicit frozen snapshots.
    results=[]
    prompts=[]
    rng=secrets.SystemRandom()
    for uid,label,text in tasks:
        choices=rng.sample(ACTIONS[:-1],3)
        if label!='chat' and label not in choices:choices[rng.randrange(3)]=label
        prompts.append('Select one action. Reply with the action name only. Actions: '+', '.join(choices+['chat'])+'.\n'+text)
        results.append(dict(id=uid,expected=label,choices=choices+['chat']))
    for arm,root in [('base',None),('previous',old),('candidate',new)]:
        if root:
            bank.compose([(sr.folder(root,name),scale) for name,scale in mix])
        for result,prompt in zip(results,prompts):
            result[arm]=decoded(tok.decode(generate(model,tok,prompt,'stream',12)['ids'])).strip().lower()
        print(arm,sum(r[arm]==r['expected'] for r in results),len(results),flush=True)
    return results


def main():
    from huggingface_hub import HfApi
    ap=argparse.ArgumentParser()
    for arg in ('runtime','candidate','tasks','report','signer'):
        ap.add_argument('--'+arg,type=Path,required=True)
    ap.add_argument('--training',type=Path,nargs='+',required=True)
    ap.add_argument('--specialist',choices=PROFILES,required=True)
    ap.add_argument('--train-config',type=Path,help='Train before evaluating, from an approved local MLX config')
    ap.add_argument('--evaluate-only',action='store_true')
    ap.add_argument('--workflow-tasks',type=Path,help='Fresh native pairs required before publication')
    a=ap.parse_args()
    runtime=a.runtime.resolve()
    sys.path[:0]=[str(runtime),str(runtime/'workbench')]
    if a.report.exists():raise FileExistsError(a.report)
    if a.train_config:
        import yaml
        cfg=yaml.safe_load(a.train_config.read_text())
        if (not cfg.get('train') or a.candidate.exists()
            or Path(cfg['adapter_path']).resolve()!=a.candidate.resolve()
            or Path(cfg['model']).resolve()!=runtime/PROFILES[a.specialist][0]
            or Path(cfg['data']).resolve()/'train.jsonl' not in {f.resolve() for f in a.training}):
            raise ValueError('Training configuration does not match evaluation inputs')
        subprocess.run([sys.executable,'-B','-m','mlx_lm.lora','--config',str(a.train_config)],check=True)
    info=HfApi().model_info(pub.REPO)
    pointer=sr.STORE/'selection.json'
    meta=json.loads(pointer.read_bytes()) if pointer.exists() else {}
    current=sr.checked(runtime)
    with tempfile.TemporaryDirectory() as tmp:
        root=Path(tmp).resolve()
        # Compare against the public release, even when this Mac is pinned to an older one.
        item,stage=sr.fetch(runtime,sr.STORE,root,current,meta)
        old=stage or sr.STORE/item['version']
        pack=sr.checked(old)
        if pack['version']!=item['version']:
            raise ValueError('Cached release mismatch')
        sr.snapshot(old,root,pack)
        new=root/item['version']
        update_pack(sr,new,a.specialist,a.candidate)
        candidate=sr.checked(new)
        if candidate['compatibility']!=pack['compatibility'] or candidate['version']==pack['version']:
            raise ValueError('Incompatible or identical candidate')
        ledger=sr.STORE/'evaluation-history'
        if set(PROFILES)!=set(pack['versions']):
            raise ValueError('Profile inventory mismatch')
        if a.specialist in TOOLS:
            tasks=reserve(a.tasks,a.training,ledger)
            results=evaluate(runtime,old,new,tasks,a.specialist)
            passed=wins(results)
        else:
            tasks=conversations(a.tasks,a.training,ledger,a.specialist,task_id)
            results=run_trials(runtime,old,new,tasks,a.specialist,sr,task_id)
            passed=beats(results)
        with a.report.open('x') as out:
            json.dump(dict(specialist=a.specialist,head=info.sha,previous=pack['version'],candidate=candidate['version'],passed=passed,rows=results),out,indent=2)
        if not passed:raise SystemExit('Held back by comparison')
        if a.evaluate_only and not a.workflow_tasks:return
        if not a.workflow_tasks:raise SystemExit('Held back: missing native workflow trials')
        from workflow_gate import native_check
        ok,evidence=native_check(a,root,pack['version'],ledger,task_id,sr.folder(new,a.specialist))
        with a.report.with_suffix('.native.json').open('x') as out:
            json.dump(dict(passed=ok,rows=evidence),out,indent=2)
        if not ok:raise SystemExit('Held back by native comparison')
        if a.evaluate_only:return
        if sr.checked(new)!=candidate:raise ValueError('Candidate changed')
        release=root/'release'
        pub.assemble(new,a.signer.resolve(),release,item['serial']+1)
        signed=sr.verify(runtime,(release/'latest.json').read_bytes(),current,meta)
        if signed['version']!=candidate['version']:raise ValueError('Signed pack differs from evaluated pack')
        pub.publish(release,info.sha)


if __name__=='__main__':main()
