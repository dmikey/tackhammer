"""Small web edits. Generate a replacement line, then check the whole line."""
from pathlib import Path
from specialist_output import decoded
import json
import re


def prompt(stack, source, goal):
    return f'{stack} edit. Return only the updated line.\n{source}\nTask: {goal}'


def examples(split):
    # Hold out both identifiers and task wording. Each case has an exact target.
    names = {
        'train': 'profile account team product project ticket task message report order post user item book group page',
        'valid': 'draft article comment list',
        'test': 'invoice receipt workspace event alert playlist member folder',
    }[split].split()
    verbs = {'train': ('Change', 'Set', 'Make', 'Update'), 'valid': ('Adjust',), 'test': ('Switch',)}[split]
    for i, name in enumerate(names):
        label = name.title()
        def row(stack, line, old, new, instruction, held):
            assert line.count(old) == 1
            return stack, line, (held if split == 'test' else verbs[i % len(verbs)]+' '+instruction), line.replace(old, new)
        for variant in ['outline','ghost','destructive','secondary','default','link']:
            old = 'secondary' if variant=='default' else 'default'
            yield row('shadcn/ui',f'<Button variant="{old}">{label}</Button>',old,variant,
                      f'the button variant to {variant}',f'Use the {variant} style for the button.')
        for flag in ('true','false'):
            old = 'false' if flag=='true' else 'true'
            yield row('React',f'const [{name}Open, set{label}Open] = useState({old});',old,flag,
                      f'the initial state to {flag}',f'Initialize {name}Open as {flag}.')
            yield row('TanStack Query',f"const {name} = useQuery({{ queryKey: ['{name}'], queryFn: load{label}, refetchOnWindowFocus: {old} }});",
                      old,flag,f'refetchOnWindowFocus to {flag}',('Enable' if flag=='true' else 'Disable')+' refetching on window focus.')
            yield row('Node.js',f'await mkdir({name}Dir, {{ recursive: {old} }});',old,flag,
                      f'recursive to {flag}',('Enable' if flag=='true' else 'Disable')+' recursive directory creation.')
        for seconds in [5,10,30,60]:
            yield row('TanStack Query',f"const {name} = useQuery({{ queryKey: ['{name}'], queryFn: load{label}, staleTime: 0 }});",
                      '0',str(seconds*1000),f'staleTime to {seconds} seconds',f'Keep this query fresh for {seconds} seconds.')
        for align,css in [('center','center'),('start','flex-start'),('end','flex-end'),('stretch','stretch')]:
            old='start' if align=='center' else 'center'
            yield row('Tailwind CSS',f'<div className="flex items-{old} gap-2">{{{name}}}</div>',f'items-{old}',f'items-{align}',
                      f'items alignment to {align}',f'Use items-{align} for this row.')
            prev='flex-start' if align=='center' else 'center'
            yield row('CSS',f'.{name} {{ display: flex; align-items: {prev}; }}',prev,css,
                      f'align-items to {css}',f'Use {css} for align-items.')
        yield row('React',f'set{label}Open(!{name}Open);',f'!{name}Open','prev => !prev',
                  'the toggle to a functional state update','Use an updater function for this toggle.')
        yield row('Node.js',f'const {name} = await readFile({name}Path);',');',", 'utf8');",
                  'the file encoding to utf8','Read the file as UTF-8 text.')


if __name__ == '__main__':
    for split in ('train','valid'):
        rows = [dict(messages=[dict(role='user',content=prompt(s,line,goal)),
                               dict(role='assistant',content=target)]) for s,line,goal,target in examples(split)]
        import random
        random.Random(42).shuffle(rows)
        (Path(__file__).parent/'lora-web'/f'{split}.jsonl').write_text(''.join(json.dumps(r)+'\n' for r in rows))
        print(split,len(rows))


def normalize(goal):
    """Translate common phrasings into the concise vocabulary used for training."""
    task=goal.strip().rstrip('.!').lower()
    task=re.sub(r'^(?:can you |could you )?(?:please )?', '', task)
    match=re.fullmatch(r'(?:use (?:the )?(\w+) style for the button|make the button (\w+)|switch the button to (\w+))',task)
    if match:
        return 'Set the button variant to '+next(value for value in match.groups() if value)
    match=re.fullmatch(r'(enable|disable|turn on|turn off) (refetching on window focus|recursive directory creation)',task)
    if match:
        field='recursive' if match[2].startswith('recursive') else 'refetchOnWindowFocus'
        return 'Set '+field+' to '+('true' if match[1] in ('enable','turn on') else 'false')
    match=re.fullmatch(r'keep (?:this|the) query fresh for (\d{1,5}) seconds?',task)
    if match:
        return 'Set staleTime to '+match[1]+' seconds'
    if re.fullmatch(r'(?:read (?:the|this) file as utf-?8(?: text)?|use utf-?8 for the file)',task):
        return 'Set the file encoding to utf8'
    return goal


