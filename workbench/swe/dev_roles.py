"""Measure role composition on development-only intent prompts."""
import os,engine
from pathlib import Path
from run import generate
engine.HOME=Path(os.environ['rt'])
pairs=[
 ('definition','Locate the declaration of the parser.'),('definition','Find where the API is defined.'),('definition','Which module implements the handler?'),
 ('caller','Trace who invokes that callback.'),('caller','Which caller starts the session?'),('caller','Find the entry point for the worker.'),
 ('state','Cached pages stay stale after update.'),('state','What persists the edited value?'),('state','Trace a write to the store.'),
 ('failure','An exception occurs on malformed keys.'),('failure','Find where parsing raises this error.'),('failure','Traceback when opening the file.')]
m,t=engine.resident(True)
for aux in [None,'role-review','repair','intent']:
    parts=[(engine.HOME/'workbench/lora-role-implementation/adapter',1.)]
    if aux:parts.append((engine.HOME/'workbench'/('lora-'+aux)/'adapter',.2))
    engine.active_bank.compose(parts)
    answers=[engine.decoded(t.decode(generate(m,t,'Evidence focus: '+q,'stream',7)['ids'])).strip() for _,q in pairs]
    print(aux,sum(a==p[0] for a,p in zip(answers,pairs)),answers,flush=True)
