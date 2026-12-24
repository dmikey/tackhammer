import unittest
from unittest.mock import patch
import engine
import memory_router as m
from vectors import encoder

class Profile(unittest.TestCase):
    def test_profile_precedes_history_and_skips_generation(self):
        for op in ('chat','side','localConversation'):
            for mode in ('Automatic','4B local','0.6B local'):
                req=dict(operation=op,mode=mode,profile_name='River',
                         instruction='What’s my name?',spoken_style=True,
                         saved_facts=[dict(kind='personal',text='Call me Mo.')],
                         history=[dict(user='What is my name?',assistant='I do not know.')])
                with patch.object(engine,'_handle',side_effect=AssertionError):
                    self.assertEqual(engine.handle(req)['answer'],'Your name is River.')
                    req['profile_name']=''
                    self.assertEqual(engine.handle(req)['answer'],'Your name is Mo.')
                    del req['saved_facts']
                    self.assertIn('What should I call you',engine.handle(req)['answer'])

    def test_voice_and_attachment_boundaries(self):
        req=dict(operation='localConversation',instruction='Welcome back',mode='Automatic',
                 spoken_style=True,profile_name='Bo',user_memory='',saved_facts=[],
                 project_memory=[['private']],permissions='Full')
        with patch.object(engine,'local_chat',return_value={'answer':'ok'}) as chat:
            engine.handle(req)
            data=chat.call_args.args[0]
            self.assertEqual(data['profile_name'],'Bo')
            self.assertIn('saved_facts',data)
            self.assertNotIn('project_memory',data)
            self.assertFalse(data['network_allowed'])
            engine.handle(dict(req,image_notes='image'))
            self.assertNotIn('profile_name',chat.call_args.args[0])

    def test_no_interception(self):
        for extra in [dict(pdf_pages=[]),dict(pending_tool='pending'),dict(mode='Literal'),
                      dict(instruction='Explain what my name means'),dict(operation='botRun')]:
            req=dict(operation='chat',instruction='What is my name?',profile_name='Ari')
            self.assertIsNone(m.profile_answer({**req,**extra}))

@unittest.skipUnless(encoder() is not None,'requires the bundled embedding model')
class PersonalRecall(unittest.TestCase):
    def batch(self,*texts,**extra):
        req=dict(operation='digestMemory',learn_memory=True,
                 history=[dict(user=t,assistant='I prefer pasta.') for t in texts])
        return engine.handle({**req,**extra})['learned_facts']

    def test_semantic_new_session(self):
        facts=self.batch('I spend my weekends climbing mountains.')
        self.assertEqual(len(facts),1)
        q='What outdoor activity do I enjoy?'
        self.assertFalse(m.words(q)&m.words(facts[0]['text']))
        self.assertEqual(m.recall(q,dict(saved_facts=facts))[1],[facts[0]['text']])
        self.assertEqual(m.recall(q,dict(saved_facts=[]))[1],[])

    def test_competing_memories(self):
        facts=self.batch('I enjoy restoring antique clocks.', 'I usually program in Kotlin.',
                         'I spend my weekends climbing mountains.')
        req=dict(operation='chat',profile_name='Rio',saved_facts=facts,history=[],user_memory='')
        with patch.object(engine,'_handle',side_effect=AssertionError):
            for q,expected in [('What outdoor activity do I enjoy?', 'mountains'),
                               ('Which programming language do I normally use?', 'Kotlin'),
                               ('Which town do I live in?', 'don’t have')]:
                self.assertIn(expected,engine.handle(dict(req,instruction=q))['answer'])

    def test_semantic_collapse(self):
        facts=self.batch('Brevity works best for me.')
        update=self.batch('I prefer short answers.',saved_facts=facts)
        self.assertEqual(update[0]['replaces'],[facts[0]['text']])
        self.assertEqual(self.batch('I enjoy climbing.',saved_facts=facts)[0]['replaces'],[])
        self.assertIn('Brevity works best for me.',m.recall('Explain recursion.',dict(saved_facts=facts))[1])

    def test_privacy(self):
        self.assertFalse(self.batch('I prefer red.',learn_memory=False))
        self.assertFalse(self.batch('I like red today.', 'My password is supersecret.',
                        'I prefer green for this project.', 'I like blue. Do not remember this.',
                        'I need help right now.', 'Do I like apples?', '/bash echo I like books'))
