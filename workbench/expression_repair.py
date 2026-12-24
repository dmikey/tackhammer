"""Inline, single-expression Python suggestions. Never execute user or model code."""
import ast
import re
from swe.intent_expression import variables
from swe.repair_route import expression_request

_FUNCTIONS = {f.__name__: f for f in (abs, all, any, bool, len, list, max, min, set, sorted, sum, tuple)}
_METHODS = {'strip','lstrip','rstrip','lower','upper','casefold','capitalize','title','swapcase','copy','startswith','endswith','split','splitlines'}

def tree(text):
    node = ast.parse(text, mode='eval').body
    nodes = list(ast.walk(node))
    if len(nodes)>32 or not variables(node):
        raise ValueError
    for n in nodes:
        if not isinstance(n,(ast.Name,ast.Load,ast.Call,ast.Attribute,ast.Constant,ast.Subscript,
                             ast.Slice,ast.UnaryOp,ast.USub,ast.Not,ast.BinOp,ast.Add,ast.Sub,ast.Div,ast.FloorDiv,ast.BitOr,ast.BitAnd)):
            raise ValueError
        if isinstance(n,ast.Attribute) and n.attr not in _METHODS:
            raise ValueError
        if isinstance(n,ast.Call) and not (isinstance(n.func,ast.Name) and n.func.id in _FUNCTIONS
                                          or isinstance(n.func,ast.Attribute) and len(n.args)<=1):
            raise ValueError
    return node

def calculate(n, values):
    def visit(child):
        return calculate(child,values) if child is not None else None
    if isinstance(n,ast.Name): return values[n.id]
    if isinstance(n,ast.Constant): return n.value
    if isinstance(n,ast.UnaryOp): return (not visit(n.operand)) if isinstance(n.op,ast.Not) else -visit(n.operand)
    if isinstance(n,ast.Slice): return slice(visit(n.lower),visit(n.upper),visit(n.step))
    if isinstance(n,ast.Subscript): return visit(n.value)[visit(n.slice)]
    if isinstance(n,ast.Call):
        if isinstance(n.func,ast.Attribute):
            return getattr(visit(n.func.value),n.func.attr)(*map(visit,n.args))
        return _FUNCTIONS[n.func.id](*map(visit,n.args))
    if isinstance(n,ast.BinOp):
        a,b=visit(n.left),visit(n.right)
        if isinstance(n.op,ast.Add): return a+b
        if isinstance(n.op,ast.Sub): return a-b
        if isinstance(n.op,ast.FloorDiv): return a//b
        if isinstance(n.op,ast.Div): return a/b
        if isinstance(n.op,ast.BitOr): return a|b
        if isinstance(n.op,ast.BitAnd): return a&b
    raise ValueError

def parse(text):
    if not text.strip() or len(text)>900: return
    first,*lines=text.strip().splitlines()
    first=re.sub(r'(?i)^(?:(?:can|could|would) you |please )+','',first.strip())
    match=re.fullmatch(r'(?i)(?:please )?(?:fix|correct|repair|review|check) (?:this |the )?python expression\s*[: ]\s*`([^`]+)`\s*(?:[.:,–-]\s*|so (?:it|that it) |to )([^`]+)',first)
    if not match: return
    original,goal=match.groups()
    if not goal.strip() or re.search(r'(?i)\b(?:explain|file|also|write|instead of|deploy|run|why)\b',goal): return
    refs={v.id for v in variables(tree(original))}
    if len(refs)!=1:return
    if any(not re.fullmatch(r'Failure: .+ expected .+, got .+',line) for line in lines):return
    return goal.strip(),original,refs,'\n'.join(lines)

def valid(original,candidate,refs,examples,bindings=''):
    proposed=tree(original if candidate=='SKIP' else candidate)
    if {v.id for v in variables(proposed)}!=refs:return False
    if any(isinstance(n,ast.Attribute) and not any(isinstance(c,ast.Call) and c.func is n for c in ast.walk(proposed)) for n in ast.walk(proposed)):return False
    names=[s.split('=')[1].strip() for s in bindings.split(',')] if bindings else list(refs)
    if '\nRejected:' in examples:
        reports=examples.split('\nRejected: ')
        if len(reports)>8:return False
        for report in reports[1:]:
            rejected,_,failure=report.partition('\n')
            if not failure or not valid(rejected,ast.unparse(proposed),refs,failure,bindings):return False
    prior=tree(original)
    for data,expected,observed in re.findall(r'(?m)^Failure: (.+) expected (.+), got (.+)$',examples.partition('\nRejected:')[0]):
        args=ast.literal_eval(data)
        # Some failure reports wrap one argument in a tuple. Require the
        # reported original result to agree before choosing an interpretation.
        possible=[]
        for inputs in ([args,(args,)] if isinstance(args,tuple) else [(args,)]):
            if len(inputs)!=len(names): continue
            values=dict(zip(names,inputs))
            try: actual=calculate(prior,values)
            except INVALID: continue
            got=ast.literal_eval(observed)
            if type(actual)==type(got) and actual==got:possible.append(values)
        if len(possible)!=1:return False
        result=calculate(proposed,possible[0])
        want=ast.literal_eval(expected)
        if type(result)!=type(want) or result!=want:return False
    return True

