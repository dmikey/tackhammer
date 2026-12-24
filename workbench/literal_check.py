"""Bounded arithmetic on explicit user literals. No eval, imports from input or namespace access."""
import ast
import operator
import re


def calculate(expr, bindings):
    if len(expr)>240:
        raise ValueError
    tree=ast.parse(expr,mode='eval')
    if sum(1 for _ in ast.walk(tree))>64:
        raise ValueError

    def value(node):
        if isinstance(node,ast.Constant) and type(node.value) in (str,int):
            return node.value
        if isinstance(node,ast.Name):
            return bindings[node.id]
        if isinstance(node,(ast.List,ast.Tuple)):
            return (tuple if isinstance(node,ast.Tuple) else list)(value(x) for x in node.elts)
        if isinstance(node,ast.UnaryOp) and isinstance(node.op,ast.USub):
            return -integer(node.operand)
        if isinstance(node,ast.BinOp):
            if isinstance(node.op,ast.Add):
                a,b=value(node.left),value(node.right)
                if type(a)==type(b)==str and len(a)+len(b)<=240:
                    return a+b
                if type(a)!=int or type(b)!=int or (a+b).bit_length()>128:
                    raise ValueError
                return a+b
            op={ast.Sub:operator.sub,ast.Mult:operator.mul,
                ast.FloorDiv:operator.floordiv,ast.Mod:operator.mod}[type(node.op)]
            return op(integer(node.left),integer(node.right))
        if isinstance(node,ast.Subscript):
            source=value(node.value)
            index=node.slice
            if isinstance(index,ast.Slice):
                index=slice(*(None if x is None else integer(x) for x in (index.lower,index.upper,index.step)))
            else:
                index=integer(index)
            return source[index]
        if isinstance(node,ast.Call) and isinstance(node.func,ast.Attribute) and not node.args and not node.keywords:
            obj=value(node.func.value)
            if not isinstance(obj,str):
                raise ValueError
            return {'lower':str.lower,'upper':str.upper,'strip':str.strip,'title':str.title}[node.func.attr](obj)
        if isinstance(node,ast.Call) and isinstance(node.func,ast.Attribute) and len(node.args)==1 and not node.keywords:
            sequence=value(node.func.value)
            if not isinstance(sequence,(str,tuple,list)):
                raise ValueError
            # Fixed builtins only, without getattr or user-defined dispatch.
            return {'count':sequence.count,'index':sequence.index}[node.func.attr](value(node.args[0]))
        if isinstance(node,ast.Call) and isinstance(node.func,ast.Name) and len(node.args)==1 and not node.keywords:
            if node.func.id in bindings:
                raise ValueError
            fn={'sum':sum,'len':len,'min':min,'max':max,'abs':abs}[node.func.id]
            return fn(value(node.args[0]))
        raise ValueError

    def integer(node):
        n=value(node)
        if type(n)!=int or n.bit_length()>128:
            raise ValueError
        return n
    return value(tree.body)


def result(prompt,recent):
    """Resolve a single explicit numeric Python question, otherwise abstain."""
    prior=(recent or {}).get('user') or ''
    if not isinstance(prior,str) or len(prompt)>600 or len(prior)>600:
        return None
    source=prompt if re.search(r'(?i)\bpython\b',prompt) else prior
    if not re.search(r'(?i)\bpython\b',source) or prompt.count('?')!=1:
        return None
    if re.search(r'(?i)\b(?:javascript|typescript|ruby|rust|java|instead|unless|except|assuming|suppose|if)\b',prompt):
        return None
    match=re.search(r'(?i)\bwhat (?:is|does) (.+?)(?: return| evaluate to| from (?:that|the) same \w+)?\?',prompt)
    if not match:
        return None
    try:
        if re.search(r'\d\.\d|\b(?:for|while|del|class|def|import)\s+[a-zA-Z_]+\s*[:=]',source):
            return None
        env={}
        for name,expr in re.findall(r"\b([a-zA-Z_]\w*)\s*=(?!=)\s*([^.;\n?]+)",source):
            if name in env:
                return None
            env[name]=calculate(expr.strip().strip('`'),env)
        if source!=prompt and ('=' in prompt or not env):
            return None
        expression=match[1].strip().strip('`')
        if not any(re.search(r'\b'+re.escape(k)+r'\b',expression) for k in env):
            return None
        answer=calculate(expression,env)
        return str(answer) if type(answer)==int and answer.bit_length()<=128 else None
    except (SyntaxError,ValueError,KeyError,IndexError,ArithmeticError,TypeError,RecursionError):
        return None


def equation(answer):
    """Recompute a model's explicit integer calculation, never execute its text."""
    text=answer.strip().strip('`').replace('×','*').replace('−','-')
    match=re.fullmatch(r'([0-9()+*% \t-]{1,160})(?:\s*=\s*-?\d+)?[.]?',text)
    if not match:
        return None
    try:
        value=calculate(match[1].strip(),{})
        return str(value) if type(value)==int and value.bit_length()<=128 else None
    except (SyntaxError,ValueError,KeyError,ArithmeticError,TypeError,RecursionError):
        return None
