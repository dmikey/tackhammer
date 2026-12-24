"""Build feedback-conditioned repair examples from closed, executable fixtures only."""
import json, random, sys, yaml
from pathlib import Path
from train_dependency_retry import build

# Only these local constants are evaluated. Neither model output nor repository data runs.
cases = [
 ('largest value','max(X)','min(X)','len(X)', [([4,9,1],9),([-4,-2],-2)]),
 ('lowest value','min(X)','max(X)','sum(X)', [([4,9,1],1),([-4,-2],-4)]),
 ('sum','sum(X)','len(X)','min(X)', [([4,9,1],14),([],0)]),
 ('item count','len(X)','sum(X)','max(X)', [([4,9,1],3),([],0)]),
 ('last element','X[-1]','X[0]','X[1]', [([4,9,1],1),([8],8)]),
 ('first element','X[0]','X[-1]','X[1]', [([4,9,1],4),([8],8)]),
 ('ascending values','sorted(X)','list(X)','X[::-1]', [([4,9,1],[1,4,9]),([],[])]),
 ('original order as list','list(X)','sorted(X)','X[::-1]', [((4,9,1),[4,9,1]),((),[])]),
 ('remove trailing whitespace only','X.rstrip()','X.strip()','X.lstrip()', [(' ab ',' ab'),('ab\n','ab')]),
 ('split at line boundaries','X.splitlines()','X.split()','X.split(" ")',[('a b\nc',['a b','c']),('',[])]),
 ('case insensitive key','X.casefold()','X.lower()','X.upper()', [('Straße','strasse'),('ABC','abc')]),
 ('drop first element','X[1:]','X[:-1]','X[2:]', [([7,6,3],[6,3]),([],[])]),
 ('drop last element','X[:-1]','X[1:]','X[:-2]', [([7,6,3],[7,6]),([],[])]),
 ('reverse order','X[::-1]','sorted(X)','list(X)', [([4,9,1],[1,9,4]),([],[])]),
 ('all truthy','all(X)','any(X)','bool(X)', [([True,False],False),([],True)]),
 ('any truthy','any(X)','all(X)','not X', [([True,False],True),([],False)]),
]
def evaluate(expr,x):
    try: return eval(expr,{'X':x})
    except (IndexError,ValueError) as e: return type(e).__name__
def generate(split):
    args={'train':'values data records inputs samples payload parts numbers seq items labels collection'.split(),
          'valid':['entries','points'],'test':['readings','series','batch']}[split]
    for arg in args:
        for goal,good,bad,failed,tests in cases:
            expected=[v for _,v in tests]
            assert [evaluate(good,x) for x,_ in tests]==expected
            for old,rejected in [(bad,failed),(failed,bad)]:
                failures=[]
                for op in (old,rejected):
                    miss=next((f'{x!r} expected {y!r}, got {evaluate(op,x)!r}' for x,y in tests if evaluate(op,x)!=y),None)
                    assert miss, (op,goal)
                    failures.append(miss)
                q=(f'Repair the expression only. Use SKIP if correct. Goal: {goal}.\n'
                   f'Original: {old}\nFailure: {failures[0]}\nRejected: {rejected}\nFailure: {failures[1]}').replace('X',arg)
                yield q,good.replace('X',arg)
            yield f'Repair the expression only. Use SKIP if correct. Goal: {goal}.\nOriginal: {good.replace("X",arg)}\nChecks passed.', 'SKIP'
if __name__=='__main__':
    root=Path(sys.argv[2])
    build(Path(sys.argv[1]),root,96)
    for split in ['train','valid','test']:
        rows=list(generate(split))
        random.Random(45).shuffle(rows)
        with (root/(split+'.jsonl')).open('w') as f:
            for q,a in rows:
                print(json.dumps(dict(messages=[dict(role='user',content=q),dict(role='assistant',content=a)])),file=f)
        print('verified',split,len(rows))
