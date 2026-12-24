"""Private, resumable generation for new project files. No tool receipts or grants."""
from contextvars import ContextVar
from pathlib import Path
import hashlib
import json
import os
import re
import tempfile
import time

current = ContextVar('project_generation',default=None)
BASE = Path.home()/'Library/Application Support/Tackhammer/ProjectDrafts'
RESUME = re.compile(r'(?i)(?:please )?(?:continue|resume|keep going|pick up where (?:you|we) left off)(?: (?:the |this )?project)?[.! ]*')


class Paused(Exception):
    pass


def digest(text):
    return hashlib.sha256(text.encode()).hexdigest()


def location(request):
    session=request.get('session_id')
    if not isinstance(session,str) or not re.fullmatch(r'[a-zA-Z0-9_-]{8,96}',session):
        return
    if request.get('scheduled_delivery') or request.get('handoffs') or request.get('attachments'):
        return
    return BASE/(digest(session)+'-project.json')


def read(path):
    if not path or not path.is_file() or path.is_symlink():return
    try:
        state=json.loads(path.read_text())
        if (isinstance(state,dict) and state.get('version')==1 and
                time.time()-path.stat().st_mtime < 7*86400):
            return state
    except (ValueError,OSError):
        return


def resume(request):
    if request.get('operation')!='chat' or not RESUME.fullmatch(request.get('instruction','').strip()):
        return request
    state=read(location(request))
    if not state or state['workspace']!=(request.get('root') or ''):return request
    history=request.get('history') or []
    if history:
        last=history[-1]
        if not isinstance(last,dict) or last.get('user')!=state['goal'] and not RESUME.fullmatch(last.get('user') or ''):
            return request
    # Only restore the user's brief. Run normal routing, approval and empty-folder checks again.
    return dict(request,instruction=state['goal'])


class Project:
    def __init__(self,request,root):
        self.path=location(request)
        self.data=dict(version=1,goal=request['instruction'],workspace=request.get('root') or '',
                       root=str(root),files={})
        old=read(self.path)
        if old and all(old.get(k)==self.data[k] for k in ('goal','workspace','root')):
            self.data=old

    def save(self):
        if not self.path:return
        self.path.parent.mkdir(mode=0o700,parents=True,exist_ok=True)
        if self.path.parent.is_symlink() or self.path.parent.stat().st_uid!=os.getuid():
            raise ValueError('Unsafe checkpoint directory')
        with tempfile.NamedTemporaryFile('w',dir=self.path.parent,delete=False) as f:
            try:
                json.dump(self.data,f)
                f.flush()
                os.fsync(f.fileno())
                os.replace(f.name,self.path)
            finally:
                Path(f.name).unlink(missing_ok=True)

    def finish(self):
        if self.path and read(self.path)==self.data:self.path.unlink(missing_ok=True)


def generate(job, name, query, model, tok, decode, encode, stream, progress, identity):
    """Continue an assistant turn directly with token IDs, preserving split UTF-8."""
    initial=list(encode(tok,query))
    fingerprint=digest(query+'\0'+identity)
    saved=job.data.get('partial',{})
    tokens=saved.get('tokens',[]) if saved.get('fingerprint')==fingerprint and saved.get('name')==name else []
    if tokens:progress('Resuming '+name+' from the last checkpoint')
    total=0
    peak=0
    last=time.monotonic()
    while True:
        # Keep the task and a rolling source suffix. Leave at least 1024 tokens for each pass.
        tail=tokens[-max(1,3072-len(initial)):]
        prompt=initial+tail
        size=4096-len(prompt)
        if size<1:raise Paused('The project brief exceeds the local context window.')
        emit=stream(tok.decode(tokens))
        def update(ids):
            nonlocal last
            if time.monotonic()-last>=5:
                job.data['partial']=dict(name=name,fingerprint=fingerprint,tokens=tokens+ids)
                job.save()
                last=time.monotonic()
            if emit:return emit(ids)
        row=decode(model,tok,query,'stream',size,emit=update,prompt_ids=prompt)
        part=list(row['ids'])
        total+=row['seconds']
        peak=max(peak,row['peak'])
        if tokens and len(part)>=96 and (part[:96]==tokens[:96] or part==tokens[-len(part):]):
            raise Paused('The model restarted the file instead of extending it.')
        tokens=tokens+part
        job.data['partial']=dict(name=name,fingerprint=fingerprint,tokens=tokens)
        job.save()
        if len(part)<size:
            return dict(row,ids=tokens,seconds=total,peak=peak,tps=len(tokens)/max(total,0.001))
        if len(tokens)>=288 and tokens[-96:]==tokens[-192:-96]==tokens[-288:-192]:
            raise Paused('The model stopped making progress.')
        progress('Continuing '+name+' · '+str(len(tokens))+' tokens saved')
