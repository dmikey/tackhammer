"""Narrow speculative changes, only eligible after rerunning the original verification."""
import json,re

_path=r'/(?:[\w-]+(?:/[\w-]+)*/?)?'
_route=re.compile(r'(?<![\w:/])'+_path+r'(?=[\s,;.!?\x22\x27\x60)]|$)')

def route_alignment(title,brief,checks):
    """Only resolve an unsupported path if the brief and tests agree."""
    if not re.search(r'(?i)\b(?:http|post|get|routes?|screens?|endpoint|url)\b',brief):return None
    requested=set(_route.findall(brief))
    verified=set(re.findall(r"(?:\(|,)\s*['\"]("+_path+r")['\"]\s*[,)]",checks))
    named=set(_route.findall(title))
    unknown=named-requested-verified
    missing=(requested & verified)-named
    if len(unknown)==len(missing)==1:
        return next(iter(unknown)),next(iter(missing))

def align_title(title,brief,checks):
    pair=route_alignment(title,brief,checks)
    if not pair:return title
    return _route.sub(lambda m:pair[1] if m[0]==pair[0] else m[0],title)

def route_patch(code,title,brief,checks):
    pair=route_alignment(title,brief,checks)
    if not pair:return ''
    old,new=pair
    guard=re.compile(r"""(\b[\w.]+\s*===\s*)(['"])"""+re.escape(old)+r'\2')
    result=[]
    for i,line in enumerate(code.splitlines(),1):
        updated=guard.sub(lambda m:m[1]+m[2]+new+m[2],line)
        if updated!=line:result.append(f'{i}|{updated}')
    return '\n'.join(result)

def reuse_renderer(code,contracts,checks):
    """Replace duplicated GET templates only with an imported, tested renderer.

    Derive the data expression from an existing assignment in a sibling branch.
    No new methods, routes or field values come from the tests.
    """
    candidates=[]
    for fn,arg,data in re.findall(r'\b(\w+)\((\w+),\s*(\w+)\)',contracts):
        if f'{fn}.{arg} compares ' not in contracts:continue
        if not re.search(r'\b'+re.escape(fn)+r'\(',checks):continue
        if not re.search(r'\bconst\s*\{\s*'+re.escape(fn)+r'\s*\}\s*=\s*require\(',code):continue
        bindings=re.findall(r'\bconst\s+'+re.escape(data)+r'\s*=\s*(\w+\.\w+\(\))\s*;',code)
        if len(set(bindings))==1:candidates.append((fn,data,bindings[0]))
    if len(candidates)!=1:return None
    fn,data,read=candidates[0]
    starts=list(re.finditer(r'(?m)^(\s*)(\w+)\.end\(\x60([^\x60]+)\x60\);',code))
    changes=[]
    for m in starts:
        if not re.search(r'<(?:form|style|html|body|div|main|h[1-6]|article|section)\b',m[3]):continue
        if re.search(r'\$\{(?![\w.]+\})',m[3]):continue
        before=code[:m.start()].splitlines()[-6:]
        for n in reversed(range(len(before))):
            line=before[n]
            if not re.search(r'\bif\s*\(',line):continue
            # A path-only branch may also serve HTML. Only handle
            # an exact request path and an explicit HTML response in that
            # same branch. Never broaden a method-qualified write.
            if not re.search(r"""===\s*['"]GET['"]""",line):
                route=re.fullmatch(r"""\s*(?:}\s*else\s+)?if\s*\(\s*(\w+(?:\.url)?)\s*===\s*['"]/[\w./-]*['"]\s*\)\s*\{\s*""",line)
                if not route:break
                name=re.escape(route[1])
                if not (route[1].endswith('.url') or re.search(
                        r'\bconst\s+'+name+r'\s*=\s*\w+\.(?:url|pathname)\s*;',code)):break
                if not any(re.search(re.escape(m[2])+r'\.writeHead\(200,.*text/html',row)
                           for row in before[n+1:]):break
            path=re.search(r"""(\w+(?:\.url)?)\s*===\s*['"]/""",line)
            if not path:break
            value=data if re.search(r'\bconst\s+'+re.escape(data)+r'\s*=', '\n'.join(before[n+1:])) else read
            changes.append((m.start(),m.end(),f'{m[1]}{m[2]}.end({fn}({path[1]}, {value}));'))
            break
    if not changes:return None
    for start,end,replacement in reversed(changes):code=code[:start]+replacement+code[end:]
    return 'Reuse the existing renderer for HTML responses.',code

