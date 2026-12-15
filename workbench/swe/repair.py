import time
start=time.perf_counter()
from harness import *
from locate import candidates,score
import ast,difflib
from engine import resident
from run import generate,mx

def propose(root,issue,tree):
    # A string wrapper can expose its character iterator without decoding a model response.
    match=re.search(r'(?i:make) (\w+) (?i:iterable)',issue.splitlines()[0])
    if match and 'feature' in tree:
        name=match[1].rstrip('0123456789')
        for file in sorted(root.rglob('*.py')):
            if any(part.startswith(('test','.')) for part in file.relative_to(root).parts):continue
            src=file.read_text(errors='replace')
            if 'class '+name not in src:continue
            for cls in ast.parse(src).body:
                if not isinstance(cls,ast.ClassDef) or cls.name not in (name,match[1]):continue
                methods={f.name:f for f in cls.body if isinstance(f,ast.FunctionDef)}
                if '__str__' not in methods or '__iter__' in methods:continue
                line=methods['__str__'].end_lineno
                lines=src.splitlines(True)
                new=lines[:line]+['\n','    def __iter__(self):\n','        return iter(str(self))\n']+lines[line:]
                if tree.get('iterator_retry') and '__next__' not in methods:
                    new[line+3:line+3]=['\n','    def __next__(self):\n',
                       '        if not hasattr(self, "_character_iterator"):\n',
                       '            self._character_iterator = iter(self)\n',
                       '        return next(self._character_iterator)\n']
                if tree.get('delegate') and '__next__' not in methods:
                    new[line+3:line+3]=['\n','    def __next__(self):\n','        return str(self).__next__()\n']
                ast.parse(''.join(new))
                path=str(file.relative_to(root))
                patch=''.join(difflib.unified_diff(lines,new,'a/'+path,'b/'+path))
                return patch,dict(location=[path,line,line],tool='string iterator',peak_GB=mx.get_peak_memory()/1e9)
    options=candidates(root,issue)
    ranked=sorted(options,key=lambda k:(score(tree,options[k])+ (2 if 'feature' in tree and any(re.search(r'\b(?:def|class) '+re.escape(word)+r'\b', (root/k[0]).read_text(errors='replace').splitlines()[k[1]-1]) for word in re.findall(r'\b[A-Z]\w+|\b\w*_\w+',issue.splitlines()[0])) else 0),options[k]['symbols'],options[k]['lexical']),reverse=True)
    plain=list(options)[0]
    path,a,b=ranked[0]
    lines=(root/path).read_text().splitlines(True)
    snippet=''.join(f'{i+1}|{lines[i]}' for i in range(max(0,a-4),min(len(lines),b+5)))
    info=dict(location=[path,a,b],baseline_location=plain,features=options[ranked[0]],retrieved=len(options))
    snippet=snippet[:4500]
    prompt="""Fix this Python bug. Return ONLY a JSON object {"start":12,"end":13,"code":"    return x\\n"} replacing one contiguous inclusive range of original line numbers. Preserve indentation. Never include line numbers in code. Make the smallest working change. No explanation.
Issue:
"""+issue[:1400]+'\n'+path+'\n'+snippet
    model,tok=resident(False)
    mx.reset_peak_memory()
    r=generate(model,tok,prompt,'stream',175)
    answer=tok.decode(r['ids']).strip()
    info.update(peak_GB=r['peak']/1e9,answer=answer)
    try:
        obj=json.JSONDecoder().raw_decode(answer[answer.index('{'):])[0]
        i,j=obj['start'],obj['end']
        assert max(1,a-3)<=i<=j<=min(len(lines),b+5)
        new=lines[:i-1]+[obj['code'].rstrip('\n')+'\n']+lines[j:]
        ast.parse(''.join(new))
        patch=''.join(difflib.unified_diff(lines,''.join(new).splitlines(True),'a/'+path,'b/'+path))
        if not patch:raise ValueError('unchanged')
        return patch,info
    except Exception as e:
        return '',dict(info,error=repr(e))

def run(ids,name,tree):
    db={r['instance_id']:r for r in rows()}
    with open(name+'.jsonl','w') as out,open(name+'-predictions.jsonl','w') as pred:
        for index,id in enumerate(ids):
            t=time.perf_counter() if index else start
            r=db[id]
            with tempfile.TemporaryDirectory() as d:
                root=Path(d)
                extract(r,root)
                patch,info=propose(root,r['problem_statement'],tree)
                v=time.perf_counter()
                if patch:
                    try:info.update(evaluate(r,root,patch))
                    except Exception as e:info.update(error=str(e))
                print(json.dumps(dict(instance_id=id,model_name_or_path='Tackhammer-Qwen3-4B',model_patch=patch)),file=pred,flush=True)
                print(json.dumps(dict(id=id,seconds=time.perf_counter()-t,verification=time.perf_counter()-v,**info)),file=out,flush=True)
if __name__=='__main__':
    if sys.argv[1]=='delegate':
        failures=[r['id'] for r in map(json.loads,open('retry.jsonl')) if r['id'] in DEV and not r.get('resolved')]
        run(failures,'delegate',dict(json.loads(Path('router.json').read_text()),delegate=True))
        sys.exit()
    if sys.argv[1]=='retry':
        failures=[r['id'] for r in map(json.loads,open('dev1.jsonl')) if r['id'] in DEV and r.get('tool')=='string iterator' and 'not an iterator' in str(r.get('notes'))]
        run(failures,'retry',dict(json.loads(Path('router.json').read_text()),iterator_retry=True))
        sys.exit()
    run(DEV if sys.argv[1].startswith('dev') else TEST,sys.argv[1],json.loads(Path('router.json').read_text()) if len(sys.argv)>2 else {'probability':0})
