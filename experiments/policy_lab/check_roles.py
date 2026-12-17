import os,engine,json
from pathlib import Path
from specialists import roles_for
from run import generate
engine.HOME=Path(os.environ['rt'])
root=Path(os.environ['roles'])
cases={
'I':['Which routine loads the settings?','Walk me through token refresh','Find where the cache gets invalidated','Explain how the parser handles escapes','Trace execution from the submit button'],
'T':['Find tests for new accounts','What verifies these conditions?','Which unit cases cover the renderer?','Suggest assertions for this code','Check the test matrix for sync'],
'R':['Review the retry loop','Flag boundary conditions in the limiter','Critique the storage design','Assess the risk of race conditions','What can go wrong in this method?'],
'IT':['Trace execution and identify tests','Explain this implementation and its tests','Show the handler and how to verify it'],
'TR':['Review the tests for this module','Suggest tests for edge cases','What regressions could our tests miss?'],
'IR':['Explain the code and review its risks','Trace the implementation and identify pitfalls'],
'ITR':['Audit the whole feature','Review implementation, tests and edge cases','Do a deep dive on this change'],
'CHAT':['Review my resume','How does a solar eclipse work?','Write a funny introduction','Is there a coffee shop nearby?','Test my vocabulary','Make a browser preview of this newsletter','Tell me a bedtime story','Draw a cat']}
model,tok=engine.resident(True)
engine.active_bank.select(root/'adapter')
with (root/'checks.jsonl').open('w') as f:
    for role,qs in cases.items():
        for q in qs:
            baseline=''.join(r[0][0] for r in roles_for(q)) or 'CHAT'
            row=generate(model,tok,'Engineering roles?\n'+q,'stream',7)
            actual=engine.decoded(tok.decode(row['ids'])).strip()
            print(json.dumps(dict(q=q,expected=role,baseline=baseline,actual=actual,seconds=row['seconds'])),file=f,flush=True)
