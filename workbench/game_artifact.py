"""Offline game artifacts. The model owns mechanics and art, the host owns the loop."""
import game_requirements
import json
import re
from pathlib import Path

ASSETS = Path(__file__).with_name("games")
BASE = """Write only JavaScript: function createGame(g) { ...; return function update(dt) { ... }; }
The host calls createGame once per restart, then update at 60Hz (dt seconds). No imports, HTML, external resources, DOM, timers, eval, requestAnimationFrame or listeners. Use a few local variables, arrays and loops. Never enumerate numbered fields. Use dt instead of clocks. Aim for 500-850 tokens. Use return dt=>{ ... }; not recursive functions.
g.x and g.y are LIVE input numbers -1..1 (right and down positive, from arrows/WASD or touch). g.action is true while Space or touch action is held. Use those inputs inside update. g.score(number) updates the HUD. g.end('short outcome') freezes play and offers restart. g.title('name','one line explaining controls and goal') sets the heading. Call it at setup.
Implement the actual requested mechanics. Clear player silhouette, contrasting targets, a restrained palette and depth. Give immediate input feedback, fair spawn positions, bounded movement, real collision and meaningful progression. Build a recognizable subject from a few related shapes. Match the promised controls to implemented actions. Never use wall-clock time or allocate a mesh per frame. No placeholder code. The host handles pause, restart, HUD and scaling."""
THREE = """Use the existing THREE scene. The camera and lights are set up. XZ ground plane x -7..7, z -4..4, +z is down. Use only these helpers for simple shapes and motion:
g.mesh(shape,color,x,y,z,w,h,d) creates and adds a THREE.Mesh, dimensions default to 1. Choose box, sphere, cylinder, cone, capsule, torus or dodecahedron. Use mesh.position and mesh.rotation. No allocation in update.
g.move(mesh,dt,speed) moves using live g.x,g.y in units per second and clamps bounds. g.hit(a,b,radius) checks two meshes on XZ. g.scatter(mesh,avoidMesh) places and returns a mesh away from another.
Example pattern:
const body=g.mesh('cone',0xffaa22,0,0,0,0.6,1,0.6);
const items=Array.from({length:6},()=>g.scatter(g.mesh('sphere',0x22aaff,0,0,0,.5),body));
return dt=>{g.move(body,dt,6);for(const item of items){item.rotation.y+=dt;if(g.hit(body,item,.8)){ /* implement effect */ }}};
Adapt mechanics to the brief. Use one loop per object type. Keep the camera fixed. Optional backdrop: g.scene.background=new THREE.Color(0x102030);"""
CANVAS = """g.ctx is the 2D canvas context with fixed coordinates 960 by 600. Clear and redraw the scene inside update. Use ctx.save/restore around local transforms and keep moving objects visible."""

def prompt(kind):
    if kind=='scene':
        return BASE.split('Implement the actual')[0]+THREE.split('g.move(')[0]+"""
Compose the requested interactive sculpture or scene. Frame one large focal group (roughly 7 units wide) at the origin, secondary forms, strong silhouette and contrasting background. Use g.scene.background=new THREE.Color(0x102030) with your own color. Additional shapes include octahedron, icosahedron and plane.
This renderer has no environment map. Use metalness below 0.45 for visible surface color. For moving scenes animate a visible child even when g.x and g.y are zero. Use a loop for repeated parts. The host already created root and added it to the scene. Attach every mesh to root with root.add(part). Do not redeclare root. Do not modify scene.fog. Put the input tilt on the parent and autonomous animation on its children. Update angles cumulatively, e.g.
return dt=>{root.rotation.y+=g.x*dt*2;root.rotation.x+=g.y*dt*2;part.rotation.z+=dt;};
Use let for mutable state, quote both title strings and keep the code concise."""
    return BASE+'\n'+(THREE if kind=='three' else CANVAS)

def looping(text):
    lines=[re.sub(r'\d+', '#', line.strip()) for line in text.splitlines()[:-1] if len(line.strip())>7]
    return any(len(lines)>=4*n and lines[-4*n:]==lines[-n:]*4 for n in range(1,5))


