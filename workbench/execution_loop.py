"""Evidence-based tool completion. Only retry explicitly replayable steps."""
import re
import math


def execute(goal, run, verify, report, repair=None, *, evidence=None):
    """A repair must use the original scope. Never replay a write or approval."""
    from plan_review import check as review_step
    review_step(goal, evidence or goal)
    report('Plan · '+goal)
    feedback=''
    for attempt in range(2):
        report('Checking the result again' if attempt else 'Gathering evidence')
        result=repair(feedback) if attempt else run()
        if result.get('error') or result.get('route') in ('Stopped','Redirected') or any(
                result.get(k) for k in ('pending_tool','web_query','browser_goal','need_project')):
            return result
        report('Verifying · '+goal)
        problem=verify(result)
        if not problem:
            if result.get('verified') is False: return result
            report('Checked · '+goal)
            return result
        if not repair or attempt or problem==feedback:
            break
        feedback=problem
        report('Retry · '+problem)
    report('Blocked · '+problem)
    return dict(answer=problem,route='Verification',verified=False)


def _pdf_excerpts(pages, question):
    """Prefer a small set of original sentences when generated prose fails review."""
    current = question.rsplit('\nCurrent request: ', 1)[-1].casefold()
    ignore = set("are can could did does from for how have here his her its may please read should show tell that the their there these this those use was were what when where which who why will with would you your and pdf document page according".split())
    def terms(text):
        return set(re.findall(r"[^\W_]{3,}",text.casefold())) - ignore
    wanted = terms(current)
    temporal = bool(re.search(r'\b(when|day|date|time|hour)\b',current))
    clock = re.compile(r'\b(?:\d{1,2}:\d{2}|\d{1,2}\s*[ap]m|noon|midnight|(?:mon|tues|wednes|thurs|fri|satur|sun)day)\b', re.I)
    matches = []
    for n, page in enumerate(pages,1):
        for line in re.split(r'(?<=[.!?])\s+|\n+',page):
            line = line.strip()
            if not line or len(line)>400: continue
            score = len(wanted & terms(line)) + int(temporal and bool(clock.search(line)))
            if score:
                matches.append((-score,n,line))
    selected = {}
    for _,n,line in sorted(matches,key=lambda m:m[0]):
        selected.setdefault(line,n)
        if len(selected)==4: break
    return '\n\n'.join(f'“{line}” (Page {n})' for line,n in selected.items())


def document(pages, answer, report, *, question=''):
    def verify(result):
        text=result.get('answer') or ''
        refs=[int(n) for n in re.findall(r'(?i)\bpage\s+(\d{1,7})\b',text)]
        if not refs or result.get('truncated'):
            return 'I couldn’t verify the summary. Cite each claim as (Page N) using the supplied text.'
        if any(not 1<=n<=len(pages) or not pages[n-1].strip() for n in refs):
            return 'A citation points outside the supplied PDF text. Cite only available pages.'
        # A single shared word anywhere in the answer cannot ground a whole paragraph.
        # Keep the citation attached even if punctuation precedes it.
        citation = re.compile(r'(?i)\bpage\s+(\d{1,7})\b')
        normalized = re.sub(r'([.!?])\s+(\(Page\s+\d+\))', r' \2\1', text, flags=re.I)
        stop = set("a an the this that these those of on in to by from at page and or for with is are was were be it its you your should can could will would must have has do does please as they their he she stated states document pdf according".split())
        def words(line):
            return set(re.findall(r"[^\W_]+", line.casefold())) - stop
        tokens = {n:words(pages[n-1]) for n in set(refs)}
        for sentence in re.split(r'(?<=[.!?])\s+|\n+', normalized):
            claim = citation.sub('', sentence)
            terms = words(claim)
            if not terms: continue
            numbers = {int(n) for n in citation.findall(sentence)}
            if not numbers:
                return 'I couldn’t verify every sentence. Use only cited PDF facts and omit commentary.'
            evidence = set().union(*(tokens[n] for n in numbers))
            if any(not terms.intersection(tokens[n]) for n in numbers) or len(terms & evidence) < len(terms)*0.6:
                return 'I couldn’t match the summary to the cited pages. Use only short direct excerpts, each with (Page N).'
            if any(any(c.isdigit() for c in word) and word not in evidence for word in terms):
                return 'I couldn’t verify the figures. Copy numbers and dates exactly from each cited page.'
        if not words(citation.sub('', text)):
            return 'Include a short supporting quote from a cited page.'
    result = execute('PDF summary with page references',lambda:answer(''),verify,report,answer,evidence='Match citations to the supplied pages')
    if question and result.get('route') == 'Verification' and result.get('verified') is False and not result.get('error'):
        excerpt = _pdf_excerpts(pages,question)
        if excerpt:
            report('Showing matching PDF excerpts')
            return dict(answer=excerpt,route='PDF excerpts')
        result['answer'] = 'I couldn’t confirm that from the available PDF text.'
    return result


