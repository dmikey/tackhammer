"""Route a brief to a visual direction with a task-local Qwen3.5 adapter."""
import json,hashlib,re
from pathlib import Path

ROOT=Path(__file__).with_name('design-v1')

def inputs(tok,brief):
    return tok.encode(brief.strip(),add_special_tokens=False)[:72]

def select(engine,model,tok,brief):
    import mlx.core as mx
    if not ROOT.exists() or engine.active_adapter is not None:return None
    cfg=json.loads((ROOT/'adapter_config.json').read_text())
    base=json.loads((engine.HOME/'coding-model.json').read_text())['4B']['sha256']['model.safetensors']
    if cfg['base']!=base or hashlib.sha256((ROOT/'adapters.safetensors').read_bytes()).hexdigest()!=cfg['sha256']:
        raise ValueError('Incompatible design adapter')
    ids=inputs(tok,brief)
    if not ids:return None
    bank=engine.active_bank
    layout=None
    try:
        bank.select(ROOT)
        core=model.language_model.model
        h=core(mx.array([ids]))[0,-1]
        scores=core.embed_tokens(mx.array(cfg['labels']))@h
        choice=int(mx.argmax(scores).item())
        if 'layout' in cfg:
            layout=read_layout(core,h,cfg)
    finally:
        bank.select(None)
    result=cfg['styles'][choice]
    return dict(result,layout=layout) if layout else result

def read_layout(core,h,cfg):
    import mlx.core as mx
    params=cfg['layout']
    gain=core.norm(mx.ones((1,h.shape[-1])))
    basis=core.layers[-1].mlp.down_proj.lora_b[-7:].astype(mx.float32)
    values=((h.astype(mx.float32)/mx.where(gain==0,1,gain))@basis.T).reshape(-1).tolist()
    if values[-1]<=0:return params['mean']
    return [round(min(hi,max(lo,m+s*x/values[-1]))) for x,m,s,lo,hi in
            zip(values,params['mean'],params['sd'],params['low'],params['high'])]


def direction(style,brief):
    # Retrieve one relevant example, never the whole catalog.
    def words(s):
        return set(re.findall(r'[a-z]{4,}',s.lower()))-set('html design make create with page build offline responsive beautiful interactive dashboard include show'.split())
    q=words(brief)
    examples=style.get('examples',[])
    advice=style['guidance']
    if examples:
        common,example=max((len(q&words(text)),hint) for text,hint in examples)
        if common>=2:advice=example
    return (f"Optional visual direction: {style['paper']} ground, "
            f"{style['ink']} text, {style['accent']} for the main action. {advice} "
            "Adapt freely. Align type and space on a 4px grid. "
            "Only include features you implement. Omit decorative copy, version labels and comments.")

