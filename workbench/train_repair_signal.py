"""Exercise fixed local mutation templates, then fit a tiny diagnostic classifier."""
from pathlib import Path
from collections import Counter,defaultdict
import subprocess,json,sqlite3,random,math,sys
from repair_signal import GUIDE,tokens,predict

def cases(i,hold):
    key=('record' if hold else ('order','project','account','metric','campaign','ticket','image','buffer','token','tile','widget','state','contact','invoice','event','batch','recording','model','trace')[i%19])+str(i)
    n=2+i%17
    value=i*n
    # All code below is constructed from integer inputs and fixed literals only.
    def pair(label,env,bad,good,expect):
        def run(expr):
            scope={'__builtins__':{},'json':json,'range':range,'list':list,'pow':pow}
            exec(env,scope)
            return eval(expr,scope)
        try:run(bad)
        except (NameError,TypeError,IndexError,KeyError,AttributeError,SyntaxError,ValueError) as ex:
            diagnostic=type(ex).__name__+': '+str(ex)
        else:raise AssertionError(bad)
        assert run(good)==expect
        return label,env,bad,diagnostic,good,expect
    yield pair('binding',f'{key}={value}',f'{key}_old+1' if not hold else f'2+new_{key}',f'{key}+1',value+1)
    yield pair('argument',f'def {key}(x,y):return x+y',f'{key}({value})' if not hold else f'{key}({value},{n},0)',f'{key}({value},{n})',value+n)
    yield pair('shape',f'{key}={{"id":{value}}}',f'{key}.id' if not hold else f'{key}["code"]',f'{key}["id"]',value)
    yield pair('bounds',f'{key}=list(range({i+1}))',f'{key}[{i+1}]' if not hold else f'{key}.pop({i+3})',f'{key}[-1]',i)
    yield pair('syntax','',f'({value}+{i}' if not hold else f'{value}+{i})',f'({value}+{i})',value+i)
    yield pair('encoding','',f"json.loads('[{value},]')" if not hold else f"json.loads('[{value}')",f"json.loads('[{value}]')",[value])
    if not hold:
        yield pair('argument','',f'pow({i})',f'pow({i},2)',i*i)
        yield pair('binding',f'def {key}(x):\n    if x: local=x\n    return local+1',f'{key}(0)',f'{key}({i})',i+1)
        yield pair('argument',f'def {key}():return {i}',f'{key}({i})',f'{key}()',i)
        yield pair('argument',f'def {key}(x):return x',f'{key}(unknown={i})',f'{key}({i})',i)
        yield pair('shape',f'{key}={{"count":{i}}}',f'{key}["missing"]',f'{key}["count"]',i)
        yield pair('shape',f'{key}=None',f'{key}[0]',f'({key} or [{i}])[0]',i)
        yield pair('bounds',f'{key}=({i},)',f'{key}[{n}]',f'{key}[0]',i)
        yield pair('syntax','',f'[{i},,{n}]',f'[{i},{n}]',[i,n])
        yield pair('encoding','',f"json.loads('{i} {n}')",f"json.loads('[{i},{n}]')",[i,n])
    db=sqlite3.connect(':memory:')
    try:
        schema=f'CREATE TABLE {key}(id INTEGER PRIMARY KEY, rank INTEGER NOT NULL); INSERT INTO {key} VALUES({i},{value});'
        db.executescript(schema)
        for label,query,correct,args in [
            ('schema',f'SELECT score FROM {key}' if not hold else f'SELECT rank FROM {key}_old',f'SELECT rank FROM {key}',()),
            ('constraint',f'INSERT INTO {key} VALUES({i},?)' if not hold else f'INSERT INTO {key} VALUES(?,NULL)',f'INSERT INTO {key} VALUES({i+1},?)',(value+1,)),
            ('sqlparams',f'SELECT rank FROM {key} WHERE id=? AND rank=?' if not hold else f'SELECT rank FROM {key} LIMIT 1',f'SELECT rank FROM {key} WHERE id=?',(i,))]:
            try:db.execute(query,args)
            except sqlite3.Error as ex:msg=type(ex).__name__+': '+str(ex)
            else:raise AssertionError(query)
            rows=db.execute(correct,args).fetchall()
            if label=='constraint':
                rows=db.execute(f'SELECT rank FROM {key} ORDER BY id').fetchall()
                assert rows==[(value,),(value+1,)]
            else:assert rows==[(value,)]
            yield label,schema,[query,args],msg,[correct,args],rows
    finally:db.close()

def train(dest):
    dest.mkdir(exist_ok=True,parents=True)
    rng=random.Random(918)
    samples=[]
    for hold in (False,True):
        with (dest/('held.jsonl' if hold else 'train.jsonl')).open('w') as out:
            if not hold:
                folder=Path(__file__).parent/'training/repair-signal'
                for lang,filename in [('ruby','ruby-cases.rb'),('node','js-cases.js')]:
                    script=folder/filename
                    for line in subprocess.check_output([lang,str(script)],text=True).splitlines():
                        obj=json.loads(line)
                        samples.append((False,obj['label'],obj['log']))
                        print(line,file=out)
            for i in (range(701,801) if hold else range(1,601)):
                for label,env,bad,msg,fix,expect in cases(i,hold):
                    log=rng.choice(['at test '+str(i)+'\n','check failed\n','worker stopped\n',''])+msg
                    print(json.dumps(dict(label=label,setup=env,before=bad,log=log,after=fix,expected=expect)),file=out)
                    samples.append((hold,label,log))
    # Negative controls keep ordinary diffs and operational failures out of repair hints.
    for msg in ['expected {} got {}','got {} expected {}','expected {} but received {}',
                'HTTP error {}','check failed exit {}','worker timed out after {} seconds',
                'permission denied for {}','unknown error {}','test {} passed','cannot connect to {}',
                'failed to fetch {}','expected {} instead of {}','error {} on line {}',
                'connection to {} refused','request failed: {}','assertion failed: {} != {}']:
        for v in ['count','12','file','widget','trace','item','name','total']:
            samples.append((False,'',msg.format(v,7)))
    model={k:defaultdict(float) for k in [*GUIDE,'']}
    train=[(y,sorted(tokens(s))) for h,y,s in samples if not h]
    for _ in range(2):
        rng.shuffle(train)
        for y,x in train:
            a={k:sum(row[t] for t in x) for k,row in model.items()}
            prob={k:math.exp(v-max(a.values())) for k,v in a.items()}
            total=sum(prob.values())
            for k,row in model.items():
                for t in x:row[t]+=.06*((y==k)-prob[k]/total)
    model={k:{t:round(w,4) for t,w in row.items() if abs(w)>.04} for k,row in model.items()}
    Path(__file__).with_name('repair-signal.json').write_text(json.dumps(model,sort_keys=True,separators=(',',':'))+'\n')
    print(len(train),'training samples',len(set(tuple(x) for y,x in train)),'distinct feature vectors')
    print(Counter((y,predict(s,model)) for h,y,s in samples if h))
if __name__=='__main__':train(Path(sys.argv[1]))