def generate(request,model,tok,runtime=None):
    from run import encode, generate as decode, mx
    from telemetry import file_stream, decode_monitor
    from specialist_output import decoded
    import arcade_design,action_design
    brief=request.get('_brief','')
    prior=request.get('_action_spec')
    picks=request.get('_plan',{}).get('mechanics',[])
    fresh=request['_game_script']=='three' and request.get('_new_game') and request.get('_retry',0)<2
    genre=prior['genre'] if prior else action_design.family(brief,picks) if fresh else None
    structured=genre or (fresh and arcade_design.eligible(brief) and 'collect' in picks)
    system=action_design.SYSTEM if genre else arcade_design.SYSTEM if structured else prompt(request['_game_script'])
    user=request['instruction']
    if genre:
        user=f'Design a {genre}. {brief}'
        if prior:
            system=action_design.EDIT
            user+='\nCurrent settings: '+json.dumps(prior)
        if request.get('_feedback'):user+='\nLast attempt: '+request['_feedback'][:380]
        if request.get('_retry'):user+='\nUse exact field names, plain hex colors and a supported theme.'
    elif structured:user=brief
    guidance=request.get('_guidance','')
    if genre:
        guidance='' if prior else request.get('_plan',{}).get('palette','')
    if request.get('_shapes'):
        guidance='\nUse the exact THREE geometry types, quantities and material RGB values specified in the request. Use loops for repeated meshes. Give each a distinct silhouette, spacing or tilt so it is visible in the first frame.'
    messages=[dict(role='system',content=system+guidance),
              dict(role='user',content=user)]
    opening='{' if prior else '{"title":"' if structured else "function createGame(g){\n  g.title('"
    if request['_game_script']=='scene':
        opening="function createGame(g){\n  const root=new THREE.Group();\n  g.scene.add(root);\n  g.title('"
    checkpoint=request.get('artifact_resume') or {}
    draft=checkpoint.get('text','')
    expected='design.json' if structured else 'game.js'
    if (checkpoint.get('name')==expected and draft.startswith(opening)
            and len(draft.encode())<=65536 and not request.get('_retry') and not prior):
        if len(encode(tok,messages))+len(tok.encode(draft,add_special_tokens=False))<3400:
            opening=draft
            if runtime:runtime.activity(request,'Resuming the saved game')
    prefix=encode(tok,messages)+tok.encode(opening,add_special_tokens=False)
    if len(prefix)>3400:
        raise ValueError('The game is too large for a safe rewrite. The previous version is unchanged.')
    monitor=file_stream('design.json' if structured else 'game.js',tok.decode,decode_monitor('Game · '+request['_game_script'],mx),opening)
    repeated=False
    def emit(ids):
        nonlocal repeated
        if monitor:monitor(ids)
        if structured and ids and '}' in tok.decode(ids[-1:]):
            try:
                json.JSONDecoder().raw_decode(opening+tok.decode(ids))
                return False
            except ValueError:
                pass
        if len(ids)%32==0 and looping(tok.decode(ids[-200:])):
            repeated=True
            return False
    from contextlib import nullcontext
    from game_code import activate
    use_code=not structured and runtime is not None and request.get('mode')!='0.6B local'
    use_art=bool(genre and not prior and not request.get("_retry") and runtime is not None and request.get('mode')!='0.6B local')
    with activate(runtime,art=use_art) if use_code or use_art else nullcontext(False) as enabled:
        if enabled:runtime.activity(request,'Game art LoRA · Composition' if use_art else 'Game code LoRA · JavaScript')
        row=decode(model,tok,messages,'stream',384 if genre else 2048,emit=emit,prompt_ids=prefix,
               temperature=.45 if request.get('_retry') else .22)
    text=opening+decoded(tok.decode(row['ids'])).strip()
    if structured:
        try:
            _,end=json.JSONDecoder().raw_decode(text)
            text=text[:end]
            return dict(answer=action_design.compile_design(text,genre,brief,prior,polish=not prior) if genre else arcade_design.compile_design(text,brief))
        except (KeyError,TypeError,ValueError) as exc:
            field=str(exc).strip("'")
            if field not in (*action_design.ART,*action_design.FIELDS,'title','speed','theme','goal','contrast'):
                field='JSON structure'
            return dict(answer='',truncated=True,design_error='Invalid '+field+'. Follow the field choices and types exactly.')
    return dict(answer=text,truncated=repeated or len(row['ids'])>=2048)

MARKER = '<script data-game="v1">'
THREE_TAG = '<script data-three="0.187.0">'
GAME = re.compile(r'(?i)\b(?:games?|playable|platformer|arcade|shooter|racer|endless runner|puzzler|side.scroller|3[ -]?d (?:runner|jumper)|side.scrolling runner|breakout)\b')
DEPTH = re.compile(r'(?i)\b(?:three[ .-]?js|3[ -]?d|webgl)\b')

