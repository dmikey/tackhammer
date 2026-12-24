import unittest
from longform import story_arc

class NarrativePlan(unittest.TestCase):
    prompt='Write a 600-word story about a painter and a gardener. Have them agree to share space before noon.'
    ending='Before noon the gardener and painter agreed to share the space. Each signed a copy of the drawing, then they took down the fence together.'
    def test_preserve_ending_when_expanding(self):
        seen=[]
        def gen(system,task,*args):
            if system.startswith('Write the final'):return self.ending
            if system.startswith('Check the requested'):return 'DONE'
            if system.startswith('Check'):return 'PASS'
            if system.startswith('Write fiction'):
                self.assertIn(self.ending,task)
                return self.paras(0,8)
            self.assertIn('BETWEEN',task)
            return self.paras(8,4)
        value=story_arc(self.prompt,600,gen,seen.append)
        self.assertEqual(seen,[value])
        self.assertTrue(value.endswith(self.ending))
        self.assertEqual(value.count(self.ending),1)
        self.assertGreaterEqual(len(value.split()),600)
    @staticmethod
    def paras(start,count):
        return '\n\n'.join(' '.join(f'p{i}w{j}' for j in range(50))+'.' for i in range(start,start+count))
    def test_no_unverified_publication(self):
        for text,judge in [(self.ending,'DONE invented nonexisting sentence'),(self.ending,'MISSING'),(self.ending.replace('Before noon','After sunset'),'DONE agreed to share the space')]:
            def gen(system,*args):
                return text if system.startswith('Write the final') else judge
            self.assertFalse(story_arc(self.prompt,600,gen,self.fail))
    def test_no_imposed_resolution(self):
        for direction in ('cliffhanger','unresolved','ambiguous ending'):
            self.assertFalse(story_arc(self.prompt+' Leave an '+direction,600,self.fail,self.fail))
    def test_expand_only_inside_validated_arc(self):
        from longform import story_with_example
        def generate(system,*args,**opts):
            if system.startswith('Write realistic'):
                self.assertTrue(opts['examples'])
                return self.paras(0,9)+'\n'+self.ending
            if system.startswith('Insert'):return self.paras(9,3)
            return 'PASS'
        seen=[]
        answer=story_with_example(self.prompt,600,generate,seen.append,lambda _:None)
        self.assertEqual(seen,[answer])
        self.assertTrue(answer.endswith(self.ending))
        self.assertGreaterEqual(len(answer.split()),600)
    def test_incomplete_cannot_publish(self):
        from longform import story_with_example
        for ending in [self.ending,self.ending.replace('Before noon','Tomorrow')]:
            def generate(system,*args,**opts):
                if system.startswith('Write realistic'):return self.paras(0,12)+'\n'+ending
                return 'FAIL'
            self.assertFalse(story_with_example(self.prompt,600,generate,self.fail,lambda _:None))
    def test_overflow_reuses_intact_opening(self):
        from longform import story_with_example
        start='The gardener met the painter.\n\n'
        def generate(system,task,*args,**opts):
            if system.startswith('Write realistic'):return start+self.paras(0,18)
            if system.startswith('Finish'):
                self.assertIn(start,task)
                self.assertNotIn('p17w0',task)
                return self.paras(20,4)+'\n'+self.ending
            return 'PASS'
        answer=story_with_example(self.prompt,600,generate,lambda _:None,lambda _:None)
        self.assertTrue(answer.startswith(start.strip()))
        self.assertTrue(answer.endswith(self.ending))
        self.assertTrue(600<=len(answer.split())<=720)
    def test_deadline_spoken_only_is_not_evidence(self):
        from longform import story_with_example
        calls=[]
        def generate(system,task,*args,**opts):
            if system.startswith('Write realistic'):
                return 'The painter met the gardener.\n'+self.paras(0,12)+'\n"Before noon we will decide."'
            if system.startswith('Finish'):
                calls.append(opts['prefix'])
                return 'they signed the agreement.\n'+self.paras(20,4)
            return 'PASS'
        answer=story_with_example(self.prompt,600,generate,lambda _:None,lambda _:None)
        self.assertTrue(calls)
        self.assertNotIn('we will decide',answer)
    def test_only_edit_conflicting_paragraph(self):
        from longform import edit_conflict
        lines=['The bags went into the van.', 'He left them on the dock.', 'The driver took them home.']
        answers=iter(['2 Keep the cargo inside the vehicle.', 'He secured them with a strap.', 'PASS', 'PASS'])
        value=edit_conflict('Write a story.', '\n\n'.join(lines),lambda *a:next(answers),lambda _:None,lambda _:True)
        self.assertEqual(value.split('\n\n'),[lines[0],'He secured them with a strap.',lines[-1]])
    def test_ambiguous_audit_is_not_approval(self):
        from longform import edit_conflict
        for answer in ('', 'PASS but check again', '99 Impossible location.'):
            self.assertFalse(edit_conflict('Story', 'First.\n\nLast.', lambda *a:answer,lambda _:None,lambda _:True))

    def test_reaudit_repaired_handoff(self):
        from longform import edit_conflict
        story='She kept both tickets.\n\nHe used one.'
        replies=iter(['PASS','2 Show how he got the ticket.', 'He showed his ticket.',
                      'PASS','2 The ticket never changed hands.', 'She passed him one to use.',
                      'PASS','PASS'])
        result=edit_conflict('Story',story,lambda *a:next(replies),lambda _:None,lambda _:True)
        self.assertEqual(result,'She kept both tickets.\n\nShe passed him one to use.')

    def test_scene_revisions_preserve_narrator_and_last_beat(self):
        from longform import scene_brief, scene_issue
        original="Write a two-sentence scene from a street artist's perspective. End with a bell."
        change="Change the mood. Keep the perspective."
        first='I finished my mural. I rang a bell.'
        task=scene_brief('Make the scene funnier.',[dict(user=original,assistant=first),dict(user=change,assistant=first)])
        self.assertIsNotNone(task)
        self.assertTrue(scene_issue(*task,'I rang the bell. I went home.'))
        self.assertTrue(scene_issue(*task,'I saw the artist. I rang a bell.'))
        self.assertFalse(scene_issue(*task,'I signed the wrong wall. I hid behind a bell.'))
    def test_no_future_leakage_during_expansion(self):
        from longform import develop_moment
        story=['I was waiting at the quay.', 'An elderly visitor arrived.', 'She carried a sealed envelope.']
        def insert(system,task,*args):
            self.assertNotIn('visitor',task)
            self.assertNotIn('envelope',task)
            return 'I knew the visitor would object.'
        self.assertFalse(develop_moment(story,1,40,insert))
        self.assertTrue(develop_moment(story,2,40,lambda *a:'The visitor breathed slowly.'))
    def test_insertion_keeps_established_objects(self):
        from longform import anticipates_event
        self.assertTrue(anticipates_event('Rain fell.', 'She studied the compass.', 'A brass compass appeared.'))
        self.assertFalse(anticipates_event('I own a compass.', 'I studied the compass.', 'Another compass appeared.'))

