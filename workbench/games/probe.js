// Only included in the isolated verifier, never the exported file.
const sample=document.createElement('canvas');
sample.width=128;sample.height=80;
const ctx=sample.getContext('2d',{willReadFrequently:true});
function capture(allowEmpty=false){
  paint();
  if(three){
    if(!allowEmpty&&!renderer.info.render.calls)throw Error('No draw calls');
    g.scene.traverse(o=>{if(!o.matrixWorld.elements.every(Number.isFinite))throw Error('Invalid transform')});
  }
  ctx.clearRect(0,0,128,80);
  ctx.drawImage(view,0,0,128,80);
  const pixels=new Uint32Array(ctx.getImageData(0,0,128,80).data.buffer);
  if(!allowEmpty&&new Set(pixels).size<2)throw Error('Uniform frame');
  return pixels;
}
/*requirements*/
function replay(input){
  let seed=711;
  Math.random=()=>((seed=Math.imul(1664525,seed)+1013904223>>>0)/4294967296);
  restart();
  if(ended||!running)throw Error('Game ended during setup');
  const images=[capture()];
  for(let i=0;i<90&&!ended;i++){
    if(input&&i%30===0){
      clearInput();
      for(const code of [['ArrowRight'],['ArrowUp','Space'],['ArrowLeft','ArrowDown']][i/30])
        window.dispatchEvent(new KeyboardEvent('keydown',{code}));
    }
    tick();
    if(i%15===14||ended)images.push(capture());
  }
  return images;
}
const random=Math.random;
const idle=replay(false),active=replay(true);
Math.random=random;
if(idle.length===active.length&&idle.every((frame,i)=>frame.every((v,j)=>v===active[i][j])))
  throw Error('Controls did not affect the rendered scene');
restart();pause();
if(running||ended)throw Error('Restart or pause failed');
if(checkPoints){
  // Drive the actual input API. Never mutate positions, rewards or hit results.
  let progressed=false;
  try{
    for(let trial=0;trial<3&&!progressed;trial++){
      let seed=1741+trial;
      Math.random=()=>((seed=Math.imul(1664525,seed)+1013904223>>>0)/4294967296);
      restart();
      let best=Number(score.value),gains=0,target=null,actor=null;
      if(three){
        const hit=g.hit;
        g.hit=(a,b,r)=>{
          if(trial===0&&a?.position&&b?.position){if(!target){actor=a;target=b}}
          const ok=hit(a,b,r);
          if(ok&&target===b)target=null;
          return ok;
        };
      }
      for(let i=0;i<600&&!ended;i++){
        clearInput();
        if(actor&&target){
          const dx=target.position.x-actor.position.x,dz=target.position.z-actor.position.z;
          if(Math.abs(dx)>.08)keys.add(dx>0?'ArrowRight':'ArrowLeft');
          if(Math.abs(dz)>.08)keys.add(dz>0?'ArrowDown':'ArrowUp');
        }else{
          keys.add(Math.floor((i+55)/110)%2?'ArrowLeft':'ArrowRight');
          if(trial!==1)keys.add(Math.floor((i+35)/70)%2?'ArrowUp':'ArrowDown');
        }
        if(i%24<12)keys.add('Space');
        tick();
        const value=Number(score.value);
        if(value>best){best=value;gains++}
        if(gains>=2||(ended&&gains>0)){progressed=true;break}
      }
    }
  }finally{Math.random=random;pause()}
  if(!progressed)throw Error('No repeatable scoring observed');
}
