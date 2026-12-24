"""Typed task references only. Never extract credentials or parse chat prose."""
import json
import re

# Typed public resource handles only. Never persist arbitrary output fields.
RESOURCES={'issue','page','document','project','record','event','comment','message','ticket','task','note','item','report','card','article','dataset','file','dashboard','release','alert','incident','order','repository','model'}

def resource(tool):
    from mcp_plan import words
    tokens=words(tool)
    if tokens and tokens[-1] in RESOURCES:
        return tokens[-1]

def field(name):
    normal=re.sub(r'[_-]?id$','',name,flags=re.I).lower()
    if normal in RESOURCES and name.lower().endswith('id'):return normal+'_id'
    match=re.fullmatch(r'(session|job|task|run|operation|thread|workflow|batch|conversation)[_-]?id',name,re.I)
    return match[1].lower()+'_id' if match else None


def capture(result,tool=""):
    if result.get('isError'):return {}
    body=result.get('structuredContent')
    if body is None:
        try:
            body=json.loads(result['content'][0]['text'])
        except (KeyError,IndexError,TypeError,ValueError):
            return {}
    found={}
    subject=resource(tool)
    def visit(obj,depth=0):
        if depth>5 or not isinstance(obj,dict):return
        if obj.get('error') or obj.get('success') is False or obj.get('ok') is False:return
        for key,value in obj.items():
            kind=field(key)
            if key=='id' and subject and depth==0:kind=subject+'_id'
            if isinstance(value,dict):
                if (key.lower()==subject or key.lower() in ('session','job','task','run','operation','thread','workflow','batch','conversation')) and 'id' in value:
                    visit({key+'_id':value['id']},depth+1)
                if key.lower() in ('result','data','output','payload','response'):
                    visit(value,depth+1)
            elif (kind and type(value) in (int,str) and re.fullmatch(r'[a-zA-Z0-9_.:@/-]{1,256}',str(value))
                  and str(value).lower() not in (kind,key.lower(),'unknown','placeholder','null','none')):
                found.setdefault(kind,set()).add(str(value))
    visit(body)
    return {k:next(iter(v)) for k,v in found.items() if len(v)==1}


def resolve(schema,history,prompt,tool=''):
    values={}
    for key,spec in schema.get('properties',{}).items():
        kind=field(key)
        subject=resource(tool)
        if key=='id' and subject:kind=subject+'_id'
        if not kind or not isinstance(spec,dict):continue
        noun=kind[:-3]
        if noun in RESOURCES and noun!='task':
            if not re.search(r'\b(?:it|that|this|last|same|previous|current|latest)\b',prompt,re.I):continue
            if re.search(r'\b(?:create|make|add|new|another|different)\b',prompt,re.I) and key=='id':continue
            if key not in schema.get('required',[]) and subject!=noun and not re.search(r'\b'+noun+r'\b',prompt,re.I):continue
            if not history or kind not in history[-1]:continue
        elif key not in schema.get('required',[]) and not re.search(r'\b(?:this|that|last|same|previous|current|latest) '+noun+r'\b',prompt,re.I):
            continue
        ids=list(dict.fromkeys(r[kind] for r in reversed(history) if kind in r))
        if not ids:continue
        if len(ids)>1 and not re.search(r'\b(?:last|latest|most recent|current)\b',prompt,re.I):
            continue
        if re.search(r'\b(?:another|different|first|earlier|older|new)\b',prompt,re.I):continue
        value=ids[0]
        if spec.get('type')=='integer' and value.isdecimal():value=int(value)
        values[key]=value
    return values
