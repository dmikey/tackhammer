"""Bounded, offline diagnostic guidance. Never executes generated text."""
import re, json
from functools import lru_cache
from pathlib import Path
GUIDE={
 'binding':'Check declaration scope, spelling and imported names at the failing line.',
 'argument':'Compare caller argument count and order with the actual signature.',
 'shape':'Inspect the value type and optional fields before the failing access.',
 'bounds':'Inspect empty inputs, collection length and inclusive versus exclusive indices.',
 'syntax':'Check delimiters, indentation and tokens immediately before the parser location.',
 'schema':'Compare table and column names with the actual schema and applied migrations.',
 'constraint':'Check key uniqueness, missing required values and transaction ordering.',
 'encoding':'Inspect serialization and escaping at the input boundary before parsing.',
 'sqlparams':'Compare SQL placeholders with bound parameters and their order.',
}
def tokens(text):
    # Stack file names and frame numbers are shared across unrelated failures.
    text=re.sub(r'(?m)^\s*File "[^"\n]+", line \d+.*$','',text[-2400:])
    words=re.findall('[a-z]+',text.lower())
    return set(words+[' '.join(pair) for pair in zip(words,words[1:])])
@lru_cache(maxsize=1)
def weights():
    try:return json.loads(Path(__file__).with_name('repair-signal.json').read_text())
    except (OSError,ValueError):return {}
def predict(text,model):
    features=tokens(text)
    scores=sorted(((sum(row.get(k,0) for k in features),label) for label,row in model.items()),reverse=True)
    if len(scores)<2 or scores[0][0]<1.4 or scores[0][0]-scores[1][0]<1.2:return ''
    return scores[0][1]
def guidance(log):
    return GUIDE.get(predict(log,weights()),'') if log else ''
