"""Rank Python functions without executing the checkout or importing model weights."""
import re,json,heapq,os
from pathlib import Path
if __package__:
    from .locate import terms,score
else:
    from locate import terms,score

_ENTRY = re.compile(r'^( *)(?:async )?(def|class) (\w+)\b').match

def sources(root):
    """Stream candidates in path order without visiting excluded subtrees."""
    with os.scandir(root) as entries:
        children = sorted(entries, key=lambda entry: entry.name)
    for entry in children:
        name = entry.name
        if name.startswith(('.', 'test')) or name in ('examples','doc','venv','build'):
            continue
        if entry.is_dir(follow_symlinks=False):
            yield from sources(Path(entry.path))
        elif (name.endswith('.py') and entry.is_file(follow_symlinks=False)
              and entry.stat(follow_symlinks=False).st_size <= 1500000):
            yield Path(entry.path)


def functions(root,issue,anchors_only=False,paths=None):
    title=issue.splitlines()[0]
    lower=issue.lower()
    primary,words=terms(title),terms(issue)
    calls=set(re.findall(r'(\w+)\s*\(',title.lower()))
    qualified=set(re.findall(r'\b(\w+)\.(\w+)\s*\(',lower))
    qualified.update((owner.lower(),method.lower()) for owner,method in
                     re.findall(r'`(\w+)\.(\w+)`',title))
    # A sentence-initial verb can collide with a method of the same name.
    # Keep lexical overlap, but require symbol evidence for the name bonus.
    leading=re.match(r'^([A-Z][a-z]+)\s+',title)
    prose=leading[1].lower() if leading else None
    if prose and re.search(r'(?i)(?:`|\.)'+re.escape(prose)+r'(?:`|\s*\()',issue):
        prose=None
    stack=set(re.findall(r'in (\w+)\s*\n',issue.lower()))
    mentioned_files=set(re.findall(r'(\w+\.py)',issue.lower()))
    anchors = re.findall(r'(\w+)\s*\(\)',title) if anchors_only else ()
    for p in (sources(root) if paths is None else paths):
        rel = str(p.relative_to(root))
        trace = int(p.name.lower() in mentioned_files)
        module = int(p.stem.lower() in words)
        src=p.read_text(errors='replace')
        if anchors_only and not any('def '+n+'(' in src or 'class '+n in src for n in anchors):continue
        lines=src.splitlines()
        entries=[(i,m) for i,line in enumerate(lines,1)
                 if (m:=_ENTRY(line))]
        start=[i for i,_ in entries]
        container=''
        for (a,m),b in zip(entries,start[1:]+[len(lines)+1]):
            name=m[3].lower()
            if m[2]=='class':container=name
            elif not m[1]:container=''
            text='\n'.join(lines[a-1:b-1])
            if not text:continue
            tok=terms(text)
            shared=words&tok
            if not shared and name not in calls:continue
            parts=set(name.split('_'))-{''}
            title_match=name in primary and (name!=prose or m[3]==leading[1] or name in calls)
            f=dict(qualified=int((container,name) in qualified),call=int(name in calls),title_name=int(title_match),mention=int(name in words),
                   trace=trace,frame=int(name in stack),
                   module=module,owner=int(container in words),
                   partial=len(parts&primary),body_title=len(tok&primary),shared=len(shared),
                   freq=min(10,lower.count(name)),density=round(len(shared)/max(len(tok),1),3),
                   size=min(200,b-a),is_class=int(m[2]=='class'))
            yield (rel,a,b-1),f

def prior(f):
    return (60*f.get('qualified',0)+50*f['call']+18*f['title_name']+8*f['frame']+5*f['trace']+3*f['module']+
            3*f['mention']+2*f['owner']+f['partial']+f['body_title']+0.15*f['shared'])

def grounded_site(root,issue,paths):
    """Resolve a source definition only when the strongest evidence is unique."""
    from repair_budget import strength
    ranked=heapq.nlargest(2,((loc,features) for loc,features in functions(root,issue,paths=paths)
                           if strength(features)==2),key=lambda item:prior(item[1]))
    if not ranked or len(ranked)==2 and prior(ranked[0][1])==prior(ranked[1][1]):
        return
    (path,first,_),_=ranked[0]
    return path,first


def shortlist(root,issue):
    return heapq.nlargest(25,functions(root,issue),key=lambda pair:prior(pair[1]))

def rank(root,issue,tree):
    # The experimental tree lost grouped validation. Record its choice separately.
    exact=[]
    if re.search(r'\w+\(\)',issue.splitlines()[0]) and not re.search(r'\.py\b|\w+\.\w+\(',issue):
        exact=[pair for pair in functions(root,issue,True) if pair[1]['call']]
    return sorted(exact or shortlist(root,issue),key=lambda x:prior(x[1]),reverse=True)

if __name__=='__main__':
    from harness import DEV,TEST,rows,extract,tempfile
    from supervision import hits
    import csv
    with open('focus.csv','w') as out:
        writer=None
        for r in rows():
            key=r['instance_id']
            with tempfile.TemporaryDirectory() as d:
                root=Path(d)
                extract(r,root)
                selected=shortlist(root,r['problem_statement'])
                labels=set(hits(r['patch']))
                indices=[]
                for index,((file,a,b),features) in enumerate(selected):
                    hit=any(file==p and a<=n<=b for p,n in labels)
                    if hit:indices.append(index)
                    record=dict(task_id=(DEV+TEST).index(key),**features,hit=int(hit))
                    if not writer:
                        writer=csv.DictWriter(out,fieldnames=record)
                        writer.writeheader()
                    writer.writerow(record)
                print(key,indices,flush=True)
