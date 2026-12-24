import unittest
from unittest.mock import Mock
from longform import target,scene_memory,story_revision,passage
from artifact_tool import run, resume_claims
from verse import compose

class WritingRange(unittest.TestCase):
    def test_local_recall_reuses_only_accepted_lines(self):
        import numpy as np
        from unittest.mock import patch
        cache={}
        history=['start','Lara dropped the ring in the sea.','end']
        with patch('vectors.encoder') as encoder:
            encode=encoder.return_value.encode
            encode.side_effect=lambda batch:np.ones((len(batch),3))
            scene_memory(history,'ring',cache)
            scene_memory(history,'lost',cache)
            encode.assert_called_with(['lost'])
            self.assertIn('ring',scene_memory(history,'ring',{}))
            encode.assert_called_with(['ring',history[1]])
            scene_memory(['start']+[f'The ring went to station number {i}.' for i in range(300)]+['end'],'ring',cache)
            self.assertEqual(len(cache),256)

    def test_story(self):
        self.assertEqual(target('Write a 450 word short story about winter.'),450)
        prior=['The ice cracked.', 'Mae gave her key to the conductor.', 'The train left.']
        self.assertIn('key',scene_memory(prior,'Unlock the door.'))
        previous=dict(user='Write a chapter about ice.',assistant='\n\n'.join(prior+['end '*115]))
        self.assertIn('key',story_revision('Retell it from his perspective.',previous)[1])
        self.assertFalse(story_revision('Rewrite it as a poem.',previous)[0])

    def test_inner_repeat(self):
        copied='The carriage rattled over the last stretch of track before dusk.'
        self.assertFalse(passage('A new start. '+copied+' An end.',[copied],4))

    def test_fixed_poem(self):
        history=[dict(user='Write a poem in four lines',assistant='A long day\nAnother mile\nDeep snow\nNo lamp')]
        draft=Mock(side_effect=[history[0]['assistant'],'Two\nLines','Shoes\nTracks\nAn owl\nHome'])
        self.assertEqual(compose('Another one',history,draft),'Shoes\nTracks\nAn owl\nHome')

    def test_resume(self):
        req=dict(instruction='Draft a resume for a test engineer. Trained 6 staff.',artifact_format='md',mode='Automatic')
        chat=Mock(side_effect=[dict(answer='Managed 80 staff.'),dict(answer='Trained 6 staff.')])
        self.assertEqual(run(req,chat)['artifact']['source'],'Trained 6 staff.')
        self.assertEqual(chat.call_count,2)
        self.assertEqual(resume_claims('1. Saved 1,000 hours, up 23 percent'),{'1000','23%'})
        with self.assertRaises(ValueError):
            run(req,Mock(return_value=dict(answer='Invented 45 jobs.')))

    def test_new_direction_after_shortening(self):
        from reply_quality import phrase_choice
        turns=[('Suggest a tagline for a pottery studio.', 'Shape your own clay.'),('Shorter.', 'Shape clay')]
        options='Shape pottery\nWheel therapy'
        self.assertEqual(phrase_choice('Another option.',turns,options),'Wheel therapy')
        self.assertEqual(phrase_choice('Keep the same opening.',turns,options),'Shape pottery')

    def test_media_revisions(self):
        from reply_quality import media_brief
        req=dict(instruction='Another one.',history=[dict(user='Create a poster from this photograph.')])
        self.assertIn('perspective',media_brief(req))
        self.assertFalse(media_brief(dict(instruction='Read the departure time.')))
        self.assertNotIn('perspective',media_brief(dict(instruction='Replace one word in this caption.')))

    def test_focus(self):
        from pdf_context import quick_context
        pages=['noise '*200]*105
        pages[54:56]=['Harbor reopening','Cut the ribbon at noon']
        body,_=quick_context(pages,'Compare pages 55–56',lambda body:len(body)<500)
        self.assertIn('[Page 55]',body)
        self.assertIn('noon',body)
        self.assertNotIn('noise',body)
        with self.assertRaises(ValueError):
            quick_context(pages,'Read page 137',lambda body:len(body)<500)
        pages[54]='water '*300+'\nKiln fires at 830 degrees.\n'+'water '*200
        body,_=quick_context(pages,'Previous question for context only: Which kiln?\nCurrent request: How hot?',lambda s:len(s)<3000)
        self.assertIn('830',body)

    def test_remove_fabricated_contact_only_when_evidence_survives(self):
        req=dict(instruction='Draft a resume. Mai taught 8 people to use the new accounting software.',artifact_format='md',mode='Automatic')
        body='Mai taught 8 people to use the new accounting software.'
        chat=Mock(return_value=dict(answer='mai@fake.example\n'+body))
        self.assertEqual(run(req,chat)['artifact']['source'],body)
        with self.assertRaises(ValueError):
            run(req,Mock(return_value=dict(answer=body.replace('8','900'))))

    def test_delimited_evidence(self):
        chat=Mock()
        req=dict(instruction='Write a CV. Use only the following facts: Alex Li, Editor, 2017–2020. Edited 33 articles.',artifact_format='md',mode='Automatic')
        body=run(req,chat)['artifact']['source']
        self.assertEqual(body,'# Alex Li\n\nEditor, 2017–2020.\n\n- Edited 33 articles.')
        chat.assert_not_called()

    def test_revision_tracks_each_source_scene(self):
        from longform import story_revision
        source=['Sal opens the hatch. '*18,'Rain fills the hold. '*17,'Sal escapes by raft. '*16]
        size,brief=story_revision('Retell it from the viewpoint of the raft.',dict(user='Write a 300 word story about Sal.',assistant='\n\n'.join(source)))
        self.assertEqual(size,300)
        for n,part in enumerate(source,1):
            self.assertIn(part.strip(),brief.source(n,3))

    def test_tone_sequence(self):
        history=[dict(user='Write a poem in four lines about snow.',assistant='Leaf\nRime\nBlackbird\nIce')]
        draft=Mock(return_value='Fox\nIn white\nIts tracks\nAre mine')
        self.assertTrue(compose('Another version with a playful voice.',history,draft))
        prompt=draft.call_args.args[1]
        self.assertIn('snow',prompt)
        self.assertIn('playful',prompt)
        self.assertIn('exactly 4',prompt)
        self.assertIsNone(compose('Make it an email.',history,draft))

    def test_verse_form_recovery(self):
        draft=Mock(side_effect=['Cold\nDark','1. Night\n2. falls\n3. softly'])
        self.assertEqual(compose('Write a poem in three lines about fog.',[],draft),'Night\nfalls\nsoftly')
        from verse import line_target
        self.assertEqual(line_target('Write about eight lines'),0)
        self.assertEqual(line_target('Write eight lines about a boat'),8)

    def test_explicit_role_edit(self):
        old=dict(title='CV',format='md',source='# Leila\n\nDesigner at Cascade since 2018.\n\n- Led 5 projects.')
        chat=Mock()
        result=run(dict(artifact=old,mode='Automatic',instruction='Change the job title to Lead Designer. Keep all dates.'),chat)
        self.assertEqual(result['artifact']['source'],old['source'].replace('Designer','Lead Designer'))
        chat.assert_not_called()

    def test_timing_and_tone(self):
        from draft_contract import reconstruct
        original='Write an invitation for a picnic on Friday at 2 PM.'
        formal='Rewrite it as a professional invitation. Keep the day and time.'
        history=[dict(user=original,assistant='Meet for the picnic Friday at 2 PM.')]
        self.assertTrue(reconstruct(formal,history))
        history.append(dict(user=formal,assistant='Please attend the picnic on Friday at 2 PM.'))
        contract=reconstruct('Make it friendlier and under 18 words.',history)
        self.assertEqual(contract.active,dict(day='Friday',time='2 PM'))
        self.assertTrue(contract.issue('Meet for the picnic Friday at 2 PM. The forecast looks good.'))

    def test_ending_verification(self):
        from longform import copied_prose,ending_check
        source='Three riders climbed the narrow ridge carrying all their supplies in saddlebags.'
        self.assertTrue(copied_prose('Then '+source+' Night fell.',source))
        self.assertFalse(copied_prose('Horsemen appeared along the ridge.',source))
        review=Mock(return_value='MISSING: They never reach the summit.')
        self.assertIn('summit',ending_check('Write a story where the team reaches the summit.',source,'They planned to climb.',review))
        self.assertFalse(ending_check('Write an open-ended story.',source,'They wait.',review))
        review.assert_called_once()

    def test_rhythm_preserves_authored_breaks(self):
        from longform import typeset,Revision
        text='The station was empty.\n\n“Wait.”\n\nA suitcase moved.'
        self.assertEqual(passage(text+' An unfinished',[],4),text)
        source='The oldest member of the orchestra stood on the empty stage looking for the instrument he had left behind. Nothing. '+('All the other cases sat together on the floor like a little town of sleeping houses. '*3).strip()
        result=typeset(source)
        self.assertIn('\n\nNothing.\n\n',result)
        self.assertEqual(result.split(),source.split())
        revision=Revision('','',text.split('\n\n')*3,'')
        self.assertIn(text,revision.source(2,3))

    def test_latest_tone_and_length(self):
        from draft_contract import reconstruct
        history=[dict(user='Write a formal invitation for lunch on Sunday.',assistant='You are cordially invited to lunch on Sunday.')]
        task=reconstruct('Make it playful and under 9 words.',history)
        self.assertTrue(task.issue('Join the playful lunch on Sunday.'))
        self.assertTrue(task.issue('Lunch on Sunday is just around the corner and we hope you can join us.'))

