"""Follow caller, base class and structured value contracts across files."""
import ast
import json
import re
from pathlib import Path
from focus import sources
from locate import source_candidates, score


def working_directory(path, text, tree):
    for block in ast.walk(tree):
        if not isinstance(block, ast.Try) or len(block.body)!=2:
            continue
        first, second = block.body
        if ast.unparse(first)!='os.getcwd()' or ast.unparse(second)!='abspath = False':
            continue
        if not any(h.type and ast.unparse(h.type)=='OSError' and
                   any(ast.unparse(s)=='abspath = True' for s in h.body) for h in block.handlers):
            continue
        if 'abspath=abspath' not in text or 'self.config.' not in text:
            continue
        config=path.parent/'config'/'__init__.py'
        if not config.is_file() or config.is_symlink() or config.parent.is_symlink():
            continue
        if 'self.invocation_params.dir' not in config.read_text():
            continue
        lines=text.splitlines(True)
        lines[first.lineno-1:second.end_lineno]=[
            ' '*first.col_offset+'abspath = os.getcwd() != os.fspath(self.config.invocation_params.dir)\n']
        yield first.lineno,'guard','The caller sets abspath=False whenever os.getcwd() succeeds, even after a directory change. It never checks self.config.invocation_params.dir before formatting the path.', ''.join(lines)


def header_option(path,text,tree,issue):
    classes={c.name:c for c in tree.body if isinstance(c,ast.ClassDef)}
    for cls in classes.values():
        attributes={ast.unparse(n.targets[0]):ast.unparse(n.value) for n in cls.body if isinstance(n,ast.Assign)}
        name=attributes.get('_format_name','').strip("'")
        data=classes.get(attributes.get('data_class'))
        if not name or '.'+name not in issue or not data or len(cls.bases)!=1:
            continue
        init=next((n for n in cls.body if isinstance(n,ast.FunctionDef) and n.name=='__init__'),None)
        write=next((n for n in cls.body if isinstance(n,ast.FunctionDef) and n.name=='write'),None)
        if not init or not write or len(init.body)!=1 or ast.unparse(init.args)!='self':
            continue
        call=init.body[0]
        if not ast.unparse(call).startswith('super().__init__(') or call.lineno!=call.end_lineno:
            continue
        base=ast.unparse(cls.bases[0])
        modules=[n.module for n in tree.body if isinstance(n,ast.ImportFrom) and n.level==1 and n.module and
                 any(x.name==base for x in n.names)]
        if len(modules)!=1 or not modules[0].isidentifier():
            continue
        module=path.with_name(modules[0]+'.py')
        if not module.is_file() or module.is_symlink():
            continue
        parent=module.read_text()
        if 'self.header.header_rows = header_rows' not in parent or 'header_rows=None' not in parent:
            continue
        starts=[n.value.value for n in data.body if isinstance(n,ast.Assign) and ast.unparse(n.targets[0])=='start_line'
                and isinstance(n.value,ast.Constant) and isinstance(n.value.value,int)]
        if len(starts)!=1 or starts[0]<1:
            continue
        lines=text.splitlines(True)
        # A duplicated separator is taken from the row just after the single default header.
        args=write.args.args
        if len(args)!=2:continue
        old=args[1].arg+'[1]'
        rows=[i for i in range(write.lineno-1,write.end_lineno) if lines[i].count(old)==2]
        if len(rows)!=1 or '(self)' not in lines[init.lineno-1]:continue
        i=rows[0]
        lines[i]=lines[i].replace(old,args[1].arg+'[len(self.header.header_rows)]')
        lines[init.lineno-1]=lines[init.lineno-1].replace('(self)','(self, header_rows=None)')
        lines[call.lineno-1]=lines[call.lineno-1].rstrip()[:-1]+', header_rows=header_rows)\n'
        lines.insert(call.end_lineno,' '*call.col_offset+f'self.data.start_line = len(self.header.header_rows) + {starts[0]-1}\n')
        yield init.lineno,'protocol',f'{cls.name} hides an option accepted by {base}. Forward it and derive the separator and data offsets from the header length.', ''.join(lines)


def equal_errors(text,tree,issue):
    for cls in tree.body:
        if not isinstance(cls,ast.ClassDef) or cls.name not in issue or 'Exception' not in map(ast.unparse,cls.bases):
            continue
        fields={n.attr for n in ast.walk(cls) if isinstance(n,ast.Attribute) and isinstance(n.ctx,ast.Store)}
        if not {'message','code','params','error_dict','error_list'}<=fields:
            continue
        if any(isinstance(n,ast.FunctionDef) and n.name in ('__eq__','__hash__','_comparison_key') for n in cls.body):
            continue
        extra='''
    def _comparison_key(self):
        from collections import Counter

        def freeze(value):
            if isinstance(value, dict):
                return frozenset((key, freeze(v)) for key, v in value.items())
            if isinstance(value, (tuple, list)):
                return tuple(map(freeze, value))
            if isinstance(value, set):
                return frozenset(map(freeze, value))
            return value

        def group(errors):
            return frozenset(Counter(error._comparison_key() for error in errors).items())

        if hasattr(self, 'message'):
            return ('single', self.message, self.code, freeze(self.params))
        if hasattr(self, 'error_dict'):
            return ('fields', frozenset((k, group(v)) for k, v in self.error_dict.items()))
        return ('group', group(self.error_list))

    def __eq__(self, other):
        if not isinstance(other, CLASS):
            return NotImplemented
        return self._comparison_key() == other._comparison_key()

    def __hash__(self):
        return hash(self._comparison_key())
'''.replace('CLASS',cls.name)
        lines=text.splitlines(True)
        lines.insert(cls.end_lineno,extra)
        yield cls.lineno,'protocol',f'{cls.name} stores single errors, groups and fields but inherits identity equality. Compare structured values, keeping counts and ignoring group order.', ''.join(lines)


def search(root,issue):
    words=issue.lower()
    rules=[]
    if 'directory' in words and 'relative' in words:rules.append(('os.getcwd()',working_directory))
    if 'header_rows' in words:rules.append(('_format_name',lambda p,s,t:header_option(p,s,t,issue)))
    if '__eq__' in words and 'order' in words:rules.append(('error_list',lambda p,s,t:equal_errors(s,t,issue)))
    if not rules:return []
    ranker=json.loads(Path(__file__).with_name('router.json').read_text())
    hits=[]
    for path in sources(root):
        text=path.read_text(errors='replace')
        for anchor,rule in rules:
            if anchor not in text or '\ufffd' in text:continue
            try:tree=ast.parse(text)
            except (SyntaxError,ValueError,RecursionError):continue
            for line,kind,reason,edit in rule(path,text,tree):
                blocks=source_candidates(issue,[(path.relative_to(root),text.splitlines())])
                rank=max((score(ranker,f) for (_,a,b),f in blocks.items() if a<=line<=b),default=0)
                hits.append((rank,path,kind,reason,edit))
    return [h[1:] for h in hits if h[0]==max(row[0] for row in hits)]
