"""Conservative checks for explicit requirements on self-contained HTML generators."""
import re

def choice_form(match):
    """Move literal, mutually exclusive choices to the clicked submitter only."""
    form=match[0]
    if re.search(r'(?i)\bon\w+\s*=|formaction|disabled|<select|<textarea',form):return form
    buttons=list(re.finditer(r'<button\b([^>]*)>([\w-]+)</button>',form))
    if len(buttons)<2 or len(buttons)!=form.count('<button'):return form
    labels={m[2].casefold() for m in buttons}
    if len(labels)!=len(buttons):return form
    if any('type="submit"' not in m[1] for m in buttons):return form
    hidden=list(re.finditer(r'<input type="hidden" name="([\w-]+)" value="([\w-]+)"\s*/?>',form))
    choices=[m for m in hidden if m[2].casefold() in labels]
    if len(choices)!=len(labels) or len({m[1] for m in choices})!=1:return form
    field=choices[0][1]
    values={m[2].casefold():m[2] for m in choices}
    if set(values)!=labels:return form
    named=0
    for m in buttons:
        attrs=m[1]
        if not re.search(r'\b(?:name|value)=',attrs):continue
        if f'name="{field}"' not in attrs or f'value="{values[m[2].casefold()]}"' not in attrs:return form
        named+=1
    if form.count('name="'+field+'"')!=len(choices)+named:return form
    for m in choices:form=form.replace(m[0],'')
    for m in buttons:
        if 'name=' in m[1]:continue
        attrs=f' name="{field}" value="{values[m[2].casefold()]}"'
        form=form.replace(m[0],m[0].replace('<button','<button'+attrs,1))
    return form

def choice_repair(text,goal):
    if not re.search(r'(?i)\bsubmit buttons\b',goal):return text
    def repair(match):
        form = match[0]
        if '\n' in form and any(token in form[5:] for token in ('`', '${', '<form')):
            return form
        return choice_form(match)
    return re.sub(r'<form\b[^>]*>.*?</form>',repair,text,flags=re.S)

def reciprocal_links(lines,goal):
    """Only consider a literal two-view branch with an explicit return link."""
    if not re.search(r'(?i)\blink back\b',goal):return {}
    targets=set(re.findall(r'(?i)\blink to (/[a-z0-9_/-]+)',goal))
    if len(targets)!=1:return {}
    target=targets.pop()
    if not all(re.fullmatch(r'[\w-]+',part) for part in target[1:].split('/')):return {}
    choices=[]
    for i in range(1,len(lines)-1):
        origin=re.search(r"""===\s*['"](/[\w/-]*)['"]\s*$""",lines[i-1])
        if not origin or origin[1]==target:continue
        if not re.match(r'^\s*\?\s*`<form\b',lines[i]) or '</form>' not in lines[i]:continue
        if not re.match(r'^\s*:\s*`',lines[i+1]):continue
        forward,back=lines[i:i+2]
        edits={}
        if '<a ' not in forward and forward.count('</form>')==1:
            label=target.split('/')[-1].replace('-',' ').replace('_',' ').capitalize()
            edits[i+1]=forward.replace('</form>',f'</form><a href="{target}">{label}</a>')
        marker=f'<a href="{target}">Back'
        if back.count(marker)==1:
            edits[i+2]=back.replace(marker,f'<a href="{origin[1]}">Back')
        choices.append(edits)
    return choices[0] if len(choices)==1 else {}

def issues(goal,code):
    g=goal.lower()
    if not re.search(r'(?i)<(?:html|form|body|main|div)\b|\b(?:html|tag)\(\s*["\'](?:form|div|main)',code):
        return []
    missing=[]
    if choice_repair(code,goal)!=code:
        missing.append('Put the choice name and value on each submit button. Hidden inputs submit every choice.')
    if re.search(r'\b(?:css|styled|stylesheet)\b',g) and not re.search(r'(?i)(?:style\s*=|<style\b|\.css\b|stylesheet|style:|className=)',code):
        missing.append('Include the requested CSS, with a coherent palette, hierarchy, spacing and typography.')
    if re.search(r'\b(?:mobile|responsive)\b',g) and not re.search(r'(?i)@media|viewport|\.css\b|auto-fit|auto-fill|clamp\(',code):
        missing.append('Add viewport metadata and responsive styles for small screens.')
    if re.search(r'\blabel(?:led|ed)?\b',g) and re.search(r'(?i)<(?:input|textarea)\b|[\'"](?:input|textarea)[\'"]',code) and not re.search(r'(?i)\blabel\b|aria-labelledby',code):
        missing.append('Associate a label with the form control.')
    if re.search(r'\b(?:mobile|viewport)\b',g) and re.search(r'<style\b|<head>',code) and 'viewport' not in code.lower():
        missing.append('Use a viewport meta tag on mobile pages.')
    if re.search(r'\blabel(?:led|ed)?\b',g) and markup_repair(code,'accessible HTML'):
        missing.append('Make each label for attribute match the control id.')
    return missing

