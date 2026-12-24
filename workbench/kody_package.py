"""Create-only, single-approval Kody package workflow. No stored grants."""
import json
import re

SLUG = re.compile(r'[a-z][a-z0-9-]{1,59}')
UNSAFE = re.compile(r'(?i)\b(?:import|export|require|eval|fetch|process|globalThis|constructor|prototype|__proto__|WebSocket|Function|kody|authorization|password|secret|token|apiKey)\b|https?://|kody_at_|[\x00-\x08\u202a-\u202e\u2066-\u2069]')


def requested(prompt):
    from kody_mcp import DISCOVERY
    return (not DISCOVERY.search(prompt)
            and all(re.search(r'(?i)\b'+s+r'\b', prompt) for s in
                    ('kody','private','package','(?:save|create)','(?:test|verify|check)'))
            and not re.search(r"(?i)\b(?:never|not|don['’]t|delete|replace|overwrite|publish|share|send|deploy|schedule|update)\b",prompt))


def valid(d):
    if not isinstance(d,dict) or set(d)!={'slug','description','body','cases'}: return False
    if not all(isinstance(d[k],str) for k in ('slug','description','body')): return False
    tests=d['cases']
    return (bool(SLUG.fullmatch(d['slug'])) and 5<=len(d['description'])<=180
            and '*/' not in d['description'] and '\n' not in d['description']
            and 'return' in d['body'] and 'params' in d['body'] and len(d['body'])<=3000
            and not UNSAFE.search(json.dumps(d,ensure_ascii=False))
            and isinstance(tests,list) and len(tests)==2
            and all(isinstance(t,dict) and set(t)=={'input','expected'} and isinstance(t['input'],dict) for t in tests)
            and tests[0]['input']!=tests[1]['input'] and tests[0]['expected']!=tests[1]['expected']
            and len(json.dumps(tests))<2400)


def draft(prompt,tools,call,generate,progress,receipt):
    if not generate or not all(k in tools for k in ('api','execute','search')):
        return 'Connect Kody with search, API and execution available to verify a private package.'
    progress('Design two independent sample checks')
    spec=None
    for attempt in range(2):
        raw=generate('Return only JSON with slug (short lowercase kebab-case), description (one sentence), '
            'and cases (exactly two objects with input and expected). Each input is a small synthetic JSON object. '
            'Work out exact expected return values independently. Use distinct outputs. Include an edge case. '
            'No code, private data or external services. '+('Check the JSON syntax and required keys.' if attempt else ''),
            prompt[:1300],450).strip().strip(chr(96)).removeprefix('json')
        try:
            spec=json.loads(raw)
            if valid(dict(spec,body='return params')):break
        except (TypeError,ValueError):pass
    else:return 'I couldn’t establish two independent checks. Nothing was saved.'
    progress('Write a self-contained package for the checks')
    for _ in range(2):
        raw=generate('Write only the JavaScript function BODY for function main(params). '
            'Use params as the input object. Do not wrap in a function. Return the exact requested JSON shape. '
            'No imports, network, filesystem, global state, test code or hardcoded answers. Keep it short.',
            json.dumps(dict(request=prompt[:1300],examples=spec['cases'])),600).strip()
        body=raw.strip(chr(96)).removeprefix('javascript\n').removeprefix('js\n').strip()
        wrapper=re.fullmatch(r'(?:export default )?(?:async )?function main\s*\(params\)\s*\{(.*)\}',body,re.S)
        proposal=dict(spec,body=wrapper[1].strip() if wrapper else body)
        if valid(proposal):break
    else:return 'I couldn’t prepare a self-contained module. Nothing was saved.'
    progress('Review the private package and verification plan')
    result=call(kind='call',name='api',digest=tools['api']['digest'],arguments={},
                privatePackage=proposal,bindings={k:tools[k]['digest'] for k in ('search','api','execute')})
    if not isinstance(result,dict) or 'packageStatus' not in result:
        return 'No verified package receipt. Check Kody before repeating the request.'
    if receipt is not None:
        receipt['_receipt']=result['packageStatus']
        if result['packageStatus']=='verified' and 'packageCard' in result:
            receipt['mcp_card']=result['packageCard']
    return result['output']


