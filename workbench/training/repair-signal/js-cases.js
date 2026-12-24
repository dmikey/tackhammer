// Only fixed templates, no external input or user code.
const assert=require('node:assert/strict')
function check(label,setup,before,after,expected){
  function run(expr){return Function('"use strict";'+setup+';return '+expr)()}
  let log
  try {run(before)} catch(e){log=e.name+': '+e.message}
  assert.ok(log)
  assert.deepEqual(run(after),expected)
  console.log(JSON.stringify({label,setup,before,after,expected,log,language:'javascript'}))
}
for(let i=1;i<=240;i++){
 const k=['price','name','owner','count','label','size','title','genre','state','grade','amount','slot','location','key','version','cache'][i%16]+i
 const s='const '+k+'='+i
 check('binding',s,k+'_missing*2',k+'*2',2*i)
 check('shape',s,'(undefined).'+k,'({'+k+'}).'+k,i)
 check('shape',s,k+'.toUpperCase()', 'String('+k+').toUpperCase()',String(i))
 check('bounds',s,'Buffer.alloc(2).readUInt8('+(i+2)+')','Buffer.alloc(2).readUInt8(1)',0)
 check('syntax',s,'({'+k+': })','({'+k+'})',{[k]:i})
 check('encoding',s,'JSON.parse("['+i+',]")','JSON.parse("['+i+']")',[i])
 check('argument',s,'Buffer.from('+k+')','Buffer.from(String('+k+')).toString()',String(i))
}
for(let i=2;i<=120;i++){
 check('bounds','','new DataView(new ArrayBuffer('+i+')).getUint16('+(i-1)+')','new DataView(new ArrayBuffer('+i+')).getUint16(0)',0)
 check('encoding','',"JSON.parse('"+i+" false')","JSON.parse('"+i+"')",i)
 check('syntax','','class A {set property'+i+'(){}}','new (class A {set property'+i+'(v){}})() instanceof Object',true)
}