class NativeWritingAudit(unittest.TestCase):
    def test_delivery_is_not_completion(self):
        from qa.native_replies import audit
        header = 'turn 1 Qwen3.5 4B unconfirmed '
        self.assertIn('1 partial draft',audit(header+'Some prose.\n\n*Partial draft. Missing ending.*',['Write.']))
        self.assertIn('1 partial draft',audit('turn 1 local · draft unconfirmed Some prose.',['Write.']))
        spec = [dict(lines=2,min_words=4,max_words=6)]
        self.assertFalse(audit(header+'Wind rises.\n\nRivers turn.',['Write.'],spec))
        self.assertEqual(len(audit(header+'Too short.',['Write.'],spec)),2)
        self.assertIn('1 over maximum length',audit(header+'All the rivers turn.\nAnd the wind rises.',['Write.'],spec))

class ShortStoryScope(unittest.TestCase):
    def test_full_document_and_incomplete_rejection(self):
        from longform import compact_story
        prose='\n\n'.join(' '.join(f'w{i}_{j}' for j in range(30))+'.' for i in range(10))
        def generate(*args):
            return 'PASS' if args[3]==56 else prose
        self.assertEqual(compact_story('A story','Brief',300,generate),prose)
        self.assertEqual(compact_story('A story','Brief',300,lambda *a:prose+' unfinished'),'')
        self.assertEqual(compact_story('A story','Brief',300,lambda *a:'MISSING action' if a[3]==56 else prose),'')
        self.assertEqual(compact_story('A story','Brief',750,generate),'')