class ViewpointRevision(unittest.TestCase):
    def test_plain_sentence_revision(self):
        from longform import scene_brief, scene_issue
        for wording in ('a sentence','a single sentence','one sentence'):
            task=f'Write {wording} about a pilot watching a storm.'
            prior='The pilot watched the storm.'
            self.assertIsNone(scene_brief(task,[]))
            for voice,good in [('first','I watched the storm.'),('second','You watched the storm.'),('third','The pilot studied the storm.')]:
                brief=scene_brief(f'Rewrite it in {voice} person.',[dict(user=task,assistant=prior)])
                self.assertEqual(brief[2],1)
                self.assertFalse(scene_issue(*brief,good))
                self.assertTrue(scene_issue(*brief,'The pilot monitored the storm.' if voice!='third' else 'I watched the storm.'))

class EndingRecovery(unittest.TestCase):
    def test_only_reviewed_ending_is_appended(self):
        from longform import recover_resolution
        brief='Write a 500-word tale about a pilot. End the flight by sunset.'
        draft=NarrativePlan.paras(0,9)
        scene='the pilot ended the flight. '+NarrativePlan.paras(11,1)
        updates=[]
        for verdict in ('PASS','CONFLICT'):
            def generate(system,*a,**kw):
                if system.startswith('Write only'):return scene
                if system.startswith('Check the full'):return verdict
                return 'PASS'
            result,complete=recover_resolution(brief,draft,500,generate,updates.append,lambda _:None)
            self.assertEqual(complete,verdict=='PASS')
            if complete:
                self.assertTrue(result.startswith(draft+'\n\nBy sunset,'))
                self.assertGreaterEqual(len(result.split()),500)
            else:self.assertEqual(result,draft)
        self.assertEqual(len(updates),1)

    def test_unchanged_speaker_and_subject(self):
        from longform import dialogue_reversal
        prior='“The shelf is too high,” Ana replied.'
        self.assertTrue(dialogue_reversal(prior,'“The shelf is too low,” Ana said.'))
        self.assertFalse(dialogue_reversal(prior,'“The shelf is too low,” Tim said.'))
        self.assertFalse(dialogue_reversal(prior,'“The desk is too low,” Ana said.'))

    def test_room_for_transition_and_rollback(self):
        from longform import recover_resolution
        draft=NarrativePlan.paras(0,7)+' Inside, a compass lay flat. The bag was empty except for a pin.'
        brief='Write a 500-word story. Get home before noon.'
        seen=[]
        def gen(system,task,prior,*args,**kw):
            if system.startswith('Write the penultimate'):
                self.assertIn('compass',task)
                return NarrativePlan.paras(12,1)+' She held the compass up to the sky and found a safe passage through the rocks.'
            if system.startswith('Write only'):
                seen.append(prior)
                self.assertEqual(kw.get('prefix'),'Before noon,' if len(seen)==1 else None)
                self.assertEqual('p12w1' in prior,len(seen)==1)
                self.assertIn('compass',task)
                self.assertNotIn('empty except',prior)
                return ''
            self.fail('Empty ending should be rejected before model review')
        self.assertEqual(recover_resolution(brief,draft,500,gen,self.fail,lambda _:None),(draft,False))
        self.assertEqual(len(seen),3)

    def test_dialogue_and_plans_are_not_deadline_evidence(self):
        import re
        from longform import narrated_deadline
        deadline=re.search('by noon','by noon')
        for text in ['“I can do it by noon.” She nodded.', 'He hoped to finish by noon.', '"By noon," she said.']:
            self.assertFalse(narrated_deadline(text,deadline))
        self.assertTrue(narrated_deadline('By noon, she had finished the repairs.',deadline))

    def test_failed_or_hypothetical_actions_are_not_events(self):
        import re
        from longform import narrated_deadline
        deadline=re.search('by noon','by noon')
        for line in ['They never finished by noon.', 'By noon she still hadn’t arrived.','He could have reached home by noon.', 'She arrived by noontime.']:
            self.assertFalse(narrated_deadline(line,deadline),line)
        self.assertTrue(narrated_deadline('They failed to leave early. By noon, they arrived.',deadline))

    def test_deadline_must_belong_to_requested_action(self):
        from longform import narrated_deadline
        import re
        request='Write a tale. Have them agree to split the rent by Friday.'
        deadline=re.search('by Friday',request)
        for text in ['They discussed rent. By Friday they agreed to split the bill.',
                     'They agreed to split the rent. By Friday they left town.',
                     '“By Friday we agreed to split the rent.” By Friday she left.']:
            self.assertFalse(narrated_deadline(text,deadline,request))
        self.assertTrue(narrated_deadline('By Friday, both agreed to split the rent.',deadline,request))

