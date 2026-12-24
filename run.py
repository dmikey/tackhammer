import argparse,json,time
from runtime_metrics import memory as sample_memory
from inference.collect import encode,mx,load,make_prompt_cache,trim_prompt_cache
from inference.lookup import Lookup
from inference.prompts import TEST, multiline_action
from inference.fused import fuse
from inference.planner import Plan
from inference.calibrate import precision,cache_for

def bounded_prefill(model,tokens,cache,interval=6,*,pipelined=False):
    # Avoid keeping the full prefill graph live at once.
    from mlx_lm.models.base import create_attention_mask
    m=model.model
    h=m.embed_tokens(tokens)
    mask=create_attention_mask(h,cache[0])
    for i,(layer,c) in enumerate(zip(m.layers,cache),1):
        h=layer(h,mask,c)
        if i%interval==0: (mx.async_eval if pipelined else mx.eval)(h)
    return m.norm(h)

# Cumulative across all model calls in one worker request, including retries.
# Count accepted tokens before the streaming callback can interrupt generation.
usage = [0, 0]
prompt_size = 0

def begin_decode(size):
    global prompt_size
    prompt_size = size
    usage[0] += size


def hybrid_generate(model, tok, ids, limit, emit, stop_line, start, stream, revision, sampler=None, on_prefill=None):
    from mlx_lm.generate import generate_step
    from inference.hybrid_prefix import HybridPrefill
    prefill = HybridPrefill(model, ids, stream, revision, stop_line)
    cache = prefill.cache
    out = []
    ready = None
    def progress(done, total):
        if on_prefill is not None:
            on_prefill(done, total)
        prefill.progress(done, total)

    for token, _ in generate_step(mx.array(ids[prefill.reused:]), model, prompt_cache=cache,
                                  prompt_progress_callback=progress, sampler=sampler,
                                  max_tokens=limit, prefill_step_size=prefill.step):
        if ready is None:
            ready = time.perf_counter()
            begin_decode(len(ids))
        if token in tok.eos_token_ids:
            break
        out.append(token)
        usage[1] += 1
        if emit and emit(out) is False:
            break
        if stop_line and '\n' in tok.decode([token]):
            if stop_line != 'action' or not multiline_action(tok.decode(out)):
                break
    end = time.perf_counter()
    ready = ready or end
    prefill.commit()
    return dict(prefix_reused=prefill.reused, prefill_step=prefill.step, mode='hybrid', prompt=len(ids), ttft_ms=(ready-start)*1000,
                tps=max(0,len(out)-1)/max(1e-9,end-ready), seconds=end-start, ids=out,
                proposed=0, accepted=0, calls=len(out), fp=0, bits=16, lengths=[],
                kv=sum(c.nbytes for c in cache), live=sample_memory(mx,'get_active_memory'), peak=sample_memory(mx,'get_peak_memory'))


