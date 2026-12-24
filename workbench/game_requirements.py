"""Small, local constraints for unambiguous art directions. Leave omissions to Qwen."""
from collections import defaultdict
import json
from pathlib import Path
import re

# CSS names and RGB values from the bundled THREE.Color.NAMES.
COLORS=json.loads(Path(__file__).with_name('game_colors.json').read_text())
COLORS.update(golden='#ffd700',copper='#b87333',mint='#98ff98')
COLORS.update({'mint green':'#98ff98','sky blue':'#87ceeb','navy blue':'#000080','hot pink':'#ff69b4',
               'lime green':'#32cd32','dark blue':'#00008b','light blue':'#add8e6'})
NUMBERS={name:i for i,name in enumerate('zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen sixteen seventeen eighteen nineteen twenty'.split())}
COUNT=r'(?:\d{1,3}|'+'|'.join(NUMBERS)+')'
COLOR=r'(?:#[a-f0-9]{6}|#[a-f0-9]{3}|'+'|'.join(sorted(COLORS,key=len,reverse=True))+')'
SHAPES={
    'TorusGeometry':r'rings?|torus|tori|hoops?',
    'SphereGeometry':r'spheres?|balls?|orbs?',
    'BoxGeometry':r'cubes?|box(?:es)?',
    'CylinderGeometry':r'cylinders?',
    'ConeGeometry':r'cones?',
    'OctahedronGeometry':r'octahedrons?|octahedra',
    'IcosahedronGeometry':r'icosahedrons?|icosahedra',
    'DodecahedronGeometry':r'dodecahedrons?|dodecahedra',
    'CapsuleGeometry':r'capsules?',
}
ROLES={
    'sky':r'sky|skies|backdrop|background',
    'floor':r'floor|ground|road|track|platforms?',
    'hero':r'hero|player|avatar|pilot|ship|robot|suit',
    'accent':r'accents?|(?:guide\s+)?rails?|trim|highlights?',
    'danger':r'barriers?|obstacles?|hazards?|enemies|enemy|drones?',
    'reward':r'crystals?|gems?|pickups?|coins?|collectibles?|tokens?',
    'gate':r'gates?',
    'target':r'targets?',
}
NOUN='|'.join('(?P<'+key+'>'+pattern+')' for key,pattern in {**SHAPES,**ROLES}.items())
MOD=r'(?:(?:small|large|tiny|bright|glowing|floating|spinning|orbital|rotating|luminous|neon|central|metallic|concentric|solid|outer|inner|low-poly|shiny)\s+){0,4}'
PHRASE=re.compile(r'(?<![\w.#-])(?:(?P<count>'+COUNT+r')\s+)?'+MOD+
    r'(?:(?P<color>'+COLOR+r')\s+)?'+MOD+'(?:'+NOUN+r')\b'
    r'(?:\s+(?:(?:is|are|in|to|should be|colored|coloured)\s+)?(?P<after>'+COLOR+r')\b(?!\s+(?:'+ '|'.join([*SHAPES.values(),*ROLES.values()])+r')\b))?')
NEGATED=re.compile(r"\b(?:not|no|without|avoid|never|instead of|rather than|don't|do not)(?:\s+(?:use|make|the|a|an))*$")

def rgb(word):
    if word in COLORS:return COLORS[word]
    return '#'+''.join(c*2 for c in word[1:]) if len(word)==4 else word

