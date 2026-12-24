"""Local single-collection projects with a generated view and an offline data contract."""
import json,re

def supports(text):
    return bool(re.search(r'(?i)\btanstack(?:\s+query)?\b',text)
                and re.search(r'(?i)\bnode(?:\.?js)?\b',text)
                and re.search(r'(?i)\b(?:add|store|save|track|list|collect)\b',text)
                and not re.search(r'(?i)\b(?:auth|login|payment|websocket|oauth|graphql|streaming|real.time|chat|sql|postgres|typescript|nextjs|router|tanstack start|multi-user|cloud)\b',text))

SERVER=r"""const http=require('node:http'), fs=require('node:fs'), path=require('node:path')
const {randomUUID}=require('node:crypto')
const db=path.join(__dirname,'records.json')
const port=Number(process.env.PORT||3000)
let rows=fs.existsSync(db)?JSON.parse(fs.readFileSync(db,'utf8')):[]
if(!Array.isArray(rows)) throw Error('Invalid records file')
http.createServer(async(req,res)=>{
  function send(status,value){
    res.writeHead(status,{'content-type':'application/json','cache-control':'no-store'})
    res.end(JSON.stringify(value))
  }
  const host='127.0.0.1:'+port
  if(req.headers.host!==host || (req.headers.origin && req.headers.origin!=='http://'+host))return send(403,null)
  try {
    if(req.method==='GET' && ['/', '/client.js'].includes(req.url)){
      const html=req.url==='/'
      const buf=fs.readFileSync(path.join(__dirname,'dist',html?'index.html':'client.js'))
      res.writeHead(200,{'content-type':html?'text/html; charset=utf-8':'text/javascript','content-security-policy':"default-src 'self'; style-src 'self' 'unsafe-inline'; frame-ancestors 'none'"})
      return res.end(buf)
    }
    if(req.url!=='/api/records')return send(404,null)
    if(req.method==='GET')return send(200,rows)
    if(req.method!=='POST'||req.headers['content-type']!=='application/json')return send(400,null)
    let raw=''
    for await(const chunk of req.setEncoding('utf8')){
      raw+=chunk
      if(raw.length>65536)return send(413,null)
    }
    const {id,data}=JSON.parse(raw)
    if(id!=null&&!rows.some(r=>r.id===id))return send(404,null)
    if(data!==null && (!data||typeof data!=='object'||Array.isArray(data)))return send(400,null)
    if(!id&&!data)return send(400,null)
    const next=!id?[...rows,{...data,id:randomUUID()}]:data===null?rows.filter(r=>r.id!==id):rows.map(r=>r.id===id?{...r,...data,id}:r)
    fs.writeFileSync(db+'.tmp',JSON.stringify(next),{mode:0o600,flag:'wx'})
    fs.renameSync(db+'.tmp',db)
    rows=next
    send(200,rows)
  }catch(e){send(e instanceof SyntaxError?400:500,null)}
}).listen(port,'127.0.0.1',()=>console.log('http://127.0.0.1:'+port))
"""
CLIENT="""import React,{useState} from 'react'
import {createRoot} from 'react-dom/client'
import {QueryClient,QueryClientProvider,useQuery,useMutation} from '@tanstack/react-query'
const cache=new QueryClient(), queryKey=['records']
async function request(options){
  const res=await fetch('/api/records',options)
  if(!res.ok)throw Error('Could not access local records')
  return res.json()
}
function App(){
  const list=useQuery({queryKey,queryFn:()=>request()})
  const change=useMutation({mutationFn:body=>request({method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(body)}),onSuccess:data=>cache.setQueryData(queryKey,data)})
  if(list.isError)return <p>Could not load records</p>
  if(list.isPending)return <p>Loading…</p>
  return <>{change.isError&&<p role="alert">Could not save changes</p>}<View rows={list.data} add={data=>change.mutate({data})} update={(id,data)=>change.mutate({id,data})} remove={id=>change.mutate({id,data:null})}/></>
}
createRoot(document.getElementById('root')).render(<QueryClientProvider client={cache}><App/></QueryClientProvider>)
"""
COLLECTION_STYLE="""<style data-tackhammer="collection">
#root{--space:var(--gutter,14px);--round:var(--curve,14px);padding:clamp(18px,5vw,64px);max-width:min(100%,var(--measure,960px));margin:auto}
#root :is(main,.main){display:grid;gap:var(--section,24px);padding:0}
#root :is(header,.header){display:grid;align-items:center;gap:var(--space);border-top:4px solid var(--accent);padding-top:var(--space)}
#root h1{font-size:var(--headline,2.4rem);font-weight:750;letter-spacing:-.055em}
#root :is(form,.row){background:var(--card);padding:clamp(14px,3vw,26px);border:1px solid #80808033;border-radius:var(--round);box-shadow:0 6px 24px #00000006}
#root :is(section,form){display:grid;gap:var(--space);min-width:0}
#root :is(input,textarea){width:100%;background:color-mix(in srgb,var(--card),var(--ink) 3%);border-radius:var(--round)}
#root :is(button,input){min-height:var(--tap,46px)}
#root form button{justify-self:end}
#root .row{justify-content:space-between;align-items:start}
#root .row>*:first-child{flex:1;min-width:0;display:grid;gap:.45rem;overflow-wrap:anywhere}
#root .row p{font-size:.9rem;opacity:.72}
#root :is(.row-actions,.form-actions){display:flex;flex-wrap:wrap;gap:.5rem;margin-top:.5rem}
#root button{border-radius:var(--round)}
@media(min-width:720px){#root :is(header,.header){grid-template-columns:1fr minmax(180px,35%)}}
</style>
"""
INDEX='<!doctype html><html><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>Local workspace</title></head><body><div id="root"></div><script src="/client.js"></script></body></html>'

