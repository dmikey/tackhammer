function createGame(g){
  const spec=/*design*/;
  const {scene}=g;
  const sky=document.createElement('canvas');
  sky.width=1024;sky.height=640;
  const ctx=sky.getContext('2d'),gradient=ctx.createLinearGradient(0,0,0,640);
  const tone=new THREE.Color(spec.sky);
  gradient.addColorStop(0,'#'+tone.clone().multiplyScalar(.42).getHexString());
  gradient.addColorStop(.54,'#'+tone.clone().lerp(new THREE.Color(spec.floor),.15).getHexString());
  gradient.addColorStop(1,spec.sky);
  ctx.fillStyle=gradient;ctx.fillRect(0,0,1024,640);
  ctx.fillStyle='#ffffff66';
  for(let i=1;i<115;i++)ctx.fillRect((i*563)%1024,(i*i*53)%440,i%3+1,i%3+1);
  scene.background=new THREE.CanvasTexture(sky);
  scene.background.colorSpace=THREE.SRGBColorSpace;
  g.mesh('box',spec.sky,0,-.64,0,15.96,.4,9.96);
  g.mesh('box',0x87ffe4,0,-.465,0,16,.05,10);
  g.mesh('box',spec.floor,0,-.24,0,16,.45,10);
  const grid=new THREE.GridHelper(16,16,0xffffff,0xffffff);
  grid.scale.z=.625;
  grid.material.transparent=true;
  grid.material.color.set(new THREE.Color(spec.floor).getHSL({}).l>.55?0x253a5d:0xffffff);
  grid.material.opacity=.18;
  scene.add(grid);
  const hero=new THREE.Group();
  scene.add(hero);
  for(const part of spec.hero)hero.add(g.mesh(...part));
  const shadow=g.mesh('cylinder',0x151727,0,.01,0,1.4,.02,1);
  const ring=g.mesh('torus',0xffffff,0,.1,0,1,.95,.15);
  ring.rotation.x=Math.PI/2;
  ring.visible=false;
  ring.material=ring.material.clone();
  const prizes=spec.waves.filter(w=>w.points>0);
  const icons={sphere:'●',box:'■',cone:'▲',cylinder:'▰',octahedron:'◆',dodecahedron:'⬟',torus:'◎',capsule:'⬮'};
  const labels=prizes.map(w=>icons[w.shape]+' +'+w.points).join('  ');
  const dangers=spec.waves.filter(w=>w.points<0).map(w=>icons[w.shape]+' '+w.points);
  g.title(spec.title,'Steer with arrows or WASD · Space boosts · Collect '+labels+' to reach '+spec.goal+(dangers.length?' · Avoid '+dangers.join(' / '):''));
  let score=0,time=0,shield=0,pulse=0;
  const objects=[];
  function place(o){
    const {mesh:m,wave:w}=o;
    g.scatter(m,hero);
    m.position.y=w.motion==='fall'?3+3*Math.random():.45;
  }
  for(const wave of spec.waves){
    for(let i=0;i<wave.count;i++){
      const mesh=g.mesh(wave.shape,wave.color,0,0,0,.68);
      mesh.material.emissive.set(wave.color);
      mesh.material.emissiveIntensity=.32;
      const marker=wave.motion==='fall'?g.mesh('torus',wave.color,0,.03,0,.8,.8,.08):null;
      if(marker)marker.rotation.x=Math.PI/2;
      const o={mesh,wave,marker,phase:i*2.4};
      place(o);
      objects.push(o);
    }
  }
  return dt=>{
    time+=dt;shield-=dt;pulse-=dt;
    g.move(hero,dt,spec.speed*(g.action?1.45:1));
    hero.rotation.z+=(-g.x*.15-hero.rotation.z)*.14;
    hero.position.y=.06+.04*Math.sin(time*4);
    shadow.position.set(hero.position.x,.01,hero.position.z);
    ring.visible=pulse>0;
    ring.scale.setScalar(1+(.32-pulse)*5);
    for(const {mesh,wave,phase,marker} of objects){
      const p=mesh.position,v=wave.speed*dt*(1+.4*score/spec.goal);
      mesh.rotation.y+=dt*2;
      if(wave.motion==='fall'){
        p.y-=v;
        marker.position.set(p.x,.03,p.z);
        const size=.6+Math.max(0,1-p.y/6)*.65;
        marker.scale.set(size,size,.1);
        if(p.y<0){place({mesh,wave});continue}
        if(p.y>1.3)continue;
      }else{
        p.y=.48+.1*Math.sin(3*time+phase);
        if(wave.motion==='drift'){p.z+=v;if(p.z>4)p.z=-4}
        if(wave.motion==='cross'){p.x+=v;if(p.x>7)p.x=-7}
      }
      if(!g.hit(hero,mesh,.91)||(wave.points<0&&shield>0))continue;
      pulse=.32;
      ring.position.set(p.x,.1,p.z);
      ring.material.color.set(wave.color);
      if(wave.points<0)shield=1;
      score=Math.max(0,score+wave.points);
      g.score(score);
      if(score>=spec.goal){g.end('Goal reached · '+score+' points');return}
      place({mesh,wave});
    }
  };
}
