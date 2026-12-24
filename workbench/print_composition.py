"""Compose small static prints using local vector art and the model's design fields."""
import base64
import json
import re
from functools import lru_cache
from html import escape
from pathlib import Path

from print_layout import PLAN, QUOTED, literal_roles, ratio, swatches

ART = re.compile(r'\b(?:illustrations?|illustrated|scene|landscape|drawing|picture|artwork|depicting|sketch)\b')
OMIT = re.compile(r'\b(?:omit|exclude|instead|avoid|not|without|replace|ignore|remove|except)\b')
FLOW = re.compile(r'\b(?:columns?|side by side|stacked|typographic|separated|divided)\b')


def scenario(brief):
    text = QUOTED.sub('', brief).lower()
    if OMIT.search(re.sub(r'(?:without|avoid|exclude) (?:any )?(?:javascript|js|scripts?)\b','',text)):
        return None
    copy = QUOTED.findall(brief)
    art = bool(ART.search(text))
    if copy or art:
        return dict(visual=True, copy=copy, art=art)


def terms(text):
    return {re.sub(r'(?<!s)s$', '', word) for word in re.findall('[a-z]{3,}', text.lower())}


@lru_cache(maxsize=1)
def library():
    entries = json.loads(Path(__file__).with_name('print_art.json').read_text())
    return [(terms(tags),terms(tags.split(',')[0]),tags.split(',')[0],svg) for tags,svg in entries]


def select(brief):
    test = scenario(brief)
    if not test or not 1 <= len(test['copy']) <= 4 or len(brief)>700:
        return None
    text = QUOTED.sub('',brief).lower()
    if re.search(r'\b(?:form|link|interactive|button|photo|logo|chart|diagram|animation|table|footer|qr|grid|gradient|collage|map|website|navigation|scripted|external)\b',text):
        return None
    if not test['art']:
        return ('','') if FLOW.search(text) else None
    query = terms(text) - terms('print poster postcard art illustration graphic design cover background scene landscape sky title header text paper type large small bold black white blue orange red yellow green pink dark light top bottom left right side')
    best,score = None,0
    for tags,primary,name,svg in library():
        hits = tags & query
        if not hits:
            continue
        rank = 3*len(hits) + len(primary & hits)/len(primary or {0})
        if rank>score:
            score,best = rank,(name,svg)
    return best


def coordinated_colors(paper, ink, svg):
    """Keep the proposed light/dark hierarchy, picking shades from the illustration."""
    def tint(color, target, amount):
        return '#' + ''.join(f'{round(int(color[i:i+2],16)*(1-amount)+target*amount):02x}'
                             for i in (1,3,5))

    colors = re.findall(r'#[0-9a-fA-F]{6}\b',svg)
    dark = ratio(paper,'#ffffff') > ratio(ink,'#ffffff')
    if colors:
        shadow = max(colors,key=lambda c:ratio(c,'#ffffff'))
        highlight = max(colors,key=lambda c:ratio(c,'#000000'))
        deep, pale = tint(shadow,0,.27), tint(highlight,255,.72)
    else:
        deep, pale = (paper,ink) if dark else (ink,paper)
        deep, pale = tint(deep,0,.4), tint(pale,255,.78)
    if ratio(deep,pale)<4.5:
        deep = tint(deep,0,.55)
    return (deep,pale) if dark else (pale,deep)


SPEC = 'Choose the ART position, palette and type for a print. Return three words. If copy goes right, art goes left. If copy goes above, art goes below. Follow explicit instructions.\nart: left right top bottom banner split masthead inset\npalette: light dark warm cool\ntype: editorial modern classic rounded mono condensed humanist display'
# Design choices are decoded separately from geometric drawing instructions.
LAYOUTS = 'left right top bottom banner split masthead inset'.split()
FACES = {
    'editorial': ('Baskerville,Georgia,serif', 'italic 500', '-.025em'),
    'modern': ('Helvetica Neue,Arial,sans-serif', 'normal 700', '-.045em'),
    'classic': ('Georgia,serif', 'normal 500', '0em'),
    'rounded': ('ui-rounded,"Arial Rounded MT Bold",sans-serif', 'normal 700', '-.02em'),
    'mono': ('Menlo,monospace', 'normal 600', '-.035em'),
    'condensed': ('"Avenir Next Condensed","Arial Narrow",sans-serif', 'normal 800', '.015em'),
    'humanist': ('"Gill Sans","Trebuchet MS",sans-serif', 'normal 500', '.01em'),
    'display': ('"Didot","Bodoni 72",serif', 'normal 700', '-.035em'),
}
TONES = {
    'light': ('#fbfbf8','#212532'),
    'dark': ('#172030','#f7f5ea'),
    'warm': ('#fff1d9','#542619'),
    'cool': ('#e3f2f5','#132e43'),
}


