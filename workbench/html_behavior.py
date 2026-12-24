"""Replace only a uniquely identified script. Never reserialize markup."""
from html.parser import HTMLParser
import re

class Document(HTMLParser):
    def __init__(self,source):
        super().__init__()
        self.source=source
        self.lines=[0]+[m.end() for m in re.finditer('\n',source)]
        self.scripts=[]
        self.styles=[]
        self.pending=self.end=None
        self.feed(source)
        self.close()

    def position(self):
        line,col=self.getpos()
        return self.lines[line-1]+col

    def handle_starttag(self,tag,attrs):
        attr=dict(attrs)
        if tag=='style':
            self.pending=(tag,self.position())
        elif tag=='script' and 'src' not in attr and 'data-tackhammer' not in attr and (
                attr.get('type') or '').lower() in ('','text/javascript','application/javascript','module'):
            self.pending=(tag,self.position()+len(self.get_starttag_text()))

    def handle_endtag(self,tag):
        if tag in ('body','html') and self.end is None:
            self.end=self.position()
        if self.pending and self.pending[0]==tag:
            start=self.pending[1]
            if tag=='style':
                self.styles.append((start,self.source.index('>',self.position())+1))
            else:
                self.scripts.append((start,self.position()))
            self.pending=None

    def target(self,reported):
        choices=self.scripts
        if reported:
            choices=[(a,b) for a,b in choices if self.source[a:b]==reported[0]]
        if len(choices)==1:return choices[0]
        if not self.scripts and self.end is not None:return self.end,self.end
        return None

    def contract(self):
        markup=self.source
        for a,b in sorted(self.styles+self.scripts,reverse=True):
            markup=markup[:a]+markup[b:]
        return re.sub(r'data:[^;,\s]+;base64,[A-Za-z0-9+/=]+','data:…',markup)

    def apply(self,target,js):
        if not js.strip() or re.search(r'(?i)</?script\b',js):return self.source
        # A repair must not use a script as a vehicle for a second document.
        if re.search(r'(?i)<(?:style|html|body|head)\b|document\s*\.\s*(?:write(?:ln)?\s*\(|(?:body|documentElement|head)\s*\.\s*(?:(?:innerHTML|outerHTML|textContent)\s*=(?!=)|replace(?:Children|With)\s*\())',js):
            return self.source
        a,b=target
        code='\n'+js+'\n'
        if target not in self.scripts:code='<script>'+code+'</script>'
        return self.source[:a]+code+self.source[b:]


def repair_page(source,patch,progress,scenario=None):
    import json
    cases=scenario if isinstance(scenario,list) else [scenario] if scenario else []
    replayed=set()
    from artifact_tool import html_problem,styled_page
    from html_checks import check,DIAGNOSIS,InvalidPage
    for attempt in range(3):
        reported=[]
        issue=html_problem(source,reported)
        if not issue:
            progress('Testing layout and interactions')
            page=styled_page(source)
            flags=check(page)
            failures=[]
            if cases and not flags-{'overflow'}:
                progress('Replaying %d independent interactions'%len(cases))
                # Each probe has a separate ephemeral WebKit process. Keep memory bounded.
                from concurrent.futures import ThreadPoolExecutor
                with ThreadPoolExecutor(max_workers=2) as pool:
                    outcomes=list(pool.map(lambda case:check(page,case),cases))
                for n,(case,outcome) in enumerate(zip(cases,outcomes)):
                    if outcome=={'skipped'} and n not in replayed:continue
                    replayed.add(n)
                    flags.update(outcome)
                    if outcome:failures.append(case)
                progress('%d passed · %d failed · %d inconclusive'%(
                    len(replayed)-len(failures),len(failures),len(cases)-len(replayed)))
            if not flags-{'overflow'}:
                return dict(answer=source,page_style=True,_verified_source=None if flags else page)
            issue=' '.join(DIAGNOSIS[k] for k in sorted(flags))
            if failures:
                examples=[dict(steps=[a[3] or a[2] or a[1] for a in c['actions']],expected=c['expect']) for c in failures[:3]]
                issue+=' Fix general logic, never special-case examples. Failing checks: '+json.dumps(examples,ensure_ascii=False)
        elif not reported:
            break
        doc=Document(source)
        target=doc.target(reported)
        if attempt==2 or target is None:break
        progress('Repairing behavior' if not attempt else 'Rebuilding behavior from the page controls')
        a,b=target
        js=patch(issue,doc.contract(),source[a:b] if not attempt else '')
        source=doc.apply(target,js)
    raise InvalidPage(issue+' Previous version preserved.')

