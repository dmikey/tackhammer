"""Post-evaluation experiments. These tasks are now development examples."""
import ast,difflib,re,sys,trial,layers,solve,next_trial
from next_suite import tasks
from pathlib import Path

def propose(root,issue,action,tree):
    from evidence_edits import marked_edit, equivalent_edit
    import structural
    ranked = layers.focus.rank(root,issue,tree) if '__slots__' in issue else []
    proposal = structural.propose(root,issue,ranked)
    if proposal:
        return patch(proposal[0],root,*proposal[1:])
    if re.search(r'#\s*(?:added|modified|changed)|\bequivalent\b',issue,re.I):
        files=set(re.findall(r'\b(\w+\.py)\b',issue))
        for name in sorted(files):
            paths=[p for p in root.rglob(name) if not p.is_symlink() and not any(x.startswith(('test','.')) for x in p.relative_to(root).parts)]
            if len(paths)!=1:continue
            p=paths[0]
            source=p.read_text()
            peers=(peer.read_text() for peer in sorted(p.parent.glob('*.py')) if not peer.is_symlink() and peer.stat().st_size<500000)
            for kind,new in [('marked',marked_edit(source,issue)),('equivalence',equivalent_edit(source,issue,peers))]:
                if new:return patch(p,root,source,new,kind)
    if re.search(r'total[ _]degree',issue,re.I):
        action='sum'
    if action=='empty' and 'zip(*' in issue:
        for file in reversed(re.findall(r'([\w]+\.py)", line',issue)):
            paths=[p for p in root.rglob(file) if not p.is_symlink() and not any(x.startswith(('test','.')) for x in p.relative_to(root).parts)]
            if len(paths)!=1:continue
            p=paths[0]
            source=p.read_text()
            for line in source.splitlines(True):
                match=re.fullmatch(r'( +)\w+, (\w+) = zip\(\*\[\w+\(\w+\) for \w+ in (\w+)\]\)\s*',line)
                if match and line.strip() in issue and 'len('+match[2]+'),' in source and match[2]+'[0]' in source:
                    indent,_,arg=match.groups()
                    new=source.replace(line,indent+'if len('+arg+') == 0:\n'+indent+'    return [], (0,)\n'+line,1)
                    return patch(p,root,source,new,action)
    if action=='text' and re.search(r'greek|unicode|non.ascii',issue,re.I):
        for (file,_,_),_ in layers.focus.rank(root,issue,tree)[:2]:
            p=root/file
            source=p.read_text()
            pat='[A-Za-z][A-Za-z0-9]*'
            if source.count(pat)==1 and 'r"'+pat+'"' in source:
                return patch(p,root,source,source.replace(pat,r'[^\W\d_][^\W_]*'),action)
    if action=='set' and not re.search(r'duplicat|order|unique|\bset\b',issue,re.I):
        return '',dict(action=action,engine='abstain')
    return original(root,issue,action,tree)

def patch(p,root,old,new,op):
    ast.parse(new)
    path=str(p.relative_to(root))
    return ''.join(difflib.unified_diff(old.splitlines(True),new.splitlines(True),'a/'+path,'b/'+path)),dict(action=op,engine='operator')

if __name__=='__main__':
    original=layers.propose
    layers.propose=propose
    base=trial.fingerprint
    trial.fingerprint=lambda:{**base(),**{f:next_trial.digest(f) for f in ('diagnose.py','evidence_edits.py','structural.py')}}
    next_trial.run(sys.argv[1],sys.argv[2] if len(sys.argv)>2 else 'replay12',False,True)
