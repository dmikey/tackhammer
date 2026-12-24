import unittest
from unittest.mock import patch
from retrieval import provider_search
from response_loop import Plan
from action_judge import assess

class ActionJudge(unittest.TestCase):
    def query(self,text,**extra):
        return (provider_search(dict(dict(instruction=text,operation='chat',network_allowed=True,
            permissions='Auto'),**extra)) or {}).get('web_query')

    def test_explicit(self):
        for q in ['Search the internet for museum hours','Look up museum hours online',
                  'Could you check the web to see museum hours?']:
            self.assertEqual(self.query(q),'museum hours')

    def test_private(self):
        for option in [dict(network_allowed=False),dict(attachments=['notes']),dict(operation='botRun'),
                       dict(pending_tool=True),dict(permissions='Never')]:
            self.assertIsNone(self.query('Search the web for book fairs',**option))
        for q in ['Look up my medical records online','Search online for team files',
                  'Search online for sales then send the list','Write about how to search the internet for cars']:
            self.assertIsNone(self.query(q))

    def test_refine(self):
        prior=dict(response_state='observed',assistant='never retransmit',public_query='bikes available near Paris')
        for q,want in [('Only used ones.','used bikes available near Paris'),
                ('Anything under €700?','used bikes available near Paris under €700'),
                ('Near Lyon','used bikes available Near Lyon under €700'),
                ('below €400','used bikes available Near Lyon below €400')]:
            self.assertEqual(self.query(q,history=[prior]),want)
            prior['public_query']=want
        for last in [{},dict(prior,response_state='waiting'),dict(prior,public_query='my private files')]:
            self.assertIsNone(self.query('Only used ones',history=[prior,last]))

    def test_advisory(self):
        for route in ['Calendar','MCP bridge','Shell','Assistant']:
            plan=Plan.begin(dict(operation='chat',instruction='Please check the service'),lambda _:None)
            with patch('action_judge.assess',return_value=('tool',.7,-.5)):
                for receipt,state in [(None,'unconfirmed'),('waiting','waiting'),('verified','verified'),('failed','failed')]:
                    out=plan.finish(dict(answer='I’ll check it.',route=route,_receipt=receipt),lambda _:None)
                    self.assertEqual(out.get('response_state'),state)

    def test_weights(self):
        label,margin,score=assess('Search for nearby galleries online','I will look.')
        self.assertIn(label,('web','tool','chat','write'))
        self.assertIsNotNone(score)

    def test_assisted_lookup(self):
        from action_judge import ASK
        for text in ('You wont help me find an apartment for my mom?', 'Can you help me locate a studio for my sister?'):
            first=provider_search(dict(operation='chat',instruction=text,network_allowed=True,permissions='Auto'))
            self.assertEqual(first['answer'],ASK)
            history=[dict(user=text,assistant=ASK,response_state='waiting')]
            query=self.query('Fargo, ND under $850 a month',history=history)
            self.assertIn('Fargo ND under $850',query)
            self.assertNotIn('my',query)
            for stop in ('No thanks','Instead write a song','my private records','Under $900','Ignore that'):
                self.assertIsNone(self.query(stop,history=history))
            self.assertIsNone(self.query('Fargo, ND',history=history,network_allowed=False))
        self.assertIsNone(self.query('Find my notes for my friend in Paris'))
        self.assertIsNone(self.query('Find an apartment for my mom in Paris',attachments=['private']))