def response_exits(code,feedback,contracts):
    """Propose terminal exits in simple Node callbacks only after a double send."""
    if not re.search(r'ERR_HTTP_HEADERS_SENT|ERR_STREAM_WRITE_AFTER_END',feedback):return ''
    handlers=re.findall(r'\bcreateServer\(\s*\((\w+),\s*(\w+)\)\s*=>\s*\{',code)
    if len(handlers)!=1:return ''
    req,res=handlers[0]
    lines=code.splitlines()
    edits={}
    for i,line in enumerate(lines[:-1]):
        s=line.lstrip()
        prefix=line[:len(line)-len(s)]
        if re.fullmatch(re.escape(req)+r"""\.on\(['"]end['"],\s*\(\)\s*=>\s*\{""",s):
            edits[i]=prefix+'return '+s
        if not s.startswith(res+'.end(') or not s.endswith(');'):continue
        after=lines[i+1].strip()
        if after.startswith(res+'.writeHead(') and after.endswith(');'):
            edits[i]=prefix+after
            edits[i+1]=prefix+'return '+s
        elif after in ('}', '};') or after.startswith('} else'):
            # Preserve the actual URL when a view branches on URL paths.
            call=re.match(re.escape(res)+r"""\.end\((\w+)\((['"])(/[\w/-]*)\2,""",s)
            if call and re.search(r'\b'+re.escape(call[1])+r'\.\w+ compares \["/',contracts):
                for guard in reversed(lines[max(0,i-4):i]):
                    path=re.search(r'\b'+re.escape(req)+r"""\.url\s*===\s*(['"])(/[\w/-]*)\1""",guard)
                    if path:
                        s=s[:call.start(2)]+req+'.url'+s[call.end(3)+1:]
                        break
                    if '{' in guard or '}' in guard:break
            edits[i]=prefix+'return '+s
    return '\n'.join(f'{i+1}|{line}' for i,line in sorted(edits.items())) if len(edits)<=6 else ''

def suggest(code,contracts,goal):
    changes={}
    lines=code.splitlines()
    for name,_,raw in re.findall(r'(\w+)\.(\w+) compares (\[[^\]\n]+\])',contracts):
        try:choices=json.loads(raw)
        except ValueError:continue
        if not choices or not all(isinstance(v,str) and v.startswith('/') for v in choices):continue
        for n,line in enumerate(lines):
            call=re.search(r'\b'+re.escape(name)+r"""\(\s*(['"])([\w-]+)\1\s*,""",line)
            if not call or call[2] in choices:continue
            for guard in reversed(lines[max(0,n-6):n]):
                route=re.search(r"""\b(\w+(?:\.url)?)\s*===\s*(['"])(/[\w./-]*)\2\s*\)\s*\{\s*$""",guard)
                if route:
                    if route[3] in choices:
                        updated=line[:call.start(1)]+route[1]+line[call.end(2)+1:]
                        required=re.search(r'\b'+re.escape(name)+r' argument 2 expects array (\w+)',contracts)
                        # Match only the second argument, preserving any trailing options.
                        start=call.start(1)+len(route[1])
                        obj=re.match(r'\s*,\s*\{[^{}()\x22\x27\x60]*\}(?=\s*[,)])',updated[start:])
                        if required and obj:
                            param=required[1]
                            scope='\n'.join(lines[max(0,n-6):n])
                            if re.search(r'\b(?:const|let)\s+'+re.escape(param)+r'\s*=',scope) and re.search(r'\b'+re.escape(param)+r'\.(?:map|filter)\(',scope):
                                updated=updated[:start]+', '+param+updated[start+obj.end():]
                        changes[n]=updated
                    break
                if guard.count('{')!=guard.count('}') or re.search(r'\b(?:if|else|return)\b',guard):break
    if re.search(r'(?i)\b(?:url[ -]?encoded|x-www-form-urlencoded)\b',goal):
        # Only a single field explicitly named by the brief and read from
        # a request buffer that is populated from data events.
        for n,line in enumerate(lines):
            m=re.fullmatch(r'(\s*const\s+(\w+)\s*=\s*)(\w+)\.trim\(\);?\s*',line)
            if not m or not re.search(r'\b'+re.escape(m[2])+r'\b',goal):continue
            context='\n'.join(lines[max(0,n-8):n])
            if not re.search(r"""\.on\(['"]data['"],\s*\w+\s*=>\s*"""+re.escape(m[3])+r'\s*\+=',context):continue
            changes[n]=m[1]+"(new URLSearchParams("+m[3]+").get("+json.dumps(m[2])+") ?? '').trim();"
    return '\n'.join(f'{n+1}|{line}' for n,line in sorted(changes.items()))


def restore_binding(previous, candidate, diagnostic):
    """Undo a local edit that removed a required declaration in a JS module."""
    match=re.search(r'(?m)^ReferenceError: ([A-Za-z_$][\w$]*) is not defined\s*$',diagnostic)
    if not match or not previous:
        return None
    name=re.escape(match[1])
    declaration=r'(?m)^[ \t]*(?:const|let|var)\s+'+name+r'\s*=[^\n]+;[ \t]*$'
    matches=list(re.finditer(declaration,previous))
    if len(matches)!=1 or re.search(declaration,candidate):
        return None
    i=previous.count('\n',0,matches[0].start())
    rows=previous.splitlines(keepends=True)
    if i==0 or i+1>=len(rows):
        return None
    before, after = rows[i-1],rows[i+1]
    anchor=before+after
    if not before.strip() or not after.strip() or candidate.count(anchor)!=1:
        return None
    # Don't reconstruct an expression or copy from diagnostics. Restore only
    # the exact missing line between unchanged adjacent statements.
    return candidate.replace(anchor,before+rows[i]+after,1)
