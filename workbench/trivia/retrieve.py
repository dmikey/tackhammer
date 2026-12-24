"""Small semantic index of dated fact cards and separately expiring news briefs."""
import json
import math
import re
from datetime import date
from pathlib import Path
import unicodedata
if __package__:
    from .build import read_cards
else:
    from build import read_cards


STOP=set('a an as at for in is it of on the this to was what when where which who with won would'.split())


def words(text):
    clean=unicodedata.normalize('NFKD',text.casefold())
    return set(re.findall(r'[a-z0-9]+',''.join(c for c in clean if not unicodedata.combining(c))))-STOP


class Index:
    def __init__(self,cards,encoder=None):
        self.cards=cards
        self.labels=[c['question']+' '+c['evidence'] for c in cards]
        self.keys=[words(text) for text in self.labels]
        self.idf={word:1+math.log((1+len(self.keys))/(1+sum(word in row for row in self.keys)))
                  for word in set().union(*self.keys)}
        self.encoder=encoder
        self.matrix=encoder.encode(self.labels) if encoder and cards else None

    def rank(self,query,n=3,event=None):
        keys=words(query)
        if not keys:return []
        years={w for w in keys if re.fullmatch(r'20[0-9]{2}',w)}
        vector_scores=self.matrix@self.encoder.encode([query])[0] if self.matrix is not None else None
        scores=[]
        for i, candidates in enumerate(self.keys):
            if event and self.cards[i]["event"]!=event:continue
            shared=candidates&keys
            if years and not years<=candidates:continue
            if not shared:continue
            lexical=sum(self.idf[word] for word in shared)/math.sqrt(len(keys)*len(candidates))
            score=lexical+(0.55*float(vector_scores[i]) if vector_scores is not None else 0.)
            # A supplied entity is normally a clue to another entity in the same event.
            answer=words(self.cards[i]['answer'])
            if self.cards[i].get('category')!='programming' and answer and answer<=keys:
                score*=.35
            scores.append((score,i))
        best=max((score for score,_ in scores),default=0)
        return [self.cards[i] for score,i in sorted(scores,reverse=True)[:n] if score>=.50*best]


def briefs(file,query,on=None):
    """Include older coverage as dated history, marking when freshness has expired."""
    on=on or date.today()
    keys=words(query)
    matches=[]
    for line in file.read_text().splitlines():
        row=json.loads(line)
        age=(on-date.fromisoformat(row['as_of'])).days
        if age<0:continue
        overlap=words(row['topic'])&keys
        if len(overlap)<2:continue
        row['refresh_required']=age>row['freshness_days']
        matches.append((len(overlap),row['as_of'],row))
    return [row for _,__,row in sorted(matches,key=lambda x:x[:2],reverse=True)]


if __name__=='__main__':
    import sys
    root=Path(__file__).parent
    q=' '.join(sys.argv[1:])
    print(json.dumps(dict(facts=Index(read_cards(root/'facts.tsv')).rank(q),
                          briefs=briefs(root/'briefs.jsonl',q)),ensure_ascii=False,indent=2))
