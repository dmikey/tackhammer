"""Ordered, checkpointed tracker operations. A lost acknowledgement is never a retry signal."""
from goal_ledger import Plan
from goal_readback import readback
import json


def batch(request,index,exchange,progress,tool=None,items=None,goal=None,record=None):
    from mcp_plan import create_rank
    server=request['mcp_keys'][index]
    def paused(reason):
        return dict(_receipt='waiting',mcp_context=server,route='MCP',answer=reason,
                    **({'mcp_receipt':record} if record else {}))
    if record:
        try:
            plan=Plan.load(record['snapshot'])
        except (ValueError,KeyError,TypeError):
            return paused('The saved plan is unreadable. I left the remaining items untouched.')
        if plan.server!=server or record.get('server')!=server or record.get('thread')!=request.get('session_id'):
            return paused('The destination or conversation changed. No items were submitted.')
        listing=exchange(index,kind='discover',query=plan.tool+' create issue task')
        candidates=[t for t in listing.get('tools',[]) if t.get('name')==plan.tool and t.get('digest')==plan.digest] if isinstance(listing,dict) else []
        if len(candidates)!=1:return paused('The tool changed or is unavailable. Review the destination before continuing.')
        tool=candidates[0]
    else:
        plan=Plan.new(goal,server,tool['name'],tool['digest'],items)
    kind=next((k for k in ('issue','task') if create_rank(plan.tool,k)),None)
    rows=plan.items
    if (not kind or not rows or not request.get('session_id') or
        any(set(row)!={'team','title','description'} or not all(isinstance(v,str) and v.strip() for v in row.values()) for row in rows)):
        return paused('This plan needs a supported tracker and an unambiguous team.')
    def save():
        nonlocal record
        record=dict(server=server,thread=request['session_id'],workflow='batch',snapshot=plan.dump(),
                    done=str(plan.index),total=str(len(rows)),phase=plan.phase)
        return exchange.checkpoint(record)
    def args(i):
        return dict(rows[i],description=rows[i]['description'].rstrip()+'\n\nTackhammer ref: '+plan.marker(i))
    records=[]
    def check(i,ref):
        progress(f'Verifying {kind} {i+1} of {len(rows)}')
        return readback(exchange,index,ref,dict(args(i),kind=kind))
    try:
        for i,ref in enumerate(plan.refs):
            row=check(i,ref)
            if not row or row['identifier']!=ref:return paused('A previously confirmed item changed or is unavailable. I paused the plan.')
            records.append(row)
        while plan.phase!='complete':
            i=plan.index
            ref=None
            if plan.phase=='ready':
                progress(f'Reviewing {kind} {i+1} of {len(rows)}')
                plan.begin()
                if not save():return paused('I couldn’t save this step. I stopped before submitting it.')
                result=exchange(index,kind='call',name=plan.tool,digest=plan.digest,arguments=args(i))
                if isinstance(result,str) and result.startswith('Skipped'):
                    return dict(route='MCP',mcp_context=server,_receipt='cancelled',answer=f'Stopped with {i} confirmed items. No more items will be submitted.')
                if isinstance(result,dict) and not result.get('failed'):
                    try:
                        body=json.loads(result['output'])
                        ref=body.get('identifier') or body.get('id')
                    except (ValueError,TypeError,KeyError,AttributeError):pass
            row=check(i,ref)
            if not row or row['identifier'] in plan.refs:
                return paused(f'I confirmed {i} of {len(rows)} items. I couldn’t verify item {i+1}, so I stopped without repeating it.')
            records.append(row)
            plan.confirm(row['identifier'])
            if not save():return paused('I couldn’t save the verified result. Check the destination before continuing.')
    except (OSError,ValueError,RuntimeError,KeyError,TypeError):
        return paused('The plan was interrupted. I did not retry the write.')
    from mcp_cards import present
    result=dict(route='MCP',mcp_context=server,_receipt='verified',verified=True,
                answer='Verified '+str(len(records))+' items.\n'+'\n'.join(f"• {r['identifier']} · {r['title']}" for r in records),
                mcp_receipt=dict(server=server,workflow='created_items',
                    **{'item_'+str(i):value for i,value in enumerate(plan.refs,1)}))
    present(result,request['mcp_servers'][index],'list_'+kind+'s',json.dumps(records))
    return result
