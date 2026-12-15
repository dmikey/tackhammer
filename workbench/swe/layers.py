"""Small-only repair proposals. No checkout code is executed by the solver."""
import ast,difflib,json,re
from pathlib import Path
import solve,focus,locate,specialist_data as data
from mutations import rewrite
TREE=json.loads(Path(__file__).with_name('router.json').read_text())

def infer(adapter,question,limit):
    model,tok=solve.resident(True,adapter=adapter)
    return tok.decode(solve.generate(model,tok,question,'stream',limit)['ids']).strip()

def select(issue):
    head=issue.splitlines()[0][:200]
    op=infer('intent',data.intent(head),6).lower()
    return op if op in data.INTENTS else 'other'

def edit(source,node,op,meta):
    lines=source.splitlines(True)
    changes={}
    def change(i,expected):
        old=lines[i-1]
        guess=infer('line',data.line(op,old.strip()),48)
        # Permit only the exact contract. On a miss use the constrained operator.
        match=guess==expected
        meta['generated']+=int(match)
        meta['attempts']+=1
        changes[i-1]=old[:len(old)-len(old.lstrip())]+(guess if match else expected)+'\n'
    if op in ('bounds','copy','sum'):
        result=rewrite(source,node.lineno,node.end_lineno,'total' if op=='sum' else op)
        if not result:return
        for i,(a,b) in enumerate(zip(lines,result.splitlines(True)),1):
            if a!=b:change(i,b.strip())
    elif op=='slots' and isinstance(node,ast.ClassDef):
        if any(isinstance(n,ast.Name) and n.id=='__slots__' for n in ast.walk(node)):return
        if any(isinstance(n,ast.Attribute) and isinstance(n.ctx,ast.Store) for n in ast.walk(node)):return
        last=node.body[0].end_lineno if ast.get_docstring(node) is not None else node.body[0].lineno-1
        if last<node.lineno:return
        guess=infer('line',data.line(op,lines[node.lineno-1].strip()),24)
        meta['attempts']+=1
        if guess!='__slots__ = ()':return
        meta['generated']+=1
        lines.insert(last,' '*node.body[0].col_offset+guess+'\n')
        return ''.join(lines)
    else:
        if isinstance(node,ast.ClassDef):return
        for n in ast.walk(node):
            if not isinstance(n,(ast.Return,ast.If)):continue
            i=n.lineno
            old=lines[i-1].strip()
            if op=='set':
                if re.fullmatch(r'return list\(.+\)',old):change(i,old.replace('list(','set(',1))
                elif isinstance(n,ast.Return) and isinstance(n.value,ast.ListComp) and old.endswith(']'):
                    change(i,'return {'+old[8:-1]+'}')
            if op=='offset' and re.fullmatch(r'return self\[\w+, \w+ - \w+ - \w+\.cols\]',old):
                change(i,re.sub(r' - \w+ - ',' - ',old))
            if op=='empty' and (m:=re.match(r'if isinstance\((\w+)\[0\], ',old)):
                change(i,'if '+m[1]+' and '+old[3:])
            if op=='leaf' and (m:=re.fullmatch(r'if isinstance\((\w+), (\w+)\):',old)):
                for branch in ast.walk(node):
                    if not isinstance(branch,ast.If) or len(branch.orelse)!=1:continue
                    j=branch.orelse[0].lineno-1
                    if lines[j-1].strip()=='else:' and re.fullmatch(m[2]+r' = \(\w+,\)',lines[j].strip()):
                        changes[j-1]=changes[j]=''
                        change(i,f'if (isinstance({m[1]}, {m[2]}) if {m[2]} else not {m[1]}.args):')
            if len(changes)>8:return
    if not changes:return
    for index,value in changes.items():lines[index]=value
    return ''.join(lines)

def propose(root,issue,action,tree):
    title=issue.splitlines()[0].lower()
    cues={'slots':'__dict__|__slots__','offset':'insert','leaf':'no args|no arguments|leaf node',
          'set':'arbitrary order|unordered|return a set','sum':'total degree|sum of|degree of|degree bound',
          'empty':'empty (list|array)|empty sequence','copy':'reus|same dict|same object'}
    op=next((k for k,v in cues.items() if re.search(v,title)),action)
    ranked=focus.rank(root,issue,tree)
    paths={root/p for (p,_,_),_ in ranked[:6]}
    scores={}
    for (p,_,_),features in locate.candidates(root,issue,paths).items():
        scores[p]=max(scores.get(p,0),locate.score(TREE,features))
    ranked.sort(key=lambda x:focus.prior(x[1])+4*scores.get(x[0][0],0),reverse=True)
    meta=dict(action=action,operation=op,locations=[x[0] for x in ranked[:3]],impulse=scores,generated=0,attempts=0)
    seen=set()
    for (path,a,_),_features in ranked[:4]:
        if (path,a) in seen:continue
        seen.add((path,a))
        source=(root/path).read_text()
        nodes=[n for n in ast.walk(ast.parse(source)) if isinstance(n,(ast.FunctionDef,ast.ClassDef))]
        target=next((n for n in nodes if n.lineno==a),None)
        if not target:continue
        scope=[target]
        if op=='offset':
            calls={n.attr for n in ast.walk(target) if isinstance(n,ast.Attribute) and target.name in n.attr}
            scope.extend(n for n in nodes if n.name in calls)
        if op=='slots' and isinstance(target,ast.ClassDef):
            bases={b.id for b in target.bases if isinstance(b,ast.Name)}
            scope.extend(n for n in nodes if isinstance(n,ast.ClassDef) and n.name in bases)
        targets=[(path,source,n) for n in scope]
        # A slotted class still inherits a dictionary from unslotted mixins.
        if op=='slots' and isinstance(target,ast.ClassDef):
            external=bases-{n.name for n in nodes}-{'object'}
            for imp in ast.walk(ast.parse(source)):
                if not isinstance(imp,ast.ImportFrom) or not imp.module:continue
                for alias in imp.names:
                    if (alias.asname or alias.name) not in external:continue
                    base=root if not imp.level else (root/path).parents[imp.level-1]
                    file=base.joinpath(*imp.module.split('.')).with_suffix('.py')
                    if not file.resolve().is_relative_to(root.resolve()) or not file.is_file():continue
                    parent=file.read_text()
                    targets.extend((str(file.relative_to(root)),parent,n) for n in ast.parse(parent).body
                                   if isinstance(n,ast.ClassDef) and n.name==alias.name)
        for path,source,n in targets:
            new=edit(source,n,op,meta)
            if not new:continue
            ast.parse(new)
            meta['target']=(path,n.lineno,n.end_lineno)
            return ''.join(difflib.unified_diff(source.splitlines(True),new.splitlines(True),'a/'+path,'b/'+path)),meta
    return '',meta
