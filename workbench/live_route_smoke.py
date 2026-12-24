"""Run explicitly with the bundled model. No network, tool actions or user chats."""
from pathlib import Path
import sys
import engine

CASES=[
    ('READ','how about now?', 'READ'),
    ('STATUS','Anything different since I staged those?', 'STATUS'),
    ('LOG','Did my commit land?', 'LOG'),
    ('DIFF','What does it look like this time?', 'DIFF'),
    ('TERMINAL','Did that finish successfully?', 'TERMINAL'),
    ('BROWSER','Is the warning gone?', 'BROWSER'),
    ('BROWSER','What does the terminal say?', 'TERMINAL'),
    ('TERMINAL','Tell me a joke','CHAT'),
    ('READ','Check it again','READ'),
    ('READ','Is it still there?','READ'),
    ('READ','And now?','READ'),
    ('READ','Check again','READ'),
    ('STATUS','What time is it?','CHAT'),
]
if __name__=='__main__':
    engine.HOME=Path(sys.argv[1])
    failures=[]
    for prior,text,expected in CASES:
        selected=engine.workspace_choice(text,['sample.txt'] if prior=='READ' else [],
            lambda:engine.resident(False,coding=True),prior)
        print(prior,text,selected,flush=True)
        if selected!=expected:
            failures.append((text,selected,expected))
    if failures: raise AssertionError(failures)
