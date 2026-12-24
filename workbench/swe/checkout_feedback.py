"""Small regression probes from the unmodified checkout. No grading inputs."""
import ast
import os
from pathlib import Path
import re
import subprocess
from repair_feedback import diagnostic

def calling_tests(text, symbols, module, same_module):
    """Find test bodies using the changed symbol, ignoring strings and comments."""
    if not any(name in text for name in symbols):
        return set()
    try:
        tree = ast.parse(text)
    except (SyntaxError, ValueError, RecursionError):
        return set()
    local = set(symbols) if same_module else set()
    for node in ast.walk(tree):
        if isinstance(node, ast.ImportFrom) and (node.module or '').split('.')[-1] == module:
            local.update(alias.asname or alias.name for alias in node.names if alias.name in symbols)
    found = set()
    for node in ast.walk(tree):
        if not isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) or not node.name.startswith('test_'):
            continue
        for expr in ast.walk(node):
            if isinstance(expr, ast.Call):
                fn = expr.func
                if ((isinstance(fn, ast.Name) and fn.id in local)
                        or (isinstance(fn, ast.Attribute) and same_module and fn.attr in symbols)):
                    found.add(node.name)
                    break
    return found


def targets(root,path,source,candidate,issue,*,anchor=None):
    # Prefer tests naming the changed function. Never import checkout code here.
    try:
        tree=ast.parse(source)
    except (ValueError,SyntaxError,RecursionError):
        return []
    before,after=source.splitlines(),candidate.splitlines()
    changed=anchor or next((i for i,(a,b) in enumerate(zip(before,after),1) if a!=b),len(before))
    symbols={n.name for n in ast.walk(tree)
           if isinstance(n,(ast.FunctionDef,ast.AsyncFunctionDef,ast.ClassDef))
           and n.lineno<=changed<=n.end_lineno and len(n.name.strip('_'))>=4}
    names={s.strip('_').lower() for s in symbols}
    stem=Path(path).stem.strip('_').lower()
    mentioned=set(re.findall(r'\btest_\w+',issue))
    files=[]
    for parent,dirs,entries in os.walk(root):
        dirs[:]=sorted(d for d in dirs if not d.startswith('.') and d not in ('build','venv','node_modules','vendor'))
        for f in entries:
            if re.fullmatch(r'(?:test_\w+|\w+_test)\.py',f):
                p=Path(parent)/f
                if p.is_symlink() or p.stat().st_size>600000:continue
                rel=p.relative_to(root).as_posix()
                if not re.fullmatch(r'[\w][\w./-]*',rel):continue
                score=int(stem in rel.lower())+2*int(f in issue)
                files.append((-score,rel))
    choices=[]
    for rank,rel in sorted(files)[:24]:
        text=(root/rel).read_text(errors='replace')
        callers=calling_tests(text,symbols,Path(path).stem,rank<0)
        for m in re.finditer(r'(?m)^ *(?:async )?def (test_\w+)\(',text):
            name=m[1]
            exact=name in mentioned
            match=any('_'+s+'_' in name.lower()+'_' for s in names)
            if exact or name in callers or (match and rank<0):
                choices.append((0 if exact else 1 if name in callers else 2,rank,rel,name))
    if not choices:return []
    choices.sort()
    file=choices[0][2]
    tests=list(dict.fromkeys(n for _,_,f,n in choices if f==file))[:3]
    return [file,'-k',' or '.join(tests)]

def run_tests(root,argv):
    from harness import guest,CHECK,runtime_profile
    from guest_profiles import native
    # Prebuilt shared libraries are cheap. Exclude only source builds.
    project=runtime_profile(root)
    if {'gcc','g++'}.intersection(native.get(project,'').split()):
        return None
    try:
        status,results,notes=guest(root,argv,script=CHECK,project=project)
        if status not in (0,1) or not results:return None
        return results,diagnostic('\n'.join(notes))
    except (ValueError,RuntimeError,OSError,subprocess.TimeoutExpired):
        return None

class CheckoutChecks:
    """One immutable target set per file, with a bounded VM and retry budget."""
    def __init__(self,root,issue,run=run_tests):
        self.root=root
        self.issue=issue
        self.run=run
        self.events=[]
        self.remaining=4
        self.failed={}

    def before_edit(self,path,source,anchor):
        argv=targets(self.root,path,source,source,self.issue,anchor=anchor)
        if not argv or self.remaining<2:
            return
        self.remaining-=1
        baseline=self.run(self.root,argv)
        self.events.append(dict(path=path,tests=argv,status='baseline' if baseline else 'unavailable',
                                phase='before edit'))
        return argv,baseline

    def wrap(self,path,source,submit,prepared=None):
        file=self.root/path
        if file.resolve()!=file or not file.is_relative_to(self.root) or not file.is_file():
            raise ValueError('Unsafe test target')
        original=file.read_bytes()
        argv,baseline=prepared or (None,None)
        def check(candidate):
            nonlocal argv,baseline
            diff=submit(candidate)
            if argv is None:
                argv=targets(self.root,path,source,candidate,self.issue)
                if not argv or self.remaining<2:
                    self.events.append(dict(path=path,status='no probe'))
                    return diff
                self.remaining-=1
                baseline=self.run(self.root,argv)
                self.events.append(dict(path=path,tests=argv,status='baseline' if baseline else 'unavailable'))
            if not baseline:return diff
            first,log=baseline
            required={k for k,v in first.items() if v in ('failed','passed')}
            if not required:return diff
            key=(path,candidate)
            if key in self.failed:raise ValueError(self.failed[key])
            if self.remaining<=0:raise ValueError('Checkout test failed. Probe budget exhausted.')
            self.remaining-=1
            if file.read_bytes()!=original:raise RuntimeError('Checkout changed during verification')
            try:
                file.write_text(candidate)
                result=self.run(self.root,argv)
            finally:
                file.write_bytes(original)
            outcomes,detail=result or ({},'Probe unavailable')
            broken=sorted(k for k in required if outcomes.get(k)!='passed')
            broken.extend(k for k,v in outcomes.items() if v=='failed' and k not in required)
            self.events.append(dict(path=path,status='failed' if broken else 'passed',
                required=len(required),previous_failures=sum(v=='failed' for v in first.values()),
                failed=broken[:2],diagnostic=detail[:280] if broken else ''))
            if broken:
                msg='Checkout test failed. '+broken[0][:120]+'\nDiagnostic data: '+(detail or log)[:300]
                self.failed[key]=msg
                raise ValueError(msg)
            return diff
        return check
