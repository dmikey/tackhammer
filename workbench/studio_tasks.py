"""Local task queue. Only the guest or an offline container executes task commands."""
import argparse
import fcntl
import json
import os
from pathlib import Path
import re
import shutil
import sqlite3
import stat
import subprocess
import time
import uuid
from contextlib import contextmanager

import worktrees

SCHEMA = """
CREATE TABLE IF NOT EXISTS tasks(
 id TEXT PRIMARY KEY, repository TEXT NOT NULL, base TEXT NOT NULL,
 goal TEXT NOT NULL, state TEXT NOT NULL, gitlink BLOB);
CREATE TABLE IF NOT EXISTS runs(
 seq INTEGER PRIMARY KEY, task TEXT NOT NULL REFERENCES tasks(id),
 state TEXT NOT NULL, command TEXT, runner TEXT NOT NULL, code INTEGER,
 output TEXT, created REAL NOT NULL, finished REAL);
CREATE UNIQUE INDEX IF NOT EXISTS one_active ON runs(task)
 WHERE state IN ('queued','running');
"""

def safe_tree(root, gitlink):
    if root.is_symlink() or not root.is_dir():
        raise ValueError('Missing or substituted task directory')
    for folder, dirs, files in os.walk(root, onerror=raise_error):
        for name in dirs + files:
            path = Path(folder) / name
            st = path.lstat()
            if stat.S_ISDIR(st.st_mode):
                if name.lower().startswith('.env') or name.lower() in {'.git','.ssh','.aws','.gnupg','.docker'}:
                    raise ValueError('Protected directory')
                continue
            if not stat.S_ISREG(st.st_mode) or st.st_nlink != 1:
                raise ValueError('Linked or special files cannot be shared')
            lower = name.lower()
            if (lower.startswith('.env') or lower.endswith(('.pem','.p12','.key')) or
                lower in {'.npmrc','.netrc','id_rsa','id_ed25519','.git-credentials'}):
                raise ValueError('Protected file in task tree')
    link = root / '.git'
    if not link.is_file() or link.stat().st_size != len(gitlink) or link.read_bytes() != gitlink:
        raise ValueError('Worktree pointer changed')

def raise_error(error):
    raise error

def redact(text):
    text = re.sub(r'(?i)(bearer\s+|(?:password|token|secret|api[_-]?key)\s*[:=]\s*)\S+',r'\1[redacted]',text)
    return re.sub(r'\b(?:gh[pousr]_|sk-|AKIA)[\w-]{12,}', '[redacted]', text)[:8192]

def execute(root, command, runner):
    if runner == 'vm':
        from guest_check import check
        receipt = check(command.encode(), '', bash=True, workspace=str(root), network=False)
        header, _, output = receipt['answer'].partition('\n')
        return int(header.removeprefix('Exit ')), output
    docker = shutil.which('docker')
    if not docker or ',' in str(root):
        raise RuntimeError('Docker unavailable or unsupported mount path')
    name = 'tack-' + uuid.uuid4().hex
    args = [docker,'run','--rm','--name',name,'--pull=never','--network=none',
            '--cpus=1','--memory=384m','--pids-limit=64','--cap-drop=ALL',
            '--security-opt=no-new-privileges','--read-only','--tmpfs','/tmp:size=32m',
            '--user',f'{os.getuid()}:{os.getgid()}','--mount',f'type=bind,src={root},dst=/task',
            '-w','/task','alpine:3.21','/bin/sh','-c',
            'ulimit -f 16; /bin/sh -c "$1" >/tmp/log 2>&1; rc=$?; head -c 8192 /tmp/log; exit "$rc"',
            'sh',command]
    try:
        proc = subprocess.run(args, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, timeout=25)
        return proc.returncode, proc.stdout[:8192].decode(errors='replace')
    except subprocess.TimeoutExpired:
        subprocess.run([docker,'rm','-f',name],capture_output=True,timeout=8)
        raise

