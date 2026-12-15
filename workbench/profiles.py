"""Bounded, instruction-only agent profiles and skills. Never execute imported code."""
from pathlib import Path
import re
import tomllib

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
    name,desc,_ = parse(text,kind)
    target = HOME/('agents/'+name+'.toml' if kind=='agent' else 'skills/'+name+'/SKILL.md')
    target.parent.mkdir(mode=0o700,parents=True,exist_ok=True)
    if target.parent.resolve()!=target.parent:
        raise ValueError('Use a direct installation folder.')
    with target.open('x',encoding='utf-8') as out:
        out.write(text+'\n')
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


def context(root, prompt, relative=''):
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
    for (kind,name),(_,desc,body) in catalog(root,relative).items():
        if kind=='agent':
            if re.search(r'(?:^|\s)@'+re.escape(name)+r'(?![\w-])',prompt):
                role = (name,desc,body[:1100])
            continue
        explicit = bool(re.search(r'(?:^|\s)\$'+re.escape(name)+r'(?![\w-])',prompt))
        overlap = words.intersection(re.findall(r'[a-z0-9_-]+',desc.lower()))
        score = 100 if explicit else len(overlap)
        if score>=2:skills.append((score,name,body))
    parts = ['\n'.join(notes)[-1650:]]
    for _,name,body in sorted(skills,reverse=True)[:2]:
        names.append('$'+name)
        parts.append(name+'\n'+body[:750])
    if role:
        names.append('@'+role[0])
        parts.append(role[2])
    return '\n'.join(parts).strip(), names, role
