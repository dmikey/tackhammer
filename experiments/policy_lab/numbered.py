"""Synthetic edits, negative controls and unseen variable names. No benchmark input."""
import json,os,random
from pathlib import Path
import dialogue

def prompt(goal,n,line):
    return f'The last edit did not fix the problem. Return NUMBER|changed Python code. Use SKIP for unrelated or already correct code.\nRequirement: {goal}\nSource: {n}|{line}'

def rows(names, split):
    rng=random.Random(82+split)
    for x in names:
        for family,a,b,old,new in [
            ('bounds','Require at least {} elements','The collection must have {} or more entries','if len({}) > limit:','if len({}) >= limit:'),
            ('bounds','Permit exactly {} elements too','Accept any length up to and including {}','if len({}) < limit:','if len({}) <= limit:'),
            ('bounds','Reject values at the threshold {}','Strictly below the cutoff {} only','if {} <= limit:','if {} < limit:'),
            ('bounds','Handle empty {} before indexing','Avoid indexing an empty {} sequence','if {}[0] is None:','if {} and {}[0] is None:'),
            ('bounds','Include the final {} value in the range','The loop should reach {} itself','for i in range({}):','for i in range({} + 1):'),
            ('collections','Return distinct {} as a set','Deduplicate {} into a set','return list({})','return set({})'),
            ('collections','Take a snapshot of {} each time','Do not share mutable {} across yields','yield {}','yield {}.copy()'),
            ('collections','Compute the total for {}','Combine {} with addition','return max({})','return sum({})'),
            ('other','Retain falsy {} values unless None','Only treat None as absent for {}','if not {}:','if {} is None:'),
            ('other','Compare {} for equality, not identity','Use value comparison for {}','if {} is target:','if {} == target:'),
            ('other','Strip surrounding whitespace from {}','Remove whitespace on both ends of {}','return {}.rstrip()','return {}.strip()'),
            ('other','Sort {} in descending order','Order {} largest first','return sorted({})','return sorted({}, reverse=True)'),
            ('other','Read {} as UTF-8','Use UTF-8 to decode {}','return {}.decode("ascii")','return {}.decode("utf-8")'),
            ('other','Keep the first item of {}','Pick the initial element of {}','return {}[-1]','return {}[0]')]:
            old=old.format(x,x);new=new.format(x,x)
            subject='limit' if 'limit' in old else x
            goal=(b if split else a).format(subject)
            for tag,q,source,target in [('edit',goal,old,new),('correct',goal,new,None),('unrelated','Document the public interface' if not split else 'Rename the package metadata',old,None)]:
                n=rng.randint(2,1999)
                yield tag,family,prompt(q,n,source),f'{n}|{target}' if target else 'SKIP'

if __name__=='__main__':
    dst=Path(os.environ['dst'])
    dialogue.prepare(dst,Path(os.environ['rt'])/'model-q35/0.8B')
    train='data stack records index series marks sizes names columns labels points headers counts queue results cache first rows items actions dates info current node tasks temp size length limit_count sample values strings flags nodes attributes args parts output history fields entries features queries tokens filenames tags ids jobs keys offsets handles events packets elements stream blocks matches groups scores positions params weights targets context parameters'.split()
    for split,names in enumerate((train,['positions2','totals','signals'])):
        data=list(rows(names,split))
        random.Random(449).shuffle(data)
        with (dst/('valid.jsonl' if split else 'train.jsonl')).open('w') as file:
            for _,_,q,a in data:
                print(json.dumps(dict(messages=[dict(role='user',content=q),dict(role='assistant',content=a)])),file=file)
        print(len(data))
    cfg=json.loads((dst/'run.yaml').read_text())
    cfg.update(batch_size=2,iters=180,steps_per_eval=90,save_every=180,max_seq_length=120,learning_rate=.00010)
    (dst/'run.yaml').write_text(json.dumps(cfg))