class Studio:
    def __init__(self, home):
        self.home = Path(home).expanduser().resolve()
        self.home.mkdir(mode=0o700, parents=True, exist_ok=True)
        st = self.home.stat()
        if st.st_uid != os.getuid() or st.st_mode & 0o077:
            raise ValueError('Use a private task directory (0700)')
        self.db = sqlite3.connect(self.home/'tasks.sqlite', timeout=10)
        self.db.row_factory = sqlite3.Row
        self.db.executescript('PRAGMA journal_mode=WAL; PRAGMA foreign_keys=ON;'+SCHEMA)
        self.recover()

    @contextmanager
    def lock(self, task):
        if not re.fullmatch('[a-f0-9]{32}',task):
            raise ValueError('Invalid task ID')
        with (self.home/(task+'.lock')).open('a') as file:
            fcntl.flock(file, fcntl.LOCK_EX | fcntl.LOCK_NB)
            yield

    def recover(self):
        for row in self.db.execute("SELECT id FROM tasks WHERE state IN ('running','creating')").fetchall():
            task = row['id']
            try:
                with self.lock(task), self.db:
                    self.db.execute("UPDATE runs SET state='interrupted',command=NULL,finished=? WHERE task=? AND state='running'",(time.time(),task))
                    self.db.execute("UPDATE tasks SET state='paused' WHERE id=? AND state IN ('creating','running')",(task,))
            except BlockingIOError:
                continue

    def create(self, repo, goal, base='HEAD', *, task_id=None):
        repo = Path(repo).resolve(strict=True)
        top = subprocess.check_output(['/usr/bin/git','rev-parse','--show-toplevel'],cwd=repo,text=True).strip()
        if Path(top).resolve() != repo:
            raise ValueError('Select the repository root')
        if self.home.is_relative_to(repo):
            raise ValueError('Store tasks outside the repository')
        commit = subprocess.check_output(['/usr/bin/git','rev-parse','--verify','--end-of-options',
                                          base+'^{commit}'],cwd=repo,text=True).strip()
        task = task_id or uuid.uuid4().hex
        with self.lock(task):
            with self.db:
                self.db.execute("INSERT INTO tasks VALUES(?,?,?,?,'creating',NULL)",(task,str(repo),commit,redact(goal)))
            try:
                path = Path(worktrees.create(repo,self.home,task_id=task,revision=commit))
                link = (path/'.git').read_bytes()
                safe_tree(path,link)
                with self.db:
                    self.db.execute("UPDATE tasks SET state='ready',gitlink=? WHERE id=?",(link,task))
            except Exception:
                with self.db:
                    self.db.execute("UPDATE tasks SET state='blocked' WHERE id=?",(task,))
                raise
        return task

    def enqueue(self,task,command,runner='vm'):
        if runner not in ('vm','docker') or not command.strip() or len(command.encode())>8000 or redact(command)!=command:
            raise ValueError('Use a short command without secrets and an offline runner')
        with self.lock(task), self.db:
            changed = self.db.execute("""UPDATE tasks SET state='queued' WHERE id=? AND gitlink IS NOT NULL
                AND state IN ('ready','passed','failed','paused')""",(task,))
            if changed.rowcount != 1:
                raise ValueError('Unknown, blocked or busy task')
            return self.db.execute("INSERT INTO runs(task,command,runner,state,created) VALUES(?,?,?,'queued',?)",
                                   (task,command,runner,time.time())).lastrowid

    def step(self):
        rows=self.db.execute("""SELECT r.*,t.gitlink FROM runs r JOIN tasks t ON t.id=r.task
                              WHERE r.state='queued' ORDER BY seq""").fetchall()
        for row in rows:
            try:
                seq=self._claim(row)
                if seq is not None:
                    return seq
            except BlockingIOError:
                continue
        return None

    def _claim(self,row):
        task=row['task']
        with self.lock(task):
            with self.db:
                if not self.db.execute("UPDATE runs SET state='running' WHERE seq=? AND state='queued'",(row['seq'],)).rowcount:
                    return None
                self.db.execute("UPDATE tasks SET state='running' WHERE id=?",(task,))
            root=self.home/task
            try:
                safe_tree(root,row['gitlink'])
                code, output=execute(root,row['command'],row['runner'])
                safe_tree(root,row['gitlink'])
                state='passed' if code==0 else 'failed'
            except Exception as error:
                state,code,output='paused',None,type(error).__name__+': check the task before retrying.'
            with self.db:
                self.db.execute("UPDATE runs SET state=?,code=?,output=?,finished=? WHERE seq=?",
                                (state,code,redact(output),time.time(),row['seq']))
                self.db.execute("UPDATE tasks SET state=? WHERE id=?",(state,task))
            return row['seq']

    def diff(self, task):
        with self.lock(task):
            row=self.db.execute('SELECT base,gitlink FROM tasks WHERE id=?',(task,)).fetchone()
            if not row or not row['gitlink']:
                raise ValueError('No worktree available')
            root=self.home/task
            safe_tree(root,row['gitlink'])
            args=['/usr/bin/git','-c','core.fsmonitor=false','-c','core.hooksPath=/dev/null']
            patch=subprocess.check_output(args+['diff','--no-ext-diff','--no-textconv',row['base'],'--'],cwd=root)
            new=subprocess.check_output(args+['ls-files','--others','--exclude-standard','-z'],cwd=root)
            return patch.decode(errors='replace')+''.join('New file: '+repr(f.decode(errors='replace'))+'\n' for f in new.split(b'\0') if f)

    def status(self):
        return [dict(r) for r in self.db.execute('SELECT id,repository,base,goal,state FROM tasks ORDER BY rowid')]

    def logs(self,task):
        return [dict(r) for r in self.db.execute('SELECT * FROM runs WHERE task=? ORDER BY seq',(task,))]