class Streaming(unittest.TestCase):
    def test_edits_replace_in_place_without_showing_reviews(self):
        from longform import ProsePreview
        view=ProsePreview()
        self.assertIsNone(view.render('Plan goes here',None))
        self.assertIsNone(view.render('<think>private',('','','')))
        self.assertEqual(view.render('A',('','','')),'A')
        self.assertEqual(view.render('A door.',('','','')),'A door.')
        span=('A door.','Rain fell.','At dusk,')
        view.render('she',span)
        text=view.render('she opened it.',span)
        self.assertEqual(text,'A door.\n\nAt dusk, she opened it.\n\nRain fell.')
        self.assertEqual(view.render('FAIL',None),text)
        self.assertEqual(view.render('TOOL_QUERY {}',span),text)
        self.assertFalse(ProsePreview().text)

    def test_only_prose_opt_in(self):
        from longform import prose
        calls=[]
        def model(*a,**kw):calls.append(kw)
        model.streams_prose=True
        prose(model,'first','last')('rewrite')
        model('review')
        self.assertEqual(calls,[dict(preview_span=('first','last','')),{}])

    def test_short_repeated_lines_even_in_epistolary_fiction(self):
        from longform import continuity_issue
        sample='The streets were quiet.\n\nThe door creaked.\n\n'*3
        self.assertTrue(continuity_issue('A story about a letter.',sample))
        self.assertFalse(continuity_issue('Use a repeated refrain.',sample))

    def test_guidance_does_not_train_the_writer_to_echo_keywords(self):
        import re
        from longform import outcome_guidance,narrated_deadline
        task='Write a story. Have them agree to open the gate before sunset.'
        deadline=re.search('before sunset',task)
        self.assertIn('open the gate',outcome_guidance(task,deadline))
        self.assertFalse(narrated_deadline('Before sunset, they agreed to open, gate.',deadline,task))
        self.assertTrue(narrated_deadline('Before sunset, they agreed to open the gate.',deadline,task))

