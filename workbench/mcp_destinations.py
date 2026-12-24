"""Resolve create destinations from live provider records, outside model context."""
import re
import unicodedata

KINDS=('team','project','workspace','folder')


class Unresolved(ValueError):
    pass


def directory_tools(tools):
    # Return only identifiers. Never stuff directory schemas or records into chat.
    from mcp_plan import words
    result={}
    for kind in KINDS:
        matches=[]
        for name,tool in tools.items():
            if words(name)!=['list',kind+'s']:continue
            data=tool.model_dump(mode="json",by_alias=True,exclude_none=True)
            hints=data.get("annotations") or {}
            if hints and (hints.get("readOnlyHint") is False or hints.get("destructiveHint") is True):continue
            if not data["inputSchema"].get('required'):matches.append(name)
        if len(matches)==1:result[kind]=matches[0]
    return result


def clean(value):
    if not isinstance(value,str) or not 0<len(value.strip())<=100:return ''
    return '' if any(unicodedata.category(c).startswith('C') for c in value) else value.strip()


def records(data,kind):
    import json
    body=data.get('structuredContent')
    if body is None:
        items=[c['text'] for c in data.get('content',[]) if c.get('type')=='text']
        try:
            parsed=[json.loads(item) for item in items]
        except (ValueError,RecursionError):return []
        body=parsed[0] if len(parsed)==1 else parsed
    for _ in range(3):
        if not isinstance(body,dict):break
        if 'name' in body:
            body=[body]
            break
        body=next((body[k] for k in (kind+'s','items','nodes','results','result','data') if k in body),None)
    if not isinstance(body,list):return []
    entries=[]
    for row in body[:100]:
        if not isinstance(row,dict) or row.get('archived') or row.get('archivedAt'):continue
        name=clean(row.get('name'))
        if not name:continue
        entries.append(dict(name=name,id=clean(row.get('id')),key=clean(row.get('key'))))
    return entries


def resolve(key,listing,call,ask,server,proposed=None):
    kind=re.sub(r'_?id$','',key.lower())
    directory=listing.get('directories',{}).get(kind)
    if not directory:return proposed
    response=call(kind='call',name=directory['name'],arguments={},digest=directory['digest'],directory=kind)
    if isinstance(response,str) and response.startswith('Skipped'):raise InterruptedError
    rows=response.get('choices',[]) if isinstance(response,dict) and not response.get('failed') else []
    if not rows:
        raise Unresolved(f"I couldn’t verify the available {kind}s in {server}. Check access to the {kind} list. Nothing was submitted.")
    def match(text):
        return [r for r in rows if text.casefold() in {v.casefold() for v in r.values() if v}]
    def value(row):
        if key.lower().endswith('id') or len(match(row['name']))!=1:
            if not row['id'] or len(match(row['id']))!=1:
                raise Unresolved(f"I can’t distinguish these {kind}s in {server}. Nothing was submitted.")
            return row['id']
        return row['name']
    if isinstance(proposed,str) and len(match(proposed))==1:return value(match(proposed)[0])
    labels=[r['name']+(' · '+r['id'] if len(match(r['name']))>1 else '') for r in rows]
    question=f"Which {kind} in {server} should I use?"
    if proposed:question=f"I couldn’t match that {kind} uniquely. "+question
    for start in range(0,len(rows),5):
        options=labels[start:start+5]
        more='Show more…'
        if start+5<len(rows) and more not in labels:options.append(more)
        answer=ask(question,options,source='MCP · '+server)
        if not answer or not answer.strip():raise InterruptedError
        answer=answer.strip()
        if answer==more and more not in labels:continue
        if labels.count(answer)==1:return value(rows[labels.index(answer)])
        matches=match(answer)
        if len(matches)==1:return value(matches[0])
        question=f"That doesn’t identify one available {kind}. Please select a listed {kind}."
        answer=ask(question,options[:5],source='MCP · '+server,free=False)
        if not answer:raise InterruptedError
        if answer in options[:5] and labels.count(answer)==1:return value(rows[labels.index(answer)])
        break
    raise Unresolved(f"I couldn’t identify one {kind} in {server}. Nothing was submitted.")