def config(path):
    if path is None:return {}
    import tomllib
    with open(path,'rb') as f:
        settings=tomllib.load(f)
    if set(settings)-{'runner','home'} or settings.get('runner','vm') not in ('vm','docker'):
        raise ValueError('Expected only home and runner (vm or docker)')
    if 'home' in settings and (not isinstance(settings['home'],str) or
                               not Path(settings['home']).expanduser().is_absolute()):
        raise ValueError('Select an absolute or home-relative storage path')
    return settings

def main():
    p=argparse.ArgumentParser()
    p.add_argument('--home')
    p.add_argument('--config')
    commands=p.add_subparsers(dest='action',required=True)
    create=commands.add_parser('create')
    create.add_argument('repo')
    create.add_argument('goal')
    create.add_argument('--base',default='HEAD')
    queue=commands.add_parser('queue')
    queue.add_argument('task')
    queue.add_argument('command')
    queue.add_argument('--runner',choices=['vm','docker'])
    commands.add_parser('status')
    commands.add_parser('logs').add_argument('task')
    commands.add_parser('diff').add_argument('task')
    worker=commands.add_parser('worker')
    worker.add_argument('--once',action='store_true')
    args=p.parse_args()
    settings=config(args.config)
    studio=Studio(args.home or settings.get('home','~/.tackhammer-studio'))
    if args.action=='create':print(studio.create(args.repo,args.goal,args.base))
    elif args.action=='queue':print(studio.enqueue(args.task,args.command,args.runner or settings.get("runner","vm")))
    elif args.action=='diff':print(studio.diff(args.task),end='')
    elif args.action=='worker':
        while True:
            seq=studio.step()
            if seq:print(seq,flush=True)
            if args.once:break
            if not seq:time.sleep(.5)
    else:print(json.dumps(studio.logs(args.task) if args.action=='logs' else studio.status(),indent=2))

if __name__=='__main__':
    main()
