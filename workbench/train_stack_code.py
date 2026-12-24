"""Generate runnable Node and TypeScript examples, with a held-out task family."""
from pathlib import Path
import json, random, subprocess, sys, tempfile

def examples():
    for i, noun in enumerate(('order','ticket','account','project','invoice','profile','report','job')):
        cap=noun.title()
        yield 'cache',f'Implement {noun}Key(tenant, id) as an unambiguous JavaScript query key array for tenant-scoped {noun} details.', f"""export function {noun}Key(tenant, id) {{
  return ['{noun}', tenant, id];
}}""",f"""assert.deepEqual({noun}Key('a','b'), ['{noun}','a','b']);
assert.notDeepEqual({noun}Key('a:b','c'), {noun}Key('a','b:c'));"""
        yield 'race',f'Write a JavaScript make{cap}Loader(fetchOne, commit) returning an async id callback. Only the newest {noun} response may commit.',f"""export function make{cap}Loader(fetchOne, commit) {{
  let generation = 0;
  return async (id) => {{
    const current = ++generation;
    const value = await fetchOne(id);
    if (generation === current) commit(value);
  }};
}}""",f"""const seen = [];
const slow = Promise.withResolvers();
const load = make{cap}Loader(id => id === 1 ? slow.promise : Promise.resolve(id), x => seen.push(x));
const old = load(1);
await load(2);
slow.resolve(1);
await old;
assert.deepEqual(seen,[2]);"""
        yield 'validation',f'Write a TypeScript parse{cap}Id(value: unknown) function. Only accept nonempty trimmed strings, throw TypeError otherwise.',f"""export function parse{cap}Id(value: unknown): string {{
  if (typeof value !== 'string' || !value.trim()) {{
    throw new TypeError('Invalid {noun} id');
  }}
  return value.trim();
}}""",f"""for(const value of [null,undefined,3,'   ',{{}}]) assert.throws(()=>parse{cap}Id(value), TypeError);
assert.equal(parse{cap}Id(' x '),'x');"""
        yield 'cli',f'Write a Node ES module with main(args, print) for {noun} lookup. Print usage on missing input, otherwise print the id. No import side effects.',f"""export function main(args, print) {{
  const [id] = args;
  if (!id) {{
    print('Usage: {noun} <id>');
    return;
  }}
  print(id);
}}""","""const lines=[];
main([], s=>lines.push(s));
main(['42'], s=>lines.push(s));
assert.equal(lines.length,2);
assert.match(lines[0],/usage/i);
assert.equal(lines[1],'42');"""
        yield 'sql',f'Write {noun}ById(tenant, id) returning a node-postgres query config to select only the {noun} id from {noun}s scoped to tenant_id. Bind both inputs.',f"""export function {noun}ById(tenant, id) {{
  return {{
    text: 'SELECT id FROM {noun}s WHERE tenant_id = $1 AND id = $2',
    values: [tenant, id]
  }};
}}""",f"""const q={noun}ById('private','a:b');
assert.deepEqual(q.values,['private','a:b']);
assert.equal(q.text,'SELECT id FROM {noun}s WHERE tenant_id = $1 AND id = $2');"""
        yield 'union',f'Model {cap}Result in TypeScript as a discriminated union of loading, ready with id, failed with message. Implement label(result) returning Loading, id, or message.',f"""export type {cap}Result =
  | {{ kind: 'loading' }}
  | {{ kind: 'ready'; id: string }}
  | {{ kind: 'failed'; message: string }};

export function label(result: {cap}Result): string {{
  switch (result.kind) {{
    case 'loading': return 'Loading';
    case 'ready': return result.id;
    case 'failed': return result.message;
    default: {{
      const unreachable: never = result;
      throw new Error('Unknown state');
    }}
  }}
}}""","""assert.equal(label({kind:'loading'}),'Loading');
assert.equal(label({kind:'ready',id:'42'}),'42');
assert.equal(label({kind:'failed',message:'offline'}),'offline');"""
        yield 'cleanup',f'Write JavaScript with{cap}Connection(pool, work) that awaits work with a checked out connection and always releases it.',f"""export async function with{cap}Connection(pool, work) {{
  const connection = await pool.connect();
  try {{
    return await work(connection);
  }} finally {{
    connection.release();
  }}
}}""",f"""let releases=0;
const pool={{connect:async()=>({{release:()=>releases++}})}};
assert.equal(await with{cap}Connection(pool, async()=>7),7);
await assert.rejects(with{cap}Connection(pool,async()=>{{throw Error('failed')}}));
assert.equal(releases,2);"""

def generate(path):
    path.mkdir(parents=True,exist_ok=True)
    data={'train':[],'valid':[]}
    with tempfile.TemporaryDirectory() as tmp:
        tmp=str(Path(tmp).resolve())
        file=Path(tmp)/'case.mts'
        for group,brief,answer,test in examples():
            file.write_text("import assert from 'node:assert/strict';\n"+answer+'\n'+test)
            subprocess.run(['node','--permission','--allow-fs-read='+tmp,str(file)],check=True,timeout=6)
            split='valid' if group=='cleanup' else 'train'
            data[split].append(dict(messages=[dict(role='user',content=brief+' Return source only.'),dict(role='assistant',content=answer)]))
    for split,rows in data.items():
        random.Random(42).shuffle(rows)
        (path/(split+'.jsonl')).write_text(''.join(json.dumps(row)+'\n' for row in rows))
        print(split,len(rows))
if __name__=='__main__':generate(Path(sys.argv[1]))
