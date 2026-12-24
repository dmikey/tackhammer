"""Select a supported simulation family and validate the model's design."""
import game_requirements
import hashlib
import json
import re
from pathlib import Path

SOURCE=Path(__file__).with_name('games')/'action.js'
GENRES=('runner','platformer','shooter')
THEMES=('cosmos','forest','industrial','ocean')
FIELDS=('sky','floor','accent','hero','danger')
ART={
    'landscape': ('city','peaks','islands','nebula','canopy'),
    'lighting': ('dawn','noon','dusk','night'),
    'focal': ('left','right','center'),
    'motif': ('halo','sun','crescent','rings','clouds'),
}
SYSTEM="""Design a playable Three.js game. Return one flat JSON object only. Include every key below, choosing one option per field.
title: short original game name
theme: cosmos|forest|industrial|ocean
landscape: city|peaks|islands|nebula|canopy
lighting: dawn|noon|dusk|night
focal: left|right|center
motif: halo|sun|crescent|rings|clouds
sky, floor, accent, hero, danger: five distinct #rrggbb colors, matching the user's sky, ground, highlights, player and hazards respectively
speed: integer 4-10
goal: integer 5-40
Keep the player and hazards visible against the ground. End after the closing brace."""
EDIT="Change an existing game. Return just the changed keys as a flat JSON object. Valid fields and values follow.\n"+SYSTEM.split('\n',1)[1]

def family(brief,picks):
    # A specific gameplay contract outweighs an incidental secondary mechanic.
    q=brief.lower()
    if re.search(r'\b(?:fps|first.person|multiplayer|two.player|split.screen|rpg|puzzle|custom physics|boss|level editor|rhythm|turn.based|no shooting|without jumping)\b',q):
        return
    genres=[key for key,pattern in (
        ('shooter',r'\b(?:shooters?|shoot.em.up|shmup|space blaster)\b'),
        ('runner',r'\b(?:runner|auto.running|auto.scrolling|endless run)\b'),
        ('platformer',r'\b(?:platformer|platforming|jumper)\b')) if re.search(pattern,q)]
    if len(genres)==1:return genres[0]
    if genres:return
    main=next(iter(picks),None)
    if main=='jump' and re.search(r'\b(?:ledges?|platforms?|jump\w*|leap\w*|hopp?\w*)\b',q):return 'platformer'
    if main=='shoot' and re.search(r'\b(?:fire|shoot\w*|blast\w*|laser\w*|target\w*|drones?)\b',q):return 'shooter'
    if main=='dodge' and re.search(r'\b(?:sprint\w*|run\w*|lanes?|dash\w*)\b',q):return 'runner'


def luminance(color):
    rgb=[int(color[i:i+2],16)/255 for i in (1,3,5)]
    return sum(w*(v/12.92 if v<=.04045 else ((v+.055)/1.055)**2.4)
               for w,v in zip((.2126,.7152,.0722),rgb))

def contrast(a,b):
    lo,hi=sorted([luminance(a),luminance(b)])
    return (hi+.05)/(lo+.05)

def separate(color,floor):
    # Minimum change toward light or dark for gameplay silhouettes.
    rgb=[int(color[i:i+2],16) for i in (1,3,5)]
    for step in range(1,21):
        for end in (255,0):
            candidate='#'+''.join(f'{round(v+(end-v)*step/20):02x}' for v in rgb)
            if contrast(candidate,floor)>=3:return candidate
    return color

def compile_design(raw,genre,brief="",prior=None,*,polish=False):
    data=json.loads(raw.strip())
    if not isinstance(data,dict) or genre not in GENRES:raise ValueError('Unknown action game')
    if prior:
        data={**prior,**data}
    explicit=game_requirements.fields(brief,genre)
    data.update(explicit)
    config={'genre':genre}
    if genre=='shooter' and 'population' in data:
        if type(data['population']) is not int or not 1<=data['population']<=16:
            raise ValueError('population')
        config['population']=data['population']
    if 'reward' in data:
        if not isinstance(data['reward'],str) or not re.fullmatch(r'#[0-9a-fA-F]{6}',data['reward']):
            raise ValueError('reward')
        config['reward']=data['reward']
    for key,choices in ART.items():
        if key in data:
            if data[key] not in choices:raise ValueError(key)
            config[key]=data[key]
    if genre=='runner':
        endless=(prior or data).get('endless') is True
        if re.search(r'\b(?:endless|infinite|nonstop|keep running|no finish line)\b',brief,re.I):endless=True
        if re.search(r'\b(?:finite|not endless|finish after|end after|stop after)\b',brief,re.I):endless=False
        if endless:config['endless']=True
    # Landscape supplies the default local prop family when the model invents
    # a theme. Only repair new designs, never reinterpret a saved script.
    if polish and not prior and data.get('theme') not in THEMES and 'landscape' in config:
        data['theme']={'city':'industrial','peaks':'forest','islands':'ocean',
                       'canopy':'forest','nebula':'cosmos'}[config['landscape']]
    for key in ('title','theme',*FIELDS):
        value=data[key]
        if not isinstance(value,str) or not 1<=len(value.strip())<=64:raise ValueError(key)
        config[key]=value.strip()
    if config['theme'] not in THEMES:raise ValueError('theme')
    for key in FIELDS:
        if not re.fullmatch(r'#[0-9a-fA-F]{6}',config[key]):raise ValueError(key)
    if polish and not prior:
        for key in ('hero','danger'):
            if key not in explicit and contrast(config[key],config['floor'])<3:
                config[key]=separate(config[key],config['floor'])
    if len({config[k].lower() for k in ('hero','floor','danger')})<3:raise ValueError('contrast')
    for key,lo,hi in [('speed',4,10),('goal',1,40)]:
        n=data[key]
        if type(n) not in (int,float) or not lo<=n<=hi:raise ValueError(key)
        config[key]=round(n)
    encoded=json.dumps(config,separators=(',',':')).replace('<',r'\u003c')
    return SOURCE.read_text().strip().replace('/*design*/',encoded)


def previous(code):
    # Never discard hand-written logic in an edit.
    if not code or 'const spec={"genre":' not in code:return
    try:
        before,body=code.split('const spec=',1)
        spec,end=json.JSONDecoder().raw_decode(body)
        canonical=compile_design(json.dumps(spec),spec['genre'])
        if canonical==code:return spec
        # Accept only an exact earlier engine with an unmodified, validated data slot.
        template=before+'const spec=/*design*/'+body[end:]
        if hashlib.sha256(template.encode()).hexdigest() in ('a642238dc32c7408bd2f5406d274954421945964faf93007a2e97ad0c382a1e5','2bbd1a9ea70fab36df00acd796c15f0cf76e5790c36a1cef3c3af7de3333e6e6','f1fb35411894df511cf505ea5771b4cb751f7a2d7de2153cda0f292b90546684'):
            if canonical.split('const spec=',1)[1].startswith(body[:end]+';'):return spec
    except (TypeError,KeyError,ValueError):pass
