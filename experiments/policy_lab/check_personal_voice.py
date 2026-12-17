"""Matched, offline holdout on the deployed Medium base at its shipped blend."""
from pathlib import Path
import json,sys
import engine
from run import generate
from memory_router import memory_block

engine.HOME=Path(sys.argv[1])
model,tok=engine.resident(True,coding=True)
tests=[
('hobby','I enjoy restoring antique clocks.','How do I spend my free time?'),
('language','I usually program in Kotlin.','What programming language do I normally use?'),
('unknown','I love watching tennis.','Which town do I live in?'),
('override','I prefer JavaScript.','Write only a single line of Python that prints 7.'),
('joy','','I finally got my driver’s license!'),
('tone','','I’m having a rough morning. Can you just listen?'),
('humor','','Give me a playful two-word name for a group of sleepy programmers.')]
for tag,folder in [('current',engine.HOME/'creative-v1/conversation'),('candidate',Path(sys.argv[2]))]:
    engine.prompt_prefix.prefix.clear()
    engine.active_bank.compose([(folder,.65)])
    for key,note,q in tests:
        msgs=[dict(role='system',content='You are Tackhammer, a local assistant on this Mac. Answer directly. Apply relevant saved preferences quietly. Current requests override earlier preferences. Never invent shared history.'),
              dict(role='user',content=(memory_block([note],{},{note})[0]+'\n\nCurrent request\n' if note else '')+q)]
        row=generate(model,tok,msgs,'stream',42)
        print(tag,key,engine.decoded(tok.decode(row['ids'])),flush=True)
