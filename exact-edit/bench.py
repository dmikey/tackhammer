"""Paired warm generation. This suite measures literal edits."""
import argparse,csv,gc,json,sys
from pathlib import Path
ROOT=Path(__file__).resolve().parent
sys.path.insert(0,str(ROOT.parent))
from run import generate,load,mx
from inference.adapter_bank import AdapterBank

def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('model',choices=['adapter','small','large'])
    parser.add_argument('split',choices=['router','heldout'])
    parser.add_argument('--limit',type=int,default=48)
    options=parser.parse_args()
    model,tok=load('model' if options.model=='large' else 'model-fast')
    if options.model=='adapter':
        AdapterBank(model).select(ROOT/'adapter')
    generate(model,tok,'Copy exactly: hello','stream',8)
    items=[json.loads(l) for l in (ROOT/f'{options.split}.jsonl').read_text().splitlines()]
    with (ROOT/f'{options.split}-{options.model}.jsonl').open('w') as out:
        for item in items[:options.limit]:
            gc.collect()
            mx.reset_peak_memory()
            row=generate(model,tok,item['prompt'],'stream',112)
            answer=tok.decode(row.pop('ids'))
            row.update(case=item['case'],exact=answer==item['answer'],text=answer)
            print(json.dumps(row),file=out,flush=True)

if __name__=='__main__':
    main()
