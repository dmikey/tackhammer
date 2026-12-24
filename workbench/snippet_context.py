"""Keep small code examples in chat. No eval, imports or generated calls."""
import ast
import operator
import re

OPS={ast.Add:operator.add,ast.Sub:operator.sub,ast.Mult:operator.mul,
     ast.Mod:operator.mod,ast.FloorDiv:operator.floordiv,ast.Pow:operator.pow,
     ast.Eq:operator.eq,ast.NotEq:operator.ne,ast.Lt:operator.lt,ast.Gt:operator.gt,
     ast.LtE:operator.le,ast.GtE:operator.ge}


def number(x):
    if type(x) is not int or x.bit_length()>64:
        raise ValueError
    return x


def scalar(node, name, value):
    if isinstance(node,ast.Name) and node.id==name:
        return value
    if isinstance(node,ast.Constant):
        return number(node.value)
    if isinstance(node,ast.UnaryOp) and isinstance(node.op,ast.USub):
        return -number(scalar(node.operand,name,value))
    if isinstance(node,ast.BinOp):
        a=number(scalar(node.left,name,value))
        b=number(scalar(node.right,name,value))
        if isinstance(node.op,ast.Pow) and not 0<=b<=12:
            raise ValueError
        return number(OPS[type(node.op)](a,b))
    if isinstance(node,ast.Compare) and len(node.ops)==1:
        a=number(scalar(node.left,name,value))
        b=number(scalar(node.comparators[0],name,value))
        return OPS[type(node.ops[0])](a,b)
    raise ValueError


def trace(code, literal):
    """Evaluate a single integer comprehension, optionally reduced."""
    try:
        items=ast.literal_eval(literal)
        if type(items)!=list or len(items)>128:return
        items=list(map(number,items))
        fn,=ast.parse(code).body
        if not isinstance(fn,ast.FunctionDef) or fn.decorator_list:return
        param,=fn.args.args
        if fn.args.posonlyargs or fn.args.kwonlyargs or fn.args.vararg or fn.args.kwarg:return
        stmt,=fn.body
        if not isinstance(stmt,ast.Return):return
        expr=stmt.value
        reduce=None
        if isinstance(expr,ast.Call) and isinstance(expr.func,ast.Name) and not expr.keywords:
            if expr.func.id==param.arg:return
            reduce={'sum':sum,'min':min,'max':max,'sorted':sorted,'len':len}[expr.func.id]
            expr,=expr.args
        if not isinstance(expr,ast.ListComp) and not (isinstance(expr,ast.GeneratorExp) and reduce and reduce!=len):return
        loop,=expr.generators
        if loop.is_async or not isinstance(loop.target,ast.Name) or not isinstance(loop.iter,ast.Name) or loop.iter.id!=param.arg:return
        def calc(n,x):return scalar(n,loop.target.id,x)
        values=[calc(expr.elt,x) for x in items if all(calc(cond,x) for cond in loop.ifs)]
        return str(reduce(values) if reduce else values)
    except (SyntaxError,ValueError,TypeError,ArithmeticError,KeyError,RecursionError):
        return


def chat_code(text):
    """An explicit request for code in the conversation has no workspace authority."""
    return bool(re.search(r'(?i)\b(?:in (?:the )?chat|in a code block|function (?:only|here)|code block only|just a code block)\b',text)
                and re.search(r'(?i)\b(?:function|snippet|implementation|code|class|method)\b',text)
                and not re.search(r'(?i)\b(?:terminal|repository|workspace|deploy|install|command|edit the file)\b',text))


def prior_requirements(request,body):
    """Carry only contiguous user requirements for the same declaration."""
    name=re.search(r'\b(?:def|function|func|fn)\s+(\w+)',body)
    if not name:return ''
    turns=[]
    for t in reversed((request.get('history') or [])[-3:]):
        if (t.get('observation') or t.get('source_paths') or t.get('attachments')
                or not re.search(r'\b(?:def|function|func|fn)\s+'+re.escape(name[1])+r'\b',t.get('assistant') or '')):
            break
        turns.append((t.get('user') or '')[:380])
    return ('Earlier requirements, latest request takes precedence:\n'+'\n'.join(reversed(turns))) if turns else ''