def generate(model,tok,q,mode,limit,emit=None,policy=None,*,prefix_stream=None,prefix_revision=None,prompt_ids=None,stop_line=False,temperature=0.0,on_prefill=None):
    start=time.perf_counter()
    sampler=None
    if temperature:
        from mlx_lm.sample_utils import make_sampler
        if not 0 < temperature <= 1:
            raise ValueError("Invalid sampling temperature")
        sampler=make_sampler(temp=temperature,top_k=20,top_p=.90)
    ids=encode(tok,q) if prompt_ids is None else prompt_ids
    if getattr(model, 'model_type', None) == 'qwen3_5':
        return hybrid_generate(model, tok, ids, limit, emit, stop_line, start, prefix_stream, prefix_revision, sampler, on_prefill)
    plan=None
    if mode in ('joint','boost','compact','lean','packed','stream') or mode.startswith('fixed-'):
        plan=Plan(len(model.layers)==28,ids,mode)
    prefix_key=None
    reused=0
    if sampler is None and prefix_stream is not None and mode=='stream':
        first,cache,reused,prefix_key=prefix_stream.prefill(model,ids,plan,revision=prefix_revision)
    else:
        precision(model,plan.fp if plan else 0)
        cache=cache_for(model,16,plan.step) if plan else make_prompt_cache(model)
        if len(ids)>4096: raise ValueError('Demo supports up to 4096 prompt tokens')
        # Avoid computing the vocabulary projection for earlier prompt positions.
        chunk=128 if plan else len(ids)
        for pos in range(0,len(ids),chunk):
            tokens=mx.array([ids[pos:pos+chunk]])
            h=bounded_prefill(model,tokens,cache,3 if mode=="stream" else 6) if plan else model.model(tokens,cache=cache)
            if pos+chunk<len(ids): mx.eval(h)
            if mode=='stream' and pos==0:
                from inference.packed import Packed
                cache=[Packed(c) for c in cache]
                mx.eval([c.data for c in cache])
        if mode=='packed':
            from inference.packed import Packed
            cache=[Packed(c) for c in cache]
            mx.eval([c.data for c in cache])
        elif plan and plan.bits<16 and mode!='stream':
            cache=[c.to_quantized(bits=plan.bits) for c in cache]
            for c in cache: c.step=plan.step
            mx.eval([(c.keys,c.values) for c in cache])
        logits=model.model.embed_tokens.as_linear(h[:,-1:])
        first=(sampler(logits-mx.logsumexp(logits,axis=-1,keepdims=True)) if sampler else mx.argmax(logits,axis=-1)).item()
        del logits
        del h
    ready=time.perf_counter()
    begin_decode(len(ids))
    out=[]
    proposed=accepted=calls=0
    lookup=plan.prompt_index if plan and plan.prompt_index is not None else Lookup(ids)
    new=[first]
    while True:
        stop=False
        for t in new:
            if t in tok.eos_token_ids:
                stop=True
                break
            out.append(t)
            usage[1] += 1
            if stop_line and '\n' in tok.decode([t]):
                if stop_line=='action' and multiline_action(tok.decode(out)):
                    continue
                stop=True
                break
        if emit and emit(out) is False: break
        if stop or len(out)>=limit: break
        draft=[]
        if sampler is None and mode!='serial':
            lookup.extend(new)
            draft,x=lookup.propose()
            if plan:
                k=plan.choose(x,min(len(draft),limit-len(out)-1),len(ids)+len(out))
                draft=draft[:k]
            elif draft:
                if mode in ('adaptive','margin'):
                    if policy(x)<=(0.25 if mode=='margin' else 0): draft=[]
                elif mode=='rule':
                    if x[0]<3: draft=[]
                else:
                    draft=draft[:int(mode)]
            draft=draft[:limit-len(out)-1]
        proposed+=len(draft)
        logits=model(mx.array([[out[-1],*draft]]),cache=cache)
        predictions=([sampler(logits[:,-1,:]-mx.logsumexp(logits[:,-1,:],axis=-1,keepdims=True)).item()]
                     if sampler else mx.argmax(logits,axis=-1).tolist()[0])
        del logits  # Drop the full vocabulary before scheduling another draft.
        calls+=1
        n=0
        for a,b in zip(draft,predictions):
            if a!=b: break
            n+=1
        accepted+=n
        if n<len(draft):
            if trim_prompt_cache(cache,len(draft)-n)!=len(draft)-n:
                raise RuntimeError('Invalid KV rollback')
        new=predictions[:n+1]
    end=time.perf_counter()
    if prefix_key is not None:
        prefix_stream.retain(prefix_key,ids,cache)
    return dict(prefix_reused=reused,mode=mode,prompt=len(ids),ttft_ms=(ready-start)*1000,
                tps=max(0,len(out)-1)/(end-ready),seconds=end-start,ids=out,
                proposed=proposed,accepted=accepted,calls=calls,
                fp=plan.fp if plan else 0,bits=plan.bits if plan else 16,
                lengths=plan.counts if plan else [],kv=sum(c.nbytes for c in cache),
                live=sample_memory(mx,'get_active_memory'),peak=sample_memory(mx,'get_peak_memory'))

