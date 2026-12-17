"""Development-only classifier. Never reads benchmark data or grants execution."""
import re,json,math
from pathlib import Path
import numpy as np
def features(s):
    words=re.findall('[a-z]+',s.lower())
    words=[w for w in words if w not in {'a','the','each','this','one','of','to','for','should','on','in','between','across','when','please','an','and','it','is','be','must','with'}]
    features=set(words+[' '.join(pair) for pair in zip(words,words[1:])])
    for i,w in enumerate(words):
        if w in {'no','not','never','avoid','prevent','without','stop'}:
            features.update('neg '+v for v in words[i+1:i+4])
    return features
def train():
    positives=[
        'Copy the {} before returning','Duplicate the {} before passing it along','Always copy this {}',
        'Return a separate copy of the {}','Make a new copy of the {}','Provide a separate {} instance',
        'Every {} should be copied','Take a shallow copy of {}','Emit snapshots from {}','Yield snapshots instead of references to {}','Avoid reuse of a {}','Never share the {}',
        'The {} must not be shared','Never reuse the same {}','Do not share the {} with other callers',
        'Clone the {}','Avoid sharing of the {}','Return distinct {} instances','Do not preserve {} identity',
        'Yield independent copies of the {}','Prevent aliasing when returning a {}','Later mutations should not affect earlier {} values',
        'Stop sharing the same {} between iterations','Produce an independent snapshot for each {}',
        'The {} should be copied on each yield','Avoid returning shared {} references','Do not reuse a mutable {}',
        'Avoid aliasing of the {}','Do not share mutable {} state','Take snapshots of each {}','The iterator must copy the {}',
        'The {} should be independent from the next one','Each iteration requires a fresh {}','Yield separate {} objects',
        'Protect each {} from later changes','When yielding the {} isolate it from future mutations']
    negatives=[
        'Return the same {} for every invocation','Share the same {}','Keep {} identity intact','Return shared {} references',
        'Preserve the identity of {}','Keep a shared mutable {}','Return a reference to {}','Yield a shared {} reference',
        'Avoid duplicate {} objects','Do not duplicate the {}','Avoid a shallow copy of {}',
        'Never make snapshots of {}','Return the {} as is without copying','Do not clone {}','Keep identity of each {}','Never copy a {}','Avoid copying {} data','Instances of {} should be reused',
        'Reuse one {} instance','Preserve the same {} instance','Never make a copy of {}','No copies of {} allowed',
        'The {} should remain mutable and shared','Preserve {} object identity by reference',
        'Preserve identity of the {}','Do not copy the {}','Reuse the same {} on each yield',
        'Never allocate independent copies of the {}','Keep sharing the mutable {} across iterations',
        'Yield the original {} unchanged','Share this {} by reference','Keep a single {} object',
        'Avoid copying the {}','Allow aliasing of the {}','The mutable {} must remain shared',
        'Iterate the {} in reverse','Return the first {} only','Sort the {} records',
        'Do not take snapshots of the {}','Keep the {} object identity','All iterations should share the {}']
    rows=[(features(pre+t.format(n)),y) for y,ts in enumerate((negatives,positives)) for t in ts
        for n in 'record frame row mapping key object buffer state'.split() for pre in ['','Generator issue. ','Please fix this. ']]
    vocab=sorted(set.union(*(f for f,y in rows)))
    x=np.array([[int(w in f) for w in vocab] for f,y in rows],dtype=float)
    y=np.array([y for _,y in rows])
    weights=np.linalg.solve(x.T@x+np.eye(x.shape[1])*4,x.T@(2*y-1))
    print('synthetic rows',len(rows))
    return {w:round(float(v),5) for w,v in zip(vocab,weights) if abs(v)>.015}
def classify(weights,text):
    score=sum(weights.get(w,0) for w in features(text))
    return 'copy' if score>.25 else 'keep' if score<-.25 else 'unsure'
if __name__=='__main__':
    weights=train()
    path=Path(__file__).with_name('copy-policy.json')
    path.write_text(json.dumps(weights,sort_keys=True))
    for expected,examples in [('copy',['Do not share the mutable bundle across yields.','Avoid aliasing across yields.', 'Each iteration needs a separate copy.', 'The generator should yield snapshots.', 'Return independent copies.', 'Each emitted dictionary needs its own independent snapshot.','Prevent sharing mutable results between yields.','Copy each payload before yielding.']),('keep',['Keep the same mutable buffer for all yields.','Preserve object identity for mutable values.','Never copy a yielded dictionary.','Share the same container for every result.','Avoid copying each element.','Only one instance should be reused.','Keep the original mutable item.','Return a shared reference to the result.'])]:
        for text in examples:print(expected,classify(weights,text),text)
