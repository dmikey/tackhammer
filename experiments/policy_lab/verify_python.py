"""Exercise saved candidate statements in a networkless guest. No host execution."""
import json
import sys
from pathlib import Path
from project_agent import snapshot
import tool_guest
from evaluate_blends import exercise

CHECKS=[
('Remove duplicates','assert f([3,1,3,4,1])==[3,1,4] and f([])==[]'),
('Normalize case','assert f("Straße")=="strasse" and f("")==""'),
('Return a new sorted','x=[2,1,2]; assert f(x)==[1,2,2] and x==[2,1,2]'),
('Prevent later','x=[[]]; y=f(x); x.append(0); assert y==[[]] and x[0] is y[0]'),
('Make the upper','assert list(f(2))==[0,1,2] and list(f(0))==[0]'),
('Narrow the handler','assert f(ValueError)==1\ntry: f(TypeError)\nexcept TypeError: pass\nelse: raise AssertionError'),
('Return an immutable','assert f([4,2,4])==(4,2,4) and f([])==()'),
('Keep the result','assert f(-1)==-1 and type(f(0)) is int'),
('Return the first','assert f([4,8,1])==4'),
('Use UTF-8','assert f("ñ".encode())=="ñ"'),
]


def fixture(q,answer):
    goal=q.split('Task: ')[1].splitlines()[0]
    check=next(c for t,c in CHECKS if goal.startswith(t))
    old=q.split('Source: ')[1]
    name=next(n for n in ('harbor','lantern','orchard','quartz','records','raw') if n in old)
    if old.startswith('except'):
        body='def f(error):\n    try:\n        raise error\n    '+answer+'\n        return 1'
    else:
        body='def f('+name+'):\n    '+answer
        if old.startswith('snapshot'):
            body+='\n    return snapshot'
    return body+'\n'+check


def run(folder, arms=('base','single','pair','triple')):
    generated=[r for r in map(json.loads,(folder/'proposals.jsonl').read_text().splitlines()) if r['domain']=='coding' and r['split'] in ('variants','novel')]
    questions=list(exercise('coding'))
    baseline=[dict(index=i,arm=arm,answer=(expected if arm=='reference' else q.split('Source: ')[1]))
              for i,(split,q,expected) in enumerate(questions) for arm in ('broken','reference')]
    jobs=baseline+generated
    expected={(i,a) for i in range(len(questions)) for a in (*arms,'broken','reference')}
    if len(jobs)!=len(expected) or {(r['index'],r['arm']) for r in jobs}!=expected:
        raise ValueError('Incomplete evaluation')
    candidates=[fixture(questions[r['index']][1],r['answer']) for r in jobs]
    script="""import json
results=[]
for source in json.load(open('examples.json')):
    try:
        exec(source,{})
    except BaseException:
        results.append(False)
    else:
        results.append(True)
print('RESULT',json.dumps([int(x) for x in results]))
"""
    code,log=tool_guest.run('python','run',snapshot({'main.py':script.encode(),
                            'examples.json':json.dumps(candidates).encode()}),lambda _:None,network=False)
    if code or 'RESULT ' not in log:
        raise RuntimeError(log[-240:])
    results=json.loads(log.split('RESULT ')[-1].splitlines()[0])
    if len(results)!=len(jobs) or results[:len(baseline)]!=[0,1]*len(questions):
        raise ValueError('Invalid control outcomes')
    report={}
    for job,result in zip(jobs,results):
        arm=report.setdefault(job['arm'],dict(variants=0,novel=0))
        arm[questions[job['index']][0]]+=result
    return report


if __name__=='__main__':
    print(json.dumps(run(Path(sys.argv[1])),indent=2))