def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('prompt',nargs='?')
    parser.add_argument('--fast',action='store_true')
    parser.add_argument('--adapter',help='Directory with MLX LoRA files')
    parser.add_argument('--chat',action='store_true')
    parser.add_argument('--modes',help='Default stream for chat or a prompt, serial,rule,7 for a benchmark')
    parser.add_argument('--tokens',type=int,default=96)
    parser.add_argument('--rounds',type=int,default=1)
    parser.add_argument('--fuse',choices=['metal','mlx'])
    parser.add_argument('--output',default='bench.jsonl')
    a=parser.parse_args()
    modes=(a.modes or ('stream' if a.prompt or a.chat else 'serial,rule,7')).split(',')
    if min(a.tokens,a.rounds)<1 or any(not m.startswith('fixed-') and m not in ['joint','boost','compact','lean','packed','stream','serial','adaptive','margin','rule',*map(str,range(1,8))] for m in modes):
        parser.error('Use positive tokens and rounds. Modes are joint, boost, compact, lean, packed, stream, fixed-FP-KV-DRAFT, serial, rule, adaptive, margin or 1 through 7.')
    policy=None
    if 'adaptive' in modes or 'margin' in modes:
        from inference.policy import predict
        policy=predict
    model,tok=load('model-fast' if a.fast else 'model')
    if a.fuse:
        fuse(model)
        for l in model.layers: l.mlp.metal=a.fuse=='metal'
    bank=None
    if a.adapter:
        if a.fuse: parser.error('Adapter assembly requires the original projection names')
        from inference.adapter_bank import AdapterBank
        bank=AdapterBank(model)
        bank.select(a.adapter)
    messages=[]
    while a.prompt or a.chat:
        if a.chat:
            try: line=input('You> ').strip()
            except (EOFError,KeyboardInterrupt): break
            if line in ('/exit','/quit'): break
            if line=='/base' or line.startswith('/adapter '):
                if a.fuse:
                    print('Restart without --fuse to switch adapters.')
                    continue
                if bank is None:
                    from inference.adapter_bank import AdapterBank
                    bank=AdapterBank(model)
                try:
                    size=bank.select(None if line=='/base' else line.split(maxsplit=1)[1])
                except (ValueError,TypeError,OSError,RuntimeError,KeyError) as err:
                    print('Adapter unchanged.',err)
                    continue
                messages.clear()
                print('Loaded',bank.active or 'base',f'({size/1e6:.2f} MB adapter). History cleared.')
                continue
            if line=='/clear':
                messages.clear()
                continue
            if not line: continue
            messages.append(dict(role='user',content=line))
            while len(messages)>1 and len(encode(tok,messages))>4096: del messages[:2]
            if len(encode(tok,messages))>4096:
                print('Please shorten the prompt to 4096 tokens.')
                messages.pop()
                continue
        
        shown=0
        def stream(ids):
            nonlocal shown
            s=tok.decode(ids)
            if not s.endswith('�'):
                print(s[shown:],end='',flush=True)
                shown=len(s)
        result=generate(model,tok,messages or a.prompt,modes[0],a.tokens,stream,policy)
        print(f"\n{result['tps']:.2f} tok/s, first token {result['ttft_ms']:.0f} ms")
        if not a.chat: return
        messages.append(dict(role='assistant',content=tok.decode(result['ids'])))
    if a.chat: return
    generate(model,tok,"Explain the seasons.",'serial',12)
    with open(a.output,'w') as file:
        for r in range(a.rounds):
            for i,(case,prompt) in enumerate(TEST.items()):
                shift=(r+i)%len(modes)
                for mode in modes[shift:]+modes[:shift]:
                    mx.reset_peak_memory()
                    row=generate(model,tok,prompt,mode,a.tokens,policy=policy)
                    row.update(case=case,trial=r)
                    print(json.dumps(row),file=file,flush=True)
                    print(case,mode,round(row['tps'],2),round(row['ttft_ms']),row['accepted'],row['proposed'],flush=True)
    print('MLX peak GB',mx.get_peak_memory()/1e9)
if __name__=='__main__': main()
