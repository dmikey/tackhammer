"""Template families for two independent 0.6B LoRAs. No checkout or test readers."""
import json,random
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
INTENTS={
'copy':'shares mutable state|returns a reused dict|changes earlier yielded results|mutates every item|all snapshots are the same|aliasing bug in generator|recycling the buffer|yields references',
'set':'output order arbitrary|should return a set|redundant elements|duplicates in output|list order varies|remove repeated entries|unordered collection required|non deterministic result list',
'empty':'IndexError with an empty list|fails on []|raises when there are no values|cannot construct from []|zero length input|empty array failure|crashes when passed an empty sequence|no entries provided',
'bounds':'outside valid range|index out of range|IndexError for tall matrix|offset past end|rectangular data exception|wrong loop bounds|tries to read outside columns|rows exceed width',
'sum':'maximum instead of total|wrong total degree|weights should add up|needs the sum|sum of powers incorrect|bad minimum degree|combine exponents by addition|largest item instead of combined value',
'slots':'instances have unexpected attribute dictionaries|object has __dict__|wasted instance memory|missing slots|objects allow arbitrary attributes|unwanted instance dict|should use __slots__|unexpected dynamic attributes',
'group':'missing braces|fractions need parentheses|incorrect precedence|needs brackets|nested expression missing grouping|missing parentheses|ambiguous printing|denominator needs grouping',
'text':'unicode identifier unsupported|non ASCII characters fail|cannot tokenize Greek symbols|accented variable rejected|invalid unicode name|regex ignores non latin letters|parser loses international characters|foreign alphabet ignored',
'offset':'inserting corrupts subsequent columns|insert moves wrong elements|wrong offset after insertion|index shifted twice|prefix lost after insert|incorrect column insertion|wrong position after splice|subtracts insertion point twice',
'leaf':'should select leaves|without children|zero arguments instead of type|nodes without operands|return terminal objects|no args instead of subclasses|filter by absence of children|only leaf nodes',
'other':'wrong formatting|incorrect result|unexpected crash|needs new behavior|missing method|invalid shape|inconsistent expression|unexpected exception|slow lookup|raises on symbolic input|refuses to simplify|nested inputs fail|not working|cannot compute derivative|recursion error|infinite loop|display issue|wrong variable|incorrect conversion|test fails'}
def intent(text):
    return 'Select Python repair: '+', '.join(INTENTS)+'. Output only the operation.\n'+text
def line(op,source):
    return f'Python repair: {op}. Return only one corrected line, no indentation.\n'+source
def examples(kind,valid):
    rng=random.Random(231+valid)
    names=['probe','trail','store'] if valid else ['count','entries','items','numbers','data','vec','grid','temp','xs','mapping','table','buffer','res','key','sequence','vals','col','index','degree','powers']
    if kind=='intent':
        for op,phrases in INTENTS.items():
            for phrase in (phrases.split('|')[-1:] if valid else phrases.split('|')[:-1]):
                for n in rng.sample(names,2 if valid else 7):
                    yield intent(rng.choice([f'{n}() {phrase}',f'{phrase} in {n}',phrase,f'Bug: {n} {phrase}',f'{n}.{n} {phrase}.'])),op
    else:
        for i in range(36 if valid else 720):
            n,m=rng.sample(names,2)
            choices=[
                ('copy',f'yield {n}',f'yield {n}.copy()'),
                ('copy',f'yield {m}, {n}',f'yield {m}, {n}.copy()'),
                ('set',f'return list({n}.values())',f'return set({n}.values())'),
                ('set',f'return [{m} for {m} in {n}]',f'return {{{m} for {m} in {n}}}'),
                ('empty',f'if isinstance({n}[0], list):',f'if {n} and isinstance({n}[0], list):'),
                ('bounds',f'for {n} in range({m}):',f'for {n} in range(min({m}, self.cols)):'),
                ('sum',f'{m} = max({n})',f'{m} = sum({n})'),
                ('sum',f'if max({n}.values()) >= {m}:',f'if sum({n}.values()) >= {m}:'),
                ('offset',f'return self[i, j - {n} - {m}.cols]',f'return self[i, j - {m}.cols]'),
                ('leaf',f'if isinstance({n}, {m}):',f'if (isinstance({n}, {m}) if {m} else not {n}.args):'),
                ('slots',f'class {n}({m}):','__slots__ = ()'),
                ('group',f'return str({n})',f'return "(" + str({n}) + ")"')]
            op,old,new=choices[i%len(choices)]
            yield line(op,old),new
def build(kind):
    folder=ROOT/('lora-'+kind)
    folder.mkdir(exist_ok=True)
    for valid in (False,True):
        records=[dict(messages=[dict(role='user',content=q),dict(role='assistant',content=a)]) for q,a in examples(kind,valid)]
        random.Random(479).shuffle(records)
        (folder/('valid.jsonl' if valid else 'train.jsonl')).write_text(''.join(json.dumps(r)+'\n' for r in records))
    cfg=(ROOT/'lora-repair/train.yaml').read_text().replace('lora-repair','lora-'+kind).replace('145','180' if kind=='intent' else '240')
    (folder/'train.yaml').write_text(cfg)
if __name__=='__main__':
    for kind in ('intent','line'):build(kind)