# Reusable offline formula primitive for generated JS. No DOM, string execution or host access.
FORMULA_JS=r"""
function evaluateExpression(source) {
  const s=String(source).replace(/\s/g,'').replace(/×/g,'*').replace(/÷/g,'/').replace(/−/g,'-');
  if(!s || s.length>512) return 'Error';
  let i=0;
  function term(min) {
    let n;
    if(s[i]==='(') {
      ++i;
      n=term(0);
      if(s[i++]!==')') throw Error();
    } else if(s[i]==='+' || s[i]==='-') {
      n=(s[i++]==='-'?-1:1)*term(3);
    } else {
      const m=/^(?:\d+(?:\.\d*)?|\.\d+)(?:[eE][+-]?\d+)?/.exec(s.slice(i));
      if(!m) throw Error();
      i+=m[0].length;
      n=Number(m[0]);
    }
    while(i<s.length) {
      const op=s[i];
      if(op==='%'){n/=100;++i;continue;}
      const level={'+':1,'-':1,'*':2,'/':2,'^':3}[op];
      if(!level || level<min) break;
      ++i;
      const r=term(level+(op==='^'?0:1));
      n=op==='+'?n+r:op==='-'?n-r:op==='*'?n*r:op==='/'?n/r:n**r;
      if(!Number.isFinite(n))throw Error();
    }
    return n;
  }
  try {
    const value=term(0);
    return i===s.length && Number.isFinite(value) ? String(+value.toPrecision(14)) : 'Error';
  } catch {return 'Error';}
}
"""

# Bind a generated pure transition function to an existing single-output control group.
# The document remains the source of truth for the labels, initial state and target.
CONTROL_BINDINGS=r"""
(() => {
  const region = document.querySelector('[aria-live], output, [role=status]');
  const out = region.querySelector('output,input') || region.lastElementChild || region;
  const initial = ('value' in out ? out.value : out.textContent).trim();
  const controls = [...document.querySelectorAll('button')];
  const label = el => el.textContent.trim();
  let value = '', committed = false;
  for(const el of controls)el.addEventListener('click',ev=>{
    ev.preventDefault();
    const key=label(el);
    if(committed && /^[\d.]/.test(key))value='';
    const prior=value;
    value=String(next(value,key));
    committed=!!value && value!==prior+key && value!==prior.slice(0,-1);
    if ('value' in out)out.value=value||initial;
    else out.textContent=value||initial;
  });
  document.addEventListener('keydown',e=>{
    if(e.metaKey||e.ctrlKey||e.altKey||e.target.matches?.('input,textarea,[contenteditable]'))return;
    const el=controls.find(b=>label(b)===e.key || b.getAttribute('aria-keyshortcuts')===e.key)
      || controls.find(b=>label(b)===({'*':'×','/':'÷','-':'−','Enter':'=','Backspace':'⌫'}[e.key]));
    if(el){e.preventDefault();el.click()}
  });
})();
"""


def native_actions(source):
    """Promote plain, directly click-bound text spans to keyboard-operable controls."""
    doc=Document(source)
    ids=set()
    for a,b in doc.scripts:
        script=source[a:b]
        bindings=re.finditer(r"""\b(?:let|var|const)\s+(\w+)\s*=\s*document\.getElementById\(['"]([\w:-]+)['"]\)""",script)
        for var,key in (m.groups() for m in bindings):
            if re.search(rf"""\b{re.escape(var)}\.addEventListener\(\s*['"]click['"]""",script):
                ids.add(key)
    if not ids:return source
    class Actions(HTMLParser):
        def handle_starttag(self,tag,attrs):
            if tag!='span' or dict(attrs).get('id') not in ids:return
            if any(k not in ('id','class','title','aria-label') for k,_ in attrs):return
            line,col=self.getpos()
            a=doc.lines[line-1]+col
            start=self.get_starttag_text()
            match=re.match(r'([^<>]+)</span>',source[a+len(start):],re.I)
            if match and match[1].strip():
                edits.append((a,a+len(start)+match.end(),'<button type="button"'+start[5:]+match[1]+'</button>'))
    edits=[]
    parser=Actions()
    parser.feed(source)
    parser.close()
    for a,b,text in reversed(edits):source=source[:a]+text+source[b:]
    return source
