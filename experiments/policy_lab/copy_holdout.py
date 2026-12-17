from copy_policy import classify
from pathlib import Path
import json
weights=json.loads(Path(__file__).with_name('copy-policy.json').read_text())
pairs=[
('Each value yielded must be independent','References should point at the same dictionary'),
('Avoid aliasing previously produced maps','Avoid cloning maps for read-only consumers'),
('Clone every outgoing row','The generator must reuse its internal storage'),
('Copy the current list before yield','Preserve reference equality between results'),
('A mutable result leaks into earlier responses','Avoid making extra copies for performance'),
('The consumer requires a snapshot','Expose the original list to the consumer'),
('Do not share output dictionaries','Do not make separate copies per step'),
('Create an independent result per iteration','Always use the same instance'),
('Make a fresh copy for the caller','Provide a live reference instead of a copy'),
('Yield distinct snapshots of the mapping','Identity must remain unchanged'),
('Separate the generated objects to avoid shared state','No duplication of the underlying object is allowed'),
('Later edits must not mutate previous data','Let changes propagate to all previously emitted values')]
for column,expected in enumerate(('copy','keep')):
    labels=[classify(weights,p[column]) for p in pairs]
    print(expected,labels.count(expected),'abstained',labels.count('unsure'),'errors',[p[column] for p,y in zip(pairs,labels) if y not in (expected,'unsure')])
