"""Independent checks for tiny_native_cases.json only. Not packaged with models."""
import json,re,sys,unicodedata
from pathlib import Path
def norm(s):
    return ''.join(c for c in unicodedata.normalize('NFD',s.lower()) if not unicodedata.combining(c))
def sentences(v):return len(re.findall(r'[.!?]+(?=\s|$)',v))
def grade(i,turns):
    if len(turns)!=3:return [False]*3
    a,b,c=[norm(t[-1]).strip() for t in turns]
    anchors={2:('reykjavik','copenhagen','denmark'),4:('tokyo','paris','japan'),11:('thimphu','kathmandu','nepal'),14:('lima','quito','ecuador'),22:('helsinki','tallinn','finland')}
    if i in anchors:return [w in s for w,s in zip(anchors[i],(a,b,c))]
    if i==18:
        return ['queue' in a and 'stack' in a and ('fifo' in a or 'first' in a), 'queue' in b, sentences(c)==1 and ('queue' in c or 'first' in c)]
    if i==3:return [sentences(a)==1 and '1938' in a and 'turin' in a and 'exhibition' in a,*[v.rstrip('.')=='1938' for v in (b,c)]]
    if i in (5,6,8):
        terms,x,y={5:('pottery bristol friday beginner','yes','bring'),6:('printmaking vienna monday noon','registration','cost'),8:('watercolor bath wednesday 5pm','bring','accessibility')}[i]
        return [all(w in a for w in terms.split()) and sentences(a)==1,
                x in b and ('beginner' in b if i==5 else 'specify' in b),
                'specify' in c and y in c]
    # invariant words, original schedule, length, transformation on turns 2 and 3
    specs={
      0:('kite workshop dublin','monday 2pm',0,'monday friday','=2pm'),
      1:('garden walk lisbon','thursday noon',12,'thursday sunday','=sunday'),
      7:('winter festival dublin','sunday 4pm',13,'sunday tuesday','=tuesday'),
      9:('library fundraiser','friday noon',14,'style','friday thursday'),
      10:('garden tour','saturday noon',12,'noon midnight','style'),
      12:('ceramics festival leeds','sunday',0,'style','style'),
      13:('puppet show bristol','monday 8pm',0,'monday friday','style'),
      15:('pottery market lisbon','thursday 9am',0,'thursday sunday','style'),
      16:('lantern parade york','tuesday 6pm',0,'style','tuesday saturday'),
      17:('coastal cleanup blue shore','monday',0,'style','monday wednesday'),
      19:('jazz concert bern','sunday noon',0,'sunday monday','noon 7pm'),
      20:('film workshop oslo','wednesday 3pm',0,'wednesday friday','3pm noon'),
      21:('sculpture fair madrid','sunday noon',12,'sunday saturday','style')}
    fixed,time,n,u,v=specs[i]
    def valid(t):
        return all(re.search(r'\b'+w+r'\b',t) for w in (fixed+' '+time).split()) and (len(re.findall(r"[\w]+(?:[’'-][\w]+)*",t))==n if n else sentences(t)==(2 if i==17 else 1)) and (i!=17 or 'blue shore' in t)
    ok=[bool(valid(a))]
    for op,last,actual in [(u,a,b),(v,b,c)]:
        if op.startswith('='):ok.append(actual.rstrip('.')==op[1:])
        elif op=='style':ok.append(bool(valid(actual) and actual!=last and actual!=a))
        else:
            old,new=op.split()
            time=time.replace(old,new)
            ok.append(bool(valid(actual) and actual==last.replace(old,new)))
    return ok
def report(root):
    cases=json.loads(Path(__file__).with_name('tiny_native_cases.json').read_text())
    runs=[]
    for line in (root/'native.jsonl').read_text().splitlines():
        r=json.loads(line); text=(root/(r['name']+'.log')).read_text()
        r['mode']='offline' if r['name'].startswith('YES') else 'Auto'
        r['modeConfirmed']='Offline '+str(r['mode']=='offline').lower()+' approvals Auto' in text
        r['turns']=re.findall(r'^turn \d+ (.*?) (waiting|unconfirmed|observed|confirmed|failed|blocked) (.*?)(?=\nsteps |\nturn \d+ |\Z)',text,re.M|re.S)
        r['passed']=grade(cases.index(r['prompts']),r['turns'])
        if r['exit'] or not r['modeConfirmed']:r['passed']=[False]*3
        runs.append(r)
    for mode in ('offline','Auto'):
        group=[r for r in runs if r['mode']==mode]
        if group: print(mode,len(group),'turns passed',sum(sum(r['passed']) for r in group),'threads passed',sum(all(r['passed']) for r in group),'peak',max(r['sumHighWater'] for r in group),[r['name'] for r in group if not all(r['passed'])])
    if len(runs)==2*len(cases):
        assert len(set(r['name'] for r in runs))==len(runs)
        Path('tiny_native_results.json').write_text(json.dumps(dict(notes='Mechanical checks only. Style changes require distinct wording, not proof of tone. See notes for manual review.',runs=runs),indent=2,ensure_ascii=False)+'\n')
if __name__=='__main__':report(Path(sys.argv[1]))
