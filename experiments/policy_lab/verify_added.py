"""Behavioral transfer on new families with different identifiers and phrasing."""
import json
from pathlib import Path
import sys
import tool_guest
from project_agent import snapshot
from compare_edits import questions

CHECKS = [
    'assert f([0,False,None,"",3]) == [0,False,"",3]',
    'assert parse() is None and parse(3)==3',
    'assert f("a=b=c")==["a","b=c"]',
    'assert f({})==0 and f({"count":4})==4',
    'assert f([]) is None and f([-3])==-3',
    'assert f("ab") is None and f("a")',
    'try: list(f([0]))\nexcept ValueError: pass\nelse: raise AssertionError',
    'assert f("api/api/foo")=="api/foo" and f("apple")=="apple"',
    'v=[[1]]; y=f(v); y[0].append(0); assert v==[[1]] and y==[[1,0]]',
    'assert f(["b","b","a"])==["b","a"]',
    'v=[1,3,2]; assert f(v)==[3,2,1] and v==[1,3,2]',
    'async def g(): return 4\nassert asyncio.run(f(g))==4',
]


def source(j,answer):
    name=('sparrow','blue_river')[j%2]
    head='import asyncio,copy,re\npattern="a"\nother=[1,2]\n'
    body=answer+'\n    return '+name if j//2==1 else ('async ' if j//2==11 else '')+'def f('+name+'):\n    '+answer
    return head+body+'\n'+CHECKS[j//2]


def verify(root):
    rows=[r for r in map(json.loads,(root/'proposals.jsonl').read_text().splitlines())
          if r['domain']=='coding' and r['split']=='added']
    arms=['broken','reference','prior','expanded']
    programs=[]
    for j,(_,q,a) in enumerate(list(questions('coding'))[34:]):
        pair={r['arm']:r['answer'] for r in rows if r['index']==34+j}
        programs.extend(source(j,s) for s in [q.split('Source: ')[1],a,pair['prior'],pair['expanded']])
    script="""import json,warnings
warnings.filterwarnings('ignore')
out=[]
for text in json.load(open('checks.json')):
    try: exec(text,{})
    except BaseException: out.append(0)
    else: out.append(1)
print('RESULT',json.dumps(out))
"""
    code,log=tool_guest.run('python','run',snapshot({'main.py':script.encode(),
                       'checks.json':json.dumps(programs).encode()}),lambda _:None,network=False)
    if code or 'RESULT ' not in log:
        raise RuntimeError(log[-300:])
    out=json.loads(log.split('RESULT ')[-1].splitlines()[0])
    assert len(out)==96 and out[::4]==[0]*24 and out[1::4]==[1]*24,out
    return {a:sum(out[i::4]) for i,a in enumerate(arms)}


if __name__=='__main__':
    print(json.dumps(verify(Path(sys.argv[1]))))
