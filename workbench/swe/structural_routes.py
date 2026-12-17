"""Recover output dispatch and decomposition contracts from adjacent source."""
import ast
import re
from focus import sources


def signs(path, text, tree, title):
    # Require a shared eigenvector result across dense and sparse solvers.
    if 'svd_flip' in text or 'import numpy as np' not in text:
        return
    for cls in tree.body:
        if not isinstance(cls,ast.ClassDef) or cls.name not in title:
            continue
        for fn in cls.body:
            if not isinstance(fn,ast.FunctionDef):
                continue
            targets={}
            for n in ast.walk(fn):
                if (isinstance(n,ast.Assign) and len(n.targets)==1
                        and isinstance(n.targets[0],ast.Tuple) and len(n.targets[0].elts)==2
                        and isinstance(n.value,ast.Call)):
                    name=ast.unparse(n.value.func).split('.')[-1]
                    if name in ('eigh','eigsh'):
                        targets[name]=tuple(map(ast.unparse,n.targets[0].elts))
            if len(targets)!=2 or targets['eigh']!=targets['eigsh']:
                continue
            values,vectors=targets['eigh']
            if not re.fullmatch(r'self\.\w+',vectors):
                continue
            sorting=[n for n in fn.body if isinstance(n,ast.Assign) and values+'.argsort(' in ast.unparse(n)]
            imports=[n for n in tree.body if isinstance(n,ast.ImportFrom)]
            if len(sorting)!=1 or not imports:
                continue
            for peer in sources(path.parent):
                sibling=peer.read_text(errors='replace')
                hit=re.search(r'^from ([.\w]+) import [^\n]*\bsvd_flip\b',sibling,re.M)
                if hit and 'svd_flip(' in sibling:
                    break
            else:
                continue
            lines=text.splitlines(True)
            pad=' '*sorting[0].col_offset
            # This helper also flips the paired right vectors. There are none for eigh.
            lines.insert(sorting[0].lineno-1,
                         f'{pad}{vectors}, _ = svd_flip({vectors}, np.empty(({vectors}.shape[1], 0)))\n')
            lines.insert(imports[-1].end_lineno,f'from {hit[1]} import svd_flip\n')
            yield path,'siblings','Both eigensolvers produce columns with arbitrary sign. Use the sibling decomposition sign convention at their shared exit.', ''.join(lines)


def shared_hook(root,symbol):
    """Use the narrow common base only when sibling applications share a contract."""
    bases=set()
    for path in sources(root):
        text=path.read_text(errors='replace')
        if 'class '+symbol+'(' not in text:
            continue
        try:
            types=[n for n in ast.parse(text).body if isinstance(n,ast.ClassDef)]
        except (SyntaxError,ValueError,RecursionError):
            continue
        for cls in types:
            if cls.name!=symbol or not cls.bases:
                continue
            parents=[ast.unparse(b) for b in cls.bases]
            if (parents[0].endswith('Base') and 'Application' in parents
                    and any(t.name==parents[0] for t in types)
                    and any(t.name!=symbol and [ast.unparse(b) for b in t.bases]==parents for t in types)):
                bases.add(parents[0])
    return next(iter(bases)) if len(bases)==1 else symbol


def printers(root,path,text,tree,title,issue):
    for cls in tree.body:
        if not isinstance(cls,ast.ClassDef) or not cls.name.endswith('Printer'):
            continue
        for fn in cls.body:
            if not isinstance(fn,ast.FunctionDef) or not fn.name.startswith('_print_'):
                continue
            kind=fn.name[len('_print_'):]
            if kind in title and 'sympify' in issue and 'string' in issue:
                for branch in ast.walk(fn):
                    if not isinstance(branch,ast.If):
                        continue
                    test=ast.unparse(branch.test)
                    match=re.fullmatch(r'S\((\w+)\.args\[0\]\)\.is_negative',test)
                    if not match or text.count(test)!=1:
                        continue
                    obj=match[1]
                    check=f"getattr({obj}, 'is_MatMul', False) and {obj}.as_coeff_matrices()[0].is_negative"
                    yield path,'guard',f'{fn.name} runs {test} before checking the term type. A symbol stores a string here. Check for a matrix product before inspecting its coefficient.',text.replace(test,check)
            if kind!='Function' or '.stringify(' not in ast.unparse(fn):
                continue
            api=[n.name for n in tree.body if isinstance(n,ast.FunctionDef) and n.name in title]
            if not api:
                continue
            for symbol in re.findall(r'\b[A-Z]\w+\b',title):
                if ('_print_'+symbol in text or symbol+'(' not in issue
                        or symbol+'[' not in issue):
                    continue
                lines=text.splitlines(True)
                hook=shared_hook(root,symbol)
                if '_print_'+hook in text:
                    continue
                lines.insert(fn.end_lineno,'\n'+' '*fn.col_offset+f'_print_{hook} = {fn.name}\n')
                yield path,'protocol',f'The requested {symbol} call bypasses the existing target-language function formatter. Delegate the {hook} print hook.', ''.join(lines)


def search(root,issue):
    title=issue.splitlines()[0]
    eigen=bool(re.search(r'\bsigns?\b',issue,re.I) and 'kernel' in issue.lower())
    output='print' in title or '_code' in title
    if not (eigen or output):
        return []
    hits=[]
    for path in sources(root):
        text=path.read_text(errors='replace')
        if '\ufffd' in text or not ((eigen and 'eigsh(' in text) or (output and '_print_' in text)):
            continue
        try:
            tree=ast.parse(text)
        except (SyntaxError,ValueError,RecursionError):
            continue
        if eigen:
            hits.extend(signs(path,text,tree,title))
        if output:
            hits.extend(printers(root,path,text,tree,title,issue))
    return hits
