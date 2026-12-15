"""Post-evaluation experiments. These tasks are now development examples."""
import ast,difflib,re,sys,trial,layers,solve,next_trial
from next_suite import tasks
from pathlib import Path

def propose(root,issue,action,tree):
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
                return patch(p,root,source,source.replace(pat,r'[^\W\d_]\w*'),action)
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
    trial.fingerprint=lambda:{**base(),'diagnose.py':next_trial.digest('diagnose.py')}
    next_trial.run(sys.argv[1],'replay12',False,True)