def prediction_fields():
    yield LAYOUTS
    yield list(TONES)
    yield list(FACES)


def normalize_prediction(value):
    fields=value.split()
    if len(fields)!=3:
        return ''
    layout,tone,font=fields
    if tone not in TONES or font not in FACES or layout not in LAYOUTS:
        return ''
    return f'{layout} {font} {tone}'


def choices():
    yield LAYOUTS
    yield list(FACES)
    yield list(TONES)


@lru_cache(maxsize=1)
def cue_weights():
    with Path(__file__).with_name('print_cues.json').open() as stream:
        return json.load(stream)


def style_hint(text, field, default):
    """Use corroborating style cues only. Unclear requests retain the model plan."""
    weights=cue_weights()[field]
    support={}
    for word in set(re.findall('[a-z]{3,}',text.lower())):
        if word in weights:
            label,weight=weights[word]
            support.setdefault(label,[]).append(weight)
    if support:
        ranked=sorted(((sum(v),k) for k,v in support.items()),reverse=True)
        score,label=ranked[0]
        runner=ranked[1][0] if len(ranked)>1 else 0
        if len(support[label])>=2 and score>=4 and score-runner>=2:
            return label
    return default


def illustrated_palette(tone, svg):
    """Derive a legible tint and shade from the artwork within the requested temperature."""
    from colorsys import rgb_to_hls,hls_to_rgb
    paper,ink=TONES[tone]
    colors=re.findall(r'#[0-9a-fA-F]{6}\b',svg)
    if not colors:
        return paper,ink
    def hls(c):
        return rgb_to_hls(*(int(c[i:i+2],16)/255 for i in (1,3,5)))
    def color(h,l,s):
        return '#'+''.join(f'{round(ch*255):02x}' for ch in hls_to_rgb(h%1,l,s))
    def warm(h):
        return h<.18 or h>.88
    pool=[hls(c) for c in colors if warm(hls(c)[0])==(tone=='warm') and hls(c)[2]>.2]
    if not pool:
        return paper,ink
    h,l,s=max(pool,key=lambda v:v[2]*(1-abs(v[1]-.5)))
    tint=color(h,.90+.06*l,.32+.42*s)
    shade=color(h,.14+.09*l,.26+.4*s)
    return (tint,shade) if ratio(tint,shade)>=4.5 else (paper,ink)


def artwork_tone(svg, default):
    """Use the full-bleed ground of a bundled print as a guide when color is open."""
    from colorsys import rgb_to_hls
    ground=re.search(r'<rect\b[^>]*\bfill="(#[0-9a-fA-F]{6})"',svg)
    if not ground:
        return default
    color=ground[1]
    h,l,s=rgb_to_hls(*(int(color[i:i+2],16)/255 for i in (1,3,5)))
    if l<.35:
        return 'light'
    if l>.85:
        return 'dark'
    if s<.25:
        return default
    return 'warm' if h<.18 or h>.88 else 'cool'


def typography(text, default):
    for pattern,family in [
        (r'mono(?:spaced?|space)?','mono'), ('condensed','condensed'),
        ('rounded','rounded'),
        (r'modern(?= (?:face|font|lettering|type))','modern'),
        (r'classic(?= (?:face|font|lettering|type))','classic'), ('humanist','humanist'), ('display','display'),
        ('sans(?:[ -]serif)?','modern'), ('editorial','editorial'), ('serif','classic')]:
        if re.search(r'\b'+pattern+r'\b',text):
            return family
    return style_hint(text,'face',default)


