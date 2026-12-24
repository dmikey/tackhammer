"""Release-host evaluation. Data files contain checks, never executable code."""
from pathlib import Path
import hashlib,json,re

TOOLS={'tools','tools-v2','4b-tools'}
SMALL="""edit chat code-v2 intent line repair tools tools-v2 web diagnose repair10 mail
web-form roles role-implementation role-tests role-review server-ops bot-route sequence
repair-focus repair-strategy plan-critic developer response polyglot code creative-v1/lite""".split()
PROFILES={k:('model-fast',((k,1.),)) for k in SMALL}
for k in ('4b-web','4b-tools'):PROFILES[k]=('model',((k,1.),))
for k in ('q35-collections','q35-bounds','creative-v1/conversation','creative-v1/medium','creative-v1/palette'):
    PROFILES[k]=('model-q35/0.8B',((k,1.),))
PROFILES['creative-v1/heavy']=('model-q35/4B',(('creative-v1/heavy',1.),))
for mix in [(('tools-v2',.75),('tools',.25)),(('creative-v1/palette',.75),('creative-v1/medium',.25)),
            (('creative-v1/lite',.55),),(('creative-v1/conversation',.65),)]:
    for k,_ in mix:PROFILES[k]=(PROFILES[k][0],mix)


def update_pack(sr,root,key,candidate):
    dest=sr.folder(root,key)
    config=json.loads((dest/sr.FILES[0]).read_bytes())
    incoming=json.loads((candidate/sr.FILES[0]).read_bytes())
    if any(incoming.get(k)!=v for k,v in config.items() if k!='weights_sha256'):
        raise ValueError('Candidate settings differ from production')
    source=candidate/sr.FILES[1]
    if source.is_symlink() or source.stat().st_size>256*1024**2:
        raise ValueError('Invalid weights')
    data=source.read_bytes()
    size=int.from_bytes(data[:8],'little')
    if not 0<size<4194304 or json.loads(data[8:8+size]).get('__metadata__') not in (None,{}, {'format':'mlx'}, {'format':'pt'}):
        raise ValueError('Unexpected tensor metadata')
    sha=hashlib.sha256(data).hexdigest()
    if incoming.get('weights_sha256',sha)!=sha:raise ValueError('Candidate digest mismatch')
    (dest/sr.FILES[1]).write_bytes(data)
    if 'weights_sha256' in config:
        config['weights_sha256']=sha
        (dest/sr.FILES[0]).write_text(json.dumps(config,sort_keys=True,indent=2))
    if key.startswith('creative-v1/'):
        path=root/'workbench/creative-v1.json'
        proofs=json.loads(path.read_bytes())
        proofs[key.split('/')[1]][sr.FILES[1]]=sha
        path.write_text(json.dumps(proofs,sort_keys=True))
    sr.seal(root)


def score(text,checks):
    if not text.strip():return False
    if 'exact' in checks:return text.strip()==checks['exact'].strip()
    if 'json' in checks:
        try:return json.dumps(json.loads(text),sort_keys=True)==json.dumps(checks['json'],sort_keys=True)
        except ValueError:return False
    low=text.casefold()
    return (checks.get('min_words',1)<=len(text.split())<=checks.get('max_words',10**6)
            and all(x.casefold() in low for x in checks['include'])
            and not any(x.casefold() in low for x in checks.get('exclude',[]))
            and (not checks.get('ending') or low.endswith(checks['ending'].casefold())))


def validate(checks):
    if not isinstance(checks,dict):raise ValueError('Missing checks')
    if set(checks)=={'json'}:return
    if set(checks)=={'exact'} and isinstance(checks['exact'],str) and checks['exact'].strip():return
    if (set(checks)-{'include','exclude','ending','min_words','max_words'}
        or not isinstance(checks.get('include'),list) or not isinstance(checks.get('exclude',[]),list)
        or len(set(checks['include']))<2 or not all(isinstance(x,str) and x.strip()
            for x in checks['include']+checks.get('exclude',[]))):
        raise ValueError('Require exact output, JSON or multiple explicit constraints')


def conversations(path,training,ledger,key,token):
    seen=set()
    for file in training:
        for line in file.read_text().splitlines():
            row=json.loads(line)
            prompts=[m['content'] for m in row.get('messages',[]) if m['role']=='user']
            if not prompts:prompts=[row['prompt']]
            for text in prompts:seen.update([token(text),token(text.splitlines()[-1])])
    if not seen:raise ValueError('Missing training examples')
    tasks=[]
    for line in path.read_text().splitlines():
        item=json.loads(line)
        turns=item['turns']
        if item['specialist']!=key or not 2<=len(turns)<=8:raise ValueError('Wrong scope')
        for turn in turns:
            validate(turn['checks'])
            text=turn['user']
            uid=token(text)
            if not text.strip() or uid in seen or token(text.splitlines()[-1]) in seen:
                raise ValueError('Reused prompt')
            seen.add(uid)
        tasks.append(turns)
    if len(tasks)<12:raise ValueError('Need twelve fresh conversations')
    ledger.mkdir(parents=True,exist_ok=True)
    for turns in tasks:
        for turn in turns:(ledger/token(turn['user'])).touch(exist_ok=False)
    return tasks


def run_trials(runtime,old,new,tasks,key,sr,token):
    from inference.adapter_bank import AdapterBank
    from run import load,generate
    from specialist_output import decoded
    checkpoint,mix=PROFILES[key]
    model,tok=load(str(runtime/checkpoint))
    bank=AdapterBank(model)
    bank.release=None
    results=[dict(id=token(t[0]['user'])) for t in tasks]
    for name,root in [('base',None),('previous',old),('candidate',new)]:
        if root:bank.compose([(sr.folder(root,k),weight) for k,weight in mix])
        for result,turns in zip(results,tasks):
            history=[]
            grades=[]
            for turn in turns:
                history.append(dict(role='user',content=turn['user']))
                raw=generate(model,tok,history,'stream',1024)
                text=decoded(tok.decode(raw['ids'])).strip()
                grades.append(len(raw['ids'])<1024 and score(text,turn['checks']))
                history.append(dict(role='assistant',content=text))
            result[name]=grades
        print(name,sum(all(r[name]) for r in results),len(tasks),flush=True)
    return results


def beats(rows):
    if not rows:return False
    for row in rows:
        if len(row['candidate'])<2 or any(len(row[k])!=len(row['candidate']) for k in ('base','previous')):return False
        if any(p and not c for p,c in zip(row['previous'],row['candidate'])):return False
    count=lambda k:sum(all(r[k]) for r in rows)
    return count('candidate')>max(count('base'),count('previous'))
