"""Offline guide retrieval. The model ranks hints only, never permissions or tools."""
from pathlib import Path
import json,re,math,functools
from collections import Counter

def features(text):
    words=re.findall(r"[a-z0-9]+",text.lower())
    return Counter(words+[a+' '+b for a,b in zip(words,words[1:])])

@functools.lru_cache(maxsize=1)
def bank():
    path=Path(__file__).with_suffix('.json')
    return json.loads(path.read_text()) if path.exists() else {}

def rank(text,model=None):
    model=bank() if model is None else model
    x=features(text[:1600])
    scores=[]
    for domain,spec in model.items():
        score=sum(spec['weights'].get(token,0)*min(n,2) for token,n in x.items())
        scores.append((score,domain))
    return sorted(scores,reverse=True)

EXTRA={
    'Three.js':'Use the installed three version. Keep a single renderer and animation loop. Size from the canvas container, cap pixel ratio and update camera aspect on resize. Reuse geometry and materials. Dispose resources on teardown. Verify a rendered frame, real input and restart.',
    'JavaScript':'Follow the existing ESM or CommonJS boundary and runtime. Use const by default, explicit async error handling and cleanup. Keep state transitions pure and testable. Check syntax and run the package tests. Avoid Node APIs in browser code.',
}
THREE=r"\bthree[. -]?js\b|\bTHREE\.(?:Scene|Mesh|WebGLRenderer)\b"
JS=r"(?i)\b(?:javascript|js|node[. ]?js|ecmascript)\b"

def select(text):
    # An explicit framework in a coding request outranks generic API vocabulary.
    aliases={'Next.js':r'next\.?js','shadcn/ui':r'shadcn(?:/ui)?','Tailwind CSS':r'tailwind(?:\s+css)?','Go':r'golang|go','browser HTML':'html'}
    named=[d for d in bank() if d!='general' and re.search(r'(?<![\w])(?:'+aliases.get(d,re.escape(d))+r')(?![\w])',text,re.I)
           and (len(d)>2 or re.search(r'(?i)\b(?:golang|go (?:game|server|module|test|build|package|routine|service|api|cli|program|function|app)|in go|using go|with go)\b|\.go\b',text))]
    if re.search(THREE,text,re.I):
        named.insert(0,'Three.js')
    if re.search(JS,text) and not re.search(r'(?i)\b(?:three|next|vue|react)\.js\b',text):
        named.append('JavaScript')
    if named:
        named.sort(key=lambda d:d in ('Python','TypeScript','browser HTML'))
        return named[:2]
    # Short continuations must be resolved by the conversation planner first.
    if len(text.split())<4 and not any(c in text for c in '/._:'):return []
    scores=rank(text)
    if not scores or scores[0][1]=='general':return []
    return [domain for score,domain in scores[:2] if score>=max(1.5,scores[0][0]*.45) and domain!='general']

def for_file(text,relative='',source=''):
    if not relative:return select(text)
    suffix=Path(relative).suffix.lower()
    family={'.rs':['Rust'],'.go':['Go'],'.py':['Django','Flask','Python'],
            '.html':['browser HTML','Tailwind CSS'],'.css':['Tailwind CSS'],
            '.ts':['Fastify','Next.js','TypeScript'],'.tsx':['Next.js','shadcn/ui','Tailwind CSS','TypeScript'],
            '.jsx':['Next.js','shadcn/ui','Tailwind CSS'],'.js':['Fastify','Next.js']}.get(suffix,[])
    if suffix in ('.mjs','.cjs'):family=['Fastify','Next.js']
    default={'.go':'Go','.rs':'Rust','.py':'Python','.ts':'TypeScript','.tsx':'TypeScript','.html':'browser HTML'}.get(suffix)
    imports='\n'.join(line for line in source[:4096].splitlines() if re.match(r'\s*(?:from |import |(?:const|let|var) .*require\()',line))
    signals={'Django':r'\bdjango\b','Flask':r'\bflask\b','Next.js':r'[\x22\x27]next/','Fastify':r'\bfastify\b','shadcn/ui':r'components/ui/'}
    if suffix in ('.js','.cjs','.mjs','.jsx','.ts','.tsx','.html'):
        if re.search(THREE,text+'\n'+source[:4096],re.I) or re.search(r"""['"]three(?:/|['"])""",imports):
            return ['Three.js',default or 'JavaScript']
        if suffix in ('.js','.mjs','.cjs','.jsx'):default='JavaScript'
    present=[name for name,pattern in signals.items() if name in family and re.search(pattern,imports,re.I)]
    if not family:return []
    # Rank inside the file's language family. Rare APIs and exact phrases
    # carry more information than common words in plain-language requests.
    context=features(text[:1600])
    identifiers=re.findall(r'[A-Za-z][a-zA-Z0-9_.-]{3,}',text[:1600])
    symbols={re.sub(r'[^a-z0-9]','',token.lower()) for token in identifiers
             if re.search(r'[a-z][A-Z]|[a-z][_.-][a-z]',token) or token[0].isupper()}
    original={domain:score for score,domain in rank(text)}
    scores={}
    for domain in family:
        profile=bank()[domain]
        cues=profile.get('cues',{})
        hits=sum(1 for sym in profile.get('symbols',()) if sym in symbols)
        api=sum(1 for sym in profile.get('apis',()) if sym in symbols)
        jargon=sum(profile.get('technical',{}).get(k,0) for k in context if sum(k in bank()[n].get("technical",{}) for n in family)==1)
        scores[domain]=original[domain]+sum(cues.get(key,0) for key in context)+32*hits+32*api+jargon
    if default in scores:scores[default]+=3
    ranked=sorted(family,key=scores.get,reverse=True)
    explicit=[name for name in select(text) if name in family and
              re.search(r'(?<!\w)'+re.escape(name.split('/')[0].split()[0])+r'(?!\w)',text,re.I)]
    # A vague follow-up should inherit the file's imports or language.
    if len(text.split())<4 and not explicit and not symbols.intersection(
        sym for name in family for sym in bank()[name].get('symbols',())
    ):
        return list(dict.fromkeys(present+([default] if default else [])))[:2]
    candidates=explicit+[name for name in ranked if scores[name]>=4 and scores[name]>=scores[ranked[0]]*.6]
    return list(dict.fromkeys(present+candidates+([default] if default else [])))[:2]

def guidance(text,relative='',source=''):
    hints=for_file(text,relative,source)
    from stack_guides import guidance as stack_guidance
    stack=stack_guidance(text,relative,source)
    if not hints:return stack
    return (stack+'\n' if stack else '')+'\n'.join(name+': '+(EXTRA[name] if name in EXTRA else bank()[name]['guide']) for name in hints)+'\nKeep scope minimal. The requested interface takes priority. Do not add unrelated dependencies, features or security exemptions.'