def composition_style(layout, font, artwork, aligned):
    """Local system font stacks, hierarchy, rules and responsive image proportions."""
    family,style,spacing=FACES[font]
    slant,weight=style.split()
    caption='Georgia,serif' if font in ('modern','humanist') else 'Helvetica Neue,Arial,sans-serif'
    rules=[
        f'h1{{font-style:{slant};font-weight:{weight};letter-spacing:{spacing}}}',
        f'h1+div p{{font-family:{caption};letter-spacing:.03em;line-height:1.3;padding-inline:0}}',
        'section{flex:1 1 auto} img{flex:none} main{margin:auto}',
    ]
    if not aligned and layout in ('left','split','banner','masthead'):
        rules.append('main{text-align:left}')
    if layout=='masthead':
        rules.append('section{display:contents}h1{order:-1;font-size:clamp(28px,7vw,72px);width:100%;overflow-wrap:anywhere;border-top:4px solid;padding-top:.16em}div{width:100%;overflow-wrap:anywhere}img{max-height:45vh}main{gap:12px}')
    elif layout=='inset':
        rules.append('main{width:min(92%,800px);margin:4vh auto;border:1px solid;padding:clamp(18px,5vw,70px);outline:1px solid;outline-offset:-7px}img{width:77%;max-height:42vh}h1{font-size:clamp(26px,6vw,58px)}')
    elif layout=='split':
        rules.append('main{gap:3vw}section{border-left:2px solid;padding-left:3vw}img{width:44%}')
    elif layout=='banner':
        rules.append('main{gap:16px}img{width:100%;max-height:46vh;object-fit:contain}section{border-top:5px solid;padding-top:12px}h1{font-size:clamp(30px,7vw,78px)}')
    elif layout=='bottom':
        rules.append('section{border-bottom:1px solid;padding-bottom:1em}')
    if not artwork and layout in ('right','left','split'):
        rules.append('section{border-inline-start:6px solid;padding-inline-start:4vw}')
    if layout in ('left','right','split'):
        rules.append('@media(max-width:520px){main{gap:12px;padding:4vw}img{width:43%}h1{font-size:clamp(18px,5.5vw,30px)}p{font-size:16px}}')
    if artwork and layout not in ('left','right','split'):
        # Keep the final caption in the short inline preview even with wrapped headings.
        rules.append("""
@media(max-height:620px){
 main{padding-block:2.5vh;gap:2vh}
 img{max-height:38vh}
 h1{font-size:clamp(24px,min(7vw,9vh),54px)}
 h1+div:not(:empty){margin-top:1vh}
 p{font-size:clamp(15px,min(3vw,4vh),24px);padding-block:.2em}
}""")
    return '\n'.join(rules)



_ART = r'(?:illustrations?|artwork|art|drawing|picture|image|graphic|scene|visual|sketch|engraving|vignette|icon|motif|illustrated panel)'
_COPY = r'(?:body text|text block|written material|prose|text|copy|words|lettering|heading|headline|title|wording|caption|type|header|title line|display line)'
_SIDE = r'(?:left|right|top|bottom|above|below|beneath|underneath|under|over)'
_OPPOSITE = {'left':'right','right':'left','top':'bottom','bottom':'top'}


