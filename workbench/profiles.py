"""Bounded, instruction-only agent profiles and skills. Never execute imported code."""
from pathlib import Path
import re
import tomllib
import json

RESERVED = {'image','schedule','timer','email','skills','agents','tools','instructions','mcp','wiki','browser','bash','read','search','log','files','status','diff','assist','studio','findfile','serve','stop-preview','commit','versions'} | {'web','build','test','environment','preview','stop','terminal','run'}

HOME = Path.home()/'Library/Application Support/Tackhammer'
NAME = r'[a-zA-Z][a-zA-Z0-9_-]{0,63}'


def read(base, relative):
    path = base/relative
    try:
        if path.resolve()!=path or not path.is_file() or path.stat().st_size>65536:
            return ''
        return path.read_text(encoding='utf-8').strip()
    except (OSError,RuntimeError,UnicodeError):
        return ''


def parse(text, kind):
    if kind == 'agent':
        obj = tomllib.loads(text)
        body = obj.get('developer_instructions')
    else:
        match = re.match(r'^---\n(.*?)\n---\n(.*)',text,re.S)
        if not match:
            raise ValueError('SKILL.md needs name and description in a Markdown header.')
        obj = dict(re.findall(r'^(name|description):[ \t]*(.+)$',match[1],re.M))
        obj = {k:v.strip().strip('"\'') for k,v in obj.items()}
        body = match[2]
    name, desc = obj.get('name'), obj.get('description')
    if not all(isinstance(x,str) and x.strip() for x in (name,desc,body)) or not re.fullmatch(NAME,name):
        raise ValueError('Expected a short name, description and instructions.')
    return name,desc[:250],body.strip()


def install(selected):
    path = Path(selected)
    if path.is_dir():
        path = path/'SKILL.md'
    kind = 'agent' if path.suffix=='.toml' else 'skill'
    if kind=='skill' and path.name!='SKILL.md':
        raise ValueError('Select SKILL.md or an agent TOML file.')
    text = read(path.parent.resolve(),path.name)
    return save(text,kind)


def save(text,kind):
    if len(text.encode('utf-8'))>65535 or '\x00' in text:
        raise ValueError('Invalid or oversized instruction file.')
    name,desc,_ = parse(text,kind)
    if kind=='skill' and name.lower() in RESERVED:
        raise ValueError('That command belongs to Tackhammer. Choose another skill name.')
    target = HOME/('agents/'+name+'.toml' if kind=='agent' else 'skills/'+name+'/SKILL.md')
    if target.parent.resolve()!=target.parent:
        raise ValueError('Use a direct installation folder.')
    if target.with_name(target.name+'.disabled').exists(): raise FileExistsError(name)
    target.parent.mkdir(mode=0o700,parents=True,exist_ok=True)
    if target.parent.resolve()!=target.parent:
        raise ValueError('Use a direct installation folder.')
    from official_skills import write
    write(target,(text.rstrip('\n')+'\n').encode(),False)
    return f'Installed {kind} {name}. '+desc


def scopes(root, relative=''):
    if not root: return []
    base = Path(root).resolve()
    result = [base]
    for part in Path(relative).parent.parts:
        if part.startswith('.') or part=='/' or len(result)>=10:break
        child = result[-1]/part
        if child.is_symlink() or not child.is_dir():break
        result.append(child)
    return result


def catalog(root,relative=''):
    items = {}
    places = [(HOME,'skills','agents')]
    for scope in scopes(root,relative):
        places.append((scope,'.claude/skills','.claude/agents'))
        places.extend([(scope,'.agents/skills','.codex/agents'),(scope,'.tackhammer/skills','.tackhammer/agents')])
    for base,skills,agents in places:
        for folder,kind in [(skills,'skill'),(agents,'agent')]:
            directory = base/folder
            if directory.resolve()!=directory or not directory.is_dir(): continue
            for path in sorted(directory.iterdir())[:64]:
                if path.name.startswith('.') or path.is_symlink():continue
                if kind=='agent' and path.suffix!='.toml':continue
                rel = path if kind=='agent' else path/'SKILL.md'
                try:
                    item = parse(read(base,rel.relative_to(base)),kind)
                    items[kind,item[0]] = item
                except ValueError:
                    continue
    return items


def context(root, prompt, relative='', *, infer_skills=True):
    notes, names = [], []
    for scope in scopes(root,relative):
        for file in ('AGENTS.md','.impulse/instructions.md'):
            text = read(scope,file)
            if text:
                label = str((scope/file).relative_to(Path(root).resolve()))
                notes.append(label+'\n'+text[:850])
                names.append(label)
    skills = []
    role = None
    words = set(re.findall(r'[a-z0-9_-]{3,}',prompt.lower()))-{'the','for','and','this','that','you','with','can','please','use','project'}
    items = catalog(root,relative)
    explicit_request = any(kind=='skill' and re.search(r'(?:^|\s)\$'+re.escape(name)+r'(?![\w-])',prompt)
                           for kind,name in items)
    for (kind,name),(_,desc,body) in items.items():
        if kind=='agent':
            if re.search(r'(?:^|\s)@'+re.escape(name)+r'(?![\w-])',prompt):
                role = (name,desc,body[:1100])
            continue
        explicit = bool(re.search(r'(?:^|\s)\$'+re.escape(name)+r'(?![\w-])',prompt))
        if not explicit and (explicit_request or not infer_skills):continue
        overlap = words.intersection(re.findall(r'[a-z0-9_-]+',desc.lower()))
        score = 100 if explicit else len(overlap)
        if score>=2:skills.append((score,name,body))
    parts = ['\n'.join(notes)[-1650:]]
    for score,name,body in sorted(skills,reverse=True)[:2]:
        names.append('$'+name)
        if score==100:
            if len(body)>3600:
                blocks=re.split(r'(?m)(?=^##+ )',body)
                order=sorted(range(1,len(blocks)),key=lambda i:-len(words & set(re.findall(r'[a-z0-9_-]+',blocks[i].lower()))))
                body=blocks[0][:700]+'\n'+'\n'.join(blocks[i][:1250] for i in sorted(order[:3]))+'\n'+body[-380:]
            parts.append('Follow /'+name+' for this request. Do not invent tool results.\n'+body[:3600])
        else:
            parts.append(name+'\n'+body[:750])
    if role:
        names.append('@'+role[0])
        parts.append(role[2])
    return '\n'.join(parts).strip(), names, role