class NarrativeContinuity(unittest.TestCase):
    def test_names_voice_and_dialogue(self):
        from longform import continuity_issue
        brief='Write a story about a tailor named Ada.'
        self.assertIn('Ada',continuity_issue(brief,'Jo sat down.'))
        self.assertFalse(continuity_issue(brief,'Adaline waved at Ada.'))
        self.assertTrue(continuity_issue(brief,'Adaline waved.'))
        start='I put my hand on my sleeve. Ada waited.\n\n'
        speech='You lift your eyes and see your hands.'
        self.assertTrue(continuity_issue(brief,start+speech))
        self.assertFalse(continuity_issue(brief,start+'“'+speech+'”'))
        self.assertFalse(continuity_issue(brief+' Alternate viewpoints.',start+speech))

class InteriorRevision(unittest.TestCase):
    def test_preserve_end_and_reject_replay(self):
        from longform import deepen_scene,ending_check
        draft='The old violin lay under a dusty coat on the back seat of the bus.\n\nShe gave it to the driver and watched him put it under the seat for safekeeping.'
        new='At the next stop she drew a bow across one string.'
        target=len(draft.split())+10
        result=deepen_scene('A story',draft,target,lambda *a:new)
        self.assertEqual(result,draft.replace('\n\n','\n\n'+new+'\n\n'))
        self.assertFalse(deepen_scene('A story',draft,target,lambda *a:draft.split('\n')[0]))
        for verdict in ('MISSING','', 'Maybe'):
            self.assertTrue(ending_check('Write a story',draft,new,lambda *a:verdict))

