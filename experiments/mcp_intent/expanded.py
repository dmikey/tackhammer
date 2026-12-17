"""Generate diverse, deterministic training features. Does not read evaluation sets."""
import csv,itertools,random,sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[2]/'workbench'))
from mcp_intent import discovery_features
rng=random.Random(7913)
subjects='interface|connector|integration|service|MCP|plugin|endpoint|extension|connection|server|add-on|toolkit'.split('|')
facets='features|functions|tools|actions|commands|operations|capabilities|options|skills|utilities|methods|abilities|API calls'.split('|')
items='documents|PDFs|teams|pending invitations|customers|campaigns|runs|scheduled tasks|datasets|files|members|images|spreadsheets|transactions|experiments|tickets|subscriptions|notebooks|sales|transactions|branches|records|unread emails|notes|versions|meetings|orders|photos|jobs|folders|releases|worksheets|permissions|keys|messages|workflows|employees|open issues|commits|tables|columns|comments|failed builds|projects|sessions|reports|charts|appointments'.split('|')
domains='gardening|basketball|ceramics|drawing|metalworking|plumbing|network maintenance|building furniture|debugging|editing music|learning Java|automotive repair|home improvement|cooking|farming|SQL development|animation|soldering|flooring|leatherworking|installing cabinets|welding|data science|hiking|marketing|web design|wood carving|photography|painting|engineering|medical coding|roofing|bread making|electrical work|sewing|stone cutting'.split('|')
writers='analysts|fabricators|electricians|bakers|farmers|designers|scientists|plumbers|electricians|mechanics|developers|photographers|students|potters|singers|painters|artists|architects|filmmakers|musicians|consultants|engineers|workers|sculptors|craftspeople|tailors|builders|programmers|researchers|admins|traders'.split('|')
prefix=['','please ','could you tell me ','hey ','also ','ok ','just curious ','in a nutshell ','quick question ','and ','wait ','by the way ','so ']
tail=['',' please',' again',' now',' for me',' right now',' exactly',' today']
rows={}
def add(label,forms,**fields):
    for form in forms.split('|'):
        args={k:v for k,v in fields.items() if '{'+k+'}' in form}
        for values in itertools.product(*args.values()):
            core=form.format(**dict(zip(args,values)))
            for _ in range(3 if len(args)<2 else 1):
                q=rng.choice(prefix)+core+rng.choice(tail)
                if rng.random()<.14:
                    j=rng.randrange(1,len(q)-1)
                    q=q[:j]+q[j+1:]
                rows[q]=label
add(1,'what {f} are exposed by that {s}|which {f} are on the {s}|tell me about its {f}|what {f} does this {s} offer us|how many {f} come with the {s}|give me the complete set of {f} on our {s}|let me see the {f} from this {s}|I need a summary of {f} on that {s}|what are the {s} {f}|show all {f} available via the {s}|does that {s} have any {f}|what other {f} does the {s} support|which of its {f} are usable|give me a brief introduction to its {f}|please enumerate the {f} in the {s}|show the total number of {f} on this {s}|could you explain the {s} and its {f}',s=subjects,f=facets)
add(1,'are we connected to the {s}|can we use this {s}|is that {s} accessible|does the {s} still work|is the {s} up|is my {s} responding|do you still have access to the {s}|what does that {s} let you do|what is this {s} capable of doing|what is possible over this {s}|why would I use the {s}|what purpose does this {s} serve|how could we benefit from this {s}|can you reach that {s}|are you signed in to the {s}|what kind of help does the {s} provide',s=subjects)
add(1,'how many {f} do we have|which {f} can we call|describe those {f}|can I get all {f}|what are its top {f}|what {f} are enabled|what new {f} are there|list {f} by name|what {f} could I use|just count its {f}|show the {f} it has|what {f} are does it include|how many different {f} are available|overview of these {f}|what else is among its {f}',f=facets)
add(1,'what can it do for us|why is it useful|what do we have there|give me every name|what can it help with|what is possible there|how many in total|can we use it now|are we linked|what can it accomplish|how many did that find|just a number|tell me the total|all of them in order|what good is it')
add(0,'how many {i} do we have|check those {i}|show me every one of my {i}|can you use this to export {i}|look up my {i}|fetch all {i}|how many {i} are available|which {i} can you find|what are the {i} in this folder|give me the total for these {i}|what do these {i} say about it|what can we do about the {i}|print the names of all {i}|what are those {i} used for|could you delete the {i}|can I see my active {i}|summarize the {i} for me|count the {i} from yesterday',i=items)
add(0,'which tools are suitable for {d}|what tools do you recommend for {d}|what should I buy for {d}|tell me about {d}|I want to use it for {d}|what do I need to get started in {d}|do you know how to help with {d}|what is possible with {d}|how many tools are required for {d}',d=domains)
add(0,'what tools do {w} use|which tools are popular among {w}|what equipment do {w} need|what are common tools for {w}|list some tools for {w}|help me find tools for {w}',w=writers)
add(0,'how do I configure a {s}|why is my {s} broken|fix the {s} settings|start the {s}|what went wrong with this {s}|explain how a {s} works|what is a {s}|why did the {s} disconnect|write a {s} in Python|can we remove the {s}|how do I upgrade the {s}|what do the {s} logs mean|how do I integrate a {s} into my project',s=subjects)
add(0,'hello|how much is left|thank you|go ahead|run that|let us try it|when will it finish|give me an example of a poem|how is the weather|please stop it|what do you know about me|open a browser|run tests|help me build a site|try again|tell me a story|make an image|start training|what can you do for me')
if __name__=='__main__':
    samples=list(rows.items())
    rng.shuffle(samples)
    writer=csv.writer(sys.stdout,lineterminator='\n')
    seen=set()
    for text,label in samples:
        row=tuple(discovery_features(text,rng.randrange(2)).values())
        if row in seen:continue
        if not seen:writer.writerow([*discovery_features(text,0),'discovery'])
        seen.add(row)
        writer.writerow([*row,label])
