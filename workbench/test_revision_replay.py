import random,unittest
from revision_math import replay
from longform import scene_brief,scene_issue

def history(*texts):
    return [dict(user=t,assistant='stale 8888') for t in texts]

class Replay(unittest.TestCase):
    def test_prices(self):
        rng=random.Random(832)
        for _ in range(100):
            a,b,c,x,y=rng.sample(range(1,500),5)
            q=f'Blue team sold {a} tickets at ${x} and Gold team sold {b} at ${y} each. Calculate total sales.'
            self.assertEqual(replay(f'Gold sold {c} tickets.',history(q)),f'${a*x+c*y}')
            self.assertEqual(replay(f'Blue sold {c}.',history(q,'Gold sold 0.')),f'${c*x}')
        q='A bought 4 books at $3.75 and B bought 3 at $1.01. Calculate total cost.'
        self.assertEqual(replay('B actually bought 2 books.',history(q)),'$17.02')
    def test_rate(self):
        q='We contacted 64 members and 16 members responded. Calculate the response rate.'
        for n in range(1,91):
            self.assertEqual(replay(f'{n} members responded.',history(q,'We contacted 100 members.')),f'{n}%')
        self.assertEqual(replay('Two more members responded. Give the rate rounded to two decimal places.',history(q)),'28.13%')
        for edit in ['We contacted 0 members.', 'More responded.', 'We contacted 12 members.', 'We contacted 80 customers.',
                     'We contacted 80 members. Also email everyone.', 'Ten more subscribed.', 'What if we contacted 80 members?']:
            self.assertIsNone(replay(edit,history(q)),edit)
        self.assertIsNone(replay('We contacted 80 members.',history(q,'Write something new.')))
    def test_boundaries(self):
        q='Blue team sold 8 cakes at $4 each and Blue club sold 10 at $1 each. What was total revenue?'
        for change in ('Blue sold 17.', 'Blue club sold 2 more cakes.', 'Blue club sold 2 chairs.', 'Blue club sold 2. Explain.',
                       'Blue club sold 2. Apply a tax.', 'Blue club sold 2 at $15.'):
            self.assertIsNone(replay(change,history(q)),change)
        self.assertIsNone(replay('Blue club sold 2.',[dict(user=q,attachments=['statement'])]))
    def test_story(self):
        q='Write a three-sentence vignette in a railway station.'
        edit='Rewrite it with a different ending.'
        instruction='Narrate that version in first person.'
        brief,prior,n=scene_brief(instruction,history(q,edit))
        self.assertIn(edit,brief)
        self.assertEqual(n,3)
        self.assertTrue(scene_issue(brief,prior,n,'He sat. He read. He left.'))
        self.assertIsNone(scene_brief(instruction,history(q,'Explain taxes.')))

class SceneState(unittest.TestCase):
    def test_refusal_survives_viewpoint(self):
        from longform import transfer_state,scene_request
        original='Write a short scene in two sentences. A diver lends a spare compass to a swimmer near shore.'
        revision='Rewrite it so the diver declines the request.'
        pov='Tell that version in first person as the swimmer.'
        directions='\n'.join((original,revision,pov))
        self.assertEqual(transfer_state(directions)[:2],('diver','swimmer'))
        self.assertNotIn('diver lends',scene_request(directions))
        self.assertTrue(scene_issue(directions,'',2,'I took the compass. I went home.'))
        self.assertFalse(scene_issue(directions,'',2,'The diver refused to lend me a compass. I steered by the stars.'))
        self.assertIsNone(transfer_state(directions+'\nNow the diver relents.'))

class InitialCalculation(unittest.TestCase):
    def test_standalone(self):
        self.assertEqual(replay('We tested 200 switches and 14 switches failed. Give the failure rate.',[]),'7%')
        self.assertEqual(replay('We tested 200 switches and 14 switches failed. Give the pass rate.',[]),None)
        self.assertEqual(replay('Oak ordered 7 boxes at $3.50 and Ash ordered 6 at $3.10. Calculate total cost.',[]),'$43.10')
        self.assertIsNone(replay('Oak ordered 7 boxes for $3.50 and Ash ordered 6 for $3.10. Calculate total cost.',[]))

