"""Provider-independent catalog visibility, separate from model accuracy."""
import json
import unittest

from agent_mcp import select, missing_input

DOMAINS = ('deployment','issue','invoice','run','dataset','page','document','report',
           'event','incident','repository','package','forecast','project','release','record')
VERBS = ('list','get','search','update','create','archive','verify','monitor')


def examples():
    for noun in DOMAINS:
        for verb in VERBS:
            # Rotate both candidate position and schema size without provider IDs.
            for position in (0,3,7):
                actions=list(VERBS)
                actions.remove(verb)
                actions.insert(position,verb)
                tools=[]
                for op in actions:
                    key='query' if op=='search' else 'workspace' if op in ('list','create') else noun+'_id'
                    fields={'optional_'+str(i):dict(type='string',description='Extra detail '*8) for i in range(24)}
                    fields[key]=dict(type='string')
                    tools.append(dict(name=op+'_'+noun,description='Use for '+op+' '+noun,
                                      schema=dict(type='object',properties=fields,required=[key])))
                required=tools[position]['schema']['required'][0]
                yield f'Please {verb} the {noun} with {required} ref-42',tools,position,required


class CatalogBudget(unittest.TestCase):
    def test_visibility(self):
        for text,tools,position,key in examples():
            with self.subTest(text=text,position=position):
                def inspect(_,message):
                    catalog=json.loads(message)['catalog']
                    self.assertLessEqual(len(json.dumps(catalog)),4800)
                    self.assertEqual(len(catalog),8)
                    self.assertEqual(catalog[position]['schema']['fields'][key],'string')
                    return json.dumps(dict(name=catalog[position]['name'],arguments={key:'ref-42'}))
                tool,args=select(text,tools,inspect)
                self.assertIs(tool,tools[position])
                self.assertIsNone(missing_input(text,tool,args))
                self.assertEqual(missing_input(text,tool,{key:'invented'}),key)

    def test_unoffered_rejected(self):
        text,tools,_,_=next(examples())
        tools[0]['schema']['required']=['x'*5000]
        self.assertIsNone(select(text,tools,lambda *_:json.dumps(dict(name=tools[0]['name'],arguments={}))))

    def test_discovery_is_not_source_material(self):
        from unittest.mock import patch
        from agent_mcp import route
        with patch('agent_mcp.exchange') as send:
            for name in ['Atlas','Orchard','PulseDesk','Library']:
                for noun in ['document','ticket','comment','task','record','event']:
                    request=dict(_interactive=True,network_allowed=True,permissions='Auto',
                                 instruction=f'Make a {noun} about this',mcp_context='id',
                                 mcp_servers=[name],mcp_keys=['id'],
                                 history=[dict(user=f'Can you use {name}?',assistant='Yes.')])
                    self.assertEqual(route(request,None)['_receipt'],'waiting')
            send.assert_not_called()
