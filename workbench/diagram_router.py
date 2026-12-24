"""Small supervised cosine classifier. Only a hint inside the artifact route."""
from collections import Counter
from functools import lru_cache
import json, math, re
from pathlib import Path

def features(text):
    terms=Counter()
    # Structural evidence shared across domains. Learn the association
    # between these features and layouts from the teaching set.
    text=text[:1200].lower()
    signals={
        'calendar':r'\b(?:1[5-9]|20|21)\d{2}\b|\b\d{1,2}:\d{2}\b',
        'hierarchy':r'\b(?:reports? to|manag(?:e|es|ing)|oversees?|supervis(?:es?|ing)|direct reports?|subordinates?|hierarch\w*|org chart)\b',
    }
    for name,pattern in signals.items():
        hits=len(re.findall(pattern,text))
        if hits: terms['@'+name]=min(3,hits)*4

    for word in re.findall(r'[a-z]+',text.lower()[:1200]):
        if len(word)<3 or word in {'the','with','make','for','and','show','from','draw','please','diagram','using','create','this','that','into','how','mermaid','svg'}:
            continue
        terms[word]+=3
        for i in range(len(word)-3):
            terms['#'+word[i:i+4]]+=1
    return terms

def normalized(row):
    scale=math.sqrt(sum(x*x for x in row.values())) or 1
    return {k:v/scale for k,v in row.items()}

def train(examples):
    centroids={}
    for label,requests in examples.items():
        total=Counter()
        for text in requests:
            total.update(normalized(features(text)))
        centroids[label]=total
    # Downweight vocabulary that occurs across many intents.
    df=Counter(k for row in centroids.values() for k in row)
    return {label:{k:round(v,5) for k,v in normalized({k:v/math.sqrt(df[k]) for k,v in row.items()}).items()} for label,row in centroids.items()}

@lru_cache(maxsize=1)
def weights():
    return json.loads(Path(__file__).with_name('diagram_weights.json').read_text())

def predict(text,model=None):
    vector=normalized(features(text))
    scores=sorted(((sum(v*row.get(k,0) for k,v in vector.items()),label)
                   for label,row in (model or weights()).items()),reverse=True)
    return scores[0][1] if scores[0][0]>.025 and scores[0][0]>scores[1][0] else 'other'
