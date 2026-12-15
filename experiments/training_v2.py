import csv,json
from inference.lookup import Lookup,FEATURES

def fast_traces():
    from inference.collect import load,mx,TRAIN,encode,make_prompt_cache
    model,tok=load('model-fast')
    with open('fast-traces.jsonl','w') as f:
        for prompt in TRAIN:
            cache=make_prompt_cache(model)
            ids=encode(tok,prompt)
            out=[]
            seq=mx.array([ids])
            for _ in range(96):
                seq=mx.argmax(model(seq,cache=cache)[:,-1,:],axis=-1,keepdims=True)
                t=seq.item()
                if t in tok.eos_token_ids: break
                out.append(t)
            print(json.dumps([ids,out]),file=f,flush=True)

def build():
    with open('experiments/data/lengths.csv','w') as f:
        writer=csv.writer(f)
        writer.writerow(['prompt_group','small',*FEATURES,'draft','accepted'])
        for small,path in enumerate(['traces.jsonl','fast-traces.jsonl']):
            for group,line in enumerate(open(path)):
                ids,out=json.loads(line)
                s=Lookup(ids)
                for i,t in enumerate(out):
                    s.extend([t])
                    draft,x=s.propose()
                    if len(out)-i<=7 or not draft: continue
                    for size in (1,3,7):
                        if len(draft)<size: continue
                        n=0
                        for a,b in zip(draft[:size],out[i+1:]):
                            if a!=b: break
                            n+=1
                        writer.writerow([group,small,*x,size,n])

if __name__=='__main__':
    fast_traces()
    build()
