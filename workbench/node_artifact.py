"""Create an independent Node entry point from a chat's HTML snapshot."""
import json
import re


def bind_counter(page):
    """Only adapt an isolated integer counter with an identifiable render function."""
    blocks=list(re.finditer(r'<script\s*>(.*?)</script\s*>',page,re.I|re.S))
    if len(blocks)!=1:return page,None
    block=blocks[0]
    code=block[1]
    variables=re.findall(r'\b(?:let|var)\s+(\w+)\s*=\s*(-?\d{1,9})\s*;',code)
    candidates=[]
    for name,start in variables:
        pattern=r'(?m)^(\s*)'+re.escape(name)+r'\s*(\+\+|--)\s*;'
        if not re.search(pattern,code):continue
        functions=re.findall(r'function\s+(\w+)\s*\(\s*\)\s*\{([^{}]+)\}',code)
        renders=[fn for fn,body in functions if re.search(r'\.(textContent|innerText)\s*=\s*'+re.escape(name)+r'\b',body)]
        if len(renders)!=1 or len(re.findall(r'\b'+re.escape(name)+r'\s*(?:[+*/-]?=(?!=)|\+\+|--)',code))!=1+len(re.findall(pattern,code)):continue
        candidates.append((name,int(start),pattern,renders[0]))
    if len(candidates)!=1 or 'syncCounter' in code:return page,None
    name,start,pattern,render=candidates[0]
    code=re.sub(pattern,lambda m:m[1]+'syncCounter('+('1' if m[2]=='++' else '-1')+');',code)
    code+="""
let counterQueue = Promise.resolve();
function syncCounter(delta) {
  counterQueue = counterQueue.then(async () => {
    const path = delta ? (delta > 0 ? './api/increment' : './api/decrement') : './api/count';
    const response = await fetch(path, {method: delta ? 'POST' : 'GET', cache: 'no-store'});
    if (!response.ok) throw Error('Counter unavailable');
    const data = await response.json();
    VARIABLE = data.count;
    RENDER();
  }).catch(() => {
    if (!document.getElementById('counter-warning')) {
      const warning = document.createElement('p');
      warning.id = 'counter-warning';
      warning.textContent = 'Counter unavailable. Reload to reconnect.';
      document.body.append(warning);
    }
  });
}
syncCounter(0);
""".replace('VARIABLE',name).replace('RENDER',render)
    return page[:block.start(1)]+code+page[block.end(1):],start


def build(page):
    page,start=bind_counter(page)
    source="""// Run with node <filename.cjs>. No dependencies required.
const http = require('node:http');
const page = """+json.dumps(page,ensure_ascii=False)+""";
let count = """+json.dumps(start)+""";
const server = http.createServer((req,res) => {
  res.setHeader('Cache-Control','no-store');
  if (req.method === 'GET' && req.url === '/') {
    res.setHeader('Content-Type','text/html; charset=utf-8');
    return res.end(page);
  }
  if (count !== null) {
    if (req.method === 'POST' && req.url === '/api/increment') count++;
    else if (req.method === 'POST' && req.url === '/api/decrement') count--;
    else if (req.method !== 'GET' || req.url !== '/api/count') return res.writeHead(404).end();
    res.setHeader('Content-Type','application/json');
    return res.end(JSON.stringify({count}));
  }
  res.writeHead(404).end();
});
server.listen(Number(process.env.PORT || 3000),'127.0.0.1',() => {
  console.log('Dashboard ready at http://127.0.0.1:'+server.address().port+'/');
});
"""
    return source,start


def run(request,progress,ask,release):
    import project_agent,vm_preview,tool_guest
    draft=request['artifact']
    policy=request.get('permissions')
    if policy not in ('Auto','Ask first','Allow offline checks') or draft['format'] not in ('html','dashboard'):
        return dict(route='Project agent',answer='Preview only. No files changed and no server started.')
    source,start=build(draft['source'])
    if len(source.encode())>2_000_000:raise ValueError('This page is too large to package as one Node.js file.')
    plan='Keep the original HTML and create a standalone Node.js server. '
    plan+='The counter will live in server memory.' if start is not None else 'The server will serve the page. Client-side logic stays in the browser.'
    preview=request.get('network_allowed') and tool_guest.manifest('javascript').is_file()
    if preview:plan+=' Replace the current preview with a 10-minute offline VM preview.'
    from plan_review import check as review_step
    review_step('Plan · '+plan)
    progress('Plan · '+plan)
    if policy!='Auto' and ask(plan,['Run plan','Cancel'],source='Project agent',free=False)!='Run plan':
        return dict(route='Project agent',answer='Cancelled. No server started.')
    response=dict(route='Project agent',artifact=dict(title=draft['title']+' server',format='cjs',source=source))
    if not preview:
        response['answer']='Saved the Node.js source. Preview requires browser access and the cached Node.js VM tools.'
        return response
    release()
    try:
        url=vm_preview.start('javascript',3000,project_agent.snapshot({'index.js':source.encode(),'package.json':b'{}'}),progress,counter=start)
    except (ValueError,RuntimeError,OSError) as error:
        response['answer']='Could not verify the Node.js preview. '+str(error)[:300]
        return response
    response.update(preview_url=url,verified=True,answer='Node.js is serving the page in the offline VM. '+('The counter is shared until the preview stops.' if start is not None else 'Page interactions still run in the browser.'))
    return response