class AutoFinish(unittest.TestCase):
    def test_continue_in_place(self):
        from longform import finish_prose
        pieces=iter(['quiet pier as the last ferry', 'as the last ferry slipped out of sight.'])
        result,done=finish_prose('Write a scene','She sat on the quiet pier',lambda tail:next(pieces))
        self.assertTrue(done)
        self.assertEqual(result,'She sat on the quiet pier as the last ferry slipped out of sight.')
    def test_no_extra_generation(self):
        from longform import finish_prose
        for request,reply in [('Explain','This is finished.'),('Write code','def x('),('Draft','TOOL_QUERY post'),('Explain','```bash\nrun')]:
            result,_=finish_prose(request,reply,lambda tail:self.fail(tail))
            self.assertEqual(result,reply)
    def test_no_repeat_or_tool_replay(self):
        from longform import finish_prose
        for reply in ('TOOL_QUERY send','ASK_USER do it','she opened the little box'):
            self.assertEqual(finish_prose('Tell a story','she opened the little box',lambda tail:reply),('she opened the little box',False))

class RollingDraft(unittest.TestCase):
    def test_resume_prefix(self):
        from longform import compose
        updates=[]
        def generate(system,task,previous,limit,heat,stop,**kwargs):
            if limit==56:return 'PASS'
            if 'Plan an original' in system:return ''
            if previous:
                self.assertEqual(kwargs['prefix'],updates[-1][-3300:]+'\n\n')
            n=len(updates)
            return ' '.join(' '.join(f's{n}w{j}k{k}' for k in range(25))+'.' for j in range(4))
        story,done=compose('Write a 500-word story about a bell.',500,generate,updates.append,resume=True)
        self.assertTrue(done)
        self.assertEqual(len(story.split()),500)
        self.assertEqual(len(updates),5)
        self.assertTrue(all(b.startswith(a) for a,b in zip(updates,updates[1:])))

    def test_point_of_view_keeps_action(self):
        from longform import anchored_scene
        def alternate(*args):return 'I stretched a ribbon across the gap to measure its width.'
        for source,owner,item,target in [('A pilot','pilot','a ruler','clerk'),('The actor','actor','the tape','runner')]:
            q=f'Write a scene in two sentences. {source} lends {item} to a {target} near the gate.'
            edit=f'Rewrite it so the {owner} refuses the request. Show an alternative.'
            directions=q+'\n'+edit
            revised,ok=anchored_scene((directions,'',2),alternate)
            self.assertTrue(ok)
            latest=directions+f'\nRetell this in first person as the {target}.'
            result,ok=anchored_scene((latest,revised,2),lambda *args:self.fail('regenerated'))
            self.assertIn('refused',result)
            self.assertTrue(result.endswith(alternate()))
            self.assertIsNone(anchored_scene((latest+' But change the ending.',revised,2),alternate))

    def test_keep_purpose_when_equipment_becomes_unavailable(self):
        from longform import anchored_scene
        brief='Write a scene in two sentences. A sailor lends a hammer to a camper by the lake.'
        prior='A sailor lent a hammer to a camper by the lake.\nThe camper used the hammer to drive the tent stakes, then scattered gravel.'
        edit=brief+'\nRewrite so the sailor refuses the loan. Show an alternative.'
        proposals=iter(['A hammer.', 'A flat rock.'])
        def propose(system,task,*args):
            self.assertNotIn('hammer',task)
            self.assertIn('drive the tent stakes',task)
            return next(proposals)
        result,ok=anchored_scene((edit,prior,2),propose,prefill=True)
        self.assertTrue(ok)
        self.assertTrue(result.endswith('The camper used a flat rock to drive the tent stakes.'))

    def test_rejected_ending_changes_context_and_preserves_draft(self):
        from longform import compose
        updates=[]
        checks=iter(['MISSING the requested event','PASS'])
        calls=[]
        def generate(system,task,previous,limit,heat,stop,**kwargs):
            if limit==56:return next(checks)
            if 'Plan an original' in system:return ''
            if len(updates)==4:calls.append((task,previous,kwargs))
            n=len(updates)+len(calls)
            return ' '.join(' '.join(f's{n}w{j}k{k}' for k in range(25))+'.' for j in range(4))
        brief='Write a 500-word story about a race. Have both runners finish.'
        story,done=compose(brief,500,generate,updates.append,resume=True)
        self.assertTrue(done)
        self.assertEqual(len(calls),2)
        self.assertEqual(calls[0][1],calls[1][1])
        self.assertIn('prefix',calls[0][2])
        self.assertNotIn('prefix',calls[1][2])
        self.assertIn(brief,calls[1][0])
        self.assertNotIn('s5w0k0',story)
        self.assertEqual(len(updates),5)

    def test_reserve_ending_and_close_dialogue(self):
        from longform import compose
        updates=[]
        def generate(system,task,previous,limit,heat,stop,**kwargs):
            if limit==56:return 'PASS'
            if 'Plan an original' in system:return ''
            n=len(updates)
            if n==4:self.assertIn('Resolve the conflict',task)
            lines=[' '.join(f'p{n}q{j}v{k}' for k in range(25))+'.' for j in range(6 if n==4 else 4)]
            if n==2:lines[-1]='"'+lines[-1]
            return ' '.join(lines)
        result,done=compose('Write a 550-word story about a bet.',550,generate,updates.append,resume=True)
        self.assertTrue(done)
        self.assertEqual(len(updates),5)
        self.assertTrue(updates[2].endswith('."'))
        self.assertEqual(len(result.split()),550)

    def test_last_attempt_verifies_event_before_extending(self):
        from longform import compose
        updates=[]
        verdicts=iter(['MISSING resolution','MISSING resolution','PASS','PASS'])
        event='The courier placed the envelope in the hands of the waiting judge.'
        def generate(system,task,previous,limit,heat,stop,**kwargs):
            if limit==56:return next(verdicts)
            if 'Plan an original' in system:return ''
            if system.startswith('Write two sentences'):return event
            if system.startswith('Write only the missing scene'):
                self.assertIn(event,task)
                self.assertNotIn(event,updates[-1])
            n=len(updates)
            return ' '.join(' '.join(f's{n}w{j}k{k}' for k in range(25))+'.' for j in range(4))
        story,done=compose('Write a 500-word story about delivering a letter.',500,generate,updates.append,resume=True)
        self.assertTrue(done)
        self.assertEqual(story.count(event),1)
        self.assertTrue(story.endswith(event))
        self.assertEqual(len(updates),5)

    def test_keep_adjectives_and_compound_objects_in_revised_goal(self):
        from longform import anchored_scene
        directions='Write a scene in two sentences. A guide lends a torch to a diver near the reef.\nRewrite so the guide refuses the loan. Show an alternative.'
        prior='The diver used the torch to illuminate the pale, glistening shells and coral, then swam ashore.'
        result,ok=anchored_scene((directions,prior,2),lambda *args:'A lantern.',prefill=True)
        self.assertTrue(ok)
        self.assertTrue(result.endswith('to illuminate the pale, glistening shells and coral.'))

    def test_review_respects_completed_event_and_rejects_wishes(self):
        from longform import ending_check
        brief='Write a story about a storm. Deliver the package before midnight.'
        def judge(system,*args):
            return 'DONE' if system.startswith('Does the event') else 'MISSING the event'
        for line in ('Zoe hoped to deliver the package before midnight.', 'Zoe imagined she delivered the package before midnight.', 'Zoe delivered the package after midnight.'):
            self.assertTrue(ending_check(brief,'The storm started.',line,judge))
        self.assertFalse(ending_check(brief,'The storm started.','Zoe delivered the package before midnight.',judge))