def files(name,d):
    sample=json.dumps(d['cases'][0]['input'],ensure_ascii=False)
    desc=d['description']
    code=f"""/**
 * {desc}
 * @param {{object}} params Input data.
 * @returns {{unknown}} Computed result.
 * @example
 * import main from 'kody:{name}'
 * await main({sample})
 */
export default function main(params) {{
{d['body']}
}}
"""
    manifest={'name':name,'version':'1.0.0','type':'module','exports':{'.':'./index.js'},'kody':{'description':desc}}
    tree={'package.json':json.dumps(manifest,indent=2),'index.js':code,
          'README.md':f'# {name}\n\n## Intent\n\n{desc}\n\n## Usage\n\nUse a connected Kody agent. No additional setup. Pass {sample} and expect '+json.dumps(d['cases'][0]['expected']),
          'AGENTS.md':f"# Imports\n\nimport main from 'kody:{name}'\n\n## Smoke tests and edge cases\n\nCall main with each input and compare with expected.\n"+json.dumps(d['cases'],indent=2)}
    return [{'path':k,'content':v} for k,v in tree.items()]


def unpack(data):
    if data.get('isError'):raise ValueError()
    for block in data.get('content',[]):
        if block.get('type')=='text':
            try:return json.loads(block['text'])
            except ValueError:pass
    return data.get('structuredContent') or {}


async def perform(client,plan,descriptor,review,event):
    from kody_mcp import package_check
    def reply(text,status='failed'):
        return json.dumps(dict(packageStatus=status,output=text))
    d=plan['privatePackage']
    if (not valid(d) or plan['name']!='api' or plan['arguments']!={} or not review
            or plan.get('bindings')!={k:descriptor(k)['digest'] for k in ('search','api','execute')}):
        return reply('The package or tools changed. Nothing ran.')
    if not review('once'):return reply('Skipped. Nothing ran.','cancelled')
    async def invoke(tool,args):
        response=await client.call_tool(tool,args)
        return response.model_dump(mode='json',by_alias=True,exclude_none=True)
    async def api(op,**params):
        return unpack(await invoke('api',dict(operationId=op,params=params)))
    async def check(module,case):
        body=module+'\nexport default async function main(params){return {checked:await run(params)}}'
        data=unpack(await invoke('execute',dict(code=body,params=case['input'])))
        if isinstance(data,dict) and 'result' in data:data=data['result']
        if isinstance(data,str):data=json.loads(data)
        if not isinstance(data,dict) or 'checked' not in data or json.dumps(data['checked'],sort_keys=True)!=json.dumps(case['expected'],sort_keys=True):
            raise ValueError()
    phase='read Kody’s package contract'
    saved=False
    try:
        event('Kody · checking package capabilities')
        for op in ('packageSave','packageGet','packageList','metaGetCurrentUser'):
            data=await invoke('search',{'entity':'capability:'+op})
            if data.get('isError') or op not in str(data.get('content')):raise ValueError()
        phase='verify the personal workspace'
        org=(await api('metaGetCurrentUser'))['org']
        if org.get('personal') is not True or not re.fullmatch('[a-zA-Z0-9_-]+',org['slug']):raise ValueError()
        name='@'+org['slug']+'/'+d['slug']
        phase='inspect existing packages'
        event('Kody · checking for existing packages')
        inventory=await api('packageList')
        reason=package_check(json.dumps(inventory),dict(name=name,slug=d['slug']))
        if reason:return reply(reason)
        phase='pass the sample checks'
        event('Kody · testing the proposed function')
        module='function run(params){\n'+d['body']+'\n}'
        for case in d['cases']:await check(module,case)
        event('Kody · saving one new private package')
        phase='confirm the save'
        saved=True
        result=await api('packageSave',files=files(name,d))
        package_id=result['package_id']
        if not isinstance(package_id,str) or not package_id:raise ValueError()
        phase='verify the saved identity and privacy'
        event('Kody · verifying identity and private visibility')
        info=await api('packageGet',package_id=package_id)
        if (info.get('package_id')!=package_id or info.get('name')!=name or
                info.get('visibility')!='private' or info.get('internet_visible') is not False):raise ValueError()
        phase='run the saved export'
        event('Kody · running the saved package')
        for case in d['cases']:await check("import run from 'kody:"+name+"'",case)
        url='https://kody.codes/'+name
        title=d['slug'].replace('-', ' ').capitalize()
        summary='Both tests passed before and after saving.'
        description=d['description'] if not re.search(r'[{}\[\]]',d['description']) else ''
        item=dict(title=title,reference='',subtitle=description,metadata=summary,
                  status='Verified',url=url)
        details=json.dumps({'import':'kody:'+name,'examples':d['cases']},indent=2,ensure_ascii=False)
        card=dict(server='Kody',action='Private package',items=[item],remaining=0,details=details)
        return json.dumps(dict(packageStatus='verified',packageCard=card,
            output=f"Saved [{title}]({url}) privately in Kody. {summary}"))
    except Exception:
        if saved:return reply(f'I couldn’t {phase} for {name}. Check Kody before trying again. I did not repeat the save.')
        return reply(f'I couldn’t {phase}. Nothing was saved.')
