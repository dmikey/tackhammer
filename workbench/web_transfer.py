"""Measure normalized web prompts without deterministic fallback, including a second slice."""
from collections import Counter
import json
from web_specialist import examples, normalize, prompt, scope


def transfer():
    for name in ('shoppingCart','activeTeam','stockLevel','releaseNotes'):
        for variant in ('ghost','link','outline','secondary'):
            yield 'shadcn/ui',f'<Button variant="default">{name}</Button>',f'Make the button {variant}',f'<Button variant="{variant}">{name}</Button>'
        for seconds in (15,45,90):
            line=f"const {name} = useQuery({{ queryKey: ['{name}'], queryFn: loadItems, staleTime: 0 }});"
            yield 'TanStack Query',line,f'Please keep the query fresh for {seconds} seconds',line.replace('Time: 0',f'Time: {seconds*1000}')
        yield 'Node.js',f'const {name} = await readFile({name}Path);','Use UTF-8 for the file',f"const {name} = await readFile({name}Path, 'utf8');"
        yield 'Node.js',f'await mkdir({name}Dir, {{ recursive: false }});','Turn on recursive directory creation',f'await mkdir({name}Dir, {{ recursive: true }});'
        yield 'React',f'const [{name}, setValue] = useState(false);','Set initial state to true',f'const [{name}, setValue] = useState(true);'
        yield 'CSS',f'.{name} {{ display: flex; align-items: center; }}','Change align-items to stretch',f'.{name} {{ display: flex; align-items: stretch; }}'
        yield 'Tailwind CSS',f'<div className="flex items-start gap-4">{{{name}}}</div>','Set items alignment to center',f'<div className="flex items-center gap-4">{{{name}}}</div>'


if __name__=='__main__':
    import engine
    from run import generate
    model,tok=engine.resident(True,adapter='web')
    for split,rows in [('development',examples('test')),('transfer',transfer())]:
        counts=Counter()
        for stack,line,goal,target in rows:
            assert scope(line,goal,'a.css' if stack=='CSS' else 'a.tsx')==(stack,line,0,target),goal
            row=generate(model,tok,prompt(stack,line,normalize(goal)),'stream',64)
            output=tok.decode(row['ids']).strip()
            counts['total']+=1
            if output==target:
                counts['exact']+=1
            else:
                counts[stack+' miss']+=1
        print(split,json.dumps(counts),flush=True)
