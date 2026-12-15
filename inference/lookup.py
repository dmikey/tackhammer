"""Suffix lookup. Only prompt and committed output enter the index."""
import collections
FEATURES = ['match','available','distance','occurrences','agreement','from_prompt','recent_hits','unique_tokens']
class Lookup:
    def __init__(self,prompt):
        self.history=[]
        self.index=collections.defaultdict(list)
        self.boundary=len(prompt)
        self.recent=collections.deque(maxlen=8)
        self.pending=None
        self.extend(prompt)

    def extend(self,tokens):
        for token in tokens:
            if self.history:
                ends=self.index[self.history[-1]]
                if ends:
                    self.recent.append(int(self.history[ends[-1]]==token))
                ends.append(len(self.history))
            self.history.append(token)

    def propose(self):
        h=self.history
        ends=self.index[h[-1]][-32:]
        if not ends: return [],None
        best=0
        for end in reversed(ends):
            n=1
            while n<min(16,end) and h[end-n-1]==h[-n-1]: n+=1
            if n>best:
                best=n
                source=end
                if best==16: break
        draft=h[source:source+7]
        agreement=sum(h[p]==draft[0] for p in ends)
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
