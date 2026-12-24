"""Local MCP conversation features. Inputs are current text and verified pane state."""
import re
from functools import lru_cache

PROTOTYPES = {
    'overview': 'what can it do|which tools does it expose|capabilities of the integration|what functions are available|explain its features|what does this connection support|what can we accomplish with it|what is it capable of|what actions are possible|what does it offer',
    'list': 'list all tools|give me every name|full inventory|enumerate those|show them all|complete catalog|print the entire list',
    'count': 'how many are there|total number of tools|what is the count|how many does it have',
    'access': 'can you use it|do you have access|are we still connected|can it be reached|is the server online|does it work',
    'other': 'create a project|what tools should i buy|how do i write code|run this|list files|tell me a joke|what is a connection|open the browser|is my internet working|check the job|write an email',
}

def grams(text):
    return {word[i:i+3] for w in text.split() for word in [' '+w+' '] for i in range(len(word)-2)}

@lru_cache(maxsize=1)
def examples():
    return {k:[grams(s) for s in v.split('|')] for k,v in PROTOTYPES.items()}

def features(prompt, active, catalog):
    words=re.findall(r"\w+",prompt.casefold())
    parts=grams(' '.join(words))
    row={k:round(max(2*len(parts & e)/(len(parts)+len(e)) for e in group),3)
         for k,group in examples().items()}
    row.update(active=int(active), prior_catalog=int(catalog), length=len(words),
        reference=int(bool(set(words)&set('it its them those that this there these same their they'.split()))),
        subject=int(bool(set(words)&set('integration plugin mcp connection server connector service endpoint'.split()))),
        scope=int(bool(set(words)&set('tools tool features abilities capabilities operations options actions commands functions skills'.split()))))
    return row

# Labeled example retrieval, not a list of permitted words.
@lru_cache(maxsize=1)
def bank():
    from vectors import encoder
    model=encoder()
    if model is None:return None
    examples=[(k,s) for k,text in PROTOTYPES.items() for s in text.split('|')]
    import json
    from pathlib import Path
    data=json.loads(Path(__file__).with_name('mcp-examples.json').read_text())
    examples.extend((k,text) for k,items in data.items() for text in items)
    contrast={
        'overview':'what tools are available to you|what can your tools do|what can we do using this connection|what is included in its toolbox|explain what I can do using those tools|which tools do you have access to|what is possible using that integration|what capabilities are provided by this service|what is it able to do for us',
        'other':'how many items are in that folder|how many entries are shown in the document|how many issues are in the repository|count the number of records|what is the price of this subscription|what is an integration|define a server|disable that extension|what do those words mean|why is the network disconnected|show me the names of my contacts|which tools do I need for home improvement|what can we do about this issue|print all the pages|what are my choices for today|how do I resolve network problems|does this website support SSL|which tools are useful for construction|what tools can you use for a hobby|list all items in the directory|what tools do you have at home',
        'access':'is the integration available|is the connector responding|is my connection live|can we reach that service'
    }
    examples.extend((k,t) for k,v in contrast.items() for t in v.split('|'))
    for noun in ('plugin','connector','service','integration','connection','server','endpoint'):
        examples.extend([
            ('overview',f'what could this {noun} help me with'),
            ('overview',f'what is possible using the {noun}'),
            ('overview',f'what does that {noun} enable us to do'),
            ('overview',f'what can this {noun} do'),
            ('access',f'is this {noun} working'),
            ('access',f'does that {noun} respond now'),
            ('other',f'what is a {noun}'),
            ('other',f'what is an MCP {noun}'),
            ('other',f'describe what a {noun} means'),
            ('other',f'configure the {noun} settings'),
            ('other',f'why did this {noun} fail'),
            ('other',f'please disable the {noun}'),
            ('overview',f'what is supported through this {noun}'),
            ('count',f'how many in total for this {noun}'),
            ('other',f'does that {noun} support TLS'),
        ])
    for noun in ('tools','functions','abilities','actions','operations','capabilities','features','commands'):
        examples.extend([
            ('overview',f'which {noun} do you have on there'),
            ('overview',f'what are its supported {noun}'),
            ('overview',f'give me a summary of its {noun}'),
            ('overview',f'what {noun} can I access'),
            ('list',f'show me the names of all {noun}'),
            ('count',f'what is the total number of {noun}'),
        ])
    for noun in ('accounts','emails','records','orders','customers','events','files','downloads','experiments','items','pages','models','rows','jobs'):
        examples.extend([
            ('other',f'how many {noun} are in this folder'),
            ('other',f'what is the number of {noun}'),
            ('other',f'can you use it to fetch all {noun}'),
            ('other',f'list all my {noun}'),
            ('other',f'give me the names of my {noun}'),
        ])
    return model,examples,model.encode([s for _,s in examples])

def nearest(prompt):
    data=bank()
    if data is None:return {}
    model,examples,vectors=data
    scores=vectors@model.encode([prompt])[0]
    result={}
    for (kind,text),score in zip(examples,scores):
        if kind not in result or score>result[kind][0]:
            result[kind]=(float(score),text)
    return result

SYSTEM="""Classify the current request as TOOLS or OTHER.
TOOLS asks about which software tools the connected integration offers, what they do, their names, number or availability.
OTHER asks to perform a task, fetch data, asks about a different subject, general help, technical support or physical tools.
Which actions can I use? -> TOOLS
How many results did I get? -> OTHER
What does this connector provide? -> TOOLS
Execute the task -> OTHER
What is a server? -> OTHER
What features are supported? -> TOOLS
Output only TOOLS or OTHER."""

