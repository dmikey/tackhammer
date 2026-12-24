"""Small local multinomial text classifier. Keep the vocabulary in the signed adapter."""
import math
import re
from collections import Counter


def features(text):
    words=re.findall('[a-z]+', text[:1200].lower())
    return set(words) | {a+' '+b for a,b in zip(words,words[1:])}


def fit(rows):
    counts={}
    for row in rows:
        counts.setdefault(row['label'],Counter()).update(features(row['text']))
    vocab=set().union(*counts.values())
    return {word:{key:round(math.log((table[word]+1)/(sum(table.values())+len(vocab))),5)
                  for key,table in counts.items()}
            for word in sorted(vocab) if sum(t[word] for t in counts.values())>=2}


def classify(text, weights):
    scores=Counter()
    for token in sorted(features(text)):
        scores.update(weights.get(token,{}))
    if not scores:return {}
    peak=max(scores.values())
    exp={key:math.exp((score-peak)/2) for key,score in scores.items()}
    return {key:value/sum(exp.values()) for key,value in exp.items()}
