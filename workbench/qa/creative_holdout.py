"""Separate candidate scores from end-to-end creative generation."""
from pathlib import Path
import json,sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from train_creative_intent import candidates

positive = [
    'Can you give me a graduation address', 'An original lullaby', 'Come up with a campfire yarn',
    'I want a wedding vow', 'Make a theatrical skit', 'Craft a dramatic soliloquy for two actors',
    'We need an opening number', 'I would like a long satirical column', 'Draft a documentary voiceover',
    'Help me invent a folk legend', 'We need a campaign anthem', 'Create an epic fantasy prologue',
    'I need a comedy sketch','Give me a reflective journal entry','An original haibun',
    'Tell me a ghost story', 'Compose a villanelle', 'Produce a one act drama',
    'I need a commencement speech', 'A festival closing address'
]
negative = [
    'Parse a screenplay in Node', 'Help me debug my rhyme generator','An API for bedtime stories',
    'Tell me about the history of opera','Is my article persuasive', 'Compare two poems',
    'Make a blog engine', 'Schedule an interview', 'Fix the spacing in a newsletter',
    'Prepare a list of popular songs', 'Upload my radio play', 'When did dramatic monologues emerge',
    'Summarize a novel', 'Which play won', 'Draft a React component', 'Shorten my keynote',
    'Post a poem', 'Generate a chapter index', 'Create a newsletter subscription form',
    'I need a shell script to count verses'
]
if __name__=='__main__':
    model=json.loads(Path(sys.argv[1]).read_text())
    for group,expected in [(positive,True),(negative,False)]:
        scores=candidates(group,model['weights'])
        missed=[q for q,s in zip(group,scores) if (s>0)!=expected]
        print('creative' if expected else 'other',len(group)-len(missed),'/',len(group),missed)
