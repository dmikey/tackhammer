"""Small task-specific LoRA data. Held-out rows use separate seeds."""
from pathlib import Path
import json
import random

BASE=Path(__file__).resolve().parent
TASKS=('status','diff','log','search','read','files','web','bash','chat')
REQUESTS={
 'status':['Which branch am I on?','Show me git status.','List the pending tracked changes.'],
 'diff':['Show the working tree diff.','What hunks are staged?','Compare current changes with the index.'],
 'log':['Show the last few commits.','What is the commit history?','List recent Git revisions.'],
 'search':['Find route_handler in this repository.','Search source for calc_price.','Which file defines retry_queue?'],
 'read':['Read src/math.py.','Show lines 5 through 8 in app.py.','Open the text of settings.py.'],
 'files':['List source files under src.','Which Python files are available?','Browse tracked project files.'],
 'web':['Search online for SwiftUI toolbar API.','Find online documentation on async streams.','Look up Git worktree documentation on the web.'],
 'bash':['Run the Bash command pwd in the guest.','Execute printf hello in Bash.','Run this shell snippet in the offline environment.'],
 'chat':['What can this application do?','Good evening, how are you?','Explain a queue in one sentence.']
}
CHAT=(
 ('Hello, can you read this message?','Yes. I can read your message. How can I help?'),
 ('Hi! Is this working?','Yes, I received your message.'),
 ('What are you?','I’m the local coding assistant in Tackhammer.'),
 ('Can you browse the web?','Tackhammer can search the web after you approve a query.'),
 ('What does Git status tell me?','It shows the current branch and whether files are staged, modified, or untracked.'),
 ('Explain a stack in one line.','A stack is a collection that removes the most recently added item first.'),
 ('What is a cache?','A cache stores reusable results so future requests can avoid repeating work.'),
 ('Summarize branching in Git.','A Git branch is a movable name pointing to a commit, allowing work to evolve independently.'),
 ('How does a dictionary differ from a list?','A dictionary maps keys to values. A list stores an ordered sequence of items.'),
 ('What does idempotent mean?','An idempotent action has the same effect when repeated as when performed once.'),
)
SHELLS=('','Please ','Quick question. ','In Tackhammer, ')

def sample(kind,seed,count):
    rng=random.Random(seed)
    for i in range(count):
        if kind=='tools':
            tool=TASKS[i%len(TASKS)]
            prompt='Select one action. Reply with the action name only. Actions: '+', '.join(TASKS)+'.\n'+rng.choice(SHELLS)+rng.choice(REQUESTS[tool])
            answer=tool
        elif i%3==0:
            a,b=rng.randrange(2,25),rng.randrange(2,25)
            prompt=f'What is {a} plus {b}? Give the integer only.'
            answer=str(a+b)
        else:
            prompt,answer=CHAT[(i//3+i)%len(CHAT)]
            prompt=rng.choice(SHELLS)+prompt
        yield dict(messages=[dict(role='user',content=prompt),dict(role='assistant',content=answer)])

if __name__=='__main__':
    for kind in ('chat','tools'):
        path=BASE/f'lora-{kind}'
        path.mkdir(exist_ok=True)
        for split,seed,n in [('train',43,180),('valid',922,24)]:
            with (path/f'{split}.jsonl').open('w') as output:
                for row in sample(kind,seed,n):
                    print(json.dumps(row),file=output)
        (path/'train.yaml').write_text(f"""model: model-fast
data: workbench/lora-{kind}
train: true
fine_tune_type: lora
num_layers: 8
lora_parameters:
  rank: 8
  scale: 16.0
  dropout: 0.0
  keys: [self_attn.q_proj, self_attn.v_proj, mlp.up_proj]
batch_size: 2
iters: 70
learning_rate: 0.00012
max_seq_length: 224
mask_prompt: true
grad_checkpoint: true
steps_per_report: 10
steps_per_eval: 35
val_batches: 5
save_every: 70
seed: 42
adapter_path: workbench/lora-{kind}/adapter
""")
