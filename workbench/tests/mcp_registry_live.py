"""Opt-in read-only integration check. Requires interactive browser authorization."""
import asyncio,json,sys
from pathlib import Path
import mcp_bridge as bridge

async def main():
    registry=json.loads(Path(bridge.__file__).with_name('mcp-registry.json').read_text())
    provider=sys.argv[1] if len(sys.argv)>1 else 'impulse'
    entry=next(e for e in registry['servers'] if e['id']==provider)
    assert entry['address'].startswith('https://')
    command='/mcp '+entry['address']+' test '+entry['id']
    def approve(question,options,**kwargs):
        if question==command and options==['Allow once']: return options[0]
        if options==['Open browser'] and kwargs.get('source')=='MCP sign-in':
            print(question,flush=True)
            return options[0]
        return None
    bridge.ask=approve
    result=json.loads(await asyncio.wait_for(bridge.execute(command,''),220))
    print(result['status'],result['tools_seen'],flush=True)
    assert result['status']=='verified'
    assert set(entry['requiredTools'])<=set(result['verified_tools'])
    refreshed=json.loads(await asyncio.wait_for(bridge.execute(command,''),220))
    assert refreshed['status']=='verified'
    print('Repeated discovery passed',refreshed['tools_seen'])
    if provider!='impulse':return
    import profiles,tempfile
    from unittest.mock import patch
    with tempfile.TemporaryDirectory() as tmp,patch.object(profiles,'HOME',Path(tmp).resolve()):
        cmd='/mcp '+entry['address']+' install-skill impulse-connect'
        def review(q,opts,**kw):
            if q==cmd: return 'Allow once'
            if kw.get('source')=='Impulse · Skill review' and 'impulse_auth_status' in q: return 'Install skill'
            return approve(q,opts,**kw)
        bridge.ask=review
        reply=await bridge.execute(cmd,'','Ask first')
        print(reply)
        assert ('skill','impulse-connect') in profiles.catalog('')
        text,names,_=profiles.context('',profiles.slash('','/impulse-connect'))
        assert '$impulse-connect' in names and 'impulse_get_overview' in text
        print('Slash skill guidance verified')
    assert {'impulse_auth_status','impulse_get_overview'}<=set(result['verified_tools'])

if __name__=='__main__': asyncio.run(main())
