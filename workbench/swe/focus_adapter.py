"""Offline, synthetic retry study. Run from m1-decode with workbench on PYTHONPATH."""
import ast
import json
from pathlib import Path
import random
import sys
import time


def examples(split):
    names = {'train': 'rows keys values members scores counts labels words ages pages flags costs tags fees amounts rates',
             'valid': 'terms events', 'test': 'taxes job_ids payloads'}[split].split()
    phrasing = {'train': (0,1), 'valid': (2,), 'test': (3,)}[split]
    for x in names:
        limit = dict(train='limit', valid='threshold', test='ceiling')[split]
        for tag, bad, good, prompts in [
            ('order', f'return list({x})', f'return sorted({x})',
             ['Sort ascending','Produce an ordered list from smallest to largest','Sort the result','Give me the lowest entries first in sorted order']),
            ('reverse', f'return list({x})', f'return list(reversed({x}))',
             ['Reverse the input order','Return a list in reverse','Last item first, reverse all elements','Walk backwards and give a reversed list']),
            ('unique', f'return list({x})', f'return set({x})',
             ['Use a set for unique entries','Return a set without duplicates','Remove duplicates with a set','Produce a set of distinct elements']),
            ('total', f'return max({x})',f'return sum({x})',
             ['Calculate the sum','Return the total of all entries','Add these up','Aggregate by summing every value']),
            ('snapshot',f'yield {x}',f'yield {x}.copy()',
             ['Yield a shallow copy','Each yield needs its own snapshot','Copy the buffer','Stop aliasing by copying before yielding']),
            ('inclusive',f'if len({x}) < {limit}:',f'if len({x}) <= {limit}:',
             ['Include the upper bound','Equality should also pass','Use an inclusive upper limit','Allow lengths exactly equal to the maximum too']),
            ('strict',f'if len({x}) <= {limit}:',f'if len({x}) < {limit}:',
             ['Exclude the upper bound','Equality must fail','Use a strict upper limit','Reject lengths exactly equal to the maximum']),
            ('empty',f'if {x}[0] is None:',f'if {x} and {x}[0] is None:',
             ['Guard against empty input','Skip empty lists before indexing','Avoid IndexError on empty sequences','Check there is at least one element first']),
            ('avoid',f'return list({x})','SKIP',
             ['Do not change this line','Keep the list as it is','No change requested','The current conversion is already correct']),
            ('context',f'return max({x})','SKIP',
             ['Fix an unrelated import','Add tests elsewhere','Update the documentation','Only rename the module']),
        ]:
            for i in phrasing:
                prompt = ('The previous edit was rejected. Return one corrected Python line or SKIP if unrelated or already correct.\n'
                          'Requirement: '+prompts[i]+'\nSource: '+bad)
                yield tag, prompt, good


def challenge():
    # Outside the training operations. The safe fallback is to defer.
    for line, request in [
        ('return list(orders)', 'Use the database index to speed up lookups elsewhere'),
        ('return max(runs)', 'Change the median calculation in a different function'),
        ('yield record', 'Refresh the documentation only'),
        ('if len(inputs) < n:', 'The existing comparison is correct'),
        ('return list(path)', 'Sort the sidebar, leave this path alone'),
        ('return prices[0]', 'Change the build system to use Python 3.12'),
        ('return sum(weights)', 'Do not modify the sum computation'),
        ('return list(options)', 'Show a dialog for invalid credentials'),
    ]:
        yield 'defer', ('The previous edit was rejected. Return one corrected Python line or SKIP if unrelated or already correct.\n'
                        'Requirement: '+request+'\nSource: '+line), 'SKIP'


def negatives():
    sources = ('yield {x}', 'return list({x})', 'return max({x})', 'if len({x}) < limit:',
               'if len({x}) <= limit:', 'if {x}[0] is None:')
    instructions = ('Leave this code unchanged', 'Update only a different file', 'Fix the logging configuration',
                    'Document this behavior', 'No bug in this expression', 'The issue is elsewhere',
                    'Keep this code intact', 'Do not edit this function', 'Add comments only',
                    'Change a separate helper instead', 'No edits here', 'This line is fine',
                    'Correct the README', 'Only edit tests', 'Do not touch the current implementation',
                    'Fix the layout of the settings panel')
    for i, name in enumerate('rows keys values members scores counts labels words ages pages flags costs tags fees amounts rates'.split()):
        for j, source in enumerate(sources):
            yield ('The previous edit was rejected. Return one corrected Python line or SKIP if unrelated or already correct.\n'
                   'Requirement: '+instructions[(i+j)%len(instructions)]+'\nSource: '+source.format(x=name))


