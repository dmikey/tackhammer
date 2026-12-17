"""Compare the same requests on base, single, and source-routed stacked adapters."""
from pathlib import Path
import os, ast, json, time
from collections import Counter
import engine, numbered, sys
if '--balanced' in sys.argv:import numbered_v2 as numbered
from run import generate,mx

def compare(output,target):
    if output==target:return True
    if '|' not in output or '|' not in target:return False
    def parse(s):
        n,code=s.split('|',1)
        return n,ast.dump(ast.parse(code+(' pass' if code.endswith(':') else '')))
    try:return parse(output)==parse(target)
    except (SyntaxError,ValueError):return False

def route(prompt):
    line=prompt.split('\n')[-1].split('|',1)[1]
    if line.startswith(('if len(', 'for i in range(')) or '[0] is None' in line or ' limit:' in line:return 'bounds'
    if line.startswith(('return list(','return set(','yield ','return max(','return sum(')):return 'collections'

def novel():
    for i,(goal,source,target) in enumerate([
        ('Only accept strictly positive balances','if balance >= 0:','if balance > 0:'),
        ('Include customers who are exactly at the minimum','if age > minimum:','if age >= minimum:'),
        ('Allow all values including zero','if available > 0:','if available >= 0:'),
        ('Convert the iterator to a list','return tuple(choices)','return list(choices)'),
        ('Return the last response','return replies[0]','return replies[-1]'),
        ('Convert the title to lowercase','return title.upper()','return title.lower()'),
        ('Remove whitespace from the end only','return description.strip()','return description.rstrip()'),
        ('Count all records','return sum(logs)','return len(logs)'),
        ('Never mutate the original mapping','yield lookup','yield lookup.copy()'),
        ('Pick the smallest observation','return max(observations)','return min(observations)'),
        ('Order from low to high','return sorted(metrics, reverse=True)','return sorted(metrics)'),
        ('Keep None as an explicit sentinel','if response:','if response is not None:')],30):
        yield 'novel','novel',numbered.prompt(goal,i,source),f'{i}|{target}'
        yield 'novel_correct','novel',numbered.prompt(goal,i,target),'SKIP'

if __name__=='__main__':
    engine.HOME=Path(os.environ['rt'])
    root=Path(os.environ['dst'])
    model,tok=engine.resident(True,coding=True)
    assert model.model_type=='qwen3_5'
    examples=list(numbered.rows(['sensors','ratings'],2))+list(novel())
    examples.sort(key=lambda r:route(r[2]) or '')
    for mode in ['base','single','pair']:
        prev='init'
        good=Counter();totals=Counter();mx.reset_peak_memory()
        start=time.monotonic()
        with (root/(mode+'.jsonl')).open('w') as f:
            for tag,_,q,target in examples:
                aux=route(q) if mode=='pair' else None
                if mode!='base' and prev!=aux:
                    parts=[(root/'adapter',1.)]
                    if aux:parts.append((engine.HOME/'workbench'/('lora-q35-'+aux)/'adapter',.18))
                    engine.active_bank.compose(parts)
                    engine.prompt_prefix.prefix.clear()
                    prev=aux
                row=generate(model,tok,q,'stream',40,stop_line=True)
                text=engine.decoded(tok.decode(row['ids'])).strip()
                ok=len(row['ids'])<40 and compare(text,target)
                good[tag]+=int(ok);totals[tag]+=1
                print(json.dumps([tag,aux,q,target,text,ok]),file=f)
            print(mode,dict(good),dict(totals),round(time.monotonic()-start,2),round(mx.get_peak_memory()/1e6,1),flush=True)
