"""Small local decision layer. Recommendations cannot authorize actions."""
from functools import lru_cache
import json

EXAMPLES={
'diagnose':('investigate compiler errors and build failures','diagnose an exception crash panic in a stack trace','debug a failing unit test assertion','profile a memory leak high CPU and slow response','inspect locals step through a debugger breakpoint'),
'career':('write my resume experience and skills','tailor my cv to this job description','draft a cover letter for a job application','job hunting search for open positions and prepare for interviews'),
'story':('tell my personal story in my own voice','turn this memory into a memoir','write a personal essay about my life'),
'mail':('write a newsletter announcement','draft a marketing campaign email','create an HTML email news blast','compose a message in Gmail'),
'other':('write a Python program','open a web page','hello thank you','explain recursion','make a logo','read the project files','send an email now','write a unit test','create an image')}
GUIDE={
'career':'Use only supplied experience, dates, credentials and achievements. Ask for essential missing facts. Use a clear Markdown title, section headings and short accomplishment bullets. For job research distinguish verified openings from leads. Never claim to have applied.',
'story':'Preserve the narrator’s perspective, emotional tone and chronology. Anchor the opening in one supplied scene. Do not invent personal memories or quotations.',
'mail':'Prepare an unsent draft. Separate subject, preheader and body. Include a single clear call to action and mark any missing links. Never invent recipients, offers, deadlines or delivery.'}

@lru_cache(maxsize=1)
def prototypes():
    from vectors import encoder
    return encoder().encode([s for group in EXAMPLES.values() for s in group])

def classify(prompt,history):
    from vectors import encoder
    model=encoder()
    if not model or not prompt.strip() or prompt.startswith(('/','$','@')): return None
    recent=[x['user'][:300] for x in (history or [])[-2:] if x.get('user') and x.get('outcome')!='needs-work']
    vectors=model.encode([prompt[:500]]+recent)
    scores=prototypes()@vectors[0]
    if recent and len(prompt.split())<=10 and max(scores)<.55 and float(vectors[0]@vectors[-1])>.2:
        scores=.72*scores+.28*(prototypes()@vectors[-1])
    ranked=[]; start=0
    for kind,examples in EXAMPLES.items():
        ranked.append((float(max(scores[start:start+len(examples)])),kind))
        start+=len(examples)
    ranked.sort(reverse=True)
    score,kind=ranked[0]
    if kind!='other' and score>=.52 and score-ranked[1][0]>=.065: return kind

def predict(loader,adapter,query,budget):
    from run import generate
    from specialist_output import decoded
    model,tok=loader(True,adapter=adapter)
    row=generate(model,tok,query,'stream',budget)
    if len(row['ids'])>=budget: return {}
    result=json.loads(decoded(tok.decode(row['ids'])).strip())
    return result if isinstance(result,dict) else {}

MAIL_HINTS={
    'personal':'Write directly to one person. Keep the greeting and closing natural.',
    'invite':'Lead with the occasion. Include supplied time, place and RSVP details.',
    'launch':'Lead with the benefit. Use only substantiated product claims.',
    'news':'Lead with what changed, who is affected and when.',
    'digest':'Organize the highlights under brief descriptive headings.',
    'request':'State the decision or feedback needed and any supplied due date.'}

def advice(kind,prompt,home,loader,*,fast_ready=False):
    # Avoid unloading a larger resident checkpoint for a short style decision.
    if kind=='mail' and fast_ready and len(prompt)<=160:
        from email_draft import select
        style=select(prompt,home,loader)
        if style in MAIL_HINTS: return GUIDE['mail']+' '+MAIL_HINTS[style]
    if kind!='diagnose': return GUIDE.get(kind,'')
    if not (home/'workbench/lora-diagnose/adapter/adapters.safetensors').is_file(): return ''
    obj=predict(loader,'diagnose','Choose diagnostic and tool as JSON.\n'+prompt[:420],40)
    method={'compile':'first compiler diagnostic','trace':'first relevant application stack frame',
            'test':'smallest failing test and expected versus actual output','profile':'measured CPU and allocation profile',
            'debug':'breakpoint and local variables'}.get(obj.get('intent'))
    if method:
        return 'Consider the '+method+'. This is a diagnostic suggestion only. Never claim to have run a tool without evidence.'
    return ''
