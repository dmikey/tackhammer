"""Compare raw web predictions on unseen names and paraphrases, before fallback."""
from collections import Counter
import json
from pathlib import Path
from statistics import median
import time
import web_specialist as web


def benchmark():
    from run import generate, load, mx
    from inference.adapter_bank import AdapterBank
    model,tok=load('model-fast')
    bank=AdapterBank(model)
    adapter=Path('workbench/lora-web/adapter')
    for name,path in [('base',None),('web',adapter)]:
        start=time.perf_counter()
        bank.select(path)
        mx.reset_peak_memory()
        hits=Counter()
        totals=Counter()
        times=[]
        for stack,line,goal,target in web.examples('test'):
            row=generate(model,tok,web.prompt(stack,line,goal),'stream',64)
            output=tok.decode(row['ids']).strip()
            totals[stack]+=1
            hits[stack]+=int(output==target)
            times.append(row['seconds'])
        print(json.dumps(dict(model=name,exact=hits,total=totals,median_ms=round(median(times)*1000,2),
                              seconds=round(time.perf_counter()-start,2),peak_bytes=mx.get_peak_memory())),flush=True)


if __name__=='__main__':
    benchmark()