def build(folder, cautious=False):
    import yaml
    folder.mkdir(exist_ok=True, parents=True)
    rng=random.Random(32)
    for split in ('train','valid'):
        rows=[dict(messages=[dict(role='user',content=q),dict(role='assistant',content=a)])
              for _,q,a in examples(split)]
        if cautious and split=='train':
            rows.extend(dict(messages=[dict(role='user',content=q),dict(role='assistant',content='SKIP')])
                        for q in negatives())
        rng.shuffle(rows)
        (folder/(split+'.jsonl')).write_text(''.join(json.dumps(row)+'\n' for row in rows))
    config=dict(model='model-fast', train=True, fine_tune_type='lora', num_layers=8,
                lora_parameters=dict(rank=8,scale=16.0,dropout=0.0,
                                     keys=['self_attn.q_proj','self_attn.v_proj','mlp.up_proj']),
                batch_size=2, learning_rate=0.00012, max_seq_length=128, mask_prompt=True,
                grad_checkpoint=True, steps_per_report=10, val_batches=5)
    config.update(data=str(folder),adapter_path=str(folder/'adapter'),iters=220 if cautious else 180,
                  save_every=220 if cautious else 180,steps_per_eval=60,seed=32)
    (folder/'train.yaml').write_text(yaml.safe_dump(config))


def syntax(text):
    return ast.dump(ast.parse(text+(' pass' if text.endswith(':') else '')))


def fresh():
    # Paired conflicts use identical source lines. Some identifiers have multiple tokens.
    for name in ('samples', 'sku_codes', 'dailyBalances'):
        for line, edit, positive, negative in (
            ('return list(X)', 'return sorted(X)', 'Arrange the values in ascending order', 'Sort another method, not this one'),
            ('return list(X)', 'return set(X)', 'Make it a set so each entry occurs once', 'Explain why the output is a list'),
            ('return list(X)', 'return list(reversed(X))', 'Return a reversed list', 'Leave the order alone'),
            ('return max(X)', 'return sum(X)', 'Give the grand total', 'Keep the maximum calculation'),
            ('yield X', 'yield X.copy()', 'Take a copy at every yield', 'Only add a docstring'),
            ('if len(X) < cap:', 'if len(X) <= cap:', 'Pass if the size equals the cap too', 'There is nothing wrong with this line'),
            ('if len(X) <= cap:', 'if len(X) < cap:', 'Equality is disallowed', 'Modify the styling in a separate file'),
            ('if X[0] is None:', 'if X and X[0] is None:', 'Check for emptiness before the subscript', 'Rename the package only'),
        ):
            for tag, requirement, expected in [('edit', positive, edit), ('defer', negative, 'SKIP')]:
                prompt = ('The previous edit was rejected. Return one corrected Python line or SKIP if unrelated or already correct.\n'
                          'Requirement: '+requirement+'\nSource: '+line.replace('X',name))
                yield tag,prompt,expected.replace('X',name)


def evaluate(folder, paired=False):
    from inference.adapter_bank import AdapterBank
    from run import generate, load, mx
    model,tok=load('model-fast')
    bank=AdapterBank(model)
    modes = ('base','focus','cautious') if paired else ('base','focus')
    for mode in modes:
        if mode=='cautious':
            folder=folder.parent/'focus33'
        bank.select(folder/'adapter' if mode!='base' else None)
        mx.reset_peak_memory()
        for tag,prompt,target in (fresh() if paired else [*examples('test'), *challenge()]):
            start=time.monotonic()
            r=generate(model,tok,prompt,'stream',32,stop_line=True)
            answer=tok.decode(r['ids']).strip()
            try:
                match=syntax(answer)==syntax(target) and len(r['ids'])<32
            except SyntaxError:
                match=False
            print(json.dumps(dict(mode=mode,tag=tag,answer=answer,target=target,match=match,
                                  seconds=time.monotonic()-start,peak=r['peak'])),flush=True)


if __name__=='__main__':
    {'build':build,'cautious':lambda path:build(path,True),'evaluate':evaluate,'paired':lambda path:evaluate(path,True)}[sys.argv[1]](Path(sys.argv[2]))
