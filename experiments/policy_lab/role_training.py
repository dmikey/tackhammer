"""Intents and evidence retrieval. No user data, workspace paths or benchmark labels."""
from pathlib import Path
import json,sys,random,itertools
import dialogue
TASKS={
'I':'trace the implementation of|how does the code handle|find the definition of|locate the logic for|show the call path for|debug|explain the internals of|where is the source for|which function controls|help me understand the code behind',
'T':'find unit tests for|what covers|suggest tests for|which fixtures exercise|how can I verify|validate|help me test|check coverage of|suggest a test plan for|where are the assertions for',
'R':'review|identify risks in|look for edge cases in|what might break with|critique|check the correctness of|spot potential failures in|identify pitfalls in|what could go wrong with|flag unsafe assumptions about',
'IT':'trace the code and tests for|locate the logic and coverage of|show where we implement and test|explain and verify',
'IR':'trace and review|find the code and risks for|explain the logic and edge cases for|locate the source and critique',
'TR':'review the test coverage for|suggest regression tests for|find risky cases and tests for|check tests and failure modes for',
'ITR':'audit|do a deep dive into|investigate code tests and risks for|do a full review of|analyze implementation, verification and edge cases for',
'CHAT':'write a story about|make a joke about|write an email about|thank the team responsible for|tell a poem about|write a newsletter for|brainstorm a name for|make an illustration of|remind me to discuss|search the web about'}
FEATURES='indexing|search|drafts|onboarding|sign in|saving files|token parsing|handling tabs|output rendering|task scheduling|cache eviction|CSV import|billing|the queue|web preview|chat history|notification settings|uploading|the parser|the compiler|the editor|the API|the client|the backend|email generation|approval checks|intent detection|permissions|the app|the formatter'.split('|')
def data():
    for key,actions in TASKS.items():
        for action,feature,prefix in itertools.product(actions.split('|'),FEATURES,['','Please ','Could you ','In this repository, ']):
            yield 'Engineering roles?\n'+prefix+action+' '+feature,key
        for action,feature in itertools.product(actions.split('|'),FEATURES):
            yield 'Engineering roles?\nContext: We discussed '+feature+'.\nNow: '+action+' it',key
def prepare(dest,rt):
    dialogue.prepare(dest,rt/'model-fast')
    examples=list(dict.fromkeys(data()))
    random.Random(722).shuffle(examples)
    valid=[('Engineering roles?\n'+a+' data migration',k) for a,k in [('implement and verify','IT'),('look for flaws in','R'),('where are the tests for','T'),('where do we implement','I'),('write a short poem on','CHAT')]]
    for split,rows in [('train',examples),('valid',valid)]:
        with (dest/(split+'.jsonl')).open('w') as f:
            for q,a in rows:
                print(json.dumps(dict(messages=[dict(role='user',content=q),dict(role='assistant',content=a)])),file=f)
    cfg=json.loads((dest/'run.yaml').read_text())
    cfg.update(batch_size=4,iters=230,steps_per_eval=115,save_every=230,max_seq_length=96,learning_rate=.0001)
    (dest/'run.yaml').write_text(json.dumps(cfg))
if __name__=='__main__':prepare(*map(Path,sys.argv[1:]))
