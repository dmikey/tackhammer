function createGame(g){
  const spec=/*design*/;
  const {scene,camera}=g;
  const pi=Math.PI, clamp=THREE.MathUtils.clamp;
  const runner=spec.genre==='runner', platformer=spec.genre==='platformer';
  const blend=(a,b,n)=>'#'+new THREE.Color(a).lerp(new THREE.Color(b),n).getHexString();
  const ink=blend(spec.floor,'#101525',.8);
  const shade=blend(spec.floor,'#111729',.45);
  const trim=blend(blend(spec.floor,spec.accent,.64),'#ffffff',.055);
  const bright=blend(spec.accent,'#ffffff',.55);
  const mesh=(parent,...args)=>{
    const object=g.mesh(...args);
    const color=args[1];
    if(color===spec.accent||color===spec.danger){
      object.material.emissive.set(color);
      object.material.emissiveIntensity=.42;
    }
    if(parent)parent.add(object);
    return object;
  };
  const group=(parent=scene)=>{
    const object=new THREE.Group();
    parent.add(object);
    return object;
  };

  const sky=document.createElement('canvas');
  sky.width=1024;sky.height=640;
  const ctx=sky.getContext('2d');
  const orbit=spec.genre==='shooter' && spec.theme==='cosmos';
  // Paint distant scenery once. Replays reuse the same composition without
  // consuming the simulation's random stream.
  const landscape=spec.landscape||({forest:'canopy',industrial:'city',ocean:'islands',cosmos:'nebula'})[spec.theme];
  const lighting=spec.lighting||(landscape==='nebula'?'night':'dusk');
  const night=lighting==='night',day=lighting==='noon';
  const warm=lighting==='dawn'?'#ffba80':lighting==='dusk'?'#ff8683':day?'#b4efff':spec.accent;
  const high=blend(spec.sky,day?'#469bde':'#080d29',day?.55:.68);
  const low=blend(spec.sky,warm,night?.21:.65);
  const horizon=runner?304:388;
  const glowX=({left:209,center:512,right:823})[spec.focal]||(runner?340:800);
  const glowY=orbit?165:horizon-109;
  const motif=spec.motif||(night?'rings':'sun');
  const light=blend(warm,'#fffbe2',night?.36:.72);
  const gradient=ctx.createLinearGradient(0,0,0,640);
  gradient.addColorStop(0,high);
  gradient.addColorStop(horizon/640,low);
  gradient.addColorStop(1,ink);
  ctx.fillStyle=gradient;
  ctx.fillRect(0,0,1024,640);
  function disc(x,y,r,tint){
    ctx.fillStyle=tint;ctx.beginPath();ctx.arc(x,y,r,0,2*pi);ctx.fill();
  }
  function haze(x,y,r,tint){
    const halo=ctx.createRadialGradient(x,y,0,x,y,r);
    halo.addColorStop(0,tint+'75');halo.addColorStop(1,tint+'00');
    ctx.fillStyle=halo;ctx.fillRect(x-r,y-r,r*2,r*2);
  }
  let seed=73;
  for(const c of spec.title)seed=Math.imul(seed,31)+c.charCodeAt(0);
  function noise(){seed=(Math.imul(seed,1664525)+1013904223)>>>0;return seed/4294967296;}
  if(landscape==='nebula'){
    for(let i=0;i<15;i++)haze(i*78,480-i*25+noise()*140,75+noise()*128,i%2?spec.sky:spec.accent);
  }
  if(night||landscape==='nebula'){
    for(let i=0;i<460;i++){
      const x=noise()*1024,y=noise()*640;
      ctx.fillStyle=i%5?'#ffffff68':bright;
      ctx.fillRect(x,y,1+noise(),1.6);
      if(i%29===0){ctx.fillRect(x-3,y,7,1);ctx.fillRect(x,y-3,1,7);}
    }
  }
  haze(glowX,glowY,208,light);
  if(motif!=='clouds'){
    disc(glowX,glowY,62,light);
    if(motif==='crescent')disc(glowX+22,glowY-12,58,high);
    if(motif==='halo')disc(glowX,glowY,55,low);
    if(motif==='rings'){
      for(let i=0;i<440;i++){
        const a=2*pi*i/440;
        if(Math.sin(a)<0&&Math.abs(Math.cos(a))<.54)continue;
        ctx.fillStyle=bright+'bc';
        ctx.fillRect(glowX+110*Math.cos(a),glowY+18*Math.sin(a)-28*Math.cos(a),3,6);
      }
    }
  }
  if(motif==='clouds'||day){
    for(let i=0;i<10;i++){
      const x=noise()*1024,y=40+noise()*225;
      const width=54+noise()*106;
      const tint=blend(high,'#ffffff',.65+noise()*.28);
      ctx.fillStyle=tint;ctx.beginPath();ctx.moveTo(x,y);
      for(let j=0;j<=14;j++){
        const height=Math.sin(j*pi/14)*(13+noise()*26);
        ctx.lineTo(x+j*width/14,y-height);
      }
      ctx.fill();ctx.fillRect(x+width*.16,y+3,width*.55,2);
    }
  }
  for(let layer=0;landscape!=='nebula'&&layer<3;layer++){
    const tint=blend(low,ink,.48+layer*.24);
    const base=horizon+layer*49;
    const stride=landscape==='peaks'?91:32;
    for(let x=0;x<1024;x+=stride){
      const y=base+Math.sin(x/96+layer)*25-noise()*65;
      ctx.fillStyle=tint;
      if(landscape==='city'){
        ctx.fillRect(x,y,33,640-y);
        ctx.fillRect(x+8,y-13,12,14);
        if(noise()<.45)ctx.fillRect(x+11,y-52,2,44);
        ctx.fillStyle=light+'aa';
        for(let k=0;k<24;k++)if(noise()<.32)ctx.fillRect(x+4+k%4*7,y+8+Math.floor(k/4)*10,3,4);
      }else if(landscape==='islands'){
        if(noise()<.32)disc(x,base+35,30+noise()*45,tint);
      }else{
        const span=stride*1.6;
        ctx.beginPath();ctx.moveTo(x-span,base+90);
        ctx.lineTo(x,y);ctx.lineTo(x+span,base+90);ctx.fill();
        if(landscape==='peaks'){
          ctx.fillStyle=light+'5a';ctx.beginPath();ctx.moveTo(x,y);
          ctx.lineTo(x+span*.46,y+(base+90-y)*.46);ctx.lineTo(x+7,y+29);ctx.fill();
        }
      }
    }
    ctx.fillStyle=tint;ctx.fillRect(0,base+88,1024,640);
  }
  if(landscape==='islands'){
    ctx.fillStyle=blend(spec.sky,'#028999',.32);ctx.fillRect(0,horizon+38,1024,256);
    for(let i=0;i<280;i++){
      ctx.fillStyle=i%3?light+'62':spec.accent+'84';
      ctx.fillRect(i%3?glowX+(noise()-.5)*162:noise()*1024,horizon+40+noise()*203,noise()*49,2);
    }
  }
  g.lights[0].position.set(glowX<512?-6:6,day?11:6,5);
  g.lights[0].color.set(blend(light,'#ffffff',.63));
  const rim=new THREE.DirectionalLight(bright,1.85);
  rim.position.set(-g.lights[0].position.x,3,-6);scene.add(rim);
  const ui=blend(spec.accent,'#ffffff',.45);
  document.querySelector('#play').style.background=ui;
  document.querySelector('aside').style.color=ui;
  document.querySelector('body').style.background='linear-gradient(150deg,'+ink+',#080b13)';
  scene.background=new THREE.CanvasTexture(sky);
  scene.background.colorSpace=THREE.SRGBColorSpace;
  scene.fog=new THREE.FogExp2(blend(spec.sky,ink,.2),runner?.026:.018);

  function landmark(parent,x,y,z,size,type){
    const item=group(parent);
    item.position.set(x,y,z);
    const tint=type%2?blend(shade,spec.accent,.18):trim;
    if(spec.theme==='forest'){
      mesh(item,'cylinder',ink,0,.44,0,.26,.9,.26);
      mesh(item,'cone',tint,0,1.19,0,1.35,1.85,1.35);
      mesh(item,'cone',trim,0,1.82,0,.87,1.36,.87);
    }else if(spec.theme==='industrial'){
      mesh(item,'box',shade,0,.56,0,.92,1.12,.74);
      mesh(item,'cylinder',ink,.17,1.24,0,.38,1.36,.38);
      mesh(item,'cylinder',tint,.17,1.88,0,.44,.15,.44);
      mesh(item,'box',spec.accent,0,.7,.381,.52,.09,.025);
    }else if(spec.theme==='ocean'){
      for(let i=-1;i<=1;i++){
        const arm=mesh(item,'cone',i===0?tint:shade,i*.34,.62+(.35*(i===0)),0,.36,1.38+(.64*(i===0)),.4);
        arm.rotation.z=-i*.36;
      }
      mesh(item,'dodecahedron',trim,.15,.13,.25,1.1,.35,.68);
    }else{
      const rock=mesh(item,'dodecahedron',tint,0,.67,0,1.16,1.4,1.13);
      rock.rotation.set(.4,type*.71,.36);
      mesh(item,'octahedron',spec.accent,.42,1.26,0,.29,1.15,.32).rotation.z=-.42;
    }
    item.scale.setScalar(size);
    return item;
  }

  function crystal(parent,x,y,z,size=.62){
    const item=group(parent);
    item.position.set(x,y,z);
    mesh(item,'octahedron',spec.reward??spec.accent,0,0,0,size,size*1.35,size);
    mesh(item,'octahedron',bright,0,.08,size*.14,size*.43,size*.68,size*.42);
    return item;
  }

  function pilot(){
    const item=group();
    mesh(item,'capsule',spec.hero,0,.66,0,1.1,1.1,1);
    mesh(item,'sphere',spec.hero,0,1.32,.015,.77,.74,.72);
    mesh(item,'sphere',ink,0,1.37,.26,.64,.36,.28);
    mesh(item,'box',bright,0,1.37,.401,.28,.058,.035);
    mesh(item,'box',trim,0,.75,-.33,.56,.58,.35);
    const legs=[], arms=[];
    for(const side of [-1,1]){
      const boot=group(item);
      boot.position.set(side*.24,.43,0);
      mesh(boot,'box',ink,0,-.19,.055,.31,.47,.44);
      mesh(boot,'box',bright,0,-.37,.145,.30,.08,.28);
      legs.push(boot);
      const arm=mesh(item,'capsule',spec.hero,side*.46,.74,0,.43,.68,.45);
      arm.rotation.z=side*.2;
      arms.push(arm);
    }
    return {item,legs,arms};
  }

  function ship(enemy){
    const item=group(), shell=enemy?spec.danger:spec.hero;
    const prow=mesh(item,'cone',shell,0,.12,-.08,enemy?1.15:.98,1.66,.59);
    prow.rotation.x=-pi/2;
    mesh(item,'sphere',enemy?bright:ink,0,.23,-.15,.55,.38,.69);
    for(const side of [-1,1]){
      const wing=mesh(item,'box',shell,side*.56,.025,.15,.9,.13,.56);
      wing.rotation.y=side*.37;
      mesh(item,'box',trim,side*.85,.09,.24,.23,.22,.78);
      mesh(item,'box',bright,side*.85,.1,.63,.13,.11,.12);
    }
    mesh(item,'sphere',spec.accent,0,.11,.66,.39,.18,.25);
    if(enemy)item.rotation.y=pi;
    return item;
  }

  const section=document.querySelector('section');
  let hud=section.querySelector('[data-game-hud]');
  if(!hud){
    hud=document.createElement('div');
    hud.dataset.gameHud='';
    hud.style.cssText='position:absolute;top:clamp(8px,2%,18px);left:clamp(8px,2%,18px);min-width:clamp(100px,17%,160px);padding:8px 11px;background:#0b1327d9;border:1px solid #ffffff3b;border-radius:9px;color:#fff;font:600 clamp(10px,1.6vw,13px) system-ui;pointer-events:none';
    hud.append(document.createElement('div'),document.createElement('div'));
    section.append(hud);
  }
  const [readout,track]=hud.children;
  track.style.cssText='height:3px;background:#ffffff30;margin-top:6px;border-radius:2px;overflow:hidden';
  const fill=document.createElement('div');
  fill.style.cssText='height:100%;background:'+spec.accent;
  track.replaceChildren(fill);
  const objective=runner?'Gates':platformer?'Crystals':'Targets';
  let points=0,lives=3,time=0,invulnerable=0;
  const endless=runner && spec.endless===true;
  function tally(){return endless?String(points):points+'/'+spec.goal;}
  function status(){
    readout.textContent=objective+' '+tally()+'   ·   '+('●'.repeat(lives)+'○'.repeat(3-lives));
    fill.style.width=100*(endless?points%spec.goal:points)/spec.goal+'%';
    g.score(points);
  }
  status();

  const bursts=[bright,spec.danger].map(color=>({
    next:0,
    particles:Array.from({length:16},()=>{
      const item=mesh(scene,'octahedron',color,0,0,0,.12);
      item.visible=false;
      return {item,dx:0,dy:0,dz:0,left:0};
    })
  }));
  const particles=bursts.flatMap(burst=>burst.particles);
  function burst(x,y,z,hit=false){
    const pool=bursts[Number(hit)];
    for(let i=0;i<8;i++){
      const p=pool.particles[pool.next++%pool.particles.length],angle=i*pi/4;
      p.item.position.set(x,y,z);
      p.item.visible=true;
      p.dx=Math.cos(angle)*2.7;p.dz=Math.sin(angle)*2.7;p.dy=1.5+i%3;
      p.left=.36+i%2*.13;
      p.item.scale.setScalar(hit?.21:.14);
    }
  }
  function gain(x,y,z){
    points++;
    burst(x,y,z);
    status();
    if(!endless&&points===spec.goal)g.end(objective+' complete · '+points+'/'+spec.goal);
  }
  function damage(x,y,z){
    if(invulnerable>0)return false;
    lives--;
    invulnerable=1.15;
    burst(x,y,z,true);
    status();
    if(!lives)g.end('Run ended · '+tally()+' '+objective.toLowerCase());
    return true;
  }

  function runnerGame(){
    g.title(spec.title,'Steer between barriers · ↑ or Space jumps · ↓ slides · '+(endless?'Endless run':'Clear '+spec.goal+' gates'));
    camera.fov=51;camera.updateProjectionMatrix();
    camera.position.set(0,6.2,10);camera.lookAt(0,1,-8);
    const {item:hero,legs,arms}=pilot();
    hero.rotation.y=pi;
    hero.position.z=1.7;
    const shadow=mesh(scene,'cylinder',ink,0,.015,1.7,.95,.025,.65);
    const landing=contactRing(trim), cleared=contactRing(spec.accent);
    mesh(scene,'box',shade,0,-.35,-34,18,.4,100);
    mesh(scene,'box',spec.floor,0,-.22,-34,9,.44,100);
    for(const side of [-1,1]){
      mesh(scene,'box',trim,side*4.57,-.04,-34,.24,.21,100);
      mesh(scene,'box',spec.accent,side*4.62,.075,-34,.052,.035,100);
    }
    const road=Array.from({length:12},(_,i)=>{
      const segment=group();
      segment.position.z=9-i*7;
      for(const lane of [-1.43,1.43])mesh(segment,'box',trim,lane,.018,0,.045,.025,2.2);
      for(const side of [-1,1])landmark(segment,side*(6+i%3),-.09,-.7,1.05+(i%4)*.46,i);
      return segment;
    });
    const rows=Array.from({length:7},(_,i)=>{
      const gate=group();
      gate.position.z=-8-i*9;
      const lane=(i+2)%3-1, kind=i%3;
      for(const side of [-1,1]){
        mesh(gate,'box',shade,side*4.09,.55,0,.28,1.1,.45);
        mesh(gate,'box',spec.accent,side*4.09,1.1,0,.28,.13,.45);
      }
      mesh(gate,'box',trim,0,.03,0,8,.038,.13);
      const obstacle=group(gate);
      obstacle.position.x=lane*2.8;
      if(kind===1){
        mesh(obstacle,'box',ink,0,1.37,0,1.9,.96,.54);
        mesh(obstacle,'box',spec.danger,0,1.49,.29,1.8,.19,.05);
        for(const side of [-1,1])mesh(obstacle,'box',spec.danger,side*.89,.71,0,.12,1.41,.45);
      }else{
        mesh(obstacle,'box',spec.danger,0,.38,0,1.84,.74,.62);
        for(const side of [-1,0,1])mesh(obstacle,'box',ink,side*.49,.42,.327,.18,.6,.05).rotation.z=-.37;
      }
      const marker=crystal(gate,((i+1)%3-1)*2.8,.75,0,.4);
      return {gate,marker,obstacle,kind,scored:false};
    });
    let lift=0,velocity=0,wasJump=false,jumpBuffer=0,steerSpeed=0,stridePhase=0,squash=0;
    return dt=>{
      const jump=g.action||g.y<0;
      jumpBuffer=jump&&!wasJump?.135:Math.max(0,jumpBuffer-dt);
      wasJump=jump;
      const airborne=lift>0;
      if(!airborne&&jumpBuffer>0){velocity=8.6;jumpBuffer=0}
      velocity-=20.5*dt;
      lift=Math.max(0,lift+velocity*dt);
      if(!lift)velocity=0;
      steerSpeed+=(g.x*spec.speed-steerSpeed)*(1-Math.exp(-29*dt));
      hero.position.x=clamp(hero.position.x+steerSpeed*dt,-3.7,3.7);
      hero.position.y=lift;
      const slide=g.y>0&&lift===0;
      squash=Math.max(0,squash-7*dt);
      if(airborne&&!lift){landing.trigger(hero.position.x,.045,hero.position.z);squash=.22}
      const height=slide?.46:1-squash;
      hero.scale.y+=(height-hero.scale.y)*(1-Math.exp(-26*dt));
      hero.rotation.z=-steerSpeed/spec.speed*.16;
      const pitch=lift>0?velocity*.021:0;
      hero.rotation.x+=(pitch-hero.rotation.x)*.12;
      const speed=5+spec.speed*.62+Math.min(points,40)*.07;
      stridePhase+=speed*2.1*dt;
      const stride=lift||slide?.13:Math.sin(stridePhase)*.66;
      legs.forEach((leg,i)=>leg.rotation.x=stride*(i?1:-1));
      arms.forEach((arm,i)=>arm.rotation.x=-stride*(i?1:-1));
      shadow.position.x=hero.position.x;
      shadow.scale.set(.95-lift*.13,.025,.65-lift*.12);
      camera.position.x+=(hero.position.x*.24-camera.position.x)*(1-Math.exp(-5*dt));
      camera.lookAt(camera.position.x*.62,1,-8);
      landing.update(dt);
      cleared.update(dt);
      for(const segment of road){
        segment.position.z+=speed*dt;
        if(segment.position.z>13)segment.position.z-=84;
      }
      for(const row of rows){
        const {gate,marker,obstacle,kind}=row;
        gate.position.z+=speed*dt;
        marker.rotation.y=time*3;
        marker.position.y=.68+.16*Math.sin(time*4);
        if(!row.scored&&gate.position.z>=hero.position.z){
          row.scored=true;
          const blocked=Math.abs(hero.position.x-obstacle.position.x)<1.03;
          if(blocked&&(kind===1?!slide:lift<.55)){
            damage(hero.position.x,hero.position.y+.7,hero.position.z);
            if(!lives)return;
            continue;
          }
          cleared.trigger(hero.position.x,.051,hero.position.z,1.4);
          gain(hero.position.x,.38,hero.position.z);
          if(!endless&&points===spec.goal)return;
        }
        if(gate.position.z>12){
          gate.position.z-=rows.length*9;
          obstacle.position.x=2.8*(Math.floor(Math.random()*3)-1);
          marker.position.x=obstacle.position.x<0?2.8:-2.8;
          row.scored=false;
        }
      }
      hero.visible=invulnerable<=0||Math.floor(time*22)%2===0;
    };
  }

  function platformGame(){
    g.title(spec.title,'Move left or right · ↑ or Space jumps · Collect '+spec.goal+' crystals');
    camera.fov=40;camera.updateProjectionMatrix();
    const {item:hero,legs,arms}=pilot();
    const landing=contactRing(trim), collected=contactRing(spec.accent);
    const shadow=mesh(scene,'cylinder',ink,0,.025,0,.82,.018,.56);
    const ledges=[];
    const elevations=[0,.52,1.17,.66,1.37,.95,.32];
    let edge=-4,safe=0,velocity=0,grounded=true,wasJump=false,face=1;
    let jumpBuffer=0,coyote=0,steerSpeed=0,cameraX=2.2,squash=0;
    for(let i=0;i<=spec.goal;i++){
      const width=i===0?7.6:3.15+(i%4)*.17;
      const top=elevations[i%elevations.length];
      const center=edge+width/2;
      const item=group();
      item.position.set(center,top,0);
      mesh(item,'box',spec.floor,0,-.38,0,width,.76,2.7);
      // The walking surface should retain the floor color even when
      // the user chooses matching reward and accent colors.
      mesh(item,'box',spec.floor,0,-.075,0,width,.16,2.79);
      mesh(item,'box',shade,0,-.94,0,width*.76,.42,2.05);
      mesh(item,'box',spec.accent,0,-.12,1.417,width*.8,.065,.055);
      landmark(item,i%2?1:-width*.32,.02,-.95,.57+(i%3)*.18,i);
      const prizes=i===0?[.98,1.95].slice(0,spec.goal):i<spec.goal-1?[center]:[];
      ledges.push({left:edge,right:edge+width,top,item,prizes:prizes.map(x=>{
        const object=crystal(item,x-center,.66,.16,.58);
        return {x,object};
      })});
      edge+=width+1.25+(i%4)*.18;
    }
    const scenery=Array.from({length:18},(_,i)=>
      landmark(scene,i*4-14,-2.5+(i%4)*.24,-6-(i%3)*1.7,1.35+(i%5)*.47,i));
    function frameCamera(){
      const x=hero.position.x;
      camera.position.set(cameraX,5.9,11.8);
      camera.lookAt(cameraX,.94,0);
      scenery.forEach((item,i)=>{
        const original=i*4-14;
        item.position.x=original+72*Math.max(0,Math.ceil((x-original-23)/72));
      });
    }
    frameCamera();
    return dt=>{
      const p=hero.position,prevY=p.y;
      const jump=g.action||g.y<0;
      jumpBuffer=jump&&!wasJump?.14:Math.max(0,jumpBuffer-dt);
      wasJump=jump;
      coyote=grounded?.105:Math.max(0,coyote-dt);
      const onGround=grounded;
      if(jumpBuffer>0&&coyote>0){velocity=9.3;grounded=false;jumpBuffer=0;coyote=0}
      if(g.x)face=g.x;
      steerSpeed+=(g.x*spec.speed-steerSpeed)*(1-Math.exp(-(g.x?32:42)*dt));
      p.x=clamp(p.x+steerSpeed*dt,-3.5,edge);
      velocity-=21*dt;p.y+=velocity*dt;
      grounded=false;
      let shadowTop=-Infinity;
      for(const [i,ledge] of ledges.entries()){
        ledge.item.visible=Math.abs(ledge.item.position.x-p.x)<34;
        if(!ledge.item.visible)continue;
        if(p.x>=ledge.left-.19&&p.x<=ledge.right+.19){
          if(velocity<=0&&prevY>=ledge.top-.001&&p.y<=ledge.top){
            if(!onGround&&velocity<-2.25){landing.trigger(p.x,ledge.top+.033,0);squash=.22}
            p.y=ledge.top;velocity=0;grounded=true;safe=i;
          }
          if(p.y>=ledge.top)shadowTop=Math.max(shadowTop,ledge.top);
        }
        for(const prize of ledge.prizes){
          const {object,x}=prize;
          if(!object.visible)continue;
          object.rotation.y=time*2.5;
          object.position.y=.62+.13*Math.sin(time*4+i);
          if(Math.abs(p.x-x)<.72&&Math.abs(p.y+.61-ledge.top-object.position.y)<.76){
            object.visible=false;collected.trigger(x,ledge.top+.044,.22,1.25);gain(x,ledge.top+.65,.32);
            if(points===spec.goal)return;
          }
        }
      }
      if(p.y<-4.6){
        damage(p.x,0,0);
        const {left,right,top}=ledges[safe];
        p.set((left+right)/2,top,0);velocity=0;grounded=true;
        steerSpeed=0;jumpBuffer=0;coyote=0;cameraX=p.x+2.2;
        shadowTop=top;
        landing.trigger(p.x,top+.035,0,1.4);
      }
      shadow.visible=Number.isFinite(shadowTop)&&p.y-shadowTop<3.3;
      if(shadow.visible){
        shadow.position.set(p.x,shadowTop+.021,0);
        const size=clamp(1-(p.y-shadowTop)*.21,.48,1);
        shadow.scale.set(.82*size,.018,.56*size);
      }
      squash=Math.max(0,squash-6*dt);
      hero.scale.set(1+squash*.34,1-squash+(grounded?0:Math.max(0,velocity)*.009),1+squash*.2);
      const stride=grounded?Math.sin(time*15)*steerSpeed/spec.speed*.63:.34;
      hero.rotation.y+=(face*.57-hero.rotation.y)*(1-Math.exp(-14*dt));
      legs.forEach((leg,i)=>leg.rotation.x=stride*(i?1:-1));
      arms.forEach((arm,i)=>arm.rotation.x=-stride*(i?1:-1));
      hero.visible=invulnerable<=0||Math.floor(time*22)%2===0;
      cameraX+=(p.x+2.2+steerSpeed*.17-cameraX)*(1-Math.exp(-8*dt));
      landing.update(dt);collected.update(dt);
      frameCamera();
    };
  }

  function shooterGame(){
    g.title(spec.title,'Fly with arrows or WASD · Hold Space to fire · Destroy '+spec.goal+' targets');
    camera.fov=47;camera.updateProjectionMatrix();
    camera.position.set(0,19,13);camera.lookAt(0,0,-2.6);
    const hero=ship(false);
    hero.position.set(0,.82,3.5);
    const thrusters=[-.85,.85].map(x=>mesh(hero,'cone',spec.accent,x,.105,.79,.16,.36,.16));
    thrusters.forEach(flame=>flame.rotation.x=pi/2);
    const flash=mesh(hero,'octahedron',bright,0,.12,-.92,.24,.24,.42);
    flash.visible=false;
    const impact=contactRing(spec.accent);
    if(!orbit){
      mesh(scene,'box',shade,0,-.36,-11,35,.5,68);
      mesh(scene,'box',spec.floor,0,-.13,-11,15,.27,68);
    }
    for(const side of [-1,1])mesh(scene,'box',trim,side*7.6,.04,-11,.25,.1,68);
    const terrain=Array.from({length:10},(_,i)=>{
      const item=group();item.position.z=8-i*4;
      for(const side of [-1,1]){
        if(!orbit)mesh(item,'box',trim,side*3.8,.022,0,5.5,.032,.075);
        mesh(item,'box',spec.accent,side*7.6,.105,0,.14,.09,1.1);
        landmark(item,side*(8.6+i%3),0,1,.94+(i%4)*.38,i);
      }
      return item;
    });
    const drones=Array.from({length:spec.population??7},(_,i)=>{
      const item=ship(true), marker=mesh(scene,'torus',spec.danger,0,.09,0,1.5,1.5,.35);
      marker.rotation.x=-pi/2;
      if(spec.population){
        const columns=Math.min(4,Math.ceil(Math.sqrt(spec.population)));
        const row=Math.floor(i/columns);
        const width=Math.min(columns,spec.population-row*columns);
        const x=(i%columns-(width-1)/2)*3.3;
        return {item,marker,targetX:x,z:-4-row*2.6,phase:row*pi};
      }
      return {item,marker,targetX:[0,2.3,-2.4,5,-5,2.9,-3.7][i],z:-7-i*4.6,phase:i*2.4};
    });
    function recycle(drone){
      drone.z=-23-Math.random()*8;
      drone.targetX=(Math.random()-.5)*12;
      drone.item.visible=false;
      drone.marker.visible=false;
    }
    const rounds=Array.from({length:18},()=>{
      const item=group();
      mesh(item,'box',spec.accent,0,0,.19,.15,.15,.72);
      mesh(item,'box',bright,0,.015,-.12,.09,.13,.57);
      item.visible=false;
      return {item,dx:0};
    });
    let cooldown=0,nextRound=0,steerX=0,steerZ=0,muzzle=0;
    return dt=>{
      const p=hero.position;
      const move=spec.speed*1.04/Math.max(1,Math.hypot(g.x,g.y));
      const response=1-Math.exp(-18*dt);
      steerX+=(g.x*move-steerX)*response;
      steerZ+=(g.y*move-steerZ)*response;
      p.x=clamp(p.x+steerX*dt,-6.6,6.6);p.z=clamp(p.z+steerZ*dt,-4.7,6.4);
      p.y=.77+.08*Math.sin(time*7);
      hero.rotation.z+=(steerX/spec.speed*-.32-hero.rotation.z)*response;
      hero.rotation.x+=(steerZ/spec.speed*.15-hero.rotation.x)*response;
      thrusters.forEach((flame,i)=>flame.scale.y=.29+Math.max(0,-steerZ)*.038+.095*Math.sin(time*37+i));
      muzzle=Math.max(0,muzzle-dt);
      flash.visible=muzzle>0;
      flash.rotation.z=time*22;
      camera.position.x+=(p.x*.12-camera.position.x)*response;
      camera.lookAt(camera.position.x*.67,0,-2.6);
      impact.update(dt);
      cooldown-=dt;
      for(const item of terrain){
        item.position.z+=dt*5.2;
        if(item.position.z>10)item.position.z-=terrain.length*4;
      }
      const droneSpeed=3.4+spec.speed*.14+points*.055;
      for(const drone of drones){
        drone.z+=dt*droneSpeed;
        if(drone.z>8)recycle(drone);
        const x=drone.targetX+1.18*Math.sin(time*1.35+drone.phase);
        drone.item.position.set(x,.67+.11*Math.sin(time*4+drone.phase),drone.z);
        drone.marker.position.set(x,.065,drone.z);
        drone.item.visible=true;
        drone.marker.visible=true;
        const markerSize=1.42+.12*Math.sin(time*6+drone.phase);
        drone.marker.scale.set(markerSize,markerSize,.35);
        drone.item.rotation.z=.13*Math.cos(time*1.35+drone.phase);
        if(Math.hypot(p.x-x,p.z-drone.z)<1.02&&damage(p.x,.9,p.z)){
          if(!lives)return;
          recycle(drone);
        }
      }
      if(g.action&&cooldown<=0){
        const round=rounds[nextRound++%rounds.length];
        round.item.visible=true;
        round.item.position.set(p.x,.75,p.z-.85);
        cooldown=.135;
        muzzle=.055;
        flash.visible=true;
        let aimX=p.x,flight=1,best=5;
        for(const drone of drones){
          if(!drone.item.visible)continue;
          const depth=p.z-.85-drone.z;
          if(depth<.2)continue;
          const meet=depth/(23+droneSpeed);
          const nextX=drone.targetX+1.18*Math.sin((time+meet)*1.35+drone.phase);
          const distance=Math.abs(nextX-p.x)+depth*.17;
          if(distance<best){aimX=nextX;flight=meet;best=distance}
        }
        round.dx=clamp((aimX-p.x)/flight,-6.8,6.8);
        round.item.rotation.y=-Math.atan2(round.dx,23);
      }
      for(const round of rounds){
        if(!round.item.visible)continue;
        const shot=round.item.position, dx=round.dx*dt,dz=-23*dt;
        const length=dx*dx+dz*dz;
        let hit=null,nearest=Infinity;
        for(const drone of drones){
          if(!drone.item.visible)continue;
          const {x,z}=drone.item.position;
          const ox=shot.x-x,oz=shot.z-z;
          const projection=ox*dx+oz*dz;
          const outside=ox*ox+oz*oz-.91*.91;
          const discriminant=projection*projection-length*outside;
          const entry=outside<=0?0:discriminant>=0?(-projection-Math.sqrt(discriminant))/length:Infinity;
          if(entry>=0&&entry<=1&&entry<nearest){hit=drone;nearest=entry}
        }
        if(hit){
          round.item.visible=false;
          const {x,z}=hit.item.position;
          impact.trigger(x,.09,z,1.8);
          gain(x,.9,z);
          if(points===spec.goal)return;
          recycle(hit);
        }else{
          shot.x+=dx;shot.z+=dz;
          if(shot.z<-35)round.item.visible=false;
        }
      }
      hero.visible=invulnerable<=0||Math.floor(time*22)%2===0;
    };
  }

  function contactRing(color){
    const ring=mesh(scene,'torus',color,0,0,0,.5,.5,.07);
    ring.rotation.x=-pi/2;
    ring.material=ring.material.clone();
    ring.material.transparent=true;
    ring.material.depthWrite=false;
    ring.material.emissive.set(color);
    ring.material.emissiveIntensity=.45;
    ring.visible=false;
    let age=1,strength=1;
    return {
      trigger(x,y,z,size=1){
        age=0;strength=size;
        ring.position.set(x,y,z);
        ring.scale.set(.6*strength,.6*strength,.095);
        ring.material.opacity=.78;
        ring.visible=true;
      },
      update(dt){
        if(!ring.visible)return;
        age=Math.min(1,age+dt*3.8);
        const size=(.6+age*1.8)*strength;
        ring.scale.set(size,size,.095);
        ring.material.opacity=(1-age)**2*.78;
        ring.visible=age<1;
      }
    };
  }

  const update=runner?runnerGame():platformer?platformGame():shooterGame();
  return dt=>{
    time+=dt;invulnerable-=dt;
    update(dt);
    for(const p of particles){
      if(p.left<=0)continue;
      p.left-=dt;
      p.item.position.x+=p.dx*dt;p.item.position.z+=p.dz*dt;
      p.item.position.y+=p.dy*dt;p.dy-=dt*9;
      p.item.scale.multiplyScalar(.965);
      p.item.visible=p.left>0;
    }
  };
}