def context(request):
    text=request['instruction'].strip()
    if text.startswith('/') or len(text)>900 or any(request.get(k) for k in (
        'scheduled_delivery','relative','pending_tool','timer_candidate','handoffs',
        'source_paths','attachments','image_notes','pdf_pages','browser_page')):return
    revision=chat_code(text) or re.search(r'(?i)\b(?:code only|just (?:the )?code|no files|inline only)\b',text)
    if not revision and not re.match(r'(?i)^(?:what (?:about|does|would|will|is)|apply|evaluate|and (?:for|with)|how about|now show|show me|trace)\b',text):return
    if not revision and not (re.search(r'(?i)\b(?:return|returns|output|result|function|evaluate|apply|trace|give|produce|print)\b',text) or
                             re.match(r'(?i)^(?:and (?:for|with)|how about|what about)\s*\[',text)):return
    if re.search(r'(?i)\b(?:terminal|shell|repository|workspace|deploy|install|command)\b',text):return
    for key in ('history','main_history'):
        for pair in reversed((request.get(key) or [])[-3:]):
            answer=pair.get('assistant') or ''
            blocks=re.findall(r'```(\w*)\s*\n([\s\S]*?)```',answer)
            if len(blocks)!=1:
                if revision:return
                continue
            lang,body=blocks[0]
            if len(body)>1800 or not re.search(r'\b(?:def|function|func|fn)\s+\w+|=>',body):continue
            if revision:
                if not re.search(r'(?i)\b(?:revise|revised|modify|change|updated?|instead|also|rewrite|adjust|now|keep)\b',text):return
                if pair.get('source_paths') or pair.get('observation'):return
                if lang.lower() in ('js','javascript',''):
                    revised=input_revision(body,text)
                    if revised:
                        fence=chr(96)*3
                        return 'edit',body,fence+'javascript\n'+revised.strip()+'\n'+fence
                return 'edit',body,None
            literal=re.findall(r'\[[^\[\]]*\]',text)
            if not literal and re.search(r'(?i)\bempty (?:list|array)\b',text):literal=['[]']
            if len(literal)!=1:return
            result=None
            if text.count('?') <= 1 and not re.search(r'(?i)\b(?:explain|why|step|compare|and then)\b',text):
                if lang.lower() in ('python','py'):result=trace(body,literal[0])
                if lang.lower() in ('javascript','js'):result=trace_strings(body,literal[0])
            return 'example',body,result


def trace_strings(code, literal):
    """Interpret a restricted chain of JS array methods on simple string literals."""
    import json
    if not re.fullmatch(r"""\[\s*(?:(?:'[^'\\\n]*'|"[^"\\\n]*")\s*(?:,\s*(?:'[^'\\\n]*'|"[^"\\\n]*")\s*)*,?)?\]""",literal):
        return
    values=ast.literal_eval(literal)
    if not all(v.isascii() and v.isprintable() for v in values):return
    match=re.fullmatch(r'\s*function\s+\w+\s*\(\s*(\w+)\s*\)\s*\{\s*return[ \t]+\1\b([^;{}]+);?\s*\}\s*',code)
    if not match:return
    chain=match[2].strip()
    transforms={'trim':str.strip,'trimStart':str.lstrip,'trimEnd':str.rstrip,
                'toLowerCase':str.lower,'toUpperCase':str.upper}
    while chain:
        step=re.match(r'\.(map|filter)\s*\(\s*(?:\((\w+)\)|(\w+))\s*=>\s*',chain)
        if not step:return
        name=step[2] or step[3]
        chain=chain[step.end():]
        if not chain.startswith(name):return
        chain=chain[len(name):].lstrip()
        if step[1]=='map':
            while chain.startswith('.'):
                op=re.match(r'\.(\w+)\(\s*\)\s*',chain)
                if not op or op[1] not in transforms:return
                values=list(map(transforms[op[1]],values))
                chain=chain[op.end():]
        else:
            cond=re.match(r'\.length\s*(?:(>|>=|<|<=|===|!==)\s*(0|[1-9]\d{0,3}))?\s*',chain)
            if cond:
                if cond[1]:
                    check={'>':operator.gt,'>=':operator.ge,'<':operator.lt,'<=':operator.le,'===':operator.eq,'!==':operator.ne}[cond[1]]
                    values=[v for v in values if check(len(v),int(cond[2]))]
                else:values=list(filter(bool,values))
                chain=chain[cond.end():]
            else:values=list(filter(bool,values))
        if not chain.startswith(')'):return
        chain=chain[1:].strip()
    return json.dumps(values)


