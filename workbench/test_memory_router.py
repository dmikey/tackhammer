import unittest
from unittest.mock import patch
import numpy as np
import memory_router as router
from intent import TurnVectors


class Model:
    np=np
    def __init__(self):
        self.count=0

    def encode(self,texts):
        self.count+=len(texts)
        def embed(s):
            s=s.lower()
            v=np.array([any(w in s for w in ('podcast','radio','vocals')),
                        'agreed' in s, 'flower' in s],np.float32)
            return v/max(1,np.linalg.norm(v))
        return np.stack([embed(t) for t in texts])


class Recall(unittest.TestCase):
    def setUp(self):
        self.model=Model()
        self.enterContext(patch('vectors.encoder',return_value=self.model))
        self.enterContext(patch.object(router,'_cache',TurnVectors(512)))

    def test_related_decisions_reuse_and_forgetting(self):
        req=dict(project_memory=[[dict(user='Radio',assistant='We agreed on stereo.'),
                                  dict(user='Vocals',assistant='Use a compressor.')]],
                 user_memory='Podcast voice in mono\nFlower arrangement')
        query='Podcast production'
        domains,notes=router.recall(query,req)
        self.assertIn('audio',domains)
        self.assertTrue(any('stereo' in n for n in notes))
        self.assertIn('Podcast voice in mono',notes)
        self.assertNotIn('Flower arrangement',notes)
        count=self.model.count
        self.assertEqual((domains,notes),router.recall(query,req))
        self.assertEqual(count,self.model.count)
        self.assertEqual([],router.recall(query,{})[1])

    def test_never_recall_tool_output_or_rejected_turns(self):
        req=dict(project_memory=[[dict(user='Podcast',assistant='private',**extra)
            for extra in [dict(outcome='needs-work'),dict(observation='TERMINAL'),
                          dict(source_paths=['podcast.txt'])]]])
        self.assertEqual([],router.recall('Podcast',req)[1])

    def test_missing_encoder(self):
        with patch('vectors.encoder',return_value=None):
            self.assertEqual(([],[]),router.recall('Podcast',{}))

    def test_local_learning_scope_and_vectors(self):
        original=self.model.encode
        self.model.encode=lambda texts:np.pad(original(texts),((0,0),(0,253)))
        def learn(text,**changes):
            req=dict(instruction=text,operation='chat',learn_memory=True,root='/one')
            return router.learn({**req,**changes})
        personal=learn('I prefer radio podcasts.')
        project=learn('We agreed on stereo vocals.')
        self.assertEqual('personal',personal[0]['kind'])
        self.assertEqual('project',project[0]['kind'])
        self.assertEqual([],learn('We agreed on stereo vocals.',root=''))
        self.assertEqual([],learn('I prefer radio.',learn_memory=False))
        self.assertEqual([],learn('I prefer radio.',operation='side'))
        self.assertEqual([],learn('I prefer radio. My password is xyz'))
        self.assertEqual([],learn('Do I prefer radio?'))
        self.assertEqual(['I prefer radio podcasts.'],router.recall('Podcast',dict(saved_facts=personal))[1])
        self.assertEqual([],router.recall('Podcast',dict(saved_facts=[]))[1])

    def test_semantic_sources_are_scoped_and_fit(self):
        req=dict(project_memory=[
            [dict(user='Radio',assistant='We agreed on stereo.',origin_chat='chat-a'),
             dict(user='Vocals',assistant='Use compression.',origin_chat='chat-a')],
            [dict(user='Flower',assistant='Pink.',origin_chat='chat-b')]])
        origins={}
        _,notes=router.recall('Podcast',req,origins=origins)
        text,links=router.memory_block(notes,origins)
        self.assertEqual(links,['chat-a'])
        self.assertNotIn('chat-a',text)
        self.assertNotIn('Flower',text)
        self.assertIn('stereo',text)
        self.assertEqual([],router.memory_block(['x'*1395]+notes,origins)[1])
        self.assertEqual([],router.memory_block(['local preference'],origins)[1])

    def test_scoped_link_after_revision(self):
        history=[dict(user='Prepare a podcast launch',assistant='ok'),dict(user='Polish it',assistant='ok')]
        prior=dict(user='Radio',assistant='We agreed on stereo.',origin_chat='prior')
        prompt='Revise it and preserve the original technical decisions'
        sources={}
        _,notes=router.recall(prompt,dict(history=history,project_memory=[[prior]]),origins=sources)
        self.assertTrue(any('stereo' in note for note in notes))
        self.assertIn('prior',sources.values())
        self.assertEqual(router.recall(prompt,dict(history=history))[1],[])

class ProjectStyle(unittest.TestCase):
    def test_only_accepted_style(self):
        req=dict(learn_memory=True,root='/one',relative='file.py',operation='apply')
        patch_text='+    if value:\n+        return value\n+    return None'
        with patch.object(router,'learn',side_effect=lambda request:request['instruction']):
            self.assertEqual(router.accepted_style(req,patch_text),'In this project, Python indentation uses 4 spaces.')
            self.assertEqual(router.accepted_style(dict(req,learn_memory=False),patch_text),[])
            self.assertEqual(router.accepted_style(dict(req,operation='preview'),patch_text),[])
            self.assertEqual(router.accepted_style(req,patch_text+'\n+\treturn x'),[])

class ProfileScope(unittest.TestCase):
    def test_no_unrequested_salutation(self):
        for prompt in ('Write a sentence about a cyclist.', 'Hi, draft an email.',
                       'Do not use my name.', 'Rewrite the first line.', 'Explain rain.'):
            self.assertEqual(router.conversational_name({'profile_name':'Jo'}, prompt), '')

    def test_profile_remains_available(self):
        for prompt in ('Hello!', 'Use my name in the dedication.', 'Sign it with my name.'):
            self.assertEqual(router.conversational_name({'profile_name':'Jo'}, prompt), 'Jo')
