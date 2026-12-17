"""Balance positive changes and abstentions with independent operation wording."""
import os,random,json
from pathlib import Path
import dialogue
from numbered import rows as original

def prompt(goal,n,line):
    return f'Fix line {n}. Reply with {n}| followed by corrected Python. If unrelated or already correct, reply SKIP.\nTask: {goal}\n{n}|{line}'

def rows(names,split):
    for tag,family,query,answer in original(names,split):
        goal=query.split('Requirement: ')[-1].split('\n')[0]
        n,source=query.split('Source: ')[-1].split('|',1)
        yield tag,family,prompt(goal,int(n),source),answer

def training(names):
    rng=random.Random(483)
    for name in names:
        for tag,family,query,answer in rows([name],0):
            if tag!='edit':continue
            goal=query.split('Task: ')[-1].split('\n')[0]
            source=query.split('\n')[-1].split('|',1)[1]
            changed=answer.split('|',1)[1]
            i='limit' if 'limit' in source else name
            extras={
                0:[f'Use an inclusive lower bound for {i}',f'Equality with {i} should satisfy the minimum'],
                1:[f'Use an inclusive upper bound for {i}',f'The maximum is {i}, not one less'],
                2:[f'Do not allow equality with {i}',f'{i} is the exclusive upper bound'],
                3:[f'Guard the first lookup if {i} has no items',f'Empty {i} must not cause an IndexError'],
                4:[f'Make the endpoint {i} inclusive',f'End the loop at {i}, not one earlier'],
                5:[f'Use set semantics for {i}',f'Collect only unique {i} in a set'],
                6:[f'Yield an independent copy of {i}',f'Protect earlier results from mutations to {i}'],
                7:[f'Add all the numbers in {i}',f'Use the sum of {i} rather than the maximum'],
                8:[f'Zero is valid. Only reject None in {i}',f'Check {i} explicitly against None'],
                9:[f'Use == to compare {i}',f'Check that {i} equals target even for distinct objects'],
                10:[f'Also trim the beginning of {i}',f'Trim both sides of {i}'],
                11:[f'Put the greatest {i} before smaller ones',f'Reverse the sort order for {i}'],
                12:[f'Use the utf-8 codec for {i}',f'The bytes in {i} contain UTF-8 characters'],
                13:[f'Access {i} at index zero',f'Take the leading item in {i}']}
            templates=['if len({}) > limit:','if len({}) < limit:','if {} <= limit:','if {}[0] is None:','for i in range({}):','return list({})','yield {}','return max({})','if not {}:','if {} is target:','return {}.rstrip()','return sorted({})','return {}.decode("ascii")','return {}[-1]']
            idx=[s.format(name) for s in templates].index(source)
            for q in [goal,*extras[idx]]:
                n=rng.randint(1,2050)
                yield prompt(q,n,source),f'{n}|{changed}'
            yield prompt(rng.choice([goal,*extras[idx]]),rng.randint(1,2050),changed),'SKIP'
            if rng.random()<.33:
                yield prompt(rng.choice(['Write documentation','Explain the logic','Adjust the log message','Fix spelling in the README']),rng.randint(1,2050),source),'SKIP'

if __name__=='__main__':
    dst=Path(os.environ['dst'])
    dialogue.prepare(dst,Path(os.environ['rt'])/'model-q35/0.8B')
    train='records stack labels series entries quantity count output bits actions flags response idx paths log text fields people dataset capacity entries2 source path payload content rows target_list words labels2 tokens config flags2 orders snapshots events pool indices result positions columns values lines options text_data key batches chunk'.split()
    for split,examples in [('train',list(training(train))),('valid',[(q,a) for _,_,q,a in rows(['parts','choices2','chunks'],1)])]:
        random.Random(128).shuffle(examples)
        with (dst/(split+'.jsonl')).open('w') as file:
            for q,a in examples:print(json.dumps(dict(messages=[dict(role='user',content=q),dict(role='assistant',content=a)])),file=file)
        print(split,len(examples))
    cfg=json.loads((dst/'run.yaml').read_text())
    cfg.update(batch_size=4,iters=420,steps_per_eval=140,save_every=210,max_seq_length=112,learning_rate=.00009)
    (dst/'run.yaml').write_text(json.dumps(cfg))
