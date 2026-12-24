"""Bounded static print composition. The model supplies design tokens, never markup."""
import re
from html import escape
from html.parser import HTMLParser

SPEC = 'You are art director for a local HTML print renderer. Return a single line with space-separated fields:\nlayout font paper ink accent motif count angle\nlayout is top bottom left right center. It places the artwork relative to the copy. font is serif sans mono. Colors are #rrggbb hex. motif is one of disc ring square diamond triangle arch star bar wave cross hexagon. count is 1 to 8, number of copies arranged in a row. angle is clockwise degrees of each shape. Honor precise quantities, color, placement, font and rotation. Keep high contrast. Do not output the supplied text, markup or explanations.\n'
QUOTED = re.compile(r'["“]([^"“”\n]{1,140})["”]')
PLAN = re.compile(r'(top|bottom|left|right|center) (serif|sans|mono) (#[0-9a-f]{6}) (#[0-9a-f]{6}) (#[0-9a-f]{6}) (disc|ring|square|diamond|triangle|arch|star|bar|wave|cross|hexagon) ([1-8]) (-?\d{1,3})')
SHAPES = {
    'disc':'border-radius:50%',
    'ring':'border-radius:50%;background:none;border:solid var(--accent);border-width:clamp(2px,.8vw,8px)',
    'square':'',
    'diamond':'rotate:45deg',
    'triangle':'clip-path:polygon(50% 0,100% 100%,0 100%)',
    'arch':'border-radius:50% 50% 0 0',
    'star':'clip-path:polygon(50% 0,61% 35%,99% 35%,69% 57%,80% 94%,50% 72%,20% 94%,31% 57%,1% 35%,39% 35%)',
    'bar':'clip-path:inset(0 34%)',
    'wave':'background:radial-gradient(ellipse at 25% 50%,transparent 18%,var(--accent) 19% 30%,transparent 31%) top/100% 200% no-repeat,radial-gradient(ellipse at 75% 50%,transparent 18%,var(--accent) 19% 30%,transparent 31%) bottom/100% 200% no-repeat',
    'cross':'clip-path:polygon(35% 0,65% 0,65% 35%,100% 35%,100% 65%,65% 65%,65% 100%,35% 100%,35% 65%,0 65%,0 35%,35% 35%)',
    'hexagon':'clip-path:polygon(25% 7%,75% 7%,100% 50%,75% 93%,25% 93%,0 50%)',
}


def eligible(brief):
    if not isinstance(brief,str):return False
    if not 1 <= len(QUOTED.findall(brief)) <= 2 or len(brief)>700:
        return False
    rest=QUOTED.sub('',brief).lower()
    rest=re.sub(r'#[0-9a-f]{6}\b|\d+\s*(?:degrees?|°)|under \d+ characters','',rest)
    if re.search(r'\b(?:form|link|interactive|button|photo|logo|chart|diagram|animation|animate|gradient|concentric|overlap|shadow|image|table|column|rows|grid|footer|qr|date|clock|address|illustration|except|without|exclude|avoid|omit|not|instead|negate|nine|ten|[9]|\d{2,}(?!\s*degrees))\b',rest):
        return False
    motifs=re.findall(r'\b(?:circles?|dis[ck]s?|dots?|rings?|squares?|diamonds?|triangles?|arch(?:es)?|stars?|bars?|waves?|cross(?:es)?|hexagons?)\b',rest)
    return len(set(motifs))==1


def ratio(a,b):
    def lum(color):
        channels=[int(color[i:i+2],16)/255 for i in (1,3,5)]
        return sum(w*(v/12.92 if v<=.04045 else ((v+.055)/1.055)**2.4)
                   for w,v in zip((.2126,.7152,.0722),channels))
    lo,hi=sorted((lum(a),lum(b)))
    return (hi+.05)/(lo+.05)


