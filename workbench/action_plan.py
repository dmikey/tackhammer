"""Plan explicit local tasks before dispatch. Only user text can add steps."""
import re
from pathlib import Path
from project_agent import intent
from tool_discovery import discover


def step(text):
    task = intent(text)
    if task in ('build','test','check','run'):
        return task, text
    choice = discover(text)
    if choice and choice[0]=='workspace' and choice[1] in ('/status','/log','/diff','/files'):
        return choice[1][1:], choice[1]
    if re.fullmatch(r'(?i)(?:show|review|check) (?:me )?(?:the )?diff', text):
        return 'diff','/diff'


def execute(request, progress, run_project):
    text=request['instruction'].strip().rstrip('?.!')
    if not request.get('root') or text.startswith('/') or not re.search(r'\b(?:then|and)\b|[,;\n]',text,re.I):
        return
    # Keep native build+test in one guest with a single approval.
    if re.search(r'\b(?:build|compile|check) (?:and|then) test\b',text,re.I) and intent(text) in ('test','build','check'):
        return
    parts=re.split(r'(?i)\s*[,;\n]+\s*(?:(?:and )?then |and )?|\s+(?:and then|then|and)\s+',text)
    if len(parts)<2:return
    steps=[step(part.strip()) for part in parts]
    if not steps[0]:return
    if not all(steps):
        return dict(route='Project agent',answer='I could not verify every step. Nothing ran. Please separate this step from the plan: '+parts[steps.index(None)][:180])
    from workspace import tools
    from plan_review import Incomplete, check as review_step
    review_step(' → '.join(label for label,_ in steps), 'Require a result for each step in order and stop on failure')
    progress('Plan · '+' → '.join(label for label,_ in steps))
    receipts=[]
    result={}
    for i,(label,command) in enumerate(steps,1):
        progress(f'Step {i}/{len(steps)} · {label}')
        try:
            if command.startswith('/'):
                answer=tools(Path(request['root']).resolve(),command)
                progress('Listed files' if command=='/files' else 'Checked Git '+label)
                ok=True
            else:
                result=run_project(dict(request,instruction=command))
                answer=result.get('answer') or result.get('error') or 'Waiting for review.'
                ok=result.get('verified') is True
        except (OSError, ValueError, RuntimeError, Incomplete) as exc:
            answer=str(exc)
            ok=False
        receipts.append(f'**{label.title()}**\n\n{answer}')
        if not ok:
            result['verified']=False
            if i<len(steps):
                receipts.append('Stopped before '+steps[i][0]+'. The previous step needs attention.')
            break
    return dict(result,route='Project agent',answer='\n\n'.join(receipts))


def readiness(request,progress,run_project):
    """Derive checks from actual manifests. Stop on a blocker or a reviewable repair."""
    from project_agent import MANIFESTS
    from tool_guest import COMMANDS
    from workspace import tools

    text=request['instruction'].strip().rstrip('?.!')
    if not re.fullmatch(r"(?i)(?:(?:can|could|would) you |please )?(?:is (?:this|the|our|my) (?:project|repo|app|code) ready(?: to (?:ship|merge|run))?|(?:verify|validate|check|test) (?:this|the|our|my) (?:project|repo|app) (?:works|end.to.end|before (?:release|shipping))|(?:make sure|see if|check if) (?:this|it|the project) (?:works|builds|passes(?: tests)?))",text):
        return
    if not request.get('root'):
        return dict(answer='Choose a project to inspect and verify.',need_project=True,route='Project agent')
    root=Path(request['root'])
    from plan_review import Incomplete, check as review_step
    review_step('Plan · inspect project → select supported checks → verify results')
    progress('Plan · inspect project → select supported checks → verify results')
    notes=[]
    if (root/'.git').exists():
        progress('Reading Git status')
        notes.append('**Git status**\n'+tools(root,'/status'))
        progress('Checked Git status')
    languages=[lang for lang,files in MANIFESTS.items() if any((root/f).is_file() and not (root/f).is_symlink() for f in files)]
    if not languages:
        notes.append('No supported build manifest found. No checks ran.')
    for language in languages:
        commands=COMMANDS[language]
        tasks=['test'] if 'test' in commands else []
        if 'build' in commands:tasks.insert(0,'build')
        elif 'check' in commands:tasks.insert(0,'check')
        # Share the same snapshot and guest for dependent checks. The fixed
        # command uses &&, so a failed build still prevents test execution.
        for task in ['+'.join(tasks)] if tasks else []:
            progress('Selected '+language+' '+task)
            try:
                result=run_project(dict(request,instruction='/'+task+' '+language))
            except Incomplete as exc:
                result=dict(verified=False,answer=str(exc),route='Plan review')
            notes.append(result.get('answer') or result.get('error') or 'Review required.')
            if not result.get('verified'):
                notes.append('Verification stopped at '+language+' '+task+'.')
                return dict(result,answer='\n\n'.join(notes))
    return dict(answer='\n\n'.join(notes),route='Project agent')