def direction(goal):
    if not re.search(r'(?i)\b(?:css|html|responsive|stylesheet|submit buttons)\b',goal):return ''
    return ('For self-contained pages, prefer direct template literals with a complete head, inline style and semantic body. '
            'For multiple submit buttons put the field name and individual value directly on each button. '
            'Include a visible navigation link on each screen where requested. '
            'Separate attributes with spaces. Escape user text and join rendered children explicitly. Preserve navigation and existing exports. '
            'Choose a specific visual motif for the brief. Verify layout on narrow screens.')

def markup_repair(code,goal):
    """Suggest only unique label/control pairs and unambiguous document metadata."""
    edits={}
    lines=code.splitlines()
    if not re.search(r'(?i)\b(?:html|responsive|mobile|accessibility|label|submit buttons)\b',goal):return ''
    edits.update(reciprocal_links(lines,goal))
    for n,line in enumerate(lines,1):
        revised=choice_repair(edits.get(n,line),goal)
        if revised!=line:edits[n]=revised
    for name in re.findall(r'<label\s+for="([\w-]+)"',code):
        if re.search(r'\bid="'+re.escape(name)+'"',code):continue
        pattern=r'<(?:input|select|textarea)\b[^>\n]*\bname="'+re.escape(name)+r'"[^>\n]*>'
        tags=re.findall(pattern,code)
        if len(tags)!=1 or re.search(r'\bid\s*=|\$\{',tags[0]):continue
        for n,line in enumerate(lines,1):
            if tags[0] in line:
                fixed=tags[0].replace('name=',f'id="{name}" name=',1)
                edits[n]=edits.get(n,line).replace(tags[0],fixed)
    if re.search(r'(?i)\b(?:mobile|viewport|responsive)\b',goal) and 'viewport' not in code.lower():
        marker='<head>' if code.count('<head>')==1 else None
        if marker is None and '<head' not in code and code.count('<style>')==1 and '@media' in code:
            marker='<style>'
        if marker:
            meta='<meta name="viewport" content="width=device-width, initial-scale=1">'
            for n,line in enumerate(lines,1):
                if marker in line and "'" not in line and '"' not in line:
                    replacement=marker+meta if marker=='<head>' else meta+marker
                    edits[n]=edits.get(n,line).replace(marker,replacement)
    if re.search(r'(?i)\blabel(?:led|ed)?\b',goal) and not re.search(r'<label\b|aria-label',code):
        for n,line in enumerate(lines,1):
            control=re.fullmatch(r'(\s*)(<input\b[^>]*\btype="(?:text|email|search|tel|url)"[^>]*>)\s*',line)
            if not control or '$' in line:continue
            field=re.search(r'\bname="([a-zA-Z][\w-]{0,38})"',line)
            if not field:continue
            caption=re.sub(r'([a-z])([A-Z])',r'\1 \2',field[1]).replace('_',' ').replace('-',' ').capitalize()
            edits[n]=control[1]+'<label>'+caption+' '+control[2]+'</label>'
    if re.search(r'(?i)\b(?:mobile|responsive)\b',goal) and '<head' not in code and 'viewport' not in code.lower():
        for n,line in enumerate(lines,1):
            if line.strip()!='<style>' or n in edits or n<2 or not re.match(r'^\s*return\s*' + chr(96) + r'\s*$',lines[n-2]):continue
            edits[n]=line.replace('<style>','<meta name="viewport" content="width=device-width, initial-scale=1"><style>@media(max-width:40rem){*,*::before,*::after{box-sizing:border-box}input,select,textarea,button{max-width:100%;font-size:1rem}body{overflow-wrap:anywhere}}')
    return '\n'.join(f'{n}|{line}' for n,line in sorted(edits.items()))

def document_repair(code,goal):
    """Correct literal form controls and missing mobile metadata together."""
    revised = choice_repair(code,goal)
    if (re.search(r'(?i)\b(?:mobile|responsive)\b',goal)
            and not re.search(r'(?i)viewport|<head\b',code)):
        # Only a complete page template, never a component or CSS fragment.
        pattern = r'(return\s+`)(<style>[^`]*?</style>\s*<body\b[^`]*</body>\s*`)'
        if len(re.findall(pattern,revised,re.S))==1:
            meta='<meta name="viewport" content="width=device-width, initial-scale=1">'
            revised=re.sub(pattern,lambda m:m[1]+meta+m[2],revised,flags=re.S)
    if revised!=code:
        return 'Corrected document metadata or submit controls.',revised