def render(brief,answer):
    match=PLAN.fullmatch(' '.join(answer.lower().split()))
    if not match or not eligible(brief):
        return None
    position,font,paper,ink,accent,motif,count,angle=match.groups()
    directions=QUOTED.sub('',brief).lower()
    bound=literal_roles(brief)
    paper=bound.get('paper',paper)
    ink=bound.get('ink',ink)
    accent=bound.get('accent',accent)
    # Color words allow tonal adjustment. Keep literal hex swatches exact.
    if 'paper' in bound and paper not in directions and 'ink' in bound and ratio(paper,ink)<4.5:
        toward=0 if ratio('#000000',ink)>ratio('#ffffff',ink) else 255
        channels=[int(paper[i:i+2],16) for i in (1,3,5)]
        for step in range(1,11):
            toned='#'+''.join(f'{round(v+(toward-v)*step/16):02x}' for v in channels)
            if ratio(toned,ink)>=4.5 and ratio(toned,accent)>=1.5:
                paper=toned
                break
    if 'ink' not in bound and ratio(paper,ink)<4.5:
        ink=max(('#ffffff','#000000'),key=lambda c:ratio(paper,c))
    placements=set(re.findall(r'\b(above|below|left|right)\s+(?:of\s+)?(?:the\s+)?(?:copy|type|title|heading|words|text|name|lettering|headline)\b',directions))
    if len(placements)==1:
        pos=placements.pop()
        position={'above':'top','below':'bottom'}.get(pos,pos)
    if not re.search(r'\b(?:tilt\w*|rotat\w*|slant\w*|diagonal\w*|angle\w*|degrees?)\b|°',directions):
        angle='0'
    # Bind literal constraints independently of model choice. Preserve free choices.
    if re.search(r'\bmono(?:spaced?|space)?\b',directions):
        font='mono'
    elif re.search(r'\bsans\b',directions):
        font='sans'
    elif re.search(r'\bserif\b',directions):
        font='serif'
    explicit=[name for name in SHAPES if re.search(r'\b'+name+r'(?:es|s)?\b',directions)]
    if len(explicit)==1:
        motif=explicit[0]
    elif re.search(r'\b(?:circles?|dots?|disks?)\b',directions):
        motif='ring' if re.search(r'\b(?:hollow|outlined?|open)\b',directions) else 'disc'
    numbers='one two three four five six seven eight'.split()
    quantity=re.search(r'\b('+'|'.join(numbers)+r'|[1-8])\s+(?:[a-z-]+\s+){0,3}(?:circles|dis[ck]s|dots|rings|squares|diamonds|triangles|arches|stars|bars|waves|crosses|hexagons)\b',directions)
    if re.search(r'\b(?:a single|one|single)\s+(?:[a-z-]+\s+){0,3}(?:circle|dis[ck]|dot|ring|square|diamond|triangle|arch|star|bar|wave|cross|hexagon)\b',directions):
        count='1'
    if quantity:
        value=quantity[1]
        count=value if value.isdigit() else str(numbers.index(value)+1)
    turn=re.search(r'(-?\d+)\s*(?:degrees?|°)',directions)
    if turn:
        angle=str(-int(turn[1]) if 'counterclockwise' in directions else int(turn[1]))
    if re.search(r'\b(?:unrotated|upright|no rotation)\b',directions):
        angle='0'
    if abs(int(angle))>360 or ratio(paper,accent)<1.5 or ratio(paper,ink)<4.5:
        return None
    face={'serif':'Georgia,serif','sans':'system-ui,sans-serif','mono':'ui-monospace,monospace'}[font]
    title,*extra=map(escape,QUOTED.findall(brief))
    caption=f'<p>{extra[0]}</p>' if extra else ''
    direction=dict(top='column',bottom='column-reverse',left='row',right='row-reverse',center='column')[position]
    side=direction.startswith('row')
    width='36%' if side else '100%'
    align='center' if position=='center' else 'left'
    return f"""<!doctype html><html><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>{title}</title><style>
*{{box-sizing:border-box}}body{{margin:0;background:{paper};color:{ink};font-family:{face};display:grid;min-height:100vh;align-items:center}}
main{{--accent:{accent};display:flex;flex-direction:{direction};align-items:center;margin:auto;width:min(100%,56rem);padding:6vmin;gap:5vmin}}
section{{min-width:0;flex:1;width:100%;text-align:{align};overflow-wrap:anywhere}}
h1{{font-size:clamp(1.8rem,7vmin,5rem);margin:0;line-height:1.04;letter-spacing:-.035em}}
p{{font-size:clamp(1rem,3.3vmin,2rem);line-height:1.3;margin:1em 0 0}}
figure{{display:flex;justify-content:{'center' if side or align=='center' else 'flex-start'};width:{width};margin:0}}
i{{width:min({100/int(count):.3f}%,38vmin);aspect-ratio:1;transform:scale(.68) rotate({angle}deg);background:var(--accent);{SHAPES[motif]}}}
</style></head><body><main><figure aria-hidden="true">{'<i></i>'*int(count)}</figure><section><h1>{title}</h1>{caption}</section></main></body></html>"""


