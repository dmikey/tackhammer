"""A small pure-integer planning language. All slots originate in the current thread."""
import ast
import re
import string
from plan_executor import execute, bounded

DIGITS = re.compile(r'(?<!\w)[0-9]{1,9}\b')
SLOTS = string.ascii_uppercase[:15]


def bind(prompt, prior=None):
    values = {}
    def replace(match):
        if len(values) >= len(SLOTS):
            raise ValueError('too many operands')
        label = SLOTS[len(values)]
        values[label] = int(match[0])
        return '@'+label

    def mask(text):
        if len(text) > 600 or re.search(r"[][{}%=`$@]|\d[.,:/-]\d|[-−]\s*\d|\b[A-Z]\b(?=\s*[+*/])", text):
            raise ValueError('requires another expert')
        if re.search(r'(?i)\b(?:estimate|approximately|unknown|roughly|percent|about|possibly|at least|at most)\b',text):
            raise ValueError('not exact')
        result = DIGITS.sub(replace, text)
        if any(c.isdigit() for c in result):
            raise ValueError('unsupported literal')
        return result

    if prior:
        original = mask(prior[0])
        if type(prior[1]) is not int:
            raise ValueError('non-integer prior')
    split = len(values)
    current = mask(prompt)
    if len(values) < 2 or split == len(values):
        raise ValueError('insufficient inputs')
    if prior:
        values['P'] = bounded(prior[1])
    content = ('Original: '+original+'\nRecorded P (unverified): '+str(values['P'])+'\n' if prior else '') + 'Request: '+current
    return [dict(role='system',content='Return only integer arithmetic using the capital letter quantities. P means the previous result. Rebuild corrections from the original inputs.'),
            dict(role='user',content=content)], values, split


def evaluate(expr, values, split):
    if not expr or len(expr)>96 or not re.fullmatch(r'[A-P+*()/ \-]+',expr):
        raise ValueError('invalid symbols')
    tree = ast.parse(expr.strip(), mode='eval')
    nodes = list(ast.walk(tree))
    if len(nodes)>72 or not isinstance(tree.body,ast.BinOp) or any(
            not isinstance(n,(ast.Expression,ast.BinOp,ast.Add,ast.Sub,ast.Mult,
                              ast.FloorDiv,ast.Name,ast.Load)) for n in nodes):
        raise ValueError('invalid arithmetic')
    names = [n.id for n in nodes if isinstance(n,ast.Name)]
    used = set(names)
    if len(used)!=len(names) or not used.issubset(values):
        raise ValueError('missing or repeated binding')
    bound = set(values)-{'P'}
    original = set(SLOTS[:split])
    if not split and used!=bound:
        raise ValueError('unused operand')
    if split:
        current = bound-original
        if not used & current or not used & (original|{'P'}):
            raise ValueError('missing context or update')
        if 'P' in used:
            if used != current|{'P'}:
                raise ValueError('incomplete update')
        else:
            # An old value quoted again as part of a correction may be omitted.
            for k in current-used:
                if all(values[k]!=values[j] for j in original):
                    raise ValueError('unused new operand')
            excluded = original-used
            if len(excluded)>1:
                raise ValueError('ambiguous rebuild')
            if any(values[k] == values[j] for k in current for j in excluded) and len(current-used)==0:
                raise ValueError('old value reused')
    class Substitute(ast.NodeTransformer):
        def visit_Name(self, node):
            return ast.Constant(value=values[node.id])
    compiled = ast.unparse(Substitute().visit(tree))
    return execute(compiled)


def infer(request,prompt,model,tok,bank,base,generate,emit,activity,*,prior=None):
    """Try one output from the slot expert, without changing history or invoking tools."""
    import json
    from pathlib import Path
    from reconstruct import checked_folder
    if not re.search(r'(?i)\b(?:how (?:many|much)|total|integer|number|count|calculate|quantity)\b',prompt):
        return
    if re.search(r'(?i)\b(?:explain|write|code|list|text|string|compare|describe|show your work)\b',prompt):
        return
    try:
        messages,values,split=bind(prompt,prior)
        folder=checked_folder(Path(__file__).with_name('quantity-v1'),base)
    except (KeyError,OSError,ValueError,TypeError):
        return
    try:
        bank.select(folder)
        activity(request,'Checking quantities against the original inputs')
        row=generate(model,tok,messages,'stream',60,emit=emit)
        if len(row['ids'])>=60:
            return
        expr=tok.decode(row['ids']).strip()
        value=evaluate(expr,values,split)
        if prior:
            gate=json.loads((folder/'manifest.json').read_text())['revision_gate']
            continuation=classify_update(prompt,gate)
            if continuation is not None and continuation != ('P' in expr):
                activity(request,'Reviewing whether the update changes an earlier input')
                return
        return dict(answer=str(value),route='Qwen3.5 0.8B + quantity LoRA',
                    tokens=len(row['ids']),tps=row['tps'],peak=row['peak'])
    except (OSError,ValueError,KeyError,TypeError,SyntaxError,ArithmeticError,IndexError,RecursionError):
        return
    finally:
        bank.select(None)


def classify_update(prompt, spec):
    """A soft preference for continuing (True) vs rebuilding (False). None abstains."""
    from math import sqrt
    words = re.findall(r"@|[a-z]+", DIGITS.sub('@',prompt).casefold())
    terms = set(words)
    terms.update(' '.join(pair) for pair in zip(words,words[1:]))
    weights = spec['weights']
    matched = terms.intersection(weights)
    if len(matched) < 2:
        return None
    score = sum(weights[k] for k in sorted(matched)) / sqrt(len(matched))
    if abs(score) >= spec['threshold']:
        return score > 0
