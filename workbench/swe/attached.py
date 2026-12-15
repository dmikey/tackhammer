"""Use the compact specialist on narrow edits in an attached Python file."""
import ast,re
from pathlib import Path
from .mutations import rewrite
from .train_repairs import prompt

def preview(source,task,relative,loader):
    if not relative.endswith('.py') or len(task)>220 or '\n' in task:return
    if re.search(r"\b(not|never|don.t|except|also|without|instead|avoid)\b",task,re.I):return
    if not (Path(__file__).resolve().parents[1]/'lora-repair/adapter/adapters.safetensors').exists():return
    guards={'copy':r'\b(copy|copies|reus\w*|alias\w*|mutable|snapshot\w*)\b',
            'order':r'\b(sort|sorted|ascending|unstable order|nondeterministic)\b'}
    labels=[k for k,v in guards.items() if re.search(v,task,re.I)]
    if len(labels)!=1 or re.search(r'\b(descending|reverse|custom|key|preserve)\b',task,re.I):return
    try:
        funcs=[f for f in ast.walk(ast.parse(source)) if isinstance(f,ast.FunctionDef)
               and re.search(r'\b'+re.escape(f.name)+r'\(\)',task)]
        if len(funcs)!=1:return
        f=funcs[0]
        if any(isinstance(n,(ast.ClassDef,ast.FunctionDef,ast.AsyncFunctionDef)) and n is not f for n in ast.walk(f)):return
        result=rewrite(source,f.lineno,f.end_lineno,labels[0])
        if not result:return
    except (SyntaxError,ValueError):return
    from run import generate,mx
    from telemetry import publish
    publish(stage='Checking repair',model='Qwen3 0.6B · repair LoRA')
    model,tok=loader(True,adapter='repair')
    mx.reset_peak_memory()
    row=generate(model,tok,prompt(task),'stream',6)
    if tok.decode(row['ids']).strip().lower()==labels[0]:
        return result,row,'0.6B repair LoRA · '+labels[0]
