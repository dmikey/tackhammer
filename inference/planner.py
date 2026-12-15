"""Offline cost-based planning. Impulse predicts accepted prefixes, not GPU time."""
import json,math
from pathlib import Path
from functools import lru_cache
from inference.lookup import Lookup,FEATURES

ROOT=Path(__file__).resolve().parent
NAMES=['small',*FEATURES,'draft']

@lru_cache(maxsize=6)
def tree(small,k):
    # Fold the two constant features once per model and draft width.
    # Other splits address the lookup vector directly, without a row copy.
    def indexed(node):
        if 'feature' not in node:
            return min(k,max(0,node['value']))
        feature, threshold = node['feature'], node['threshold']
        if feature in ('small','draft'):
            value = small if feature=='small' else k
            return indexed(node['le'] if value<=threshold else node['gt'])
        return (FEATURES.index(feature),threshold,indexed(node['le']),indexed(node['gt']))
    return indexed(json.loads((ROOT/'length-schema.json').read_text())['policy']['tree'])

def expected(small,x,k):
    node=tree(small,k)
    while isinstance(node,tuple):
        index,threshold,left,right=node
        node=left if x[index]<=threshold else right
    return node

@lru_cache(None)
def tables(small):
    path='model-fast-cost.jsonl' if small else 'model-cost.jsonl'
    return {(r['fp'],r['bits'],r['n']):{int(w)-1:c for w,c in r['cost'].items()}
            for r in map(json.loads,(ROOT/path).read_text().splitlines())}

class Plan:
    def __init__(self,small,ids,mode):
        self.prompt_index=None
        self.small=small
        self.mode=mode
        self.counts=[0]*8
        self.fp,self.bits,self.fixed=0,16,None
        self.step=32 if mode in ('lean','packed','stream') else 64
        if mode.startswith('fixed-'):
            _,fp,bits,k=mode.split('-')
            self.fp,self.bits,self.fixed=map(int,(fp,bits,k))
            if self.fp not in (0,1) or self.bits not in (4,8,16) or self.fixed not in (0,1,3,7):
                raise ValueError('invalid fixed policy')
            return
        # Score likely verification costs using up to 48 samples of prompt repetition.
        bits_choices = (8,) if mode in ('compact','lean','packed','stream') else (8,16)
        configs = [(f,b) for f in (0,1) for b in bits_choices]
        costs = [self.costs(f,b,len(ids)+32) for f,b in configs]
        # Expected accepted tokens depend on the draft, not on precision.
        # With equal KV bits a configuration cheaper at every width wins
        # every sample. Preserve full scoring for ties and mixed costs.
        if len(bits_choices) == 1:
            for i, cost in enumerate(costs):
                other = costs[1-i]
                if all(cost[k] < other[k] * (1 - 1e-10) for k in (0,1,3,7)):
                    self.fp,self.bits = configs[i]
                    self.prompt_index = Lookup(ids)
                    return
        state=Lookup([])
        best_costs = [0.0]*len(costs)
        totals = [0.0]*len(configs)
        count = 0
        stride=max(1,math.ceil(len(ids)/48))
        start=0
        for end in range(1,len(ids)+1,stride):
            state.extend(ids[start:end])
            start=end
            draft,x=state.propose()
            # Consume each prediction once. Avoid retaining feature lists
            # and candidate tuples across the whole prefill.
            count += 1
            if not draft:
                for i,cost in enumerate(costs):
                    totals[i] += cost[0]
                continue
            for i,cost in enumerate(costs):
                best_costs[i]=cost[0]
            for k in (1,3,7):
                if k>len(draft):
                    break
                tokens=1+expected(self.small,x,k)
                for i,cost in enumerate(costs):
                    ms = cost[k]/tokens
                    if ms < best_costs[i]:
                        best_costs[i]=ms
            for i,best in enumerate(best_costs):
                totals[i]+=best
        # Planning deliberately scores with boundary zero. Decoding needs
        # the complete index and the actual prompt/output boundary.
        if start < len(ids):
            state.extend(ids[start:])
        state.boundary=len(ids)
        self.prompt_index=state
        scores = [total/count*(1+0.06*bits/16)
                  for total,(_,bits) in zip(totals,configs)]
        self.fp,self.bits = configs[scores.index(min(scores))]

    def costs(self,fp,bits,n):
        return tables(self.small)[fp,bits,40 if n<172 else 304]

    def options(self,x,available):
        yield 0,1
        for k in (1,3,7):
            if k<=available:
                yield k,1+expected(self.small,x,k)

    def choose(self,x,available,n):
        guarded = self.mode in ('boost','lean','packed','stream')
        if not available:
            k=0
        elif self.fixed is not None:
            k=min(available,self.fixed)
        elif guarded and (x[0]>=4 or (x[0]>=2 and x[5] and x[6]>=4)):
            k=min(7,available)
        elif guarded and x[0]==1 and x[4]==1 and not x[5]:
            k=0
        else:
            cost=self.costs(self.fp,self.bits,n)
            best, k = cost[0], 0
            for width in (1,3,7):
                if width>available:
                    break
                score=cost[width]/(1+expected(self.small,x,width))
                if score<best:
                    best,k=score,width
        self.counts[k]+=1
        return k
