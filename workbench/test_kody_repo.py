import json
import unittest
from unittest.mock import patch,AsyncMock
import agent_mcp,kody_repo,mcp_bridge,mcp_review
from test_kody_mcp import catalog

request='Push a private snapshot of https://github.com/example/demo at commit '+('a'*40)+' to Kody @sample/demo-source and verify it.'

class Tests(unittest.IsolatedAsyncioTestCase):
    def test_chat(self):
        with patch('agent_mcp.exchange',side_effect=[catalog(),dict(repoStatus='verified',repoCard={'items':[]},output='Verified')]) as send:
            result=agent_mcp.route(dict(_interactive=True,permissions='Auto',network_allowed=True,mcp_servers=['Kody'],mcp_keys=['id'],instruction=request),None)
            self.assertEqual(result['answer'],'Verified')
            spec=send.call_args.kwargs['repoSnapshot']
            self.assertEqual(spec['name'],'demo-source')
            self.assertEqual(mcp_review.preview('https://kody.codes/mcp?org=sample',send.call_args.kwargs,'read',auto=True)[1],'once')

    def test_scope(self):
        for url in ['https://kody.codes.evil/mcp?org=sample','https://kody.codes/mcp?org=sample&foo=x']:
            self.assertIsNone(mcp_bridge.official(url))
        self.assertEqual(mcp_bridge.official('https://kody.codes/mcp?org=sample')['id'],'kody')
        for text in ['Do not '+request,'How to '+request,request.replace('private','public'),request.replace('github.com','localhost')]:
            self.assertIsNone(kody_repo.plan(text))

    async def test_stops(self):
        c=AsyncMock()
        packet=dict(name='api',repoSnapshot=kody_repo.plan(request),arguments={},bindings={'search':'search','api':'api'})
        for org in ['sample','wrong']:
            r=await kody_repo.perform(c,packet,lambda x:dict(digest=x),lambda _:False,print,'https://kody.codes/mcp?org='+org)
            self.assertEqual(json.loads(r)['repoStatus'],'cancelled' if org=='sample' else 'failed')
        c.call_tool.assert_not_called()

    def test_scoped_connection(self):
        with patch('agent_mcp.exchange',side_effect=[catalog(),dict(repoStatus='cancelled',output='Skipped')]) as send:
            agent_mcp.route(dict(_interactive=True,permissions='Auto',network_allowed=True,
                mcp_servers=['Kody','Kody @sample'],mcp_keys=['general','org'],instruction=request),None)
            self.assertEqual([c.args[0] for c in send.call_args_list],[1,1])
