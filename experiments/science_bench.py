"""Standalone process. Only patch benchmark-local cache classes and prefill schedule."""
import sys,random,time,json,statistics
import run
from inference import packed
from inference.collect import mx,load
from inference.prompts import TEST
from inference.metal_next_prefix import ReuseStream

def cases():
    for k in ['code','edit','copy']:
        yield k,TEST[k],36
    for i in [7,39,65]:
        rows='\n'.join(f'const cacheKey{j} = "{1201+31*j}";' for j in range(72))
        yield 'key'+str(i),rows+f'\nReturn only the numeric value of cacheKey{i}.',10

if __name__=='__main__':
    name=sys.argv[1]
    model,tok=load(name)
    base=run.bounded_prefill
    original=packed.Packed
    schedules={'current':(3,False,8),'async':(3,True,8),'six':(6,False,8),'kv4':(3,False,4)}
    def sample(job,q,n):
        interval,pipeline,bits=schedules[job]
        packed.Packed=type('Candidate',(original,),dict(storage_bits=bits))
        run.bounded_prefill=lambda model,tokens,cache,*args:base(model,tokens,cache,interval,pipelined=pipeline)
        mx.reset_peak_memory()
        result=run.generate(model,tok,q,'stream',n,prefix_stream=ReuseStream())
        result['answer']=tok.decode(result['ids'])
        return result
    for job in schedules:
        sample(job,'Write a greeting.',6)
    rng=random.Random(236)
    for trial in range(int(sys.argv[2])):
        for key,q,n in cases():
            order=list(schedules)
            rng.shuffle(order)
            for job in order:
                row=sample(job,q,n)
                print(json.dumps(dict(model=name,job=job,key=key,trial=trial,**row)),flush=True)