def parse(text):
    text=text.lower().replace('’',"'")
    items=[]
    for match in PHRASE.finditer(text):
        prefix=text[max(0,match.start()-64):match.start()].rstrip()
        if re.search(r'\bor$',prefix):continue
        # In a game, "avoid red barriers" describes play. "Avoid using red" directs art.
        if NEGATED.search(prefix) and not (match['danger'] and prefix.endswith('avoid')):continue
        key=next(k for k in (*SHAPES,*ROLES) if match[k])
        color=match['color'] or match['after']
        count=match['count']
        if count and re.search(r'\b(?:at least|at most|up to|about|more than|fewer than|around|or|between)$',prefix):
            count=None
        if not (color or count):continue
        if re.match(r'\s+or\b',text[match.end():match.end()+8]):continue
        n=int(count) if count and count.isdigit() else NUMBERS.get(count)
        if n is not None and not 1<=n<=100:n=None
        goal=bool(re.search(r'\b(?:collect|pick up|gather|destroy|hit|shoot|clear|pass)(?:\s+exactly)?$',prefix))
        items.append((key,n,rgb(color) if color else None,goal))
    return items

def fields(text,genre):
    options=defaultdict(set)
    for role,n,color,goal in parse(text):
        if role in SHAPES:continue
        if color:
            name={'target':'danger','gate':'accent'}.get(role,role)
            options[name].add(color)
        if n and ((genre=='platformer' and role=='reward') or
                  (genre=='runner' and role=='gate') or
                  (genre=='shooter' and role in ('target','danger') and goal)):
            options['goal'].add(n)
        if n and genre=='shooter' and role in ('target','danger') and not goal:
            options['population'].add(n)
    return {k:next(iter(v)) for k,v in options.items() if len(v)==1}

def shapes(text):
    result=[]
    for key,n,color,_ in parse(text):
        if key in SHAPES and (n or color):
            result.append(dict(geometry=key,count=n,color=color))
    return result

def apply_arcade(design,brief):
    for role,n,color,goal in parse(brief):
        if color and role in ('sky','floor'):design[role]=color
        if role not in ('reward','danger'):continue
        waves=[w for w in design['waves'] if (w['points']>0)==(role=='reward')]
        if len(waves)!=1:continue
        wave=waves[0]
        if color:wave['color']=color
        if n and goal and role=='reward':design['goal']=n*wave['points']
        elif n:wave['count']=n


def probe(requirements):
    """Inspect the first displayed frame before replay mutates the world."""
    return '''
    paint();
    {
      const frustum=new THREE.Frustum().setFromProjectionMatrix(
        new THREE.Matrix4().multiplyMatrices(g.camera.projectionMatrix,g.camera.matrixWorldInverse));
      const parts=[];
      g.scene.traverseVisible(o=>{
        if(!o.isMesh||!o.layers.test(g.camera.layers)||!frustum.intersectsObject(o))return;
        if(Math.abs(o.matrixWorld.determinant())<1e-12)return;
        const colors=[o.material].flat().filter(m=>m.visible&&m.opacity>0&&m.color&&m.colorWrite)
          .map(m=>'#'+m.color.getHexString());
        if(colors.length)parts.push({type:o.geometry.type,colors,mesh:o});
      });
      const checks='''+json.dumps(requirements,separators=(',',':'))+''';
      for(const type of new Set(checks.map(c=>c.geometry))){
        const group=checks.filter(c=>c.geometry===type);
        if(group.every(c=>c.count!==null)&&parts.filter(p=>p.type===type).length!==group.reduce((a,c)=>a+c.count,0))
          throw Error('Wrong number of visible primitives');
      }
      const tested=new Set();
      const original=capture();
      for(const {geometry,count,color} of checks){
        const matches=parts.filter(p=>p.type===geometry&&(!color||p.colors.includes(color)));
        if(count===null?!matches.length:matches.length!==count)throw Error('Geometry or material mismatch');
        // Bound extra GPU readbacks for dense scenes. Detect fully buried duplicates.
        for(const {mesh} of matches){
          if(tested.size>=12 || tested.has(mesh))continue;
          tested.add(mesh);
          mesh.visible=false;
          let hidden;
          try {hidden=capture(true)} finally {mesh.visible=true}
          if(hidden.every((v,i)=>v===original[i]))throw Error('Requested mesh hidden');
        }
      }
    }
    '''
