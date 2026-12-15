"""Deterministic literal edit examples with separate seeds and held-out layouts."""
import json
import random
from pathlib import Path

ROOT = Path(__file__).resolve().parent
LAYOUTS = (
    'id={id}; owner={name}; region={tag}; count={count}',
    '{id} | {name} | region {tag} | {count}',
    '<row id="{id}" owner="{name}" region="{tag}" count="{count}"/>',
    'account-{id} / {name} / territory:{tag} / units:{count}',
    '({id}) {name} :: {tag} :: units {count}',
    '{name},{id},region={tag},count={count}',
)
TAGS = ('west', 'north', 'south', 'blue', 'red', 'green')
NAMES = ('Avery', 'Morgan', 'Casey', 'Quinn', 'Parker', 'Taylor', 'Reese')

def cases(seed, count, layouts, offset):
    rng = random.Random(seed)
    for index in range(count):
        layout_index = layouts[index % len(layouts)]
        layout = LAYOUTS[layout_index]
        kind = (index // len(layouts)) % 4
        size = rng.choice((1,2,3,4))
        old,new,other = rng.sample(TAGS,3)
        records = [dict(id=rng.randrange(1000,9999),name=rng.choice(NAMES),
                        tag=rng.choice((old,other)), count=rng.randrange(10,99)) for _ in range(size)]
        lines = [layout.format(**record) for record in records]
        selected = rng.randrange(size)
        if kind == 0:
            instruction = f'Replace every literal occurrence of "{old}" with "{new}".'
            expected = [line.replace(old,new) for line in lines]
        elif kind == 1:
            value = rng.randrange(100,200)
            instruction = f'On line {selected+1} only, replace "{records[selected]["count"]}" at the end of the count field with "{value}".'
            expected = lines.copy()
            record = dict(records[selected],count=value)
            expected[selected] = layout.format(**record)
        elif kind == 2:
            instruction = f'Replace every literal "{old}" with "{new}", and every literal "{other}" with "{old}". Apply both substitutions to the original text.'
            expected = [layout.format(**dict(record,tag={old:new,other:old}[record["tag"]])) for record in records]
        else:
            instruction = f'Replace "{new}" with "{old}" wherever it occurs. If it is absent, copy the input exactly.'
            expected = lines
        source = '\n'.join(lines)
        prompt = instruction + ' Preserve every other character and line break. Return only the edited text.\n\n' + source
        features = dict(lines=size, source_chars=len(source), operations=2 if kind==2 else 1,
                        scoped=int(kind==1), missing=int(kind==3), target_hits=sum(line.count(old) for line in lines) if kind in (0,2) else int(kind==1))
        yield dict(case=offset+index,kind=kind,layout=layout_index,prompt=prompt,answer='\n'.join(expected),features=features)

def messages(item):
    return dict(messages=[dict(role='user',content=item['prompt']),dict(role='assistant',content=item['answer'])])

if __name__ == '__main__':
    for name,seed,n,layouts,offset in [
        ('train',42,480,(0,1,2,3),0),('valid',314,48,(0,1,2,3),1000),
        ('router',673,96,(0,1,2,3,4,5),2000),('test',890,48,(0,1,2,3,4,5),3000)]:
        rows = list(cases(seed,n,layouts,offset))
        with (ROOT/f'{name}.jsonl').open('w') as output:
            for row in rows:
                print(json.dumps(messages(row) if name in ('train','valid') else row),file=output)