class StaticBody(HTMLParser):
    """Only close missing outer wrappers after complete content."""
    def __init__(self,source):
        super().__init__()
        self.stack=[]
        self.copy=[]
        self.body=False
        self.broken=False
        self.feed(source)
        self.close()

    def handle_starttag(self,tag,attrs):
        if tag=='body':
            if self.body:self.broken=True
            self.body=True
        if tag not in 'area base br col embed hr img input link meta param source track wbr'.split():
            self.stack.append(tag)

    def handle_endtag(self,tag):
        if not self.stack or self.stack.pop()!=tag:
            self.broken=True

    def handle_data(self,text):
        if 'body' in self.stack and not set(self.stack).intersection(('script','style','template','title','noscript')):
            self.copy.append(text)


def missing_copy(source,brief):
    if re.search(r'\b(?:omit|exclude|instead|avoid|not|without|replace|ignore)\b',brief,re.I):
        return []
    body=StaticBody(source)
    normalized=' '.join(''.join(body.copy).split())
    return [s for s in QUOTED.findall(brief) if ' '.join(s.split()) not in normalized]


def close_wrappers(source):
    if not re.search(r'(?i)</(?:p|h[1-6]|main|span|footer|div|article|section|body|figure)>\s*$',source):
        return None
    page=StaticBody(source)
    if (page.broken or not page.body or not ''.join(page.copy).strip() or
        not page.stack or page.stack[0]!='html' or len(page.stack)>12 or
        set(page.stack)-set('html body main section article div footer'.split())):
        return None
    return source+''.join(f'</{tag}>' for tag in reversed(page.stack))


def swatches(brief):
    """Resolve CSS names longest first, retaining adjacent role words."""
    import json
    from pathlib import Path
    names=json.loads(Path(__file__).with_name('game_colors.json').read_text())
    names.update(cream='#fffdd0',mint='#98ffcf',burgundy='#800020',charcoal='#36454f',
                 peach='#ffdab9',lavender='#e6e6fa',sky='#87ceeb',sand='#e4cda7')
    text=QUOTED.sub('',brief).lower()
    matches=list(re.finditer(r'#[0-9a-f]{6}\b|[a-z]+',text))
    i=0
    while i<len(matches):
        start=matches[i].start()
        for n in (3,2,1):
            if i+n>len(matches):continue
            end=matches[i+n-1].end()
            key=re.sub(r'[- ]','',text[start:end])
            value=key if key.startswith('#') and n==1 else names.get(key)
            if value:
                if not key.startswith('#') and re.search(r'\bpale\s+$',text[:start]):
                    value='#'+''.join(f'{round(191.25+int(value[j:j+2],16)/4):02x}' for j in (1,3,5))
                yield value,text[:start],text[end:]
                i+=n
                break
        else:
            i+=1


