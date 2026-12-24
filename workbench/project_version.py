"""Explicit staged-only commits. Never stage, push, or mutate the user's index."""
from pathlib import Path
import os
import subprocess
from workspace import git

def commit(root,subject,approve):
    def read(*args,**kw):
        return git(root,*args,**kw).strip()
    if Path(read('rev-parse','--show-toplevel')).resolve()!=root:
        raise ValueError('Open the repository root to commit staged files.')
    if not subject or len(subject)>160 or not subject.isprintable():
        raise ValueError('Provide a single commit subject of up to 160 characters.')
    def state():
        custom=subprocess.run(['/usr/bin/git','config','--get','core.hooksPath'],cwd=root,capture_output=True,timeout=5)
        hooks=root/read('rev-parse','--git-path','hooks')
        if custom.returncode!=1 or any(os.access(hooks/name,os.X_OK) for name in
                ('pre-commit','prepare-commit-msg','commit-msg','post-commit','reference-transaction')):
            raise ValueError('Use Git directly so your configured hooks run.')
        branch=read('symbolic-ref','HEAD')
        if not branch.startswith('refs/heads/'):raise ValueError('Select a local branch.')
        for marker in ('MERGE_HEAD','CHERRY_PICK_HEAD','REVERT_HEAD','rebase-merge','rebase-apply','sequencer'):
            if (root/read('rev-parse','--git-path',marker)).exists():
                raise ValueError('Finish the current Git operation first.')
        head=read('rev-parse','--verify','-q','HEAD',accepted=(0,1))
        staged=read('diff','--cached','--no-ext-diff','--no-textconv','--raw','--no-abbrev','-z',limit=1000001)
        if not staged:raise ValueError('No staged changes. Stage only the files you want to commit.')
        if len(staged)>=1000000 or ' U\0' in staged:raise ValueError('Review the index in Git first.')
        return branch,head,staged
    before=state()
    branch,head,_=before
    summary=read('diff','--cached','--no-ext-diff','--no-textconv','--stat')
    if len(summary)>3000:raise ValueError('Split the staged changes into smaller commits.')
    plan=f'Commit staged changes on {branch[11:]} locally as “{subject}” without pushing.\n{summary}'
    if not approve(plan,True):return 'No commit made. '+plan
    if state()!=before:raise ValueError('The staged files or branch changed. Review the changes again.')
    tree=read('write-tree')
    if state()!=before:raise ValueError('The staged files or branch changed. Review the changes again.')
    # Construct the exact tree reviewed. A concurrently updated ref cannot be overwritten.
    commit_id=read('commit-tree',tree,*(['-p',head] if head else []),'-m',subject)
    read('update-ref','-m','commit: '+subject,branch,commit_id,head or '0'*len(commit_id))
    if read('rev-parse',branch)!=commit_id or read('rev-parse',commit_id+'^{tree}')!=tree:
        raise ValueError('Branch moved during verification. Inspect /log before retrying.')
    return f'Committed {commit_id[:12]} on {branch[11:]} locally. {subject}\n{summary}'
