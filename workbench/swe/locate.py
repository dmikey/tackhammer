"""Offline Python repair candidates. Only issue text and checkout enter retrieval."""
import re,json
from pathlib import Path
from collections import Counter

_WORDS = re.compile(r'[a-zA-Z_]\w{2,}')
_STOP = frozenset('and or def for from class return should not with self this the that are none import'.split())

def terms(s):
    words = set(_WORDS.findall(s.lower()))
    words.difference_update(_STOP)
    return words

def candidates(root,issue,paths=None):
    def files():
        for p in sorted(root.rglob('*.py') if paths is None else paths):
            path=p.relative_to(root)
            if any(x.startswith(('.', 'test')) or x in ('venv','build','node_modules','examples','doc') or (root/Path(*path.parts[:i+1])).is_symlink() for i,x in enumerate(path.parts)):continue
            if p.stat().st_size>1500000: continue
            yield path, p.read_text(errors='replace').splitlines()
    return source_candidates(issue, files())


def source_candidates(issue, files):
    """Use the same Impulse features for disk and in-memory source snapshots."""
    title=issue.splitlines()[0]
    head,words=terms(title),terms(issue)
    traces=set(re.findall(r'([\w]+\.py)',issue))
    names=set(x.lower() for x in re.findall(r'\b(?:[A-Z]\w+|\w*_\w+)\b',issue))
    blocks=[]
    for path, lines in files:
        starts=[0]+[i for i,l in enumerate(lines) if i and re.match(r'^ *(def|class) ',l)]
        for a,b in zip(starts,starts[1:]+[len(lines)]):
            for i in range(a,b,44):
                end=min(i+44,b)
                code='\n'.join(lines[i:end])
                tok=terms(code)
                sig=terms(lines[a])
                f=dict(title=len(head&tok),overlap=len(words&tok),symbol=len(head&sig),named=len(names&sig),
                       path=int(path.stem.lower() in words),trace=int(path.name in traces),density=round(len(tok&words)/max(len(tok),1),3),
                       definition=int(i==a),body=len(tok))
                if f['overlap'] or f['symbol']:blocks.append((str(path),i+1,end,f))
    unique={}
    tools={'symbols':lambda f:8*f['symbol']+3*f['named']+f['title']+f['path'],
           'stack':lambda f:12*f['trace']+5*f['path']+f['overlap']+f['title'],
           'lexical':lambda f:4*f['title']+f['overlap']+3*f['density']}
    for tool,score in tools.items():
        for rank,(p,a,b,f) in enumerate(sorted(blocks,key=lambda r:-score(r[-1]))[:12]):
            unique[p,a,b]=f
            f[tool]=12-rank
    for loc,f in unique.items():
        for tool in tools:f.setdefault(tool,0)
        f['votes']=sum(f[k]>0 for k in tools)
    return unique

def score(tree,features):
    while 'feature' in tree:
        tree=tree['left' if features[tree['feature']]<=tree['threshold'] else 'right']
    return tree['probability']
