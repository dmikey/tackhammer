"""Resolve a short continuation against user goals and a live owned resource."""
import http.client
from pathlib import Path
import re
from urllib.parse import urlsplit
import site_preview


def private_root(request):
    sid=request.get('session_id') or ''
    if request.get('root') or not re.fullmatch(r'[0-9A-Fa-f]{8}(?:-[0-9A-Fa-f]{4}){3}-[0-9A-Fa-f]{12}',sid):return
    path=Path.home()/'Library/Application Support/Tackhammer/Sandboxes'/sid
    if path.is_dir() and path.resolve()==path:return path


def scope(request):
    root=request.get('root') or private_root(request)
    if request.get('session_id') and root:
        return request['session_id'], str(Path(root).resolve())


def bind(request,url):
    current=site_preview._current
    owner=scope(request)
    if current and owner and urlsplit(url).port==current[0].server_port:
        current[0].project_owner=owner
        current[0].project_url=url


def owned(request):
    current=site_preview._current
    owner=scope(request)
    if current and owner and getattr(current[0],'project_owner',None)==owner:
        return current[0]


def probe(server):
    if not server:return
    url=server.project_url
    conn=http.client.HTTPConnection('127.0.0.1',server.server_port,timeout=8)
    try:
        conn.request('GET',urlsplit(url).path)
        response=conn.getresponse()
        if 200<=response.status<300 and response.read() and site_preview._current and site_preview._current[0] is server:
            return url,response.status
    except (OSError,http.client.HTTPException):
        pass
    finally:
        conn.close()


def followup(text,request):
    if request.get('scheduled_delivery') or not (request.get('root') or private_root(request)):return
    if re.fullmatch(r'(?:stop|shut down) (?:it|this|that)(?: now)?|shut it down',text) and owned(request):
        return '/stop-preview'
    execute=r'(?:you )?(?:execute|run|launch|start) (?:it|this|that)(?: yourself| now)?'
    show=r'(?:open|show|view|preview) (?:it|this|that|the server|the app|the preview)(?: (?:in|inside) (?:the |your |a )?(?:side |web |built-in )?browser)?'
    status=r"(?:(?:is |(?:check|verify|confirm|see) (?:(?:that|if|whether) )?(?:is )?)(?:it|this|that|the (?:app|server|preview))(?: is|'s|’s)? (?:still )?(?:running|up|live|responding|online)|check (?:the )?(?:server|preview) status)"
    action=next((a for a,p in [('server',execute),('preview-open',show),('preview-status',status)] if re.fullmatch(p,text)),None)
    # A misspelt referent alone is insufficient. Require a prior server goal below.
    def near_server(phrase):
        target=re.fullmatch(r'(?:run|launch|start) (?:this|the|my) ([a-z]{5,7})',phrase)
        if not target:return False
        from difflib import SequenceMatcher
        return SequenceMatcher(None,'server',target[1]).ratio()>=.9
    if near_server(text):action='server'
    if not action:return
    import project_creation as pc
    from project_agent import intent
    for pair in reversed((request.get('history') or [])[-5:]):
        previous=(pair.get('user') or '').strip().lower().rstrip('?.! ')
        prior=intent(previous)
        if prior=='/stop-preview' and action!='server':return action
        if prior=='server':return action
        if prior in ('new-console','new-source') and re.search(r'\b(?:server|preview|browser)\b',previous):
            return action
        if near_server(re.sub(r'^(?:(?:can|could|would) you )?(?:please )?', '',previous)):continue
        spec=pc.plan(previous)
        if spec and (spec.response is not None or pc.http_goal(previous)):return action
        if not re.fullmatch(r'(?:(?:can|could|would) you )?(?:please )?(?:'+execute+'|'+show+'|'+status+')',previous):
            return
    if owned(request):return action


def matches_files(root,files):
    try:
        return bool(files) and all((root/name).resolve()==root/name and (root/name).is_file()
            and (root/name).stat().st_size==len(data) and (root/name).read_bytes()==data
            for name,data in files.items())
    except (OSError,RuntimeError):
        return False
