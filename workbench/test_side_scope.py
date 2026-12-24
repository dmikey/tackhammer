import unittest
from chat_router import side_scope
from reply_quality import applies, recycled_phrase, phrase_choice

class SideScope(unittest.TestCase):
    def setUp(self):
        self.parent=[dict(user='Write an invite to Seaport at noon.',assistant='Join us at Seaport at noon!')]
        self.req=dict(operation='side',mode='Automatic',_interactive=True,main_history=self.parent,history=[])
    def scope(self,text):
        return side_scope(dict(self.req,instruction=text))
    def test_independent(self):
        for text in ('Suggest one name for a pottery club.', 'What causes snow?', 'Write a poem that mentions a wolf.', 'Explain Python generators.'):
            self.assertEqual(self.scope(text)['main_history'],[])
        self.assertEqual(self.req['main_history'],self.parent)
    def test_inherit(self):
        for text in ('Make it shorter.', 'Where is Seaport located?', 'What did I ask?', 'Summarize the main conversation.', 'Move it to Friday at 5 PM.'):
            self.assertEqual(self.scope(text)['main_history'],self.parent,text)
    def test_local(self):
        self.req['history']=[dict(user='Suggest one name for a pottery club.',assistant='The Clay Club')]
        text='Make it shorter.'
        self.assertTrue(applies(self.scope(text),text))
        self.assertEqual(self.scope('What time was in the main chat?')['main_history'],self.parent)
        self.req['main_history']=None
        self.assertIsNone(self.scope('Summarize the main chat.')['main_history'])
    def test_parent_observation_refresh(self):
        self.assertEqual(self.scope('Please recheck')['main_history'], [])
        self.req['main_history'] = [dict(user='Show changes', assistant='Clean', observation='DIFF')]
        self.assertTrue(self.scope('Please recheck')['main_history'])
        self.assertFalse(self.scope('Refresh the art club logo')['main_history'])
        self.req['history'] = [dict(user='Show README', assistant='Here', observation='READ')]
        self.assertFalse(self.scope('Please recheck')['main_history'])

    def test_cycle(self):
        pairs=[('Suggest a name for a bakery','The Rolling Pin'),('Another','Crust House')]
        self.assertTrue(recycled_phrase('Another',pairs,'Rolling Pin!'))
        self.assertFalse(recycled_phrase('Restore the original',pairs,'The Rolling Pin'))
        self.assertEqual(phrase_choice('Another',pairs,'Rolling Pin!\nDough Light'),'Dough Light')
    def test_longer_brief(self):
        self.req['history']=[dict(user='Suggest one title for a painting.',assistant='Clouds')]
        self.req['history']+=[dict(user='Another.',assistant='Title '+str(i)) for i in range(6)]
        self.assertTrue(applies(self.scope('Another.'),'Another.'))
        self.assertTrue(recycled_phrase('Another.',[('Suggest a title','Glow in the mountain mist')],'Hidden in the mountain mist'))
        self.assertFalse(recycled_phrase('Keep the ending.',[('Suggest a title','Glow in the mountain mist')],'Hidden in the mountain mist'))

    def test_audience_is_not_the_event(self):
        from tiny_policy_verify import reconstruct
        b=reconstruct('Move it to Friday at 8 AM.',[dict(user='Write a single sentence inviting colleagues to a sale at Blue Hall on Sunday at noon.',assistant='Join us for a sale at Blue Hall on Sunday at noon.')])
        self.assertEqual(b.schedule_revision(),'Join us for a sale at Blue Hall on Friday at 8 AM.')
    def test_unrequested_daypart_removed_on_reschedule(self):
        from tiny_policy_verify import reconstruct
        b=reconstruct('Move it to Friday at 8 AM.',[dict(user='Write a single sentence inviting colleagues to a sale at Blue Hall on Sunday at noon.',assistant='Join us for lunch and a sale at Blue Hall on Sunday at noon.')])
        self.assertEqual(b.schedule_revision(),'Join us for a sale at Blue Hall on Friday at 8 AM.')
    def test_local_edit_does_not_intercept_tools(self):
        from reply_quality import side_phrase_edit
        row=dict(user='Suggest one name for a craft club.',assistant='Glue Crew')
        self.req['history']=[row]
        self.assertTrue(side_phrase_edit(self.scope('Give me another.')))
        self.assertFalse(side_phrase_edit(self.scope('Generate another image.')))
        row['attachments']=['file']
        self.assertFalse(side_phrase_edit(self.scope('Another.')))
    def test_followup_after_explicit_parent_question(self):
        self.req['history']=[dict(user='What date was in the main chat?',assistant='Thursday')]
        self.assertTrue(self.scope('Where is it?')['main_history'])
        self.assertFalse(self.scope('Suggest a name for a cafe.')['main_history'])
    def test_repeat_user_facts(self):
        from tiny_policy_verify import event_details
        history=[dict(user='Write a single sentence inviting colleagues to a sale at Blue Hall on Sunday at noon.',assistant='Join us!'),dict(user='Move it to Friday at 8 AM.',assistant='Stale Wednesday text.')]
        self.assertEqual(event_details('Where and when is the sale?',history),'Blue Hall on Friday at 8 AM.')
        self.assertIsNone(event_details('When is the dance?',history))
        self.assertIsNone(event_details('When is the sale?',history+[dict(user='Change the venue to Red Barn.')]))
