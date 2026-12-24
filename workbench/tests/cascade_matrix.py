"""Offline deterministic stress tests. Does not score model quality or send requests."""
import collections,itertools,json,random
from draft_contract import reconstruct
from compare_sources import public_question,matches_subject
from reference_context import frame,calculation
from inference.metal_next_prefix import reuse_boundary
from experiments.policy_lab.policies import plan,MIB

def run():
    rng=random.Random(8937)
    counts=collections.Counter()
    failed=collections.Counter()
    def check(family,ok,*args):
        counts[family]+=1
        if not ok:
            failed[family]+=1
            if failed[family]<=2:print(family,*args)
    days='Monday Tuesday Wednesday Thursday Friday Saturday Sunday'.split()
    for old,new in itertools.permutations(days,2):
        for time,topic in itertools.product(('1 PM','9 AM','7:30 PM'),('poetry reading','garden tour','drum lesson')):
            draft=f'Join us for a {topic} on {old} at {time} in Harbor Hall.'
            h=[dict(user=f'Write an invitation for a {topic} on {old} at {time} in Harbor Hall.',assistant=draft)]
            edit=rng.choice(['Actually, {}.', 'Move it to {}.', 'Change the day to {}.']).format(new)
            c=reconstruct(edit,h)
            got=c.generate(lambda *a:'',lambda _:None) if c else None
            check('replace day',got==draft.replace(old,new),edit,got)
            check('reject stale day',c and c.issue(draft),edit)
            check('reject lost time',c and c.issue(draft.replace(old,new).replace(time,'')),edit)
            check('release topic',reconstruct(edit,h+[dict(user='Explain tides.',assistant='Gravity.')]) is None,edit)
    for i in range(120):
        year=1980+i%45
        subject=f'the {year} {rng.choice(["Silver","Northern","Harbor","Island"])} {rng.choice(["Cup","Championship","Race"])}'
        q=rng.choice(['Who','Which country','What team'])+' won '+subject+'?'
        row=dict(user=q,observation='BROWSER',assistant='Use unrelated page text instead.')
        request=dict(operation='chat',permissions='Auto',browser_page=True,network_allowed=True,
                     instruction=rng.choice(['Where was that competition hosted?', 'Where was it held?', 'When was the event played?']),history=[row])
        result=public_question(request)
        check('recover subject',result and subject in result and 'unrelated' not in result,q,result)
        for field,value in [('network_allowed',False),('attachments',['secret']),('permissions','Preview only'),('bot_run_id','private'),('relative','memo.txt')]:
            check('privacy boundary',not public_question(dict(request,**{field:value})),field)
        for pivot in [dict(row,origin_chat='foreign'),dict(row,observation='FILE'),dict(row,user='Write a message'),dict(row,response_state='blocked')]:
            check('reject invalid source',not public_question(dict(request,history=[row,pivot])),pivot)
        check('wrong edition',not matches_subject('Who won '+subject,f'An entry from {year+1}.'),subject)
    for n in rng.sample(range(2,9900),300):
        check('fresh arithmetic',calculation(f'And {n*n}?',[dict(user='What is the square root of 25?')])==str(n),n)
        prefix=list(range(n%1000))
        check('cache prefix',reuse_boundary(prefix+[n],prefix+[-1])==len(prefix)//128*128,n)
    for pressure,available in itertools.product([1,2,4],range(500,8500,25)):
        result=plan(True,available*MIB,pressure,True)
        check('memory guard',result.model!='4B' or (pressure==1 and available>=3584),pressure,available)
    print(json.dumps(dict(checks=counts,total=sum(counts.values()),failed=failed),indent=2))
    return int(bool(failed))
if __name__=='__main__':raise SystemExit(run())