def revision_warning(text, task=""):
    """Flag high-confidence control/data-flow mistakes without running the snippet."""
    issues=[]
    if (re.search(r'(?i)\breturn(?:s|ing)?\s+(?:an?\s+)?array\b',task)
            and re.search(r'\breturn\s+[^;{}]{1,640}\.join\([^()]*\)\s*;',text)
            and not re.search(r'(?i)\b(?:instead|change|convert|as)\b.{0,32}\b(?:single string|joined string|text output)\b',task)):
        issues.append('The result must remain an array. A final join converts the array to a string. Return the collected elements directly.')
    if re.search(r'\bif\s*\([^{};\n]+\)\s*\{\s*return\s+([^;{}\n]+);?\s*\}\s*(?:else\s*\{\s*)?return\s+\1\s*;',text):
        issues.append('Both paths return the identical expression. Implement the missing behavior before computing the result.')
    for pipeline in re.finditer(r'\.filter\s*\(([^;{}]{1,360}?)\)\s*\.map\s*\(([^;]{1,360})',text):
        for name in re.findall(r'\b(\w+)\.has\s*\(',pipeline[1]):
            if (re.search(r'\b'+name+r'\s*=\s*new\s+(?:Set|Map)\s*\(\s*\)',text[:pipeline.start()])
                    and re.search(r'\b'+name+r'\.(?:add|set)\s*\(',pipeline[2])):
                issues.append('The filter finishes before the map updates shared state. Use one loop and update state before processing the next item.')
                break
    if re.search(r'(?<![.\w])(?:isFinite|isNaN)\s*\(',text) and 'function ' in text:
        issues.append('Global numeric predicates coerce input. Where strict types are requested, use the non-coercing Number methods.')
    if re.search(r'\+\s*(?:Number\.)?is(?:Finite|NaN|Integer|SafeInteger)\([^;{}?\n]+\)\s*\?',text):
        issues.append('Addition binds tighter than the conditional operator. Parenthesize the conditional value before adding it and preserve the required input types.')
    if re.search(r'\b(?:let|var)\s+\w+\s*=\s*\w+\[0\]\s*;',text) and re.search(
            r'\bfor\s*\([^;]*=\s*1\s*;[^{}]*\{[^{}]*\b(?:typeof|Number\.is\w+)\b',text):
        issues.append('The seed bypasses the eligibility check. Validate the first element just like subsequent elements.')
    return ' '.join(issues)


def revision_guidance(task):
    """Translate cross-cutting contract changes into implementation invariants."""
    requirements = re.sub(r'(?s)\nfunction\s.*?\nRequest:', '\n', task)
    hints = []
    if re.search(r'(?i)\b(?:bounds?|limits?|endpoints?|interval|range)\b', requirements) and re.search(r'(?i)\b(?:revers\w*|swapp\w*|either order|both .{0,20}orders?|order.independent)\b', requirements):
        hints.append('For interchangeable numeric endpoints, normalize their order once before using them. If out of order swap the two parameters with a temporary variable. Then use the original calculation once.')
    if re.search(r'(?i)\b(?:skip|discard|ignore|exclude|filter|omit|drop)\w*\b',requirements):
        hints.append('Check eligibility for every item including index zero. Start with the empty result, never seed from unchecked input. Prefer a single for-of loop.')
    if re.search(r'(?i)\b(?:non.numeric|finite|without coercion|strictly numeric)\b',requirements):
        hints.append('Use non-coercing numeric checks on original values before any conversions or arithmetic.')
    return ' '.join(hints)


