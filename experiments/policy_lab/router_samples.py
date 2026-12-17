"""Synthetic development data only. Export similarities, never chat text."""
import csv,sys
from memory_router import DOMAINS
from vectors import encoder

groups={
'voice':"""How's your morning going|Hey there|Good to see you|I feel a bit lonely|Today was pretty tough|Let's chat about our day|Thanks for listening|My first day went well|I need a little encouragement|I'm nervous about tomorrow|How are you doing|Just wanted to say hello|You made me smile|What do you like to do|I'm feeling hopeful|Can we talk for a minute|I'm exhausted|My friend moved away|I'm excited about this weekend|Nice meeting you|Good night|Tell a silly joke|I need a laugh|Roast my messy desk|Pun about a pear|A dry bit of humor|Make me laugh|Be playful for a moment|Funny comeback please|Tell me a joke about a keyboard|Can you cheer me up|I finally finished|That was funny|Guess what happened|What should I call you|You are kind|I feel overwhelmed|Let's have a conversation|I'm proud of myself|Thanks so much""",
'task':"""Find the bug in this code|Fix my Rust build|Explain a Python list|Write unit tests|Run the shell script|Summarize a CSV|Read this worksheet|Find missing totals|Compute my sales average|Check a git branch|What is gravity|Explain quantum physics|What's the time|Tell me today's news|Open a web page|Search for documentation|Describe this photo|Draw a frog|Make the sky lighter|Paint a landscape|Design a brand mark|Improve lighting|Change the background|Compare image styles|Help me with audio|Remove microphone noise|Fix vocal hiss|Mix a song|What is a compressor|Record a podcast|Trim the movie|Color grade video|Edit animation frames|Plan a film shoot|Cut the footage|Create a timelapse|Write a funny story|Rewrite that paragraph|Edit a short email|Draft a proposal|Write a novel|Design a game|Fix player movement|Plan a level|Build a website|Read this file|List all folders|Show me a chart|Debug a memory leak|Review database indexes|How does docker work|Check my deployment|Where is my document|Schedule a meeting|Find my last decision|How to tell a joke on stage|What is social anxiety|How do I make friends|Quote a line of dialogue|Build a chat assistant"""}
if __name__=='__main__':
    m=encoder()
    anchors=m.encode([v[0] for v in DOMAINS.values()])
    out=csv.writer(sys.stdout)
    out.writerow([*DOMAINS,'target'])
    for label,phrases in groups.items():
        for vec in m.encode(phrases.split('|')):
            out.writerow([*(f'{x:.4f}' for x in anchors@vec),label])
