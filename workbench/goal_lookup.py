"""Recover only schema-pinned, repeatable reads. Never save credentials or arbitrary payloads."""
import json
import re


def eligible(tool,args):
    name=tool.get('name','')
    return (tool.get('repeatable_read') is True and tool.get('read_only') is True
            and re.fullmatch(r'[A-Za-z0-9._-]{1,100}',name)
            and isinstance(args,dict) and len(args)<=5 and all(
                re.fullmatch(r'(?i)(?:[a-z]+_)?id|limit|offset|page',key)
                and (type(value) is int and 0<=value<=100000 or
                     type(value) is str and re.fullmatch(r'[A-Za-z0-9_.:-]{1,100}',value))
                for key,value in args.items()))


def reconnect(request,record,index,exchange):
    server=record.get('server')
    if not server or not record.get('thread') or record['thread']!=request.get('session_id'):return
    name=record.get('name')
    keys=request.get('mcp_keys') or []
    if (keys.count(server)!=1 or keys.index(server)!=index or not record.get('digest')
            or not isinstance(name,str) or not re.fullmatch(r'[A-Za-z0-9._-]{1,100}',name)):return
    try:args=json.loads(record['arguments'])
    except (KeyError,TypeError,ValueError):return
    listing=exchange(index,kind='discover',query=name)
    if not isinstance(listing,dict) or not isinstance(listing.get('tools'),list):return
    tools=[t for t in listing.get('tools',[]) if isinstance(t,dict) and t.get('name')==name and t.get('digest')==record.get('digest')]
    if len(tools)!=1 or not eligible(tools[0],args):return
    result=exchange(index,kind='call',name=name,digest=record['digest'],arguments=args)
    if not isinstance(result,dict) or result.get('failed') is not False or not result.get('output'):return
    from mcp_review import readable_result
    from mcp_cards import render
    response=dict(route='MCP',mcp_context=server,_receipt='returned',answer=readable_result(result['output']))
    render(response,request['mcp_servers'][index],name,result['output'])
    if result.get('refs'):response['mcp_receipt']=dict(result['refs'],server=server)
    return response
