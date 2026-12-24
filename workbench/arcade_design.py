"""Compact, data-driven authoring for a bounded arcade simulation."""
import json
import re
from pathlib import Path

SYSTEM="""You are a low-poly game artist. Design an original playable game following the brief. Output only a compact JSON object. The engine handles steering, acceleration, scoring, contact, invulnerability, restart, lighting, and camera.
Fields in order:
title (short string), sky and floor (#rrggbb colors), goal (integer points to win, 4..50), speed (4..10), hero (array of 5 to 9 distinct primitive parts depicting the requested subject), waves (array of 1 to 3 groups of interactive objects).
Use flat tuples, for example "hero":[["box","#ffab11",0,0.5,0,1,1,1],["cone","#81afff",0,1.2,0,0.6,0.7,0.6]]. Each part is [shape,color,x,y,z,width,height,depth]. Offsets in units relative to the hero center. Y is up. Show recognizable features. Separate head, body, limbs and visible face details for characters. Vehicles need distinct hull, propulsion and steering details. Do not hide a small component inside a bigger one. Keep the silhouette about 1.6 units wide, feet at y=0. Shapes: box, sphere, cone, cylinder, torus, octahedron, capsule, dodecahedron.
Example "waves":[{"shape":"sphere","color":"#ffab22","count":8,"points":1,"motion":"cross","speed":2}]. Each wave is an object with shape, color, count (3..12), points (positive for objectives, negative for hazards), motion (one of "still", "fall", "drift", "cross"), speed (1..4). Include reachable positive targets. "fall" moves vertically from above, "drift" slides toward the viewer. Contrast hero, goals, danger and floor. No comments or JavaScript."""

def eligible(text):
    return (re.search(r'(?i)\b(?:collect\w*|catch\w*|gather\w*|pick(?:s|ing)? up)\b',text)
            and not re.search(r'(?i)\b(?:jump\w*|platform\w*|shoot\w*|maze|puzzle|multiplayer|first.person|fps|levels|inventory|no score|without|custom|physics|single|one|turn.based)\b',text))

def compile_design(raw,brief=""):
    # Small models sometimes omit the color key directly after the shape.
    raw=re.sub(r'("shape"\s*:\s*"[a-z]+"\s*,)\s*("#[0-9a-fA-F]{6}")(?=\s*[,}])',r'\1"color":\2',raw)
    try:
        design=json.loads(raw.strip())
    except json.JSONDecodeError:
        design=json.loads(raw.replace(r'\"','"').strip())
    shapes={'box','sphere','cone','cylinder','torus','octahedron','capsule','dodecahedron'}
    def color(c):
        return isinstance(c,str) and re.fullmatch(r'#[0-9a-fA-F]{6}',c)
    def between(n,a,b):
        return type(n) in (int,float) and a<=n<=b
    def require(ok):
        if not ok:raise ValueError('Invalid arcade design')
    require(isinstance(design,dict))
    require(isinstance(design['title'],str) and 0<len(design['title'])<=70)
    require(color(design['sky']) and color(design['floor']))
    require(between(design['speed'],3,12) and between(design['goal'],1,100))
    for name in ('hero','waves'):
        seq=design[name]
        if isinstance(seq,list) and len(seq)==1 and isinstance(seq[0],list) and seq[0] and isinstance(seq[0][0],(dict,list)):
            design[name]=seq[0]
    parts,waves=design['hero'],design['waves']
    require(isinstance(parts,list) and 1<=len(parts)<=10)
    parts=design['hero']=[[part[k] for k in ('shape','color','x','y','z','width','height','depth')]
                          if isinstance(part,dict) else part for part in parts]
    for i,(shape,c,x,y,z,w,h,d) in enumerate(parts):
        require(shape in shapes and color(c) and all(between(v,-3,3) for v in (x,y,z)))
        require(all(between(v,0,4) for v in (w,h,d)) and max(w,h,d)>0)
        parts[i]=[shape,c,x,y,z,max(.04,w),max(.04,h),max(.04,d)]
    require(isinstance(waves,list) and 1<=len(waves)<=4)
    for wave in waves:
        require(isinstance(wave,dict) and wave['shape'] in shapes and color(wave['color']))
        require(type(wave['count']) is int and 1<=wave['count']<=16)
        require(between(wave['points'],-50,50) and wave['motion'] in ('still','cross','drift','fall'))
        require(between(wave['speed'],0,6) and (wave['speed'] or wave['motion']=='still'))
    require(any(w['points']>0 for w in waves))
    if brief:
        import game_requirements
        game_requirements.apply_arcade(design,brief)
        require(between(design['goal'],1,100))
        require(all(1<=wave['count']<=16 for wave in waves))
    config=json.dumps(design,allow_nan=False,separators=(',',':')).replace('<',r'\u003c')
    return Path(__file__).with_name('games').joinpath('arcade.js').read_text().strip().replace('/*design*/',config)
