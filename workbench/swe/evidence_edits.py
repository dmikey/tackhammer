"""Development-only proposals from issue text and checkout source. Never execute snippets."""
import ast
import re


def marked_edit(source, issue):
    """Require a unique signature and unchanged anchors around a single marked hunk."""
    lines = source.splitlines(keepends=True)
    for block in re.findall(r'```(?:python|py)?[ \t]*\n([\s\S]*?)```', issue.replace('\r\n', '\n')):
        rows = block.strip('\n').splitlines()
        marker = re.compile(r'\s+#\s*(?:added|modified|changed)\s*$', re.I)
        changed = [i for i, line in enumerate(rows) if marker.search(line)]
        if not changed or len(changed) > 10 or changed != list(range(changed[0], changed[-1]+1)):
            continue
        start, end = changed[0], changed[-1]+1
        if start < 2 or end >= len(rows) or not rows[0].lstrip().startswith('def '):
            continue
        before, after = rows[start-1], rows[end]
        if not before.strip() or not after.strip() or '...' in before+after:
            continue
        for node in ast.walk(ast.parse(source)):
            if not isinstance(node, ast.FunctionDef) or lines[node.lineno-1].strip() != rows[0].strip():
                continue
            span = range(node.lineno, node.end_lineno)
            left = [i for i in span if lines[i].rstrip() == before.rstrip()]
            right = [i for i in span if lines[i].rstrip() == after.rstrip()]
            if len(left) != 1 or len(right) != 1 or not 1 <= right[0]-left[0] <= 11:
                continue
            replacement = [marker.sub('', line)+'\n' for line in rows[start:end]]
            result = ''.join(lines[:left[0]+1]+replacement+lines[right[0]:])
            try:
                ast.parse(result)
            except SyntaxError:
                continue
            if result != source:
                return result


def equivalent_edit(source, issue, peers):
    """Use a project equivalence predicate when a traceback identifies an exact comparison."""
    if not re.search(r'\bequivalent\b', issue, re.I):
        return
    methods = set(re.findall(r'\bin (\w+)\s*\n', issue))
    for node in ast.walk(ast.parse(source)):
        if not isinstance(node, ast.FunctionDef) or node.name not in methods:
            continue
        body = ast.get_source_segment(source, node)
        for cmp in ast.walk(node):
            if not isinstance(cmp, ast.Compare) or len(cmp.ops)!=1 or not isinstance(cmp.ops[0],ast.NotEq):
                continue
            a,b=cmp.left,cmp.comparators[0]
            if not isinstance(a,ast.Name) or not isinstance(b,ast.Name) or not b.id.endswith('_'+a.id):
                continue
            getters=set(re.findall(r'self\.get_(\w+)\(\)\.',body))
            getters=[name for name in getters if name.startswith(a.id)]
            if len(getters)!=1:
                continue
            predicate='equivalent_'+a.id+'s'
            if not any(re.search(r'def '+predicate+r'\(self,\s*\w+,\s*\w+\)', text) for text in peers):
                continue
            expr=ast.get_source_segment(source,cmp)
            if source.count(expr)==1:
                return source.replace(expr,f'not self.get_{getters[0]}().{predicate}({a.id}, {b.id})')