def table(request,report):
    from table_tool import inspect
    q=request['instruction']
    chart=bool(re.search(r'(?i)\b(chart|plot|graph|visuali[sz]e)\b',q))
    def run():
        points=[] if chart else None
        summary=inspect(request['root'],request['relative'],q,points)
        result=dict(answer=summary,route='Local table')
        if points:result['chart']=points
        return result
    def verify(result):
        if chart and not result.get('chart'):
            return result['answer']+'\n\nNo chart rendered. Choose a sheet and a numeric column with populated values.'
        if any(not math.isfinite(p['value']) for p in result.get('chart',[])):
            return 'Values exceed the chart’s numeric range.'
    return execute('Chart with source values' if chart else 'Compute table statistics',run,verify,report,
                   evidence='Require finite plotted values from nonempty rows' if chart else 'Check the computed statistics against the source table')


def image(subject,render,report):
    def verify(result):
        if not result.get('generated_png') or result.get('image_seed') is None:
            return 'The renderer did not return a viewable image.'
        if not result.get('inspection_complete'):
            # Preserve the artifact even when visual verification is unavailable.
            result.update(verified=False,answer='The image rendered, but I couldn’t verify its contents.')
            report('Visual inspection inconclusive')
    return execute('Render and inspect image',lambda:dict(render(subject),image_prompt=subject),verify,report,evidence='Check the rendered PNG, seed and visual inspection')


def draft(create,report):
    def verify(result):
        if not result.get('email_draft') or (result.get('email_preview') and not result.get('email_html')):
            return 'The draft or requested preview is missing. Nothing was sent.'
    return execute('Prepare an unsent email',create,verify,report,evidence='Require a draft and any requested HTML preview')

# This flags a missing receipt. It cannot grant any tool permissions.
CLAIM=re.compile(
    r"(?im)^\s*(?:sure[,!. ]+|okay[,!. ]+)?(?:i(?:['’]ll| will|['’]ve| have|['’]m| am)?|let me)\s+"
    r"(?:now |just |already |successfully |go ahead and )?"
    r"(?:run|running|ran|built|build|building|fix(?:ed|ing)?|deploy(?:ed|ing)?|generat(?:e|ing|ed)|render(?:ed|ing)?|creat(?:e|ing|ed)|open(?:ed|ing)?|schedul(?:e|ing|ed)|sav(?:e|ing|ed)|sent|search(?:ed|ing)?|tested|install(?:ed|ing)?)\b"
)

def recover(request,result,report,propose):
    """One bounded recovery from a prose-only promise, never from tool output."""
    answer=result.get('answer') or ''
    text=request['instruction'].strip()
    if (not CLAIM.search(answer) or result.get('error') or result.get('route') in ('Stopped','Redirected')
        or request.get('handoffs') or request.get('mode')=='Literal' or text.startswith('/') or len(text)>600
        or any(result.get(k) for k in ('web_query','pending_tool','observation','patch','generated_png','browser_goal','outputs','links','sources','agents'))):
        return result
    from tool_catalog import lookup
    options={hint:key for key,hint in lookup(text,request) if key in ('search','files','status','diff','log','image','email','web')}
    if not options:
        return result
    report('Checking for missing tool evidence')
    if chr(96)*3 in answer or len(answer)>700:
        return dict(result,answer='Draft only. No external action was verified.\n\n'+answer)
    if request.get('_interactive') and request.get('permissions') in ('Auto','Ask first'):
        from questions import ask
        choice=ask('No tool result yet. Which action should I try with your original request?',
                   [*options,'Cancel'],free=False)
        if choice in options:
            report('Retrying with '+options[choice])
            return propose(options[choice],text)
    return dict(answer='No action was verified. Available options\n'+'\n'.join(options),route='Verification')
