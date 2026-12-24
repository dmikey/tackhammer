"""Conservative contract checks for small server-rendered CommonJS projects."""
import re


def inspect_web(files, goal):
    """Infer roles only from explicit signatures and literal routes in the brief."""
    if len(files)<2 or len(goal)>16000:return {}
    pairs=re.findall(r'\bPOST\s+(/[\w/-]*)\s+(?:calls|invokes|runs)\s+(\w+)\(\)',goal)
    actions=dict(pairs)
    if len(actions)!=len(pairs):return {}
    routes=set(re.findall(r'\bGET\s+(/[\w/-]*)(?=\s|[,.;]|$)',goal))
    if not actions or not routes:return {}
    changes={}
    ignored=set()
    for code in files.values():
        for route in actions:
            block=re.findall(r'''(?ms)^([ ]*)if \(\w+ === ['"]POST['"] && \w+ === ['"]'''+re.escape(route)+r'''['"]\) \{(.*?)^\1\}''',code)
            if len(block)!=1:continue
            body=block[0][1]
            if 'writeHead(30' in body and not re.search(r'parse|params|decode|form|query|\.body|\.get\(',body,re.I):
                ignored.add(route)
    for name,text in files.items():
        if not name.endswith(('.js','.cjs')) or len(text)>64000:continue
        def contract(m):
            fn,arg,body=m.groups()
            brief=re.search(r'\b'+re.escape(fn)+'\\('+re.escape(arg)+r'\) returns ([^.\n]{1,240})',goal)
            if not brief:return m[0]
            desc=brief[1]
            if not arg and re.search(r'\bstring\b',desc):
                # Only unwrap a scalar explicitly initialized as a string.
                found=re.fullmatch(r"""\s*return `<\w+[^>`]*>[^<$`]*\$\{(\w+)\}</\w+>`;?\s*""",body)
                if found and re.search(r"""(?m)^let """+re.escape(found[1])+r"""\s*=\s*['"]""",text):
                    return m[0].replace(body,'\n    return '+found[1]+';\n')
            if not arg or body.count('`')!=2 or 'return `' not in body:return m[0]
            draft=body
            if re.search(r'\b(?:showing|displaying)\s+'+re.escape(arg)+r'\b',desc):
                alias=re.search(r"""\bconst (\w+) = """+re.escape(arg)+r""" (?:\|\||\?\?) ['"][^'"]*['"];""",body)
                if alias and body.count(alias[1])==1 and '${' not in body and body.count('<form ')==1:
                    expr='${String('+alias[1]+').replaceAll("&","&amp;").replaceAll("<","&lt;").replaceAll(">","&gt;")}'
                    draft=draft.replace('<form ','<p>'+expr+'</p>\n<form ',1)
            if re.search(r'\blink (?:back )?home\b',desc) and '/' in routes and draft.count('<a ')==1:
                def back(link):
                    if link[1] in actions and link[1] not in routes:return '<a href="/">Home</a>'
                    return link[0]
                draft=re.sub(r"""<a href=["'](/[\w/-]*)["']>[^<]*</a>""",back,draft)
            # Remove a lone invented required text field only for a no-input action.
            if not re.search(r'(?i)\b(?:input|enter|field|type|edit|search|filter)\b',goal):
                for route in ignored:
                    form=re.search(r'<form [^>]*action="'+re.escape(route)+r'"[^>]*>(.*?)</form>',draft,re.S)
                    if form and form[1].count('<input ')==1 and '<button' in form[1]:
                        field=r'<label for="([\w-]+)">[^<]*</label>\s*<input type="text" id="\1" name="'+re.escape(arg)+r'" required>'
                        draft=draft.replace(form[1],re.sub(field,'',form[1]))
            return m[0].replace(body,draft)
        revised=re.sub(r'(?ms)^function (\w+)\((\w*)\) \{([^\n]*(?:\n(?!\})[^\n]*)*\n)\}',contract,text)
        for route,call in actions.items():
            if not re.search(r'\bconst\s*\{[^}]*\b'+re.escape(call)+r'\b[^}]*\}\s*=\s*require\(',text):continue
            if re.search(r'\b'+re.escape(call)+r'\s*\(',text):continue
            branch=re.findall(r"""(?ms)^([ ]*)if \(\w+ === ['"]POST['"] && \w+ === ['"]"""+re.escape(route)+r"""['"]\) \{(.*?)^\1\}""",text)
            if len(branch)!=1:continue
            body=branch[0][1]
            target=re.findall(r'(?m)^([ ]+\w+\.writeHead\(30[23],.*)$',body)
            if len(target)==1 and text.count(target[0])==1 and 'Location' in target[0]:
                line=target[0]
                revised=revised.replace(line,' '*(len(line)-len(line.lstrip()))+call+'();\n'+line)
        if revised!=text:changes[name]=revised
    return changes
