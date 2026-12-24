"""Bounded chat presentation for MCP results. Never infer URLs or completion."""
from datetime import datetime
import json
import re
from urllib.parse import urlsplit
from mcp_review import label


def compact(value, limit=100):
    if isinstance(value, dict):
        value = value.get('name') or value.get('label') or value.get('title')
    if isinstance(value, bool) or not isinstance(value, (str, int, float)):
        return ''
    text = ' '.join(str(value).split())
    if looks_structured(text):return ''
    return text if len(text) <= limit else text[:limit-1] + '…'


def link(value):
    if not isinstance(value, str) or len(value)>2048 or re.search(r'[\s\\\x00-\x1f\x7f]',value):
        return None
    try:
        url=urlsplit(value)
        if url.scheme=='https' and url.hostname and url.username is None and url.port != 0:
            return value
    except ValueError:
        pass
    return None


def item(row):
    if not isinstance(row,dict) or row.get('error') or row.get('success') is False or row.get('ok') is False:
        return None
    fields={k.lower().replace('_','').replace('-',''):v for k,v in row.items()}
    def first(keys,limit=100):
        for k in keys.split():
            text=compact(fields.get(k),limit)
            if text:return text
        return ''
    title=first('title subject name summary displayname filename headline message',160)
    ref=first('identifier shortid key number id',48)
    if len(ref)>26:ref=''
    url=next((u for k in 'htmlurl weburl webviewlink permalink url link href'.split() if (u:=link(fields.get(k)))),None)
    status=first('status state stage',40)
    meta=[]
    for keys in ('team project workspace repository organization','assignee owner author sender','duedate date updatedat createdat'):
        value=first(keys,52)
        if keys.startswith('duedate') and re.match(r'^\d{4}-\d{2}-\d{2}(?:T|$)',value):
            try:
                date=datetime.fromisoformat(value.replace('Z','+00:00'))
                if date.tzinfo:date=date.astimezone()
                prefix='Due ' if compact(fields.get('duedate')) else ''
                value=prefix+f'{date:%b} {date.day}, {date.year}'
            except ValueError:
                pass
        if value and value not in meta and value!=title:meta.append(value)
    if not title and not (ref and (url or status)):
        if any(isinstance(v,(dict,list)) for v in row.values()):return None
        # Numeric reports can be useful without a resource name or link.
        metrics=[f'{label(k)} · {v}' for k,v in row.items()
                 if type(v) in (float,int) and not k.lower().endswith('id')]
        if not metrics:return None
        title=compact(metrics[0],160)
        meta=[compact(m,64) for m in metrics[1:4]]
        url=None
    description=first('description excerpt snippet subtitle abstract summary',240)
    return dict(title=title or ref,reference=ref if title and ref!=title else '',
                subtitle=description if description!=title else '',metadata=' · '.join(meta),status=status,url=url)


def present(response,server,tool,raw):
    """Keep original output in the disclosure and a small summary in history."""
    try:
        obj=json.loads(raw)
        for _ in range(5):
            if not isinstance(obj,dict):break
            if obj.get('error') or obj.get('isError') or obj.get('success') is False or obj.get('ok') is False:return
            if 'structuredContent' in obj:
                obj=obj['structuredContent']
                continue
            if isinstance(obj.get('content'),list) and len(obj['content'])==1 and isinstance(obj['content'][0],dict) and obj['content'][0].get('type')=='text':
                obj=json.loads(obj['content'][0]['text'])
                continue
            if item(obj):break
            keys=[k for k,v in obj.items() if isinstance(v,(dict,list)) and k not in ('metadata','pageInfo','pagination','_meta')]
            if len(keys)!=1:break
            obj=obj[keys[0]]
        rows=obj if isinstance(obj,list) else [obj]
        cards=[item(r) for r in rows[:5]]
        if not cards or not all(cards):return
        if any(isinstance(r,dict) and (r.get('error') or r.get('isError') or r.get('success') is False or r.get('ok') is False) for r in rows):return
        action=label(tool)
        if action.startswith(('Get ','List ','Save ','Fetch ','Search ')):
            action=action.split(' ',1)[1].capitalize()
        action=action or 'Result'
        response['mcp_card']=dict(server=server,action=action,items=cards,remaining=len(rows)-len(cards),details=raw)
        summary=[' · '.join(v for v in (c['reference'],c['title'],c['status'],c['metadata'],c['url']) if v) for c in cards]
        if len(rows)>len(cards):summary.append(f'{len(rows)-len(cards)} more in Technical details')
        response['answer']=server+' · '+action+'\n'+'\n'.join(summary)
    except (TypeError,ValueError,RecursionError):
        return


def looks_structured(text):
    return bool(re.search(r'(?m)(?:^\s*[\[{]|"{1}[^"\n]{1,60}"\s*:|\x60{3}\s*json\b|^\s*[\w.-]+=\S)',text))


def render(response, server, tool, raw, *, failed=False):
    """Final display boundary. Keep present() strict for callers probing for records."""
    if not isinstance(raw,str):
        raw=json.dumps(raw,ensure_ascii=False)
    action=label(tool) or 'Result'
    try:
        obj=json.loads(raw)
    except (ValueError,RecursionError):
        obj=None
    if isinstance(obj,dict):
        failed=failed or bool(obj.get('error') or obj.get('isError') or
                             obj.get('ok') is False or obj.get('success') is False)
    if not failed:
        present(response,server,tool,raw)
        if response.get('mcp_card'):return
    url=None
    title='Request failed' if failed else 'Tool response'
    subtitle=''
    if failed:
        message=obj.get('error') or obj.get('message') if isinstance(obj,dict) else raw
        if isinstance(message,dict):message=message.get('message')
        subtitle=compact(message,180) or 'Open technical details to inspect the error.'
    elif obj==[] or obj=={} or (isinstance(obj,dict) and any(obj.get(k)==[] for k in ('results','items','packages','data'))):
        title='No results'
    elif isinstance(obj,dict):
        url=next((link(obj.get(k)) for k in ('url','webUrl','html_url','href','permalink') if link(obj.get(k))),None)
        title=urlsplit(url).hostname if url else action
        fields=[]
        for k,v in obj.items():
            if re.search(r'(?i)token|secret|password|credential|key|authorization|email|cookie|id$|url|href',k):continue
            value=('Yes' if v else 'No') if isinstance(v,bool) else compact(v,70)
            if value:fields.append(label(k)+' · '+value)
        subtitle='   ·   '.join(fields[:3])
    elif isinstance(obj,list):
        title=f'{len(obj)} result'+('s' if len(obj)!=1 else '')
        subtitle=' · '.join(filter(None,(compact(x,48) for x in obj[:3])))
    else:
        text=obj if isinstance(obj,str) else raw
        if not looks_structured(text):
            title=compact(text,160) or title
            url=link(text.strip())
        else:
            first=text.strip().splitlines()[0]
            if not looks_structured(first):title=compact(first,120) or title
    row=dict(title=title,reference='',subtitle=subtitle[:220],metadata='',status='',url=url)
    response['mcp_card']=dict(server=server,action=action,items=[row],remaining=0,details=raw)
    response['answer']=' · '.join(filter(None,(server,action,title,subtitle,url)))