def spatial_roles(brief):
    """Resolve the role being positioned, ignoring directions inside quoted copy."""
    text=QUOTED.sub(' ',brief).lower()
    text=re.sub(r'\s+',' ',text)
    # Fronted prepositions name the reference object first. Resolve the
    # subject only within that clause and only if both roles are different.
    role=rf'(?:{_ART}|{_COPY})'
    # A named region can be allocated to either role before it is mentioned.
    region=r'(?:panel|column|row|half|side|section|portion|area|band|zone|quadrant)'
    text=re.sub(rf'\b(upper|lower)(?=[ -]{region}\b)',
                lambda m:'top' if m[1]=='upper' else 'bottom',text)
    text=re.sub(
        rf'(?:^|(?<=[.!?,;:]))\s*(?:(?:reserve|use|give|assign|allocate|dedicate|leave|on|at|in) )?'
        rf'(?:the )?(left|right|top|bottom)(?:[ -]hand)?(?:[ -]{region})?'
        rf'(?: of (?:the )?(?:page|sheet|layout|canvas|poster))?'
        rf'(?:,? (?:for|to|holds?|goes|sits|belongs|put|place|set|contains?|features?)) (?:the )?({role})\b',
        lambda m:' '+m[2]+' '+m[1],text)
    def relation(match):
        subject,reference=match['subject'],match['reference']
        if bool(re.fullmatch(_ART,subject))==bool(re.fullmatch(_ART,reference)):
            return match[0]
        return subject+' '+match['side']+' '+reference
    text=re.sub(
        rf'(?<!\w)(?P<subject>{role})\s+(?:on |to |at )?(?:the )?'
        rf"(?P<reference>{role})['’]s (?P<side>left|right|top|bottom)\b",relation,text)
    text=re.sub(
        rf'(?:^|(?<=[.!?,;:]))\s*(?:directly |just )?(?:to the |on the )?'
        rf'(?P<side>{_SIDE}) (?:of )?(?:the )?(?P<reference>{role})\b,? '
        rf'(?:(?:\w+) ){{0,4}}?(?P<subject>{role})\b',relation,text)
    relations=set()
    for match in re.finditer(
            rf'\b(?P<role>{_ART}|{_COPY})\b'
            rf'(?P<subject_detail> of(?: (?!{_SIDE}\b|{_COPY}\b|and\b|with\b)[\w-]+){{1,6}})?'
            rf'(?: (?:go(?:es)?|sits?|rests?|belongs?|placed|positioned|appears|hangs?|lands?|floats?|runs?|anchored|tucked|set|a spot|follows?|directly|just|is|at|on|to|the|in|along)){{0,5}}'
            rf' (?P<side>{_SIDE})\b(?![ -]align)',text):
        # A relation within the depicted scene need not position the illustration.
        if match['subject_detail'] and match['side'] in ('above','below','under','over','beneath','underneath'):
            tail=text[match.end():]
            if re.match(rf' (?:an? |the )?(?!{_COPY}\b|{_ART}\b)(?!(?:the|an?|and|with|in|on|titled)\b)\w+',tail):
                continue
        direction=match['side']
        if direction in ('above','over'):
            direction='top'
        elif direction in ('below','under','beneath','underneath'):
            direction='bottom'
        role='copy' if re.fullmatch(_COPY,match['role']) else 'art'
        relations.add((role,direction))
    return relations


def design_brief(brief):
    """Preserve the source relation. Do not feed the renderer’s answer into inference."""
    relations=spatial_roles(brief)
    if len(relations)!=1:
        return brief
    role,direction=next(iter(relations))
    return (brief+'\nSpatial relation: '+role+' is '+direction+
            '. Predict the art position. Use the same side for art, the opposite for copy.')


def placement_request(brief):
    sides={_OPPOSITE[d] if r=='copy' else d for r,d in spatial_roles(brief)}
    if sides:
        return next(iter(sides)) if len(sides)==1 else None
    text=QUOTED.sub(' ',brief).lower()
    requested=re.search(r'\b(masthead|banner|inset|split)\b',text)
    return requested[1] if requested else None


def flexible_layout(brief):
    """Only explore alternatives when the brief leaves placement open."""
    text=QUOTED.sub('',brief).lower()
    return not re.search(rf'\b{_SIDE}\b|\b(?:beneath|stacked|masthead|banner|split|inset|columns?|side by side|centered|frame[ds]?|vertical|horizontal|panoram\w*|layout|arrange\w*)\b',text)


def _draw(scores, fit, rng):
    """Blend model preferences with a fit prior so one logit cannot monopolize a field."""
    import math
    import random
    if not scores or not all(math.isfinite(v) for v in scores.values()):
        return None
    peak=max(scores.values())
    scale=max(1.,(peak-min(scores.values()))/2.)
    weights=[math.exp((v-peak)/scale) for v in scores.values()]
    mean=sum(weights)/len(weights)
    weights=[(.65*w+.35*mean)*fit.get(k,1.) for k,w in zip(scores,weights)]
    return (rng or random.SystemRandom()).choices(list(scores),weights=weights,k=1)[0]


def recent_layouts(path):
    """Only anonymous layout names are retained. Missing or damaged cache is harmless."""
    try:
        with path.open() as stream:
            data=json.loads(stream.read(256))
        if isinstance(data,list):
            return [v for v in data if v in LAYOUTS][-6:]
    except (OSError,ValueError):
        pass
    return []


def remember_layout(path, value):
    if value not in LAYOUTS:
        return
    import tempfile
    tmp=None
    try:
        path.parent.mkdir(parents=True,exist_ok=True)
        with tempfile.NamedTemporaryFile(dir=path.parent,mode='w',delete=False) as f:
            tmp=Path(f.name)
            json.dump((recent_layouts(path)+[value])[-6:],f)
        tmp.replace(path)
    except OSError:
        if tmp:
            try:
                tmp.unlink(missing_ok=True)
            except OSError:
                pass


