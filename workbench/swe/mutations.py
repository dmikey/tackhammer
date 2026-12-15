"""Constrained syntax edits. Only the selected definition can change."""
import ast

def rewrite(source,first,last,operation):
    lines=source.splitlines(keepends=True)
    nodes=[n for n in ast.walk(ast.parse(source)) if first<=getattr(n.target if isinstance(n,ast.comprehension) else n,'lineno',0)<=last]
    edits={}
    def replace(n,value):
        if n.lineno!=n.end_lineno:return
        edits[n.lineno,n.col_offset,n.end_col_offset]=value
    def raw(n):return ast.get_source_segment(source,n)
    def name(n):return n.id if isinstance(n,ast.Name) else None
    def call(n):return name(n.func) if isinstance(n,ast.Call) else None
    if operation=='copy':
        # Copy only visibly mutable variables escaping through yield.
        mutable=set()
        for n in nodes:
            if isinstance(n,ast.Assign) and (isinstance(n.value,(ast.Dict,ast.List,ast.Set,ast.DictComp,ast.ListComp)) or call(n.value) in ('dict','set','list','defaultdict')):
                mutable.update(name(t) for t in n.targets)
            if isinstance(n,ast.Subscript) and isinstance(n.ctx,ast.Store):mutable.add(name(n.value))
            if isinstance(n,ast.Attribute) and n.attr in ('append','update','clear','extend','add'):mutable.add(name(n.value))
        for n in nodes:
            if isinstance(n,ast.Yield) and n.value:
                for t in n.value.elts if isinstance(n.value,ast.Tuple) else [n.value]:
                    if isinstance(t,ast.Name) and t.id in mutable:replace(t,t.id+'.copy()')
    elif operation in ('unique','order'):
        target='set' if operation=='unique' else 'sorted'
        for n in nodes:
            if not isinstance(n,ast.Return) or n.value is None:continue
            v=n.value
            if call(v)=='list' and len(v.args)==1:
                replace(v,('list(set('+raw(v.args[0])+'))' if target=='set' else 'sorted('+raw(v.args[0])+')'))
            elif isinstance(v,ast.ListComp):replace(v,'list(dict.fromkeys('+raw(v)+'))' if target=='set' else 'sorted('+raw(v)+')')
    elif operation=='total':
        for n in nodes:
            if call(n)=='max' and len(n.args)==1 and not n.keywords:replace(n.func,'sum')
    elif operation=='bounds':
        # Nested range indexed into a 2D object must respect both dimensions.
        for n in nodes:
            if not isinstance(n,ast.Subscript) or not isinstance(n.slice,ast.Tuple) or len(n.slice.elts)!=2:continue
            for idx,axis in zip(n.slice.elts,('rows','cols')):
                if not name(idx):continue
                for loop in nodes:
                    if not isinstance(loop,(ast.For,ast.comprehension)) or name(loop.target)!=name(idx):continue
                    it=loop.iter
                    if call(it)!='range' or len(it.args)!=1 or not name(it.args[0]):continue
                    bound=raw(n.value)+'.'+axis
                    if isinstance(n.value,ast.Name) and bound in source:
                        replace(it.args[0],f'min({name(it.args[0])}, {bound})')
    elif operation=='boundary':
        for n in nodes:
            if call(n)=='range' and len(n.args) in (1,2) and name(n.args[-1]):
                replace(n.args[-1],raw(n.args[-1])+' + 1')
    if not edits or len(edits)>8:return
    for (line,start,end),value in sorted(edits.items(),reverse=True):
        old=lines[line-1].encode()
        lines[line-1]=(old[:start]+value.encode()+old[end:]).decode()
    result=''.join(lines)
    ast.parse(result)
    return result if result!=source else None
