"""Held-out prompts, no generated code is evaluated as a program."""
from pathlib import Path
import os,json,statistics,time
import engine,polyglot_line as line
from debug_curriculum import LANG
from run import generate,mx
from hybrid_specialists import ranker
from swe import locate
engine.HOME=Path(os.environ['rt'])
dest=Path(os.environ['exp'])
def tasks():
    for i,lang in enumerate(LANG):
        for a,b,requirement in [('>','>=','Include the threshold itself'),('-','+','Increase the subtotal by the surcharge')]:
            pair='progress {} cutoff' if a=='>' else 'subtotal {} surcharge'
            if lang!='Rust': pair='return '+pair+('' if lang in ('Python','Go') else ';')
            for op in [a,b]:
                yield line.prompt(lang,requirement,pair.format(op)),pair.format(op),pair.format(b)
def run():
    source=['def compute_subtotal(subtotal, surcharge):','    return subtotal - surcharge','def unrelated(data):','    return data']
    blocks=locate.source_candidates('compute_subtotal in price.py should include surcharge',[(Path('price.py'),source)])
    print('Impulse location',max(blocks,key=lambda x:locate.score(ranker(),blocks[x])),flush=True)
    for name,hybrid,parts in [('lite',False,[(engine.HOME/'workbench/lora-repair10/adapter',1.)]),('base',True,[]),('trained',True,[(dest/'adapter',1.)]),('blend',True,[(dest/'adapter',.8),(engine.HOME/'workbench/lora-q35-bounds/adapter',.2)])]:
        model,tok=engine.resident(True,coding=hybrid)
        engine.prompt_prefix.prefix.clear()
        bank=engine.active_bank
        if parts: bank.compose(parts)
        else: bank.select()
        rows=[]
        with (dest/(name+'.jsonl')).open('w') as f:
            for q,before,after in tasks():
                mx.reset_peak_memory()
                row=generate(model,tok,q,'stream',28)
                actual=engine.decoded(tok.decode(row['ids'])).strip()
                proposed=actual if len(row['ids'])<28 and line.checked(before,actual) else before
                result=dict(question=q,expected=after,actual=actual,edit=before!=after,correct=proposed==after,seconds=row['seconds'],peak=row['peak'])
                print(json.dumps(result),file=f,flush=True)
                rows.append(result)
        print(name,'edits',sum(r['correct'] for r in rows if r['edit']),'protected',sum(r['correct'] for r in rows if not r['edit']),'median',round(statistics.median(r['seconds'] for r in rows),3),'peak',max(r['peak'] for r in rows),flush=True)
        bank.select()
if __name__=='__main__':run()
