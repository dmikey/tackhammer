"""Bounded, read-only parallel roles run serially on one resident model."""
from pathlib import Path
from specialist_output import decoded
import re

ROLES=(
    ('Implementation', 'entry point implementation definition', 'Locate the relevant implementation. Include exact source paths.'),
    ('Tests', 'unit test fixture expected behavior regression', 'Identify relevant tests and one useful verification. Describe evidence only.'),
    ('Review', 'edge cases errors validation behavior', 'Identify one edge case or uncertainty visible in the provided sources.'),
)

def roles_for(prompt):
    """Select complementary read-only perspectives from the user request alone."""
    text=prompt.lower()
    if re.search(r"\b(?:no|skip|without|avoid|don.t use) (?:sub)?agents?\b",text):return ()
    if re.search(r'\b(?:deep dive|comprehensive review|audit|go wide|full review)\b',text):
        return ROLES
    implementation = re.search(r'\b(?:trace|investigate|debug|diagnose|implementation|root cause|architecture|how does|explain|refactor)\b',text)
    tests = re.search(r'\b(?:tests?|testing|coverage|regressions?|verify|validation)\b',text)
    review = re.search(r'\b(?:review|risks?|edge cases?|critique|correctness|regressions?|tradeoffs?)\b',text)
    return tuple(role for role,needed in zip(ROLES,(implementation,tests,review)) if needed)


FOCUS={
    'Implementation':{'definition':'class function definition','caller':'invoke caller entry point','state':'store cache save update','failure':'error exception raise throw'},
    'Tests':{'unit':'test assert expected','integration':'integration smoke workflow','fixture':'mock fixture setup','regression':'regression failing reproduce'},
    'Review':{'bounds':'limit length empty index','concurrency':'async lock await race','cleanup':'close release cleanup finally','errors':'except catch error return'},
}

def predict(key,question,loader,home):
    if not (home/'workbench'/('lora-'+key)/'adapter/adapters.safetensors').is_file():
        return ''
    try:
        from run import generate
        model,tok=loader(True,adapter=key)
        row=generate(model,tok,question,'stream',7)
        return decoded(tok.decode(row['ids'])).strip()
    except (ImportError,OSError,RuntimeError,ValueError,KeyError):
        return ''

def route(request,loader,home):
    prompt=request['instruction']
    excluded=set(request.get('excluded_roles') or ())
    if prompt.startswith('/') or re.search(r"\b(?:no|skip|without|avoid|don.t use) (?:sub)?agents?\b",prompt,re.I):
        return ()
    eligible=tuple(r for r in ROLES if r[0] not in excluded)
    baseline=tuple(r for r in roles_for(prompt) if r in eligible)
    if not eligible:
        return baseline
    history=request.get('history') or []
    context='Context: '+history[-1].get('user','')[:120]+'.\nNow: ' if history and len(prompt)<64 else ''
    import turn_policy
    def consult():
        label=predict('roles','Engineering roles?\n'+context+prompt[:500],loader,home)
        if not label:return explicit
        return label if label in ('I','T','R','IT','IR','TR','ITR') else ''
    explicit=''.join(r[0][0] for r in baseline)
    scores=turn_policy.score(prompt)
    label=turn_policy.select(scores,explicit,consult)
    if context and not label and len(prompt.split())<=4 and not explicit:
        label=consult()
    return tuple(r for r in eligible if r[0][0] in label)

def evidence_lines(hit,prompt):
    """Rerank within already authorized excerpts, never reopen a larger scope."""
    lines=hit['text'].splitlines()
    start,end=0,len(lines)
    if lines and hit['path'].endswith('.py') and prompt.strip():
        try:
            from swe import locate
            from hybrid_specialists import ranker
            tree=ranker()
            blocks=locate.source_candidates(prompt[:650],[(Path(hit['path']),lines)])
            if blocks:
                (_,first,end),_=max(blocks.items(),key=lambda pair:(
                    locate.score(tree,pair[1]),pair[1]['symbol'],pair[1]['overlap'],-pair[0][1]))
                start=first-1
        except (ImportError,OSError,KeyError,ValueError,AttributeError,TypeError):
            start,end=0,len(lines)
    return [(i,line.strip()) for i,line in enumerate(lines[start:end],start) if line.strip()]


def investigate(root,prompt,roles,loader,home,progress):
    from telemetry import publish
    from workspace import index
    source=index(str(Path(root).resolve()))
    findings=[]
    for number,(title,terms,task) in enumerate(roles,1):
        progress(f'Subagent · {title} · Running')
        publish(stage=f'Agent {number}/{len(roles)} · {title}',model='Qwen3 0.6B')
        label=predict('role-'+title.lower(),'Evidence focus: '+prompt[:500],loader,home)
        focus=FOCUS[title].get(label,'')
        hits=source.search(prompt[:650]+' '+(focus or terms))[:2]
        # Quote the best matching line verbatim. Do not synthesize test results.
        terms=set(re.findall(r'\w{3,}',(prompt[:650]+' '+focus).lower()))
        def score(item):
            return len(terms.intersection(re.findall(r'\w+',item[1].lower())))
        excerpts=[]
        for h in hits:
            lines=evidence_lines(h,prompt)
            if lines:
                offset,text=max(lines,key=score)
                excerpts.append(f"{h['path']}:{h['start']+offset} {text[:120]}")
        status='Done' if excerpts else 'No relevant source'
        summary=(label+' · ' if focus and excerpts else '')+'\n'.join(excerpts)
        findings.append(dict(role=title,status=status,summary=summary[:460]))
        progress(f'Subagent · {title} · {status}')
    return findings