def model_vote(generate, prior, prompt):
    text=f"Previous question: {prior[:200]}\nClassify this new message: {prompt[:600]} ->"
    answer=generate(SYSTEM,text)
    if isinstance(answer,str):
        label=answer.strip().casefold().strip('."')
        if label in ('tools','other'):return label
    return None

@lru_cache(maxsize=1)
def lexicon():
    return sorted({w for _,text in bank()[1] for w in text.casefold().split() if len(w)>=6})

@lru_cache(maxsize=512)
def correct(word):
    # Only repair close typographical variants. Never modify the actual tool query.
    import difflib
    candidates=difflib.get_close_matches(word,lexicon(),n=1,cutoff=.90)
    return candidates[0] if candidates else word

def classify(prompt, prior, infer=None):
    """Decide whether to refresh a verified catalog. Never select an action."""
    if not prompt.strip() or len(prompt)>600:return None
    if re.search(r"\b(?:use|using)\s+(?:it|that|this)\s+to\s+\w+",prompt,re.I):
        return None
    if not bank():
        return 'overview' if infer and model_vote(infer,prior.get('user',''),prompt)=='tools' else None
    # Strip conversational lead-ins for similarity scoring, keeping the full prompt for Qwen.
    content=re.sub(r"^(?:(?:okay|ok|so|well|hey|thanks|cool|great|also|then|now|please|and|alright)[,!. ]+)+",
                   "",prompt.strip().casefold())
    text=re.sub(r'\b[a-z]{6,}\b',lambda m:correct(m.group()),content)
    catalog=bool(re.search(r'\b\d+ tools? available\b',prior.get('assistant',''),re.I))
    row=discovery_features(text,catalog)
    probability=discovery_probability(row)
    scores={k:.78*row['sim_'+k]+.22*row[k] for k in PROTOTYPES}
    if catalog and row['reference']:
        scores['list']+=.04
        scores['count']+=.04
    best=max(scores,key=scores.get)
    positive=max(v for k,v in scores.items() if k!='other')
    negative=scores['other']
    evidence=.5 if probability is None else probability
    # New concepts can redirect a request even when most of its words are familiar.
    if row['sim_other']>.84 and row['sim_other']>max(row['sim_'+k] for k in PROTOTYPES if k!='other'):
        return None
    if row['weakest']<.3 and row['drift']>.5 and row['difference']<0:
        return None
    if evidence<.25 and row['weakest']<.30 and positive<.60 and not row['scope']:
        return None
    if not (row['scope'] or row['subject'] or row['reference']) and positive<.61:
        return None
    # A direct reference to a capability is stronger than a shared verb in an unrelated example.
    refers_to_catalog=row['scope'] and row['reference'] and evidence>=.5 and positive>.6
    if best=='other' and negative>.70 and not refers_to_catalog:return None
    # With an explicit back-reference and no new topic, require agreement
    # between retrieval and the tree before skipping the model tie-breaker.
    continuity=row['reference'] and row['weakest']>.8 and positive>negative and evidence>=.5
    strong=continuity or refers_to_catalog or (positive>=.62 and positive>negative) or (
        evidence>=.80 and positive>.48 and positive>negative and row['weakest']>.2)
    if best=='count' and not (row['scope'] or row['subject']) and row['length']>6 and evidence<.65:
        return None
    if not (row['reference'] or row['subject']) and row['length']>6 and evidence<.65:
        if not infer:return None
        strong=False
    if not strong and not (row['scope'] and row['subject']):
        if infer:
            if model_vote(infer,prior.get('user',''),prompt)!='tools':return None
        elif best=='other' or positive<.4 or evidence<.25:return None
    if re.search(r'\b(how many|count|number of|total|size of)\b',text):
        return 'count'
    if re.search(r'\b(list|all|every|enumerate|names?|catalog|inventory|directory)\b',text):
        return 'list'
    if not row['scope'] and (best=='access' or
            (row['sim_access']>.7 and re.match(r'(?:can|could|is|are|does|do|did)\b',text))):
        return 'access'
    return 'overview'

@lru_cache(maxsize=1)
def anchors():
    model,examples,_=bank()
    groups=[]
    for positive in (True,False):
        words=sorted({word for kind,text in examples if (kind!='other')==positive
                      for word in re.findall(r'\w+',text.lower()) if len(word)>2})
        groups.append(model.encode(words))
    return groups

def discovery_features(text, catalog):
    """Measure sentence similarity and whether its individual concepts shift topic."""
    scores=nearest(text)
    row=features(text,True,catalog)
    row.pop('active')
    row.update({'sim_'+k: round(v[0],3) for k,v in scores.items()})
    model=bank()[0]
    words=[w for w in re.findall(r'\w+',text.casefold()) if len(w)>2]
    vectors=model.encode(words or [text])
    pos,neg=[(vectors@a.T).max(axis=1) for a in anchors()]
    row.update(alignment=round(float(pos.mean()),3),weakest=round(float(pos.min()),3),
               drift=round(float((neg-pos).max()),3),difference=round(float((pos-neg).mean()),3))
    return row

@lru_cache(maxsize=1)
def discovery_policy():
    import json
    from pathlib import Path
    return json.loads(Path(__file__).with_name('mcp-discovery.json').read_text())

def discovery_probability(row):
    """Bounded, data-only evaluation. A model cannot request a connection or a call."""
    import struct
    try:
        tree=discovery_policy()
        for _ in range(40):
            if type(tree) in (int,float):
                return tree if 0<=tree<=1 else None
            name,threshold,left,right=tree
            value=struct.unpack('f',struct.pack('f',row[name]))[0]
            tree=left if value<=threshold else right
    except (KeyError,TypeError,ValueError,OSError,OverflowError):
        return None
