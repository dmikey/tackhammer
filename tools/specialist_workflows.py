"""Diagnostic copy only. Exercise local specialist boundaries without dispatching actions."""
import json,os,sys,hashlib
from pathlib import Path
from unittest.mock import patch

def workflow(engine,key,task,source,prior):
    import specialists
    from run import generate
    from specialist_output import decoded
    home,load=engine.HOME,engine.resident
    def predict(name,prompt):
        return specialists.predict(name,prompt,load,home)
    if key=='mail':
        import email_draft
        result=email_draft.draft('/email '+task+' | '+source,home,load)
        return result['answer'] if result.get('email_draft') and result.get('email_html') else ''
    if key=='web-form':
        import browser_agent
        return browser_agent.form_choice(task,json.loads(source),load)
    if key in ('developer','server-ops'):
        import server_ops,developer_tools
        return (server_ops if key=='server-ops' else developer_tools).guidance(task,load,home)
    if key=='diagnose':
        from specialist_intent import advice
        return advice(key,task,home,load)
    if key=='plan-critic':
        import plan_critic
        return plan_critic.classify(*load(True,adapter=key),[plan_critic.question(source,task)])[0][0]
    if key=='response':
        import response_loop
        return response_loop.advise(task,load,home)[0]
    if key=='bot-route':
        return predict(key,'Bot intent: '+task)
    if key=='roles':
        return predict(key,'Engineering roles?\n'+('Context: '+prior[0]+'.\nNow: ' if prior else '')+task)
    if key.startswith('role-') or key.startswith('repair-'):
        return predict(key,('Next repair: ' if key=='repair-strategy' else 'Evidence focus: ')+task)
    if key in ('web','4b-web','code-v2','code','polyglot','repair10','edit'):
        import web_specialist,code_specialist,polyglot_line
        if key.endswith('web'):
            result=web_specialist.propose(source,task,'card.tsx',load,small=key=='web')
        elif key.startswith('code'):
            result=code_specialist.propose(source,task,'gate.py',load)
        elif key=='edit':
            result=engine.local_model(source,task,'prefs.ini','0.6B adapter')
        else:
            with patch.object(polyglot_line,'available',return_value=key):
                result=polyglot_line.propose(source,task,'limit.js',load)
        if result and 'Exact web edit' in result[-1]:return {'fallback':result[0]}
        return result[0].strip() if result else ''
    if key in ('tools','tools-v2','4b-tools'):
        import tempfile
        with tempfile.TemporaryDirectory() as root:
            import subprocess
            subprocess.run(['/usr/bin/git','init','-q',root],check=True)
            Path(root,'ledger.txt').write_text('fresh entry')
            subprocess.run(['/usr/bin/git','-C',root,'-c','user.name=Fixture','-c','user.email=test@example.invalid','-c','core.hooksPath=/dev/null','commit','--no-gpg-sign','--allow-empty','-qm','Trial'],check=True)
            result=engine.tool_assist(root,task,'4B local' if key=='4b-tools' else '0.6B local')
            return result['route'].split(' · ')[-1].split()[0]
    if key=='repair':
        from swe_agent import retry_operation
        return retry_operation(task,[(1,source)],[])
    if key in ('intent','line','sequence'):
        import swe_agent
        scope=swe_agent.specialist_scope(source,task)
        if not scope:return ''
        return swe_agent.LocalPolicy().specialist_retry(scope,source,task)
    if key.startswith('q35-'):
        import hybrid_specialists as h
        name=key[4:]
        if h.eligible(source,task)==name:
            model,tok=load(True,coding=True,adapter=key)
            row=generate(model,tok,h.HEADER+task+'\nSource: '+source,'stream',32,stop_line=True)
            answer=decoded(tok.decode(row['ids'])).strip()
            return answer if len(row['ids'])<32 and h.valid(source,answer) else None
        return ''
    if key=='chat' or key.startswith('creative-v1/'):
        palette=key.endswith(('/medium','/palette'))
        lite=key.endswith('/lite')
        name='chat' if key=='chat' else 'creative-lite' if lite else 'creative-palette' if palette else 'creative-voice'
        model,tok=load(not key.endswith('/heavy'),coding=not lite and key!='chat',adapter=name)
        messages=[] if not prior else [dict(role='user',content=prior[0]),dict(role='assistant',content=prior[1])]
        messages.append(dict(role='user',content=source+task))
        return decoded(tok.decode(generate(model,tok,messages,'stream',84)['ids'])).strip()
    raise ValueError(key)

def compare(request,engine):
    from inference.adapter_bank import AdapterBank
    from specialist_releases import folder,selected_root,checked
    if request.get('network_allowed'):raise ValueError('Offline only')
    cases=json.loads(os.environ['TACKHAMMER_SPECIALIST_CHECK'])
    tokens=json.loads(os.environ['TACKHAMMER_TEST_PROJECT_GOAL'])
    n=tokens.index(request['instruction'])
    key,turns=cases[n//2]
    task,source=turns[n%2]
    past={}
    if n%2:
        prev=request['history'][-1]
        if prev['user']!=tokens[n-1]:raise ValueError('Missing turn')
        past=json.loads(prev['assistant'])
    root=selected_root(engine.HOME)
    result={'version':checked(root)['version']}
    original=AdapterBank.compose
    # SWE modules import engine by name even when the worker starts as __main__.
    arms=['base','previous']
    candidates=json.loads(os.environ.get('TACKHAMMER_TRIAL_WEIGHTS','{}'))
    if key in candidates:
        directory=Path(candidates[key])
        if (directory/'origin').read_text()!=result['version']:raise ValueError('Release changed')
        weights=directory/'candidate'
        result['sha256']=hashlib.sha256((weights/'adapters.safetensors').read_bytes()).hexdigest()
        arms.append('candidate')
    for arm in arms:
        seen=[]
        def compose(bank,parts):
            paths=[Path(p).resolve() for p,w in parts]
            target=folder(engine.HOME,'code-v2' if key=='code' else key).resolve()
            if target in paths:
                if arm=='base':
                    bank.select(None)
                    seen.append('base')
                    return 0
                if key=='code':parts=[(folder(engine.HOME,key),1.)]
                if arm=='candidate':
                    parts=[(weights if Path(p).resolve()==target else p,w) for p,w in parts]
                value=original(bank,parts)
                seen.append(key)
                return value
            return original(bank,parts)
        if engine.active_bank is not None:engine.active_bank.select(None)
        engine.active_adapter=None
        engine.prompt_prefix.prefix.clear()
        sys.modules['engine']=engine
        with patch.object(AdapterBank,'compose',compose):
            try:
                prior=(turns[0][0],past[arm]['value']) if past else None
                value=workflow(engine,key,task,source,prior)
                result[arm]=dict(value=value,used=bool(seen))
            except Exception as exc:
                result[arm]=dict(value=None,used=bool(seen),error=str(exc)[:160])
    if engine.active_bank is not None:engine.active_bank.select(None)
    engine.active_adapter=None
    return dict(answer=json.dumps(result),route='Workflow '+key)