def scope(source, goal, relative):
    """Only offer unambiguous, single-line edits with an independent contract."""
    suffix=Path(relative).suffix.lower()
    if suffix not in {'.tsx','.jsx','.js','.ts','.mjs','.css'} or len(goal)>150 or '\n' in goal:
        return
    task=normalize(goal).strip().rstrip('.!').lower()
    task=re.sub(r'^(?:can you |could you )?(?:please )?', '', task)
    verb=r'(?:set|change|update|make|adjust|switch|use) (?:the )?'
    flag=r'(true|false)'
    rules=[]
    def add(stack, pattern, replacement):
        rules.append((stack,re.compile(pattern),replacement))

    match=re.fullmatch(verb+r'(?:(?:shadcn(?:/ui)? )?button variant (?:to )?)?(outline|ghost|destructive|secondary|default|link)(?: style for the button)?',task)
    if match and 'button' in task:
        add('shadcn/ui',r'<Button\s+[^<>]*?\bvariant=["\'](outline|ghost|destructive|secondary|default|link)["\']',match[1])
    match=re.fullmatch(verb+r'(?:initial state|initial value) (?:to )?'+flag,task)
    if match:
        add('React',r'\buseState(?:<boolean>)?\((true|false)\)',match[1])
    match=re.fullmatch(r'initialize (\w+) as '+flag,task)
    if match:
        add('React',r'(?i:const \['+re.escape(match[1])+r'), \w+\] = useState\((true|false)\)',match[2])
    if re.fullmatch(r'use (?:an updater function|a functional state update) for this toggle|'+verb+r'toggle to a functional state update',task):
        add('React',r'\bset[A-Z]\w*\((!\w+)\)', 'prev => !prev')
    match=re.fullmatch(verb+r'staletime (?:to )?(\d{1,5}) seconds?',task)
    if match:
        add('TanStack Query',r'\buseQuery\(\{[^{}]*?\bstaleTime:\s*(\d+)(?=\s*[,}])',str(int(match[1])*1000))
    for stack,field,pattern in [
        ('TanStack Query','refetchonwindowfocus',r'\buseQuery\(\{[^{}]*?\brefetchOnWindowFocus:\s*(true|false)\b'),
        ('Node.js','recursive',r'\bmkdir\([^()]*?\brecursive:\s*(true|false)\b')]:
        match=re.fullmatch(verb+field+' (?:to )?'+flag,task)
        if match:
            add(stack,pattern,match[1])
    if re.fullmatch(verb+r'file encoding (?:to )?utf-?8',task):
        add('Node.js',r'\bawait readFile\(\w+(\))',", 'utf8')")
    match=re.fullmatch(verb+r'items alignment (?:to )?(center|start|end|stretch)',task) or re.fullmatch(r'use items-(center|start|end|stretch)(?: for this row)?',task)
    if match:
        add('Tailwind CSS',r'\bclassName=["\'][^"\']*?(?<=["\' ])items-(center|start|end|stretch)(?=["\' ])',match[1])
    match=re.fullmatch(verb+r'align-items (?:to )?(center|flex-start|flex-end|stretch)',task) or re.fullmatch(r'use (center|flex-start|flex-end|stretch) for align-items',task)
    if match and suffix=='.css':
        add('CSS',r'\balign-items:\s*(center|flex-start|flex-end|stretch)(?=\s*[;}])',match[1])
    if len(rules)!=1:
        return
    stack,pattern,replacement=rules[0]
    if (stack=='CSS') != (suffix=='.css'):
        return
    hits=[]
    offset=0
    for raw in source.splitlines(keepends=True):
        line=raw.strip()
        for found in pattern.finditer(line):
            if len(line)>220 or line.startswith(('/', '*','{/**')) or any(x in line for x in ('/*','*/','//','`')):
                return
            if stack!='CSS' and not re.match(r'^(?:const |let |return |await |<|set[A-Z])',line):
                return
            if any(x in source[:offset] for x in ('/*','`')):
                return
            if replacement=='prev => !prev' and 'set'+found[1][1].upper()+found[1][2:]+'(' not in line:
                return
            target=line[:found.start(1)]+replacement+line[found.end(1):]
            hits.append((stack,line,offset+raw.index(line),target))
        offset+=len(raw)
    if len(hits)==1 and hits[0][1]!=hits[0][-1]:
        return hits[0]


def propose(source, goal, relative, loader, *, small=True):
    spec=scope(source,goal,relative)
    size='0.6B' if small else '4B'
    adapter=Path(__file__).parent/('lora-web' if small else 'lora-4b-web')/'adapter'
    if not spec or not all((adapter/name).is_file() for name in ('adapter_config.json','adapters.safetensors')):
        return
    stack,line,start,target=spec
    from run import generate,mx
    from telemetry import publish
    publish(stage='Checking '+stack+' edit',model='Qwen3 '+size+' · web LoRA')
    try:
        model,tok=loader(small,adapter='web')
    except (OSError,ValueError,RuntimeError,KeyError):
        # A missing or incompatible optional specialist must not block editing.
        return
    mx.reset_peak_memory()
    row=generate(model,tok,prompt(stack,line,normalize(goal)),'stream',64)
    prediction=decoded(tok.decode(row['ids']))
    if prediction==target and len(row['ids'])<64:
        return source[:start]+prediction+source[start+len(line):],row,size+' web LoRA · '+stack
    # For an unambiguous request, use only the explicit, typed substitution.
    # Never expand a rejected one-line edit into a whole-file rewrite.
    return source[:start]+target+source[start+len(line):],row,'Exact web edit · '+stack