INVALID=(SyntaxError,ValueError,TypeError,LookupError,AttributeError,RecursionError,ArithmeticError)

def preserves_constraints(goal,original,candidate,refs):
    """Probe case preservation on varied text without executing generated code."""
    if len(refs)!=1 or not re.search(r'(?i)\b(?:preserv\w*|keep\w*|retain\w*|maintain\w*) (?:the )?(?:original )?(?:capitalization|case|casing)\b',goal):
        return True
    proposed=tree(original if candidate=='SKIP' else candidate)
    for sample in ('  aBcDeF  ','\tReD bLuE\n'):
        value=calculate(proposed,{next(iter(refs)):sample})
        if not isinstance(value,str):return False
        letters=lambda s:''.join(c for c in s if c.isalpha())
        if letters(value).casefold()==letters(sample).casefold() and letters(value)!=letters(sample):return False
    return True


def suggest(text,infer):
    try: spec=parse(text)
    except INVALID:return
    if not spec:return
    goal,original,refs,examples=spec
    return resolve(goal,original,refs,examples,infer)

def resolve(goal,original,refs,examples,infer,bindings=''):
    # A single failing example can admit many coincidental solutions.
    matched_first=examples.strip()=='Checks passed.' or ('Rejected:' in examples and not bindings)
    order=([examples,''] if matched_first else ['',examples]) if examples else ['']
    for evidence in order:
        mode,prompt,restore=expression_request(goal,original,bindings,examples=evidence)
        raw,route=infer(mode,prompt)
        if not raw:continue
        try:
            candidate=restore(raw if raw.strip()=='SKIP' else one_expression(raw))
            if valid(original,candidate,refs,examples,bindings) and preserves_constraints(goal,original,candidate,refs):
                answer=('Keep `'+original+'`.' if candidate=='SKIP' else '`'+candidate+'`')
                return dict(answer=answer,route=route+' · '+mode,response_state='unconfirmed')
        except INVALID:continue


def one_expression(text):
    """Extract a single unambiguous suggestion, never execute generated Python."""
    text=text.strip()
    if not text or len(text)>4000:return ''
    if '```' in text:
        if text.count('```')!=2:return ''
        block=re.search(r'(?is)```(?:python|py)?[ \t]*\n(.+?)\n[ \t]*```',text)
        if not block:return ''
        text=block[1].strip()
    elif text.startswith('`') and text.endswith('`') and text.count('`')==2:
        text=text[1:-1]
    if len(text)>512:return ''
    node=ast.parse(text).body
    if len(node)!=1:return ''
    stmt=node[0]
    if isinstance(stmt,ast.Expr):return ast.unparse(stmt.value)
    if isinstance(stmt,ast.Assign) and len(stmt.targets)==1 and isinstance(stmt.targets[0],ast.Name):
        return ast.unparse(stmt.value)
    return ''


def finish_suggestion(text,reply):
    """Apply the same input and example checks after falling back to plain chat."""
    if not reply.get('answer') or reply.get('error') or reply.get('response_state') in ('blocked','failed'):
        return reply
    try:
        spec=parse(text)
        if not spec:return reply
        goal,original,refs,examples=spec
        candidate=one_expression(reply['answer'])
        if candidate and valid(original,candidate,refs,examples) and preserves_constraints(goal,original,candidate,refs):
            unchanged=ast.dump(tree(candidate))==ast.dump(tree(original))
            answer='Keep `'+original+'`.' if unchanged else '`'+candidate+'`'
            return dict(reply,answer=answer,response_state='unconfirmed',route=reply.get('route','')+' · expression')
    except INVALID:pass
    return dict(route=reply.get('route',''),response_state='failed',
                answer=('I couldn’t validate a replacement against the supplied example.'
                        if '\nFailure:' in text else 'I couldn’t confirm a single expression. What input and result should it handle?'))
