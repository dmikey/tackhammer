"""Build display-only approval fields from the validated request, never from model prose."""
import hashlib
import json
import re
from mcp_plan import words


def label(key):
    text=' '.join(words(key))
    return (text[:1].upper()+text[1:]) if text else key


def display(value):
    if isinstance(value,bool):return 'Yes' if value else 'No'
    if value is None:return 'None'
    if isinstance(value,list):return '\n'.join('• '+display(v) for v in value) or 'Empty list'
    if isinstance(value,dict):return '\n'.join(label(k)+' · '+display(v) for k,v in value.items()) or 'Empty object'
    return str(value) or '(empty)'


def preview(target,plan,scope,*,auto=False):
    name=plan['name']
    args=plan['arguments']
    if name=='impulse_dataset_upload_append' and isinstance(args.get('chunk_base64'),str):
        import base64
        raw=base64.b64decode(args['chunk_base64'],validate=True)
        args=dict(args,chunk_base64=f'{len(raw):,} bytes · SHA-256 {hashlib.sha256(raw).hexdigest()}')
    destination=next((key for key in ('team','project','workspace','folder') if key in args),None)
    linear=target=='https://mcp.linear.app/mcp' and name=='save_issue'
    title=label(name)
    if 'repoSnapshot' in plan:
        d=plan['repoSnapshot']
        fields=[dict(label='Source',value=d['source']),dict(label='Commit',value=d['revision']),
                dict(label='Private repository',value='@'+d['org']+'/'+d['name']),
                dict(label='One task',value='Copy all files from this public GitHub commit without history. Push once to a new private Kody repository and verify the result. No replacements.')]
        return dict(title='Push a private Git snapshot to Kody',tool=name,fields=fields,
                    details=json.dumps(d,indent=2),target=target),'once'
    if target=='https://kody.codes/mcp' and 'privatePackage' in plan:
        d=plan['privatePackage']
        fields=[dict(label='Package',value=d['slug']),dict(label='Purpose',value=d['description']),
                dict(label='One task',value='Check your personal workspace and packages, test the code twice, create one private package and rerun both checks. No replacements or public listing.'),
                dict(label='Code',value=d['body']),dict(label='Examples',value=display(d['cases']))]
        return dict(title='Create and verify a private Kody package',tool=name,fields=fields,
                    details=json.dumps(d,ensure_ascii=False,indent=2),target=target),'once'
    if target=='https://kody.codes/mcp':
        if name=='api' and isinstance(args.get('operationId'),str):
            title='Kody · '+label(args['operationId'])
        elif name=='execute':
            title='Run code in Kody'
    if linear:title='Update issue' if 'id' in args else 'Create issue'
    priority=['team','project','workspace','folder','title','name','description','body']
    order=sorted(args,key=lambda k:priority.index(k) if k in priority else len(priority))
    fields=[dict(label=label(key),value=display(args[key])) for key in order]
    details=json.dumps(dict(tool=name,arguments=args),indent=2,ensure_ascii=False)
    review=dict(title=title,tool=name,fields=fields,details=details,target=target)
    # Only explicit new objects with one fixed destination and prose fields.
    # Never extend this to updates, sends, optional IDs or extra parameters.
    safe_name=name in ('create_issue','create_task','create_note','create_document','create_page')
    if (auto and plan.get('explicit_create') is True and (safe_name or (linear and destination=='team'))
            and target.startswith('https://') and destination and 'title' in args
            and set(args)<={destination,'title','description'}
            and all(isinstance(v,str) and v.strip() for v in args.values())
            and re.fullmatch(r'[\w .-]{1,100}',args[destination])
            and re.fullmatch(r'[0-9a-f]{64}',plan.get('digest',''))):
        binding=[target,name,plan['digest'],destination,args[destination]]
        scope='create:'+hashlib.sha256(json.dumps(binding).encode()).hexdigest()
        review['repeatLabel']='Allow new '+title.split()[-1]+'s in '+args[destination]+' for this chat'
    return review,scope


def readable_result(text):
    """Format ordinary records without changing the receipt used for follow-ups."""
    if not text.lstrip().startswith(('{','[')):
        return text
    try:
        result=json.loads(text)
        rows=result if isinstance(result,list) else [result]
        if not rows:return 'No results.'
        if not all(isinstance(row,dict) and row for row in rows):return text
        rendered='\n\n'.join('\n'.join('• '+label(k)+' · '+display(v) for k,v in row.items()) for row in rows)
        return rendered if len(rendered)<=24000 else text
    except (ValueError,RecursionError):
        return text
