"""Suffix lookup. Only prompt and committed output enter the index."""
import collections
FEATURES = ['match','available','distance','occurrences','agreement','from_prompt','recent_hits','unique_tokens']
class Lookup:
    def __init__(self,prompt):
        self.history=[]
        self.index={}
        self.boundary=len(prompt)
        self.recent=collections.deque(maxlen=8)
        self.pending=None
        self.extend(prompt)

    def extend(self,tokens):
        h, index, recent = self.history, self.index, self.recent
        for token in tokens:
            if h:
                key = h[-1]
                ends = index.get(key)
                if ends is None:
                    index[key] = len(h)
                elif isinstance(ends, int):
                    recent.append(int(h[ends] == token))
                    index[key] = [ends, len(h)]
                else:
                    recent.append(int(h[ends[-1]] == token))
                    # Only 32 matches participate. Amortize trimming on long outputs.
                    if len(ends) == 64:
                        del ends[:32]
                    ends.append(len(h))
            h.append(token)

    def propose(self):
        h = self.history
        ends = self.index.get(h[-1])
        if ends is None: return [],None
        if isinstance(ends, int):
            ends = (ends,)
        elif len(ends) > 32:
            ends = ends[-32:]
        best=0
        for end in reversed(ends):
            n=1
            # A tie keeps the most recent match. A longer match must
            # agree at the first token beyond the current best suffix.
            if best and (end<=best or h[end-best-1]!=h[-best-1]):
                continue
            limit = 16 if end>=16 else end
            while n<limit and h[end-n-1]==h[-n-1]: n+=1
            if n>best:
                best=n
                source=end
                if best==16: break
        draft=h[source:source+7]
        agreement=1 if len(ends)==1 else sum(h[p]==draft[0] for p in ends)
        return draft,[best,len(draft),len(h)-source,len(ends),agreement,
                      int(source<self.boundary),sum(self.recent),len(set(draft))]

if __name__=='__main__':
    import csv,json
    costs={int(k):v for k,v in json.load(open('experiments/data/costs.json')).items()}
    with open('experiments/data/scheduler.csv','w') as f:
        writer=csv.writer(f)
        writer.writerow(['group_id',*FEATURES,'gain'])
        for group,line in enumerate(open('traces.jsonl')):
            ids,out=json.loads(line)
            state=Lookup(ids)
            for i,t in enumerate(out):
                state.extend([t])
                draft,x=state.propose()
                if not draft or len(out)-i<=len(draft): continue
                accepted=0
                for a,b in zip(draft,out[i+1:]):
                    if a!=b: break
                    accepted+=1
                # Expected serial steps saved per decision, normalized to a single decode.
                gain=1+accepted-costs[1+len(draft)]/costs[1]
                writer.writerow([group,*x,round(gain,4)])