class StreamingRecovery(unittest.TestCase):
    def test_retry_keeps_text(self):
        from longform import ProsePreview, repeated_narration
        view=ProsePreview()
        first=" ".join(f"At station {i} the train paused." for i in range(25))
        span=('','','')
        self.assertEqual(view.render(first,span),first)
        self.assertEqual(view.render('At',span),first)
        self.assertEqual(view.render(first+' Then',span),first+' Then')
        loop='The tide came back. '*3
        self.assertTrue(repeated_narration('Write a story',loop))
        self.assertFalse(repeated_narration('Use a refrain',loop))

    def test_rejected_ending_keeps_opening(self):
        from unittest.mock import patch
        from longform import compose
        def rejected(*args,remember):
            remember('First scene.')
            return ''
        with patch('longform.story_with_example',rejected), patch('longform.recover_resolution',return_value=('First scene.',False)) as recover:
            self.assertEqual(compose('Write a story.',520,self.fail,self.fail,plan=True),('First scene.',False))
            self.assertEqual(recover.call_args.args[1],'First scene.')

class RetryBudget(unittest.TestCase):
    def test_preserve_clean_prefix_with_repeated_tail(self):
        from longform import compose
        calls=[]
        first='The actor met the singer. '+NarrativePlan.paras(1,7)
        def generate(system,*args,**kwargs):
            calls.append(system)
            if system.startswith('Write realistic'):
                return first+' The same song played. '*4
            return ''
        result,complete=compose('Write a 500-word story about an actor and a singer.',500,generate,self.fail,plan=True,resume=True)
        self.assertFalse(complete)
        self.assertTrue(result.startswith(first))
        self.assertLessEqual(len(calls),4)

    def test_dialogue_echo(self):
        from longform import repeated_narration
        sentence='“I saw the last train leave the station without a driver.” '
        self.assertTrue(repeated_narration('Write fiction',sentence*2))
        self.assertFalse(repeated_narration('Use a refrain',sentence*2))

class StoryScope(unittest.TestCase):
    def test_possessive_in_premise(self):
        from longform import target
        for prompt in ('Write a 600-word story about two friends who trade their bikes.',
                       'Tell me a 600 word tale about travelers finding their way home.'):
            self.assertEqual(target(prompt),600)
        for prompt in ('Write their story.', 'Tell me the story of our company.',
                       'Write a story about my childhood.', 'Write a 600-word true story about a sailor.'):
            self.assertEqual(target(prompt),0)
