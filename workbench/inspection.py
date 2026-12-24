"""Read-only workspace tools for a single chat turn."""
from pathlib import Path
import re
import workspace

FILE = re.compile(r'(?:`([^`\n]+)`|"([^"\n]+)"|(?<![\w/.-])((?:\./)?[\w@+-][\w./@+-]*\.[a-zA-Z0-9]{1,10}|Dockerfile|Makefile|README)\b)')
BLOCK = re.compile(r"(?i)\b(?:do not|don['’]t|never|without|avoid|skip)\s+(?:using\s+)?(?:look|access|inspect|open|read|check|search|tools?|run|touch)\w*")
LOCAL = re.compile(r"(?i)\b(?:git|repo(?:sitory)?|workspace|codebase|source|implement\w*|defined|definition|branch|staged|diff|commits?|uncommitted|worktree|folders?|files?|directory|project|function|class|module|symbol|changes|patch|history|dirty|working tree)\b|[a-zA-Z]\w*_\w+|\w+\(\)")
DETAIL = re.compile(r"(?i)\b(why|explain|walk through|walk me through|summari[sz]e|review|compare|interpret|analy[sz]e|debug|meaning|mean|how does|what does .+ do|count|extract|value|difference|changed)\b")


TOOLS = {'STATUS','LOG','DIFF','FILES','TERMINAL','BROWSER','READ'}

def previous(request):
    history=request.get('history') or request.get('main_history') or []
    if not history or history[-1].get('outcome')=='needs-work':
        return None
    return history[-1]


def prior_tool(request):
    turn=previous(request) or {}
    key=turn.get('observation')
    if key in TOOLS:
        return key
    if turn.get('source_paths'):
        return 'READ'
    return None


def snapshot(request,action,progress):
    import json,sys
    label={'BROWSER':'browser page','TERMINAL':'terminal output'}[action]
    def result(answer):
        return dict(answer=answer,route='Live inspection',observation=action)
    if (request.get('permissions') not in ('Auto','Ask first') or
        action=='BROWSER' and not request.get('network_allowed') or
        not request.get('snapshot_bridge') or not request.get('_interactive')):
        return result(f'I can’t check the {label} in this session with the current permissions.')
    progress('Checking '+label)
    print(json.dumps({'observe':action}),file=sys.__stdout__,flush=True)
    payload=json.loads(sys.stdin.readline())
    text=payload.get('snapshot')
    if not isinstance(text,str) or not text.strip():
        return result(f'No current {label} available. Open that pane and try again.')
    progress('Read '+label)
    return result('Current '+label+'\n\n'+'\n'.join('    '+l for l in text[:3200].splitlines()))


def names(text):
    result=[]
    for m in FILE.finditer(text):
        name=next(v for v in m.groups() if v).removeprefix('./')
        path=Path(name)
        if (path.is_absolute() or any(p.startswith('.') or p in workspace.EXCLUDE for p in path.parts)
            or (path.suffix.lower() not in workspace.EXTENSIONS and path.name not in ('Dockerfile','Makefile','README'))):
            continue
        if name not in result:
            result.append(name)
    return result[:4]


def recent_paths(request):
    turn=previous(request) or {}
    if turn.get('observation') not in (None,'READ'):
        return []
    return list(dict.fromkeys(turn.get('source_paths') or turn.get('retry_paths') or names(turn.get('user',''))))[:4]


def inspect(request,choose,progress):
    text=request['instruction'].strip()
    if not text or BLOCK.search(text) or '://' in text:
        return None,[]
    named=names(text)
    previous=recent_paths(request)
    # A numeric follow-up in an unbound chat does not establish project scope.
    if (not request.get('root') and not named and not previous and not prior_tool(request)
            and re.search(r'\d',text)
            and re.search(r'(?i)\b(?:how many|how much|calculate|compute|total)\b',text)
            and not re.search(r'(?i)\b(?:git|repo(?:sitory)?|project|workspace|files?|commits?|worktree|diff|browser|terminal|codebase)\b',text)):
        return None,[]
    if named:
        action='READ'
    elif previous or prior_tool(request) or LOCAL.search(text) or request.get('snapshot_bridge'):
        action=choose(text,previous)
    else:
        return None,[]
    if action in ('TERMINAL','BROWSER'):
        return snapshot(request,action,progress),[]
    if action not in TOOLS|{'SEARCH'}:
        return None,[]
    if not request.get('root'):
        return dict(answer='Choose a workspace before checking project state.',route='Tackhammer'),[]
    root=Path(request['root']).resolve()
    if action in ('FILES','STATUS','DIFF','LOG'):
        command='/'+action.lower()
        progress('Running '+command)
        return dict(answer=workspace.tools(root,command),route='Local workspace tool',observation=action),[]
    recheck=bool(previous and not named and action=='READ')
    paths=named or (previous if action=='READ' else [])
    starts={}
    if not paths:
        progress('Searching workspace for source locations')
        idx=workspace.index(str(root))
        idx.refreshed=0
        for hit in idx.search(text,semantic=False):
            starts.setdefault(hit['path'],hit['start'])
        paths=list(starts)[:3]
        if not paths:
            return dict(answer='I couldn’t locate matching source in this workspace.',route='Workspace search'),[]
    if named and len(paths)==1 and '/' not in paths[0] and not (root/paths[0]).exists():
        progress('Finding file · '+paths[0])
        matches=[p for p in workspace.tools(root,'/findfile '+paths[0]).splitlines() if Path(p).name==paths[0]]
        if len(matches)>1:
            return dict(answer='Which path should I check?\n\n'+'\n'.join(sorted(matches)),route='Workspace inspection'),[]
        if matches:
            paths=matches
    hits=[]
    errors=[]
    for name in paths:
        progress('Checking file · '+name)
        try:
            body=workspace.read(root,name,50000)
        except (ValueError,OSError):
            errors.append(name)
            continue
        progress('Read file · '+name)
        lines=body.splitlines()
        start=max(1,min(starts.get(name,1),len(lines)))
        snippet='\n'.join(lines[start-1:start+41])[:3600//len(paths)]
        hits.append(dict(path=name,start=start,end=start+max(0,len(snippet.splitlines())-1),
                         text=snippet if body else '(Empty file)',empty=not body,complete=body==snippet or body==snippet+'\n'))
    if errors:
        progress('File unavailable · '+', '.join(errors))
        return dict(answer='I couldn’t read '+', '.join(errors)+' in the current workspace. '
                    'The path may be missing or outside the supported text files.',route='Workspace inspection',observation='READ',retry_paths=paths),[]
    if (len(hits)==1 and not starts and not DETAIL.search(text)
            and (recheck or named and re.search(r'(?i)\b(see|exist\w*|present|empty|contains?|contents?|inside|read|show|check)\b',text))):
        h=hits[0]
        if named and re.search(r'(?i)\b(see|exist\w*|present)\b',text) and not h['empty']:
            return dict(answer=f"Yes, `{h['path']}` exists and contains text.",route='Workspace inspection',
                        sources=[{k:h[k] for k in ('path','start','end')}]),[]
        if h['empty'] or (h['complete'] and len(h['text'])<=240 and '\n' not in h['text']):
            content='is empty.' if h['empty'] else 'contains the following text.\n\n    '+h['text']
            return dict(answer='`'+h['path']+'` '+content,route='Workspace inspection',
                        sources=[{k:h[k] for k in ('path','start','end')}]),[]
    return None,[{k:h[k] for k in ('path','start','end','text')} for h in hits]