def apply_style(source,style,brief):
    """Tint the generated palette without flipping light/dark contrast or changing layout."""
    import colorsys
    from html_behavior import Document
    if re.search(r'(?i)#[0-9a-f]{3,8}\b|\b(?:red|blue|green|orange|purple|pink|teal|yellow|monochrome|grayscale|palette|brand|black and white)\b',brief):
        return source
    def hls(value):
        raw=value.lstrip('#')
        if len(raw)==3:raw=''.join(c*2 for c in raw)
        return colorsys.rgb_to_hls(*(int(raw[i:i+2],16)/255 for i in (0,2,4)))
    hue,_,sat=hls(style['accent'])
    paper,_,tint=hls(style['paper'])
    def recolor(match):
        h,l,s=hls(match[0])
        if s<.16:
            rgb=colorsys.hls_to_rgb(paper,l,min(.23,tint))
        elif .18<h<.95 or .035<h<.18:
            rgb=colorsys.hls_to_rgb(hue,l,sat)
        else:
            return match[0]
        return '#%02x%02x%02x'%tuple(round(c*255) for c in rgb)
    doc=Document(source)
    for a,b in reversed(doc.styles):
        # Only touch explicit color custom properties. Leave selectors, assets and state colors alone.
        def token(m):
            if re.search('danger|error|warn|success|positive|negative|valid|status',m[1],re.I):return m[0]
            return m[1]+re.sub(r'#[\da-fA-F]+',recolor,m[2])
        block=re.sub(r'(--[\w-]+\s*:\s*)(#(?:[\da-fA-F]{3}|[\da-fA-F]{6}))(?=\s*[;}])',token,source[a:b])
        source=source[:a]+block+source[b:]
    font={'mono':'ui-monospace,monospace','serif':'Georgia,serif','sans':'system-ui,sans-serif'}[style['font']]
    css=('<style data-tackhammer="direction">@layer tackhammer{'
         ':root{--paper:%(paper)s;--ink:%(ink)s;--card:%(card)s;--accent:%(accent)s;'
         '--on-accent:%(onAccent)s;--radius:%(radius)spx}'
         'body{font-family:'+font+'}output,time,td{font-variant-numeric:tabular-nums}'
         'button[type=submit],button.primary{background:var(--accent);color:var(--on-accent)}'
         '}</style>')%style
    if style.get('layout'):css+=composition(style)
    return re.sub(r'(?i)</head\s*>',lambda m:css+m[0],source,count=1)

def composition(style):
    """Apply predicted proportions to semantic regions and tightly scoped tool surfaces."""
    measure,space,gap,title,tap,radius=map(round,style['layout'])
    return """<style data-tackhammer="composition">
:root{--measure:%dpx;--section:clamp(14px,5vw,%dpx);--gutter:clamp(6px,2.6vw,%dpx);--headline:clamp(24px,7vw,%dpx);--tap:%dpx;--curve:%dpx}
body>main,body>article{max-inline-size:min(100%%,var(--measure));margin-inline:auto}
main>section+section,article>section+section{margin-block-start:var(--section)}
main>header h1,article>h1,body>header h1{font-size:var(--headline);text-wrap:balance}
main>form,main>section,article>section{gap:var(--gutter)}
form button[type=submit],main button.primary{min-height:var(--tap);border-radius:var(--curve)}
/* A self-contained instrument with a readout and a grouped control surface. */
body:has(> :is(div,main,form)>[aria-live]+* >button:nth-of-type(2)){
 min-height:100svh;height:auto;padding:var(--gutter);background:var(--paper);color:var(--ink)}
body>:is(div,main,form):has(>[aria-live]+* >button:nth-of-type(2)){
 max-width:min(100%%,var(--measure),32rem);margin:auto;padding:var(--section);
 border-radius:calc(1.5 * var(--curve));background:var(--card);color:var(--ink);
 border:1px solid color-mix(in srgb,var(--ink) 18%%,transparent);box-shadow:0 16px 40px #0001}
body>:is(div,main,form)>[aria-live]:has(+* >button:nth-of-type(2)){
 background:var(--ink);color:var(--paper);border-radius:var(--curve);padding:var(--section);margin-bottom:var(--section)}
body>:is(div,main,form)>[aria-live]+:has(>button:nth-of-type(2)){gap:var(--gutter)}
body>:is(div,main,form)>[aria-live]+:has(>button:nth-of-type(2))>button{
 padding:.3rem;min-height:var(--tap);color:var(--ink);border-radius:var(--curve);
 background:color-mix(in srgb,var(--ink) 7%%,var(--card));border:1px solid #80808030}
body>:is(div,main,form)>[aria-live]+:has(>button:nth-of-type(2))>button[class]{
 background:color-mix(in srgb,var(--accent) 18%%,var(--card))}
body>:is(div,main,form)>[aria-live]+:has(>button:nth-of-type(2))>button:last-child{
 background:var(--accent);color:var(--on-accent)}
</style>"""%(measure,space,gap,title,tap,radius)
