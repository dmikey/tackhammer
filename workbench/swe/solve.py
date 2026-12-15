"""Autonomous Python solver. No evaluator fields are accepted here."""
import ast,difflib,json,re,sys,time
from pathlib import Path
from focus import rank,score
from train_repairs import prompt,families
from mutations import rewrite
HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parent))
from engine import resident
from run import generate,mx

def complete(small,prompt_text,limit):
    model,tok=resident(small,adapter='repair' if small else None)
    row=generate(model,tok,prompt_text,'stream',limit)
    return tok.decode(row['ids']).strip()

def operate(issue):
    action=complete(True,prompt(issue.splitlines()[0][:200]),6).lower()
    return action if action in families else 'fallback'

def line_edit(source,a,b,issue,path):
    lines=source.splitlines(True)
    # Docstrings are frequent retrieval hits. Supply executable lines with stable ids.
    ignore=set()
    for n in ast.walk(ast.parse(source)):
        if isinstance(n,ast.Expr) and isinstance(n.value,ast.Constant) and isinstance(n.value.value,str):
            ignore.update(range(n.lineno,n.end_lineno+1))
    code=[(i,lines[i-1].rstrip()) for i in range(a,b+1) if i not in ignore and lines[i-1].strip()]
    if not code:return
    if len(code)>65:code=code[:12]+code[-53:]
    snippet='\n'.join(f'{i}|{text}' for i,text in code)[:4200]
    query="""You repair a Python function. Replace exactly one numbered line with a corrected Python statement. The host preserves indentation. Return only the original line number, a vertical bar, and the new line. No explanations. Example output: 42|return len(entries)
Bug report:
"""+issue[:1250]+'\nFile '+path+'\n'+snippet
    out=complete(False,query,90)
    match=re.search(r'(?m)^\s*(\d+)\s*\|\s*([^\n]+)',out)
    if not match:return
    i=int(match[1])
    if i not in dict(code):return
    old=lines[i-1]
    lines[i-1]=old[:len(old)-len(old.lstrip())]+match[2].strip()+'\n'
    new=''.join(lines)
    if new.strip()==source.strip() or ast.dump(ast.parse(new))==ast.dump(ast.parse(source)):return
    return new

def propose(root,issue,action,tree):
    t=time.perf_counter()
    shortlist=rank(root,issue,tree)
    elapsed=time.perf_counter()-t
    meta=dict(action=action,retrieval_s=elapsed,locations=[k for k,_ in shortlist[:3]])
    if not shortlist:return '',meta
    meta['shadow']=max(shortlist,key=lambda pair:score(tree,pair[1]))[0]
    (path,a,b),f=shortlist[0]
    source=(root/path).read_text()
    # Avoid changes outside the function, including following module globals.
    for n in ast.walk(ast.parse(source)):
        if isinstance(n,(ast.FunctionDef,ast.ClassDef)) and n.lineno==a:
            b=min(b,n.end_lineno)
            break
    new=rewrite(source,a,b,action)
    if new:meta['engine']='operator'
    else:
        meta['engine']='4B'
        try:new=line_edit(source,a,b,issue,path)
        except (SyntaxError,ValueError) as exc:meta['invalid']=type(exc).__name__
    if not new:return '',meta
    patch=''.join(difflib.unified_diff(source.splitlines(True),new.splitlines(True),'a/'+path,'b/'+path))
    return patch,meta
