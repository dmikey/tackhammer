"""Run with Tackhammer's runtime Python from its Runtime directory.
This reports evidence checks separately from human assessment of decision quality.
Development cases come first. Keep all examples out of training.
"""
import json,sys,time
from pathlib import Path
sys.path.insert(0,str(Path.cwd()/'workbench'))
import engine
from run import generate
from search_review import SYSTEM,FULL_GUIDANCE,user,grounded,violates_choice
cases=[
('We need a venue for 45 people with step-free access. Which should I visit?', 'Lime Hall seats 60 and has a step-free entrance.', 'Brook Room seats 40 and has a wide ramp.'),
('Which printer fits a deadline of Tuesday?', 'Wren Prints offers Wednesday pickup at $45.', 'Lyric Print offers Tuesday pickup for $60.'),
('Our backup must work offline. Which option should we test?', 'Copper requires a cloud login at startup.', 'Ash stores encrypted copies locally without a connection.'),
('I need a weekend class under $70. Any fit?', 'Paper House has a Saturday class for $90.', 'Fern School offers only a Monday class for $65.')]
cases.extend([("I need a weekday appointment under $50.", "Arc offers Sunday for $35.", "Row offers Friday for $48."),("Which van can carry 12 passengers?", "Wind holds 11 passengers.", "Mist carries 8 passengers."),("Find a guide with Italian narration.", "Red Tours offers English only.", "Blue Walk includes Italian narration."),("I need delivery by Friday.", "Dale delivers Saturday.", "Hop delivers Thursday.")])

small='--specialist' in sys.argv
model,tok=engine.resident(small,coding=True,adapter='q35-judgment' if small else None)
assert engine.active_directory.name==('0.8B' if small else '4B')
for i,(query,a,b) in enumerate(cases):
    start=time.monotonic()
    messages=[dict(role='system',content=SYSTEM if small else FULL_GUIDANCE),dict(role='user',content=user(query,a,b))]
    row=generate(model,tok,messages,'stream',150)
    text=engine.decoded(tok.decode(row['ids']))
    pair=[(1,a,''),(2,b,'')]
    print(json.dumps(dict(model=engine.active_directory.name,case=i,seconds=round(time.monotonic()-start,2),
        evidence=grounded(text,pair,query),conflict=violates_choice(text,query,pair),answer=text)),flush=True)