def open_geometry(layout, lines, aligned):
    """Arrange image, headline and caption in the remaining space of an open print."""
    long=max((len(w) for w in lines[0].split()),default=0)
    side=round(max(38,min(59,65-2.1*long)))
    css=[]
    if layout in ('left','right','split'):
        css.append(f'img{{width:{side}%}}')
        # Title fit matters more than the nominal art fraction in a phone-width preview.
        if long>8:
            css.append('h1{font-size:clamp(16px,4.4vw,44px)}')
    if layout=='split':
        css.append('main{flex-direction:row-reverse;align-items:stretch;gap:0;padding:0;'
                   'border-block:1px solid}section{border:0;padding:4vw;display:grid;align-content:center}'
                   'img{background:color-mix(in srgb,currentColor 7%,transparent);max-height:60vh}')
    elif layout=='banner':
        css.append('main{align-items:start}img{width:78%;align-self:flex-end;object-position:right}'
                   'section{width:90%;border-top:2px solid}h1{max-width:18ch}')
    elif layout=='inset':
        css.append('main{width:min(86%,690px);padding-inline:6vw}img{width:64%;max-height:33vh}'
                   'h1{font-size:clamp(21px,5vw,44px)}')
    elif layout=='masthead':
        css.append('main{gap:2vh}img{width:72%;align-self:flex-start;object-position:left}'
                   'h1{border-top:0;border-bottom:2px solid;padding-bottom:.18em}')
        if len(lines)==2 and len(lines[1])<36:
            css.append('@media(min-width:540px){main{display:grid;grid-template-columns:3fr 2fr}'
                       'h1{grid-column:1/-1}img{width:100%}div{align-self:end;border-top:1px solid}}')
    elif layout=='bottom' and not aligned:
        css.append('main{text-align:right}img{width:85%;align-self:flex-start;object-position:left}')
    return ''.join(css)


def sample_layout(brief, scores, rng=None, recent=()):
    if not flexible_layout(brief) or set(scores)!=set(LAYOUTS):
        return None
    lines=QUOTED.findall(brief)
    longest=max((len(word) for line in lines for word in line.split()),default=0)
    fit={k:min(1.,12/max(1,longest)) for k in ('left','right','split')}
    if len(lines)<2:
        fit['masthead']=.6
    # Penalize recent repetitions without forcing a rotation. Preserve the model
    # distribution and prefer structurally different arrangements when feasible.
    for age,layout in enumerate(reversed(recent[-6:])):
        fit[layout]=fit.get(layout,1.)*(.02+.035*age)
    return _draw(scores,fit,rng)


def style_sampler(brief, rng=None, recent=()):
    """Sample only unspecified fields. Respect literal typography and inferred cues."""
    text=QUOTED.sub(' ',brief).lower()
    free=not typography(text,None) and not re.search(
        r'\b(?:font\w*|typeface\w*|typography|lettering|bold|italic|slab|script|grotesk|cursive|thin|heavy)\b',text)
    lines=QUOTED.findall(brief)
    length=max(map(len,lines),default=0)
    def choose(scores):
        if set(scores)==set(LAYOUTS):
            return sample_layout(brief,scores,rng,recent)
        if free and set(scores)==set(FACES):
            fit={}
            if length>18:
                fit={'condensed':1.8,'mono':.6,'display':.65}
            return _draw(scores,fit,rng)
        return None
    return choose


