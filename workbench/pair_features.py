"""Features shared by offline fitting and the frozen-vector dialogue router."""
import re

def features(old,new,history,query):
    import numpy as np
    def parts(text):
        words=re.findall(r"[\w'-]+",text.casefold())
        numbers=set(re.findall(r'\d+(?:\.\d+)?',text))
        literals=re.findall(r"""(?<!\w)(['"`])(.+?)\1""",text)
        return set(words),numbers,{x[1] for x in literals}
    a,b,c=parts(old)
    d,e,f=parts(new)
    def cover(x,y):return len(x&y)/max(1,len(x))
    def items(x):return min(len(x),6)/6
    extra=[cover(a,d),cover(d,a),cover(b,e),cover(e,b),cover(c,f),cover(f,c),
           items(b),items(e),items(e-b),items(b-e),items(c),items(f),
           items(f-c),items(c-f),min(len(new)/max(len(old),1),2)/2,
           min(new.count(','),6)/6,min(old.count(','),6)/6,
           '[' in new,':' in new,len(e)==0,len(e)==1,bool(f),float(query@history)]
    return np.concatenate([query,np.abs(query-history),query*history*6,np.array(extra,dtype='f')])
