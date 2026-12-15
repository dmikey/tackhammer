"""Local stdio MCP server for read-only workspace development tools."""
import argparse
import json
from pathlib import Path
import sys
from workspace import tools

TOOL_NAMES={
    'workspace_search':('Search source using words and semantic vectors','query','/search'),
    'workspace_read':('Read a source file, an inclusive line range or a notebook cell','path','/read'),
    'workspace_files':('List source files, optionally filtered by prefix','prefix','/files'),
    'git_status':('Read current branch and working tree status',None,'/status'),
    'git_diff':('Read staged and unstaged changes',None,'/diff'),
    'git_log':('Read recent commits',None,'/log'),
}
VERSIONS={'2024-11-05','2025-03-26','2025-06-18','2025-11-25'}

def dispatch(root,method,params):
    if method=='initialize':
        requested=params.get('protocolVersion','2025-11-25')
        return dict(protocolVersion=requested if requested in VERSIONS else '2025-11-25',
                    serverInfo=dict(name='tackhammer-workspace',version='1.0.0'),
                    capabilities=dict(tools={}))
    if method=='ping':
        return {}
    if method=='tools/list':
        listing=[]
        for name,(description,key,_) in TOOL_NAMES.items():
            fields={key:dict(type='string',maxLength=1000)} if key else {}
            schema=dict(type='object',properties=fields,additionalProperties=False)
            if key and key!='prefix': schema['required']=[key]
            listing.append(dict(name=name,description=description,inputSchema=schema,annotations=dict(readOnlyHint=True)))
        return dict(tools=listing)
    if method=='tools/call':
        name=params.get('name')
        if name not in TOOL_NAMES: raise LookupError('Unknown workspace tool.')
        _,key,command=TOOL_NAMES[name]
        arguments=params.get('arguments',{})
        value=arguments.get(key,'') if key else ''
        try:
            if not isinstance(value,str) or len(value)>1000:
                raise ValueError('Expected short text tool input.')
            answer=tools(root,f'{command} {value}'.rstrip())
            return dict(content=[dict(type='text',text=answer)])
        except Exception as error:
            return dict(content=[dict(type='text',text=str(error))],isError=True)
    raise LookupError('Method unavailable.')

def main():
    p=argparse.ArgumentParser()
    p.add_argument('--workspace',type=Path,required=True)
    root=p.parse_args().workspace.resolve(strict=True)
    sdk=Path(__file__).resolve().parents[1]/'MCP'
    if sdk.is_dir():sys.path.insert(0,str(sdk))
    try:
        from mcp.server.mcpserver import MCPServer
    except ImportError:
        if sdk.is_dir():raise
    else:
        server=MCPServer('tackhammer-workspace')
        def register(name,description,key):
            import inspect
            def invoke(**kwargs):
                result=dispatch(root,'tools/call',dict(name=name,arguments=kwargs))
                if result.get('isError'):raise ValueError(result['content'][0]['text'])
                return result['content'][0]['text']
            params=[] if not key else [inspect.Parameter(key,inspect.Parameter.KEYWORD_ONLY,annotation=str,default='' if key=='prefix' else inspect.Parameter.empty)]
            invoke.__signature__=inspect.Signature(params)
            invoke.__annotations__={key:str} if key else {}
            server.tool(name=name,description=description)(invoke)
        for name,(description,key,_) in TOOL_NAMES.items():register(name,description,key)
        server.run(transport='stdio')
        return
    for line in sys.stdin:
        identity=None
        try:
            request=json.loads(line)
            if 'id' not in request: continue
            identity=request['id']
            response=dict(result=dispatch(root,request['method'],request.get('params',{})))
        except LookupError as error:
            response=dict(error=dict(code=-32601,message=str(error)))
        except (ValueError,KeyError,TypeError) as error:
            response=dict(error=dict(code=-32602,message=str(error)))
        print(json.dumps(dict(jsonrpc='2.0',id=identity,**response)),flush=True)

if __name__=='__main__':
    main()