# Small, composable input contracts. Only change the parameter boundary of
# a previously supplied function. An ambiguous target goes back to generation.
def input_revision(source, instruction):
    fn = re.fullmatch(r'\s*function\s+([a-zA-Z_]\w*)\s*\(([^()]*)\)\s*\{([\s\S]+)\}\s*', source)
    if not fn or re.search(r"""["']use strict|[{}]\s*function|\b(?:arguments|eval|Number\s*=)\b""",fn[3]):
        return
    args = [s.strip() for s in fn[2].split(',')]
    if (len(set(args)) != len(args) or any(not re.fullmatch(r'[a-zA-Z_]\w*',s) for s in args)
            or 'Number' in args or 'return' not in fn[3] or fn[3].count('{')!=fn[3].count('}')):
        return
    text = re.split(r'(?i)[.!]\s+(?:show|give|return|provide)\s+(?:the\s+)?(?:(?:full|entire|complete|whole|updated|revised|javascript|js)\s+)+function(?: in chat| here)?[.!]?$',instruction.strip())[0]
    text = text.strip(' .!').lower()
    text = re.sub(r'^(?:please )?(?:modify|revise|change|update) (?:'+re.escape(fn[1].lower())+r'|the function) to (?:also )?', '', text)
    projected=comparison_revision(source,text)
    if projected:return projected
    lines=[]
    for clause in re.split(r'\.\s+|\s+and\s+',text):
        if re.fullmatch(r'keep (?:\w+ )?(?:safe for empty (?:arrays|lists)|both \w+ orders|existing behavior)',clause):
            if 'empty' in clause and not re.search(r'\.length\s*(?:===?|<)|!\w+\.length|\.reduce\([^\n]*,\s*[^,)]+\)',fn[3]):
                return
            if 'orders' in clause and not re.search(r'if\s*\(\s*\w+\s*[<>]\s*\w+\s*\)',fn[3]):
                return
            continue
        guard = re.fullmatch(r'return (null|undefined|false|true|-?\d+) if any (?:argument|input|parameter|value) (?:is not (?:an? )?|is non-)(finite(?: number)?|integer|number|string|boolean)',clause)
        skip = re.fullmatch(r'(?:skip|discard|ignore|omit|drop) non[- ]?(numeric|integer|string|boolean|finite) (?:entries|values|items|elements)(?: without coercion)?',clause)
        if guard or skip:
            kind = guard[2] if guard else skip[1]
            def predicate(v,negate=False):
                method = 'isFinite' if kind.startswith('finite') else 'isInteger' if kind=='integer' else None
                if method:
                    return ('!' if negate else '')+'Number.'+method+'('+v+')'
                typ = 'number' if kind=='numeric' else kind
                return f"typeof {v} {'!==' if negate else '==='} '{typ}'"
            if guard:
                test=' || '.join(predicate(v,True) for v in args)
                lines.insert(0,f'if ({test}) return {guard[1]};')
            else:
                if len(args)!=1 or not re.search(r'\b'+args[0]+r'\.(?:reduce|map|filter|some|every|forEach|find)\(',fn[3]):
                    return
                lines.append(f'{args[0]} = {args[0]}.filter(item => {predicate("item")});')
        elif re.fullmatch(r'(?:accept|support|allow|handle|normalize) (?:(?:swapped|reversed|unordered) (?:bounds|endpoints|limits)|(?:bounds|endpoints|limits) in (?:either|any) order)',clause):
            pairs=[(a,b) for a in args for b in args if (a.lower(),b.lower()) in {
                ('lower','upper'),('low','high'),('min','max'),('minimum','maximum'),('lo','hi'),('start','end'),('left','right')}]
            if len(pairs)!=1:return
            a,b=pairs[0]
            lines.append(f'if ({a} > {b}) [{a}, {b}] = [{b}, {a}];')
        else:
            return
    if not lines or len(set(lines))!=len(lines) or any(line in fn[3] for line in lines):
        return
    pos=fn.start(3)
    body=source[pos:]
    return source[:pos]+'\n  '+'\n  '.join(lines)+('' if body.startswith('\n') else '\n  ')+body


def comparison_revision(source, text):
    """Normalize only comparison keys. Preserve values, order and iteration."""
    match = re.fullmatch(
        r'(?:now |please )?(?:compare|match|deduplicate|check for duplicates)'
        r'(?: (?:strings|keys|values|items))? (case[- ]insensitively|ignoring case|ignoring surrounding whitespace|using unicode normalization)'
        r'(?:,? (?:while )?(?:keeping|preserving|keep|preserve) (?:the )?(?:first|original) (?:spelling|casing|case|value|text|form))?',text)
    if not match or re.search(r"""//|/\*|["'\x60]""",source):
        return
    suffix = {'ignoring surrounding whitespace':'.trim()', 'using unicode normalization':'.normalize()'}.get(match[1],'.toLowerCase()')
    sets=re.findall(r'\b(?:const|let|var)\s+(\w+)\s*=\s*new Set\s*\(\s*\)',source)
    if len(sets)!=1:
        return
    name=re.escape(sets[0])
    calls=list(re.finditer(r'\b'+name+r'\.(has|add)\(\s*(\w+)\s*\)',source))
    if ([c[1] for c in calls]!=['has','add'] or calls[0][2]!=calls[1][2]
            or len(re.findall(r'\b'+name+r'\b',source))!=3 or re.search(r'\breturn\s+'+name+r'\b',source)):
        return
    for c in reversed(calls):
        source=source[:c.end(2)]+suffix+source[c.end(2):]
    return source