def slash(root,prompt):
    match=re.fullmatch(r'/('+NAME+r')(?:\s+(.*))?',prompt.strip(),re.S)
    if not match or match[1].lower() in RESERVED:
        return None
    skill=catalog(root).get(('skill',match[1]))
    if not skill: return None
    return '$'+match[1]+' '+(match[2] or skill[1])


def manage(request):
    """Only dispatch explicit, top-level user commands. Never import paths from chat."""
    text = request['instruction'].strip()
    root = request.get('root')
    if text == '/skills':
        rows = [f'• /{name} — {desc}' for (kind,name),(_,desc,_) in sorted(catalog(root).items())
                if kind=='skill' and name.lower() not in RESERVED]
        return '\n'.join(rows + ['', 'Save a new command with /skills save name followed by its instructions. Restore a bundled command with /skills install name.'])
    if not text.startswith('/skills '):return
    match = re.fullmatch(r'/skills\s+(install|save)\s+('+NAME+r')(?:\s+(.+))?',text,re.S)
    if not match:
        return 'Use /skills save name instructions or /skills install name.'
    if (request.get('permissions') not in ('Auto','Ask first','Allow offline checks') or
            request.get('scheduled_delivery') or request.get('pending_tool') or request.get('bot_schedule')):
        return 'Skill installation is disabled for this request.'
    action,name,body = match.groups()
    if name.lower() in RESERVED:return 'That command belongs to Tackhammer. Choose another name.'
    if ('skill',name) in catalog(root):
        return f'/{name} is already available. Its instructions are unchanged.'
    try:
        if action=='install':
            bundle=json.loads(Path(__file__).with_name('basic-skills.json').read_text())
            if body or name not in bundle or parse(bundle[name],'skill')[0]!=name:
                return 'Choose a bundled skill from '+', '.join(sorted(bundle))+'. Import local files in Settings → Skills.'
            source=bundle[name]
        else:
            if not body:return 'Add instructions after the skill name.'
            desc=' '.join(body.split())[:150]
            source=f'---\nname: {name}\ndescription: {desc}\n---\n{body}'
        save(source,'skill')
    except FileExistsError:
        return f'/{name} already exists. Check Settings → Skills to enable it.'
    except (ValueError,OSError) as error:
        return 'Could not install the skill. '+(str(error) if isinstance(error,ValueError) else 'Check the installation folder.')
    return f'Installed /{name}. Use it in any chat. Manage it in Settings → Skills.'


def resolve_command(request):
    """Resolve local instructions before general intent routing, leaving MCP commands alone."""
    if request.get('operation') not in ('chat','side') or request.get('mode')=='Literal':
        return
    text=(request.get('instruction') or '').strip()
    if not text.startswith(('/','$')):return
    if text=='/skills' or text.startswith('/skills '):
        return 'Skills',manage(request)
    if any(request.get(k) for k in ('scheduled_delivery','pending_tool','timer_candidate','handoffs','_goal')):return
    match=re.fullmatch(r'[/\$]('+NAME+r')(?:\s+(.*))?',text,re.S)
    if not match or match[1].lower() in RESERVED:return
    name=match[1]
    directory=HOME/'skills'/name
    if (directory/'.managed').exists():return
    item=catalog(request.get('root'),request.get('relative') or '').get(('skill',name))
    if item:return name,match[2] or item[1]
    if (directory/'SKILL.md.disabled').is_file():
        return 'Skills',f'/{name} is disabled. Enable it in Settings → Skills.'


def skill_history(request, name, task):
    """Don't let the command directory or an unrelated skill contaminate a fresh task."""
    scoped=dict(request)
    recall=re.search(r'(?i)\b(?:previous|above|earlier|last (?:reply|answer|message)|main chat|that (?:text|code|draft)|again|do the same|turn (?:it|this|that) into|from (?:it|this|that)|rewrite it|summarize (?:it|this|that))\b',task)
    for key in ('history','main_history'):
        if key not in request:continue
        turns=[]
        for turn in request[key] or []:
            raw=(turn.get('user') or '').strip()
            if raw.split(' ',1)[0] in ('/skills','/agents','/tools'):continue
            if not recall and re.match(r'^[/\$][a-zA-Z]',raw) and raw.split(' ',1)[0][1:]!=name:
                continue
            turns.append(turn)
        scoped[key]=turns
    return scoped