def literal_roles(brief):
    result={}
    for color,left,right in swatches(brief):
        before=left.strip()
        after=right.strip()
        if re.match(r'(?:background|paper|ground|canvas|stock|base|backdrop|poster|print|card|flyer|pass|cover|label)\b',after):
            result['paper']=color
        elif re.match(r'(?:ink|text|lettering|copy|title|type|font|headline|serif|sans|mono\w*)\b',after):
            result['ink']=color
        elif re.match(r'(?:(?:solid|open|hollow|filled|outlined|small|large) )?(?:circle|disc|disk|dot|ring|square|diamond|triangle|arch|star|bar|wave|cross|hexagon)(?:es|s)?\b',after):
            result['accent']=color
        elif re.search(r'\b(?:on|paper|background|ground)(?: a| in| is)?(?: pale| dark| light| deep)?$',before) or re.match(r'\w+ (?:pass|poster|label|flyer|card|print|cover)\b',after):
            result['paper']=color
        elif re.search(r'\b(?:in|ink|text|lettering|copy|font|type|title)(?: is| in)?$',before):
            result['ink']=color
    return result


def palette(brief):
    """Use the application's CSS palette, preferring explicit swatches."""
    import json
    from pathlib import Path
    names=json.loads(Path(__file__).with_name('game_colors.json').read_text())
    text=QUOTED.sub('',brief).lower()
    words=re.findall(r'[a-z]+|#[0-9a-f]{6}\b',text)
    chosen=[]
    for i,w in enumerate(words):
        if w.startswith('#'):
            chosen.append(w)
        elif w in names:
            chosen.append(names.get(''.join(words[max(0,i-1):i+1]),names[w]))
    return list(dict.fromkeys(chosen)), list(dict.fromkeys(names.values()))


def choose_fields(brief):
    """Offer a finite vocabulary per slot, conditional on earlier selections."""
    selected,colors=palette(brief)
    yield 'top bottom left right center'.split()
    yield 'serif sans mono'.split()
    paper=yield selected or colors
    for threshold in (4.5,1.5):
        options=[c for c in selected if ratio(paper,c)>=threshold]
        yield options or [c for c in colors if ratio(paper,c)>=threshold]
    yield list(SHAPES)
    yield list('12345678')
    yield ['0','15','30','45','60','90','120','135','180']


def design_tokens(model,tok,messages,emit,fields=None,choose_style=None):
    """Select among valid token continuations while using one bounded KV cache."""
    import run
    from mlx_lm.generate import generate_step
    from mlx import core as mx
    ids=run.encode(tok,messages)
    if fields is None:
        fields=choose_fields(messages[-1]['content'])
    result=[]
    def paths(values):
        space=' ' if result else ''
        return {tuple(tok.encode(space+v,add_special_tokens=False)):v for v in values}
    options=paths(next(fields))
    def sample(scores):
        nonlocal options
        if not options:
            return mx.array([next(iter(tok.eos_token_ids))])
        candidates=list(dict.fromkeys(k[0] for k in options))
        token=candidates[0] if len(candidates)==1 else candidates[mx.argmax(scores[0,mx.array(candidates)]).item()]
        if choose_style and len(candidates)>1 and len(candidates)==len(options):
            # A unique first token lets us condition later choices on the actual
            # selection without decoding extra candidates or allocating a second cache.
            logits=scores[0,mx.array(candidates)].tolist()
            selected=choose_style(dict(zip(options.values(),logits)))
            if selected is not None:
                token=next(k[0] for k,v in options.items() if v==selected)
        options={k[1:]:v for k,v in options.items() if k[0]==token}
        if () in options:
            value=options[()]
            result.append(value)
            try:
                options=paths(fields.send(value))
            except StopIteration:
                options={}
        return mx.array([token])
    run.begin_decode(len(ids))
    seen=[]
    for token,_ in generate_step(mx.array(ids),model,sampler=sample,max_tokens=72,prefill_step_size=96):
        if token in tok.eos_token_ids:break
        seen.append(token)
        run.usage[1]+=1
        if emit(seen) is False:break
    return ' '.join(result)
