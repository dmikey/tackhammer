"""Turn direct engineering requests into bounded, reviewable work."""
from pathlib import Path
import re
import tempfile

import workspace

ACTION = re.compile(
    r"^(?:(?:can|could|would|will) you |please |let['’]s |go ahead and |i (?:want|need) you to )*"
    r"(?P<verb>fix|repair|implement|refactor|rewrite|change|update|edit|modify|replace|set|add|"
    r"write|create|generate|build|make|scaffold|improve|optimize|rename|remove|port)\s+", re.I)
FILE = re.compile(r'(?<![\w/.-])([\w@+-][\w./@+-]*\.[a-zA-Z]{1,8})\b')
CODE = re.compile(r'\b(?:bug|function|class|method|module|api|endpoint|script|cli|app|project|component|'
                  r'code|test|tests|file|website|page|readme|implementation|parser|handler|route|'
                  r'python|javascript|typescript|rust|react|nodejs|ruby|html|css|swift|server)\b', re.I)


def edit(request, progress, ask, provider, context):
    text = request['instruction'].strip()
    action = ACTION.match(text)
    if not action or re.search(r"\b(?:do not|don['’]t|never|explain only|without editing|example only|tutorial|plan only)\b", text, re.I):
        return
    paths = list(dict.fromkeys(p for p in FILE.findall(text) if Path(p).suffix.lower() in workspace.EXTENSIONS))
    verb = action['verb'].lower()
    if not paths and not CODE.search(text) and verb not in ('refactor','implement','repair','fix'):
        return
    def note(message, **extra):
        return dict(answer=message, route='Project agent', **extra)
    if not request.get('root'):
        return note('Choose a folder to inspect and prepare changes.', need_project=True)
    root = Path(request['root']).resolve(strict=True)
    progress('Inspecting workspace for edit targets')
    if (root/'.git').exists():
        status = workspace.tools(root,'/status')
        progress('Git status · '+str(max(0,len(status.splitlines())-1))+' entries')
    targets = []
    create = verb in ('write','create','generate','build','make','scaffold','add')
    for name in paths:
        if any(part.startswith('.') or part in workspace.EXCLUDE for part in Path(name).parts):
            return note('Choose a regular project source file.')
        if (root/name).is_file():
            targets.append(name)
        else:
            matches = [p for p in workspace.source_paths(root) if p.endswith('/'+name)]
            if not matches and create and len(paths)==1:
                return new_file(root,name,text,request,progress,ask,provider)
            targets.extend(matches)
    if not paths:
        progress('Ranking project symbols and code')
        targets = list(dict.fromkeys(hit['path'] for hit in context(request)))
    if not targets:
        return note('I couldn’t identify an editable source. Name the file to create or change, or attach it with +.')
    if len(targets)>1:
        if not request.get('_interactive'):
            return note('Choose a file to edit first.\n'+'\n'.join(targets[:5]))
        selected = ask('Which file should I edit first?',targets[:5],source='Project agent',free=False)
        if selected not in targets[:5]: return note('Edit skipped.')
    else:
        selected = targets[0]
    workspace.read(root,selected,16000)
    instruction = text[action.start('verb'):].rstrip('?.')
    if len(paths)==1:
        instruction = re.sub(r'\s+(?:in|inside|within)\s+[`"]?'+re.escape(paths[0])+r'[`"]?$','',instruction,flags=re.I)
    progress('Plan · edit '+selected+' with mini-SWE, validate and show the diff')
    from mini_bridge import run
    result = run(dict(root=str(root),relative=selected,mode=request.get('mode','Automatic'),instruction=instruction),
                 lambda *args:provider(*args,root=str(root),handoffs=request.get('handoffs')))
    progress(result['validation'])
    result['answer'] = f"Prepared a patch for `{selected}`. {result['validation']} passed. Review it before applying."
    return result


def new_file(root,name,text,request,progress,ask,provider):
    from mini_bridge import run
    from project_agent import create
    if (root/name).resolve()!=root/name or (root/name).exists():
        raise ValueError('Choose an unused, direct project path.')
    progress('Plan · generate '+name+' in scratch space and validate it before saving')
    with tempfile.TemporaryDirectory() as scratch:
        path = Path(scratch)/name
        path.parent.mkdir(parents=True,exist_ok=True)
        path.touch()
        result = run(dict(root=scratch,relative=name,mode='4B local',instruction=text),
                     lambda *args:provider(*args,root=str(root),handoffs=request.get('handoffs')))
    mode = request.get('permissions')
    approved = mode=='Auto' or (mode=='Ask first' and request.get('_interactive') and
        ask('Save new file '+name+'?\n'+result['candidate'][:1800],['Save','Cancel'],source='Project agent',free=False)=='Save')
    if approved:
        create(root,{name:result['candidate'].encode()})
        progress('Created '+name)
    return dict(answer=('Created' if approved else 'Preview only · did not save')+' `'+name+'`.\n\n```'+path.suffix[1:]+'\n'+result['candidate']+'\n```',
                route='mini-SWE · new file', outputs=[name] if approved else [],created=[name] if approved else [])