def kind(text, source=''):
    if source:
        if MARKER not in source:return None
        if '<main data-scene>' in source:return 'scene'
        return 'three' if THREE_TAG in source else 'canvas'
    if GAME.search(text):return 'three' if DEPTH.search(text) else 'canvas'
    if re.search(r'(?i)\b(?:kinetic|interactive)\s+sculpture\b',text):return 'scene'
    if DEPTH.search(text):
        return 'three' if re.search(r'(?i)\b(?:runner|jumper)\b',text) else 'scene'

# For new scenes with a host-supplied root, fit a small subject once per reset.
# Preserve a model-authored camera and leave the game simulation untouched.
SCENE_FIT="""  if (g.camera.position.equals(new THREE.Vector3(0,8,14)) && g.camera.fov===50) {
    const bounds=new THREE.Box3().setFromObject(g.scene,true);
    const ball=bounds.getBoundingSphere(new THREE.Sphere());
    const extent=ball.radius+ball.center.length();
    if(!bounds.isEmpty() && extent>0 && Number.isFinite(extent)){
      const distance=extent/Math.sin(THREE.MathUtils.degToRad(g.camera.fov/2)) * 1.22;
      if(distance<g.camera.position.length())g.camera.position.setLength(Math.max(1,distance));
    }
  }
"""

def assemble(mode, script, probe=False, score_check=False, *, motion=False, controls=False, shapes=None):
    library=''
    if mode!='canvas':
        license=(ASSETS/'THREE-LICENSE.txt').read_text()
        library=THREE_TAG+'/*\n'+license+'*/\n'+(ASSETS/'three.min.js').read_text()+'</script>'
    page=(ASSETS/'stage.html').read_text()
    if mode=='scene':
        page=page.replace('<main>','<main data-scene>').replace('<aside>','<aside hidden>').replace(
            "reset();note.textContent='Press Play to start';","reset();run(true);")
        if script.startswith('function createGame(g){\n  const root=new THREE.Group();') and 'camera' not in script:
            page=page.replace('  tick();paint();',SCENE_FIT+'  tick();paint();',1)
    if probe:
        test=(ASSETS/'probe.js').read_text()
        if mode=='scene':
            if not controls:
                test=test.split('const random=')[0]+'const idle=replay(false);pause();'
            if motion:
                test+="""
if(idle.every(frame=>frame.every((v,j)=>v===idle[0][j])))
    throw Error('Expected autonomous motion');"""
        if shapes:
            test=test.replace('/*requirements*/',game_requirements.probe(shapes))
        page=page.replace('/*probe*/','const checkPoints='+('true' if score_check else 'false')+';'+test)
    return page.replace('<!--library-->',library).replace('/*logic*/',script)

def logic(source):
    return source.split(MARKER,1)[1].split('</script>',1)[0].strip()

def scene_properties(script):
    """Fix standalone setter statements emitted for Three.js properties."""
    def setter(match):
        obj,field,value=match.groups()
        if field=='background':
            return f'{obj}.background = new THREE.Color({value});'
        return f'{obj}.fog = new THREE.Fog({value}, 12, 40);'
    # THREE.Scene.fog defaults to null. Initialize before configuring its color.
    script=re.sub(r'(?m)^([ \t]*)((?:g\.)?scene)\.fog\.color\s*=(?!=)',
                  r'\1\2.fog??=new THREE.Fog(0xffffff,12,40);\n\1\2.fog.color=',script)
    return re.sub(r'(?m)^([ \t]*(?:g\.)?scene)\.(background|fogColor)\(([\w.$]+)\);[ \t]*$',setter,script)


def repair_hint(code,mode,flags):
    """Bounded hints after a real preview failure, never rewrite user source."""
    notes=['Preview failed: '+', '.join(sorted(flags))+'.']
    if 'error' in flags:
        if re.search(r'\bg\.title\(\s*[A-Za-z_$][\w$]*\s*,',code):
            notes.append('Use a quoted string for the first g.title argument.')
        fixed=set(re.findall(r'\bconst\s+([A-Za-z_$][\w$]*)\s*=',code))
        writes=set(re.findall(r'(?<![\w$.])([A-Za-z_$][\w$]*)\s*(?:[-+*/%]=|\+\+|--)',code))
        if fixed & writes:
            notes.append('Check const reassignment. Use let for mutable values: '+', '.join(sorted(fixed & writes)[:4])[:100]+'.')
    if mode=='scene':
        notes.append('Use += dt for motion and g.x/g.y on the parent group. Keep the subject framed.')
    else:
        notes.append('Return update(dt), use finite coordinates, draw immediately, check restart and respond to g.x/g.y or g.action.')
    return ' '.join(notes)