def build(goal,engine,progress):
    import design_lora,run
    m,t=engine.resident(False,coding=True)
    style=design_lora.select(engine,m,t,goal)
    from artifact_tool import PAGE_STYLE
    index=INDEX.replace('</head>',PAGE_STYLE+COLLECTION_STYLE+'</head>')
    if style:
        progress('Design LoRA · '+style['name'])
        index=design_lora.apply_style(index,style,goal)

    system="""Implement the UI part only. Output only function View({rows,add,update,remove}){...} in JSX. React and useState already imported. Parent handles TanStack Query, storage and HTTP. rows is an array of objects with id. Call add({...fields}), update(row.id,{...changedFields}), remove(row.id). Choose consistent fields. Use main, header, section, form, .stack, .row and button.primary. CSS already provided. No styles, imports, exports, fetch, markdown or other files. Use concise JSX under 700 tokens. """
    messages=[dict(role='system',content=system),dict(role='user',content=goal+'\nYour part is only the body of View. Start with a useState hook. End with the JSX return and closing brace.')]
    prefix='function View({rows,add,update,remove}){\n'
    ids=list(run.encode(t,messages))+list(t.encode(prefix,add_special_tokens=False))
    from telemetry import file_stream
    row=run.generate(m,t,messages,'stream',2200,prompt_ids=ids,emit=file_stream('client.jsx',t.decode,prefix=CLIENT+prefix))
    code=prefix+engine.decoded(t.decode(row['ids'])).strip()
    if len(row['ids'])>=2200:raise ValueError('Incomplete React view. No files saved.')
    view=code.split('```')[0].strip()
    if not view.endswith('}') or 'return' not in view:
        raise ValueError('Incomplete view. No files saved.')
    manifest=dict(private=True,scripts=dict(build='esbuild client.jsx --bundle --outfile=dist/client.js --minify',start='node server.cjs'),
                  dependencies={'react':'19.3.1','react-dom':'19.3.1','@tanstack/react-query':'5.108.8','esbuild':'0.28.2'})
    return {k:v.encode() for k,v in {'server.cjs':SERVER,'dist/index.html':index,'client.jsx':CLIENT+view,'package.json':json.dumps(manifest,indent=2)}.items()}