class SceneRevision(unittest.TestCase):
    original='Write a three-sentence scene. Ria passes the radio to Finn. End in silence.'
    change='Keep the ending, but Ria keeps the radio.'
    prior='Ria passed the radio to Finn. He listened. Silence.'
    def contract(self):
        from longform import scene_brief
        return scene_brief(self.change,[dict(user=self.original,assistant=self.prior)])

    def test_repair_changes_consequences(self):
        from longform import short_scene
        mistake='Ria kept the radio. Finn adjusted its knob. Silence.'
        fixed='Ria kept the radio. She eased the volume down as Finn leaned closer. Silence.'
        draft=Mock(side_effect=[mistake,fixed,'PASS'])
        text,ok=short_scene(self.contract(),draft)
        self.assertTrue(ok)
        self.assertEqual(text,fixed)
        self.assertIn('Ria alone',draft.call_args_list[1].args[1])

    def test_not_every_sentence_count_is_a_scene(self):
        from longform import scene_brief
        for prompt in ('Write three sentences about monsoons.', 'Write a two-sentence user story for login.', 'Write a four-sentence email about a scene.', 'Publish that scene.'):
            self.assertIsNone(scene_brief(prompt,[]),prompt)
        self.assertIsNone(scene_brief('Keep that.',[dict(user=self.original,assistant=self.prior),dict(user='2 + 2?',assistant='4')]))

    def test_later_count_overrides(self):
        from longform import scene_brief
        self.assertEqual(scene_brief('Rewrite it in two sentences.',[dict(user=self.original,assistant=self.prior)])[2],2)

    def test_critic_cannot_approve_a_wrong_length(self):
        from longform import short_scene
        draft=Mock(return_value='Silence.')
        self.assertFalse(short_scene(self.contract(),draft)[1])
        self.assertEqual(draft.call_count,3)

    def test_critic_qualification(self):
        from longform import review_passed,scene_request
        self.assertTrue(review_passed('PASS\nThe story is complete.'))
        self.assertFalse(review_passed('PASS\nThe story is not complete.'))
        self.assertFalse(review_passed('PASS\nFIX the ending.'))
        updated=scene_request(self.contract()[0])
        self.assertNotIn('passes the radio',updated)
        self.assertIn('Finn',updated)

    def test_initial_handoff_cannot_become_retention(self):
        from longform import scene_issue
        self.assertTrue(scene_issue(self.original,'',3,'Ria kept the radio. Finn listened. Silence.'))
        self.assertFalse(scene_issue(self.original,'',3,self.prior))

    def test_failed_answer_does_not_erase_brief(self):
        from longform import scene_brief
        instructions,prior,count=scene_brief(self.change,[dict(user=self.original,outcome='needs-work',assistant='Failed')])
        self.assertIn(self.original,instructions)
        self.assertEqual((prior,count),('',3))
