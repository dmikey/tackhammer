"""Compare natural-language debugging reports to training-only domain examples."""
from collections import Counter
from functools import lru_cache
from math import sqrt
import re

def features(text):
    words = re.findall(r'[a-z_]+|[+*/%|-]', text.lower())
    return Counter([w for w in words if len(w)>2 or not w.isalpha()]+[
        w[i:i+4] for w in words for i in range(len(w)-3)])

def unit(counts):
    norm=sqrt(sum(n*n for n in counts.values())) or 1
    return {w:v/norm for w,v in counts.items()}

@lru_cache(maxsize=1)
def prototypes():
    import type_teacher, trace_teacher, absence_teacher, repair_teacher, repair_lessons, clean_teacher
    def center(rows):
        counts=Counter()
        for _,q in rows:
            counts.update(unit(features(q)))
        return unit(counts)
    other=[trace_teacher,absence_teacher,repair_teacher,repair_lessons,clean_teacher]
    return (center(type_teacher.examples('train')+type_teacher.dispatch_examples('train')),
            *[center(m.examples('train')) for m in other])

def select_adapter(report, general, dispatch):
    query=unit(features(report))
    scores=[sum(c*doc.get(w,0) for w,c in query.items()) for doc in prototypes()]
    return dispatch if scores[0]>max(scores[1:]) else general
