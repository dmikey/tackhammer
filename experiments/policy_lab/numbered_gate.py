"""Train a tiny offline edit router. Source structure constrains the available experts."""
import re,os,json,ast,keyword,collections,time
from pathlib import Path
import numpy as np
import vectors

def shape(line):
    # Normalize local variable names without abstracting operators or literals.
    if not re.fullmatch(r'[a-zA-Z0-9_ ."()\[\]<>=,:+-]+',line):return ''
    m=re.search(r'(?:len\(|range\(|list\(|max\(|sorted\(|if not |yield |return |if )(\w+)',line)
    if not m:return ''
    name=m[1]
    if name in {'len','range','list','sorted','max'}:
        m=re.search(r'\((\w+)',line)
        if not m:return ''
        name=m[1]
    return re.sub(r'\b'+re.escape(name)+r'\b','VAR',line)

def extract(q):
    goal,numbered=q.split('\n')[1:3]
    return goal.partition(': ')[2],numbered.partition('|')[2]

def fit(data,model):
    rows=[]
    for raw in data.read_text().splitlines():
        user,answer=json.loads(raw)['messages']
        goal,line=extract(user['content'])
        if answer['content']!='SKIP':rows.append((goal,shape(line)))
        elif goal in {'Write documentation','Explain the logic','Adjust the log message','Fix spelling in the README'}:rows.append((goal,''))
    # Negative directions use the same nouns and variables as positives.
    negatives=[
        'The lower bound must be exclusive','Prevent equality at the minimum',
        'Exclude the maximum','Fail when the value is exactly at the limit',
        'Compare inclusively','Accept the threshold itself','An empty sequence must raise',
        'Stop before the endpoint','Keep duplicates','Retain insertion order',
        'Do not make a copy','Keep object identity','Compute the largest value',
        'Use the minimum','Find the smallest value','Average the values',
        'Reject all false values','Compare by identity','Check object identity',
        'Keep leading whitespace','Trim the right side only','Only strip trailing spaces',
        'Sort in ascending order','Sort from smallest to largest','Place the lowest value first',
        'ASCII only','Decode as Latin-1','Pick the last value','Use the final entry']
    for task in negatives:
        for term in ('',' of the inputs',' for this list',' for values',' for items',' for the results'):
            rows.append((task+term,''))
    rows=list(dict.fromkeys(rows))
    classes=sorted(set(label for _,label in rows))
    x=np.vstack([model.encode([s for s,_ in rows[i:i+64]]) for i in range(0,len(rows),64)])
    y=np.eye(len(classes))[[classes.index(c) for _,c in rows]]
    w=np.linalg.solve(x.T@x+np.eye(x.shape[1])*.7,x.T@y)
    print('classes',len(classes),'examples',len(rows),'bytes',w.size*2)
    return classes,w.astype('float16')

def select(query,model,classes,w):
    goal,line=extract(query)
    source=shape(line)
    if not source or source not in classes:return False
    scores=model.encode([goal])[0]@w
    top=np.argsort(scores)
    return classes[top[-1]]==source and scores[top[-1]]>.3 and scores[top[-1]]-scores[top[-2]]>.12

if __name__=='__main__':
    path=Path(os.environ['dst'])
    vectors.ASSETS=Path(os.environ['rt'])/'workbench/embedding'
    model=vectors.encoder()
    classes,w=fit(path/'train.jsonl',model)
    np.savez(path/'gate.npz',weights=w,labels=np.array(classes))
    for flavor in ('single','pair'):
        counts=collections.Counter()
        start=time.perf_counter()
        for raw in (path/(flavor+'.jsonl')).read_text().splitlines():
            tag,layer,q,expected,reply,ok=json.loads(raw)
            chose=select(q,model,classes,w)
            if chose:counts['calls']+=1
            if chose and not ok:counts['wrong']+=1
            counts[tag]+=int(ok if chose else expected=='SKIP')
        print(flavor,dict(counts),'ms',round((time.perf_counter()-start)*1000,2))