def build(request,chat,mode):
    from artifact_tool import script_syntax,MAX_SOURCE
    from html_checks import check,InvalidPage
    old=request.get('artifact')
    task=request['instruction']
    code=logic(old['source']) if old else ''
    if old and assemble(mode,code)!=old['source']:
        raise InvalidPage('The game shell changed outside Tackhammer. Edit the source directly to preserve those changes.')
    points=mode!='scene' and bool(re.search(r'(?i)\b(?:collect(?:s|ing)?|gather(?:s|ing)?|catch(?:es|ing)?|pick(?:s|ing)? up|earn points|score points)\b',task)) and not re.search(r'(?i)\b(?:no score|without (?:a )?score|no points|single|one (?:item|target))\b',task)
    import action_design
    motion=mode=='scene' and bool(re.search(r'(?i)\b(?:spinning|orbiting|rotating|animated|kinetic|auto.rotate|pulsating|revolving)\b',task)) and not re.search(r'(?i)\b(?:static|manual only|no animation|no automatic|no spinning)\b',task)
    controls=mode=='scene' and bool(re.search(r'(?i)\b(?:arrows?|keyboard|wasd)\b',task))
    shapes=game_requirements.shapes(task) if mode=='scene' else []
    prior=action_design.previous(code)
    original=code
    problem=''
    guidance={}
    for attempt in range(3):
        data=dict(request=task)
        if shapes:data['required_meshes']=shapes
        if points:data['test']='Repeated pickups must increase the HUD total twice. Initialize targets at setup and keep them reachable. Use a mutable running total.'
        if code and not prior:data['existing_script']=code
        if problem:data['repair']=problem
        reply=chat(dict(mode=request['mode'],instruction=json.dumps(data,ensure_ascii=False),
                        artifact_resume=request.get('artifact_resume') if not old and not attempt else None,
                        _game_script=mode,_retry=attempt,_interactive=request.get("_interactive",False),
                        _brief=task,_shapes=shapes,_feedback=problem,_plan=guidance,_action_spec=prior,_new_game=not old,network_allowed=False,history=[],root=''))
        code=re.sub(r'^\x60{3}(?:javascript|js)?\s*|\s*\x60{3}$','',reply.get('answer','').strip(),flags=re.I).strip()
        if mode!='canvas':code=scene_properties(code)
        if reply.get('truncated'):
            problem=reply.get('design_error') or 'Too long. Use a loop for repeating geometry. Return a smaller complete version under 800 tokens.'
            code=original
        elif re.search(r"(?<![\w.])(?!(?:g)\.)\w+\.mesh\s*\(",code):
            problem="Only g.mesh(shape,color,x,y,z,w,h,d) exists. Use a string shape. Rewrite from scratch."
            code=original
        elif (not re.search(r'\bfunction\s+createGame\s*\(',code) or
              re.search(r'(?i)</?script\b|\b(?:eval|Function|fetch|requestAnimationFrame|setInterval|setTimeout|import)\s*\(',code)
              or not script_syntax(code)):
            code=original
            problem='Return a syntactically complete createGame(g) function only. Use the provided update loop.'
        else:
            if request.get('_interactive'):
                from engine import activity
                activity(request,'Checking rendering and controls')
            page=assemble(mode,code)
            if len(page.encode())>MAX_SOURCE:raise InvalidPage('Game exceeds the artifact limit.')
            verify_score=points or action_design.previous(code) is not None
            flags=check(assemble(mode,code,probe=True,score_check=verify_score,motion=motion,controls=controls,shapes=shapes))
            if shapes and 'error' in flags and not check(assemble(mode,code,True,motion=motion,controls=controls)):
                problem='The rendered mesh count or material color is wrong. Match required_meshes exactly, using one visible mesh per requested shape. Preserve working motion and input.'
                continue
            if verify_score and 'error' in flags and not check(assemble(mode,code,probe=True)):
                problem='Input works but the playtest failed to score twice. Ensure targets are reachable and successful interactions increase the total. Simplify and use the provided helpers.'
                code=original
                continue
            if not flags and (not old or page!=old['source']):
                return dict(artifact=dict(format='html',title=old['title'] if old else task[:56],source=page),
                            route='Local artifacts',answer='Created an offline interactive page.')
            problem=repair_hint(code,mode,flags) if flags else 'Game did not change. Apply the requested edit.'
            if motion and flags:
                problem+=' The scene must visibly move without input. Animate a visible child every frame, independent of the user controls.'
            if not old and 'error' in flags:
                # Keep the diagnosis, discard the failed draft to avoid copying its errors.
                code=original
        if attempt==1:code=original
    raise InvalidPage(problem+' No changes saved.')
