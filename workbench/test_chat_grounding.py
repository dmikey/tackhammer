import unittest
from unittest.mock import patch
from profiles import context
from longform import short_recall


class GroundingTests(unittest.TestCase):
    def test_skill_collision(self):
        catalog = {('skill', 'tidy'): ('tidy', 'Keep original records in place', 'Clean records')}
        with patch('profiles.catalog', return_value=catalog):
            prompt='Keep the original setting in place.'
            self.assertIn('$tidy', context('',prompt)[1])
            self.assertFalse(context('',prompt,infer_skills=False)[1])
            self.assertIn('$tidy',context('','$tidy '+prompt,infer_skills=False)[1])

    def test_extract_only(self):
        history=[dict(user='What did they bring?',assistant='They brought a wool blanket.')]
        question='What did they bring? Two words.'
        self.assertEqual(short_recall(question,history,lambda *a:'Wool blanket.'),'Wool blanket')
        for answer in ('blue blanket','blanket','UNKNOWN','They brought a wool blanket.'):
            self.assertFalse(short_recall(question,history,lambda *a:answer))
        self.assertFalse(short_recall(question,[],self.fail))
        self.assertFalse(short_recall('Write a new ending.',history,self.fail))

    def test_action_not_location(self):
        from longform import object_span
        pair=dict(user='Describe a potter who places a clay bowl beside a brass lamp.',
                  assistant='The brass lamp cast its light on the clay bowl.')
        query='What did the potter place? Two words.'
        self.assertEqual(object_span(query,pair,2),'clay bowl')
        self.assertIsNone(object_span('What did the guest place?',pair,2))
        self.assertIsNone(object_span(query,dict(pair,assistant='Just the lamp.'),2))

    def test_missing_setting_repaired(self):
        from longform import scene_brief,short_scene,object_span
        prompt='Write a sentence about a mechanic who carries a brass gauge into a garage.'
        replies=iter(['The mechanic carried the gauge.', 'The mechanic carried a brass gauge into the garage.', 'PASS'])
        text,ok=short_scene(scene_brief(prompt,[]),lambda *a,**kw:next(replies))
        self.assertTrue(ok)
        self.assertIn('garage',text)
        self.assertEqual(object_span('What did the mechanic carry?',dict(user=prompt,assistant=text),2),'brass gauge')

    def test_participle_objects_without_decoding(self):
        for verb,action in [('pack','packing'),('move','moving'),('carry','carrying')]:
            history=[dict(user=f'Describe a guide {action} a linen pouch beneath a blue shelf.',
                          assistant='A linen pouch rests beneath the blue shelf.')]
            self.assertEqual(short_recall(f'What did the guide {verb}? Two words.',history,self.fail),'linen pouch')

    def test_shared_revision(self):
        from draft_contract import shared_revision
        prompt='Rewrite the invitation in a friendly tone. Keep the location and time.'
        row=dict(user='Write a short invitation for lunch on Monday at noon in Oak Hall.',
                 assistant='Come for lunch in Oak Hall on Monday at noon.')
        
        self.assertFalse(shared_revision(prompt,[]))
        self.assertFalse(shared_revision(prompt,[dict(row,origin_chat='other')]))
        self.assertFalse(shared_revision('Write a new invitation for Friday.',[row]))
        contract=shared_revision(prompt,[row])
        self.assertTrue(contract.issue('Come to Oak Hall on Monday at noon or Tuesday.'))
        self.assertTrue(contract.issue('Enjoy lunch with friends on Monday in Oak Hall.'))