def render(brief,proposal,asset):
    fields=proposal.lower().split()
    if len(fields)==3:
        position,font,tone=fields
        if position not in LAYOUTS or font not in FACES or tone not in TONES:
            return None
        paper,ink=TONES[tone]
    else:
        # Previously saved geometric plans can still be replayed.
        plan=PLAN.fullmatch(' '.join(fields))
        if not plan:
            return None
        position,font,paper,ink,*_=plan.groups()
        font={'serif':'classic','sans':'modern','mono':'mono'}[font]
        tone=None
    text = QUOTED.sub('',brief).lower()
    copy = list(map(escape, QUOTED.findall(brief)))
    if tone:
        requested=re.search(r'\b(dark|light|warm|cool)\s+(?:palette|paper|stock|background|theme|canvas|tones?)\b',text)
        # Standalone palette directions can be coordinated with other adjectives.
        moods=set(re.findall(
            r'\b(dark|light|cool|warm)\b(?=\s*(?:and\b|[,.!;]|$))',text))
        if requested:
            tone=requested[1]
        elif len(moods)==1:
            tone=moods.pop()
        elif not moods:
            hint=style_hint(text,'tone',None)
            if hint:
                tone=hint
            elif asset[1] and not any(swatches(brief)) and not re.search(
                    r'\b(?:palette|colou?r\w*|tones?|light|dark|warm|cool|vivid|neon|bright|muted|pastel|monochrome|grayscale|saturat\w*)\b',text):
                tone=artwork_tone(asset[1],tone)
        paper,ink=illustrated_palette(tone,asset[1]) if tone in ('warm','cool') else TONES[tone]
    bound = literal_roles(brief)
    paper,ink = bound.get('paper',paper),bound.get('ink',ink)
    if tone not in ("warm","cool") and ratio(paper,ink)>=4.5 and not any(swatches(brief)) and not re.search(
            r'\b(?:bright|saturated|vivid|neon|primary|fluorescent|monochrome|grayscale)\b',text):
        paper,ink = coordinated_colors(paper,ink,asset[1])
    if ratio(paper,ink)<4.5:
        if 'ink' in bound:
            if 'paper' in bound:
                return None
            paper=max(('#ffffff','#000000'),key=lambda c:ratio(ink,c))
        else:
            ink=max(('#ffffff','#000000'),key=lambda c:ratio(paper,c))
    font=typography(text,font)
    face=FACES[font][0]
    position=placement_request(brief) or position
    alignment=re.search(r'\b(left|right|center)[ -]align|\balign(?:ed)? (?:to the )?(left|right|center)\b',text)
    align=(alignment[1] or alignment[2]) if alignment else 'center'
    treatment=composition_style(position,font,bool(asset[1]),alignment)
    if asset[1] and flexible_layout(brief) and tone and copy:
        treatment+=open_geometry(position,QUOTED.findall(brief),alignment)
    name,svg=asset
    direction='column'
    art=''
    if svg:
        direction={'bottom':'column-reverse','left':'row','right':'row-reverse','split':'row'}.get(position,'column')
        data=base64.b64encode(svg.encode()).decode()
        art=f'<img alt="{escape(name)}" src="data:image/svg+xml;base64,{data}">'
    border='dotted' if 'dotted' in text else 'dashed' if 'dashed' in text else 'solid'
    line=bool(re.search(r'\b(?:rule|divider|border|line)\b',text))
    across=bool(re.search(r'\b(?:columns|side by side|vertical rule)\b',text))
    heading=''
    if not across or (len(copy)>2 and re.search(r'\b(?:heading|title|headline|header)\b',text)):
        heading='<h1>'+copy.pop(0)+'</h1>'
    items=''.join('<p>'+s+'</p>' for s in copy)
    columns=len(copy) if across and copy else 1
    if across:
        treatment+='main div{column-gap:.6em} main div p+p{padding-inline-start:.6em}'
    side=direction.startswith('row')
    return f"""<!doctype html><html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>{escape(QUOTED.findall(brief)[0])}</title>
<style>
*{{box-sizing:border-box}}
body{{margin:0;background:{paper};color:{ink};font-family:{face};display:grid;place-items:center;min-height:100vh}}
main{{width:min(100%,940px);padding:4vw;display:flex;flex-direction:{direction};align-items:center;gap:clamp(16px,3vw,36px);text-align:{align}}}
img{{display:block;width:{'52%' if side else '100%'};max-height:54vh;object-fit:contain}}
section{{width:100%;min-width:0;overflow-wrap:anywhere}}
h1,p{{margin:0;line-height:1.1;text-wrap:balance}}
h1{{font-size:clamp(30px,{'5' if side else '8'}vw,84px);letter-spacing:-.035em}}
h1+div:not(:empty){{margin-top:1.2rem}}
div{{display:grid;grid-template-columns:repeat({columns},minmax(0,1fr))}}
p{{font-size:clamp(18px,{'3' if heading else '5'}vw,52px);padding:.4em}}
p+p{{border-{'left' if across else 'top'}:{'3px '+border+' currentColor' if line else 'none'}}}
{treatment}
</style></head><body><main>{art}<section>{heading}<div>{items}</div></section></main></body></html>"""
