"""Separate synthetic templates for the local Apple Silicon tool specialist."""
import json, random
from specialist_train import REQUESTS, TASKS, BASE
extra={
'status':['Which branch is active','Is the tree dirty','Check for changes in this checkout','What is modified locally','Check for files awaiting commit'],
'diff':['Show me line by line changes','Show the patch for my edits','Inspect staged hunks','Print a unified diff','Compare the index and working directory'],
'log':['Who committed last','List patch history','Recent commit IDs please','View the latest revisions','Show previous git commits'],
'search':['Where is user_login implemented','Search the repo for resetPassword','Find all mentions of timeout_secs','Locate AuthService','Find references to refresh_token'],
'read':['Print server.py','Display lib/main.swift','Read the first cell of demo.ipynb','View README.md','Show the source of src/api.ts'],
'files':['List all folders and files','Show all filenames','What source paths exist','Enumerate project contents','List everything in the repo'],
'web':['Find current headlines online','Look this up on the internet','Get the newest web results for Apple','Search the web for transit times','Find public docs online for numpy'],
'bash':['Use the terminal to run ls','Execute a script in the guest VM','Run echo test with bash','Use a shell to print the date','Run uname in the virtual machine'],
'chat':['How are you','How does a hash table work','What is a commit','What are your capabilities','Explain how to use bash without running it']}
prefix='Select one action. Reply with the action name only. Actions: '+', '.join(TASKS)+'.\n'
target=BASE/'lora-tools-v2'
if __name__=='__main__':
    target.mkdir(exist_ok=True)
    rng=random.Random(555)
    for split in ['train','valid']:
        rows=[]
        for tool in TASKS:
            for task in REQUESTS[tool]+extra[tool][:-1] if split=='train' else extra[tool][-1:]:
                for intro in ('','Please ','Could you ','I need you to ') if split=='train' else ('','Can you '):
                    rows.append(dict(messages=[dict(role='user',content=prefix+intro+task),dict(role='assistant',content=tool)]))
        rng.shuffle(rows)
        (target/f'{split}.jsonl').write_text(''.join(json.dumps(r)+'\n' for r in rows))
    (target/'train.yaml').write_text((BASE/'lora-tools/train.yaml').read_text().replace('lora-tools','lora-tools-v2').replace('70','126'))
