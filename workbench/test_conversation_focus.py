import unittest
from unittest.mock import patch
from conversation_plan import focus, stalled_question


def exchange(user,assistant):
    return dict(user=user,assistant=assistant,response_state='unconfirmed')


class FocusTests(unittest.TestCase):
    def setUp(self):
        self.history=[exchange("Hey","What's on your mind?")]
        self.req=dict(history=self.history,instruction="Starting a garden",operation='chat',
                      mode='Automatic',relative='',root='',_interactive=True)

    def test_open_prompt(self):
        for question in ("What should we tackle today?", "What are you working on?",
                         "Any plans? What's the goal?", "What do you want to try?"):
            for goal in ("Learning pottery","Faster startup","My first exhibition","Better sleep"):
                with self.subTest(question=question,goal=goal):
                    self.history[0]['assistant']=question
                    self.assertEqual(focus(dict(self.req,instruction=goal))['goal'],goal)

    def test_scope_and_budget(self):
        self.history.append(exchange("Starting a garden","Which one?"))
        self.assertTrue(focus(dict(self.req,instruction="everything"))['broad'])
        self.history.append(exchange("everything","What can you spend?"))
        result=focus(dict(self.req,instruction="under 30 euros"))
        self.assertEqual(result['goal'],"Starting a garden")
        self.assertEqual(result['followups'],["everything","under 30 euros"])

    def test_no_action(self):
        for text in ("Apply the patch","Fix src/main.js","Run the tests","What's the weather?",
                     "new topic: travel","Never mind","send it","do it","yes","/skills","both"):
            self.assertIsNone(focus(dict(self.req,instruction=text)),text)
        for key in ('pending_tool','scheduled_delivery','_goal','browser_page','image_notes','relative'):
            self.assertIsNone(focus(dict(self.req,**{key:True})))
        for state in ('cancelled','failed','verified','blocked'):
            self.history[0]['response_state']=state
            self.assertIsNone(focus(self.req))

    def test_grounded_choice_and_pane_boundary(self):
        for q in ('What should we tackle, A or B?', 'What should we tackle?\n1. A\n2. B\nWhich one?',
                  'Would you prefer HTML or plain text?', 'Ready to go?', 'What time works?'):
            self.history[0]['assistant']=q
            self.assertIsNone(focus(self.req))
        self.assertIsNone(focus(dict(self.req,history=[],main_history=[exchange('hey',"What's the goal?")])))

    def test_question_review(self):
        self.assertTrue(stalled_question('Sounds exciting. Which one first?'))
        self.assertFalse(stalled_question('Which one would you prefer, rail or bus?'))
        self.assertFalse(stalled_question('How much room do you have for seedlings?'))

    def test_dispatch_without_judge(self):
        import engine
        for lane in ['chat','side']:
            with patch('engine.local_chat',return_value={'answer':'ok'}) as chat, \
                 patch('conversation_plan.classify',side_effect=AssertionError('unexpected judge')):
                result=engine.handle(dict(self.req,operation=lane,permissions='Auto',network_allowed=False))
                self.assertEqual(result.get('answer'),'ok',result)
                self.assertFalse(chat.call_args.args[0]['network_allowed'])
                self.assertEqual(chat.call_args.args[0]['_focus']['goal'],'Starting a garden')

    def test_refinement_does_not_replace_goal(self):
        self.history.extend([exchange("Recording an album","Try a short demo."),
                             exchange("all of it","What are you starting with?")])
        result=focus(dict(self.req,instruction="only after work"))
        self.assertEqual(result,dict(goal="Recording an album",broad=True,
                                     followups=["all of it","only after work"]))
        self.history.append(exchange("New topic: dinner","What would you like?"))
        self.assertIsNone(focus(dict(self.req,instruction="both")))

    def test_choice_after_goal(self):
        self.history.append(exchange("Preparing a talk","Should it be formal or casual?"))
        self.assertIsNone(focus(dict(self.req,instruction="casual")))
        self.assertIsNone(focus(dict(self.req,instruction="which is easier?")))

    def test_explicit_goal_survives_an_assistant_proposal(self):
        self.history=[exchange("I'm trying to learn ceramics","Have you joined a class?")]
        goal=focus(dict(self.req,history=self.history,instruction="with a friend"))
        self.assertEqual(goal['goal'],self.history[0]['user'])
        self.assertNotIn("class",str(goal))

    def test_multi_turn_no_inference(self):
        history=[exchange("hi","What would you like to achieve?")]
        for text,reply in [("Learning guitar","Try a short riff."),
                           ("the whole thing","How much time can you set aside?"),
                           ("only after dinner","")]:
            facts=focus(dict(self.req,history=history,instruction=text))
            self.assertEqual(facts["goal"],"Learning guitar")
            history.append(exchange(text,reply))

    def test_repeated_question_under_a_new_preamble(self):
        from conversation_plan import needs_progress,evidence_history
        turns=[exchange('a new instrument','Try a few scales on a rented instrument. **What will you play?**')]
        self.assertTrue(needs_progress('Excellent, we can try that together today after dinner. What will you play?',turns))
        self.assertTrue(needs_progress('Got it! Which one?',turns))
        self.assertFalse(needs_progress('Rent a secondhand violin first and try a single scale. How does your wrist feel?',turns))
        self.assertEqual(evidence_history(turns)[0]['assistant'],'Try a few scales on a rented instrument.')
        self.assertIn('What will',turns[0]['assistant'])

    def test_informal_check_in(self):
        for reply in ("What’s up?", "Hey, how's your day going?", "Any fun projects today?"):
            turns=[exchange("hello",reply),exchange("Making furniture","Which one?")]
            facts=focus(dict(self.req,history=turns,instruction="all of it"))
            self.assertEqual(facts['goal'],'Making furniture')
            self.assertTrue(facts['broad'])

    def test_watch_for_restated_suggestion_or_dropped_limit(self):
        from conversation_plan import progress_issue, focus_prompt
        facts=dict(goal='Make a podcast',followups=['all of it','only on Fridays'],broad=True)
        history=[exchange("all of it","Borrow a microphone and record a short introduction in a quiet room at home. Then listen back.")]
        self.assertIn('next part',progress_issue(history[0]['assistant']+' On Fridays.',history,facts))
        self.assertIn('constraint',progress_issue('Try making a pilot episode.',history,facts))
        self.assertIsNone(progress_issue('On Fridays, invite one guest to record a five-minute pilot.',history,facts))
        self.assertIn('one work session per week',focus_prompt(facts))
        from conversation_plan import scope_advice
        self.assertIn('Fridays',scope_advice('Record a pilot.',facts))

    def test_advice_must_go_beyond_repeating_the_constraint(self):
        from conversation_plan import progress_issue,focus_prompt
        facts=dict(goal="Learn to draw",followups=["all of it","only on Mondays","without a tablet"],broad=True)
        self.assertNotIn("all of it",focus_prompt(facts))
        for answer in ("I can only draw on Mondays without a tablet.",
                       "Try sketching on paper without using a tablet."):
            self.assertTrue(progress_issue(answer,[],facts))
        self.assertIsNone(progress_issue("On Monday, draw a mug twice on paper instead of a tablet. Compare the shadows.",[],facts))

    def test_expanded_echo_and_unfinished_tail(self):
        from conversation_plan import progress_issue, concise_focus
        facts=dict(goal="Learn pottery",followups=["only on Mondays"],broad=False)
        prior="Roll the clay into a tight ball and press a thumb into the center."
        self.assertIn("next part",progress_issue("On Monday, "+prior+" Try another shape."*20,[exchange("Learn pottery",prior)],facts))
        self.assertEqual(concise_focus(prior+" Then start"),prior)

    def test_personal_details_and_new_goal(self):
        h=[exchange("I want to learn weaving","What tools do you have?")]
        f=focus(dict(self.req,history=h,instruction="I have a small loom"))
        self.assertEqual(f['followups'],['I have a small loom'])
        self.assertEqual(focus(dict(self.req,history=h,instruction="I want to learn chess"))['followups'],[])
        for verb in ('run tests','write a screenplay','fix the server','deploy today'):
            self.assertIsNone(focus(dict(self.req,history=[],instruction='I want to '+verb)))

    def test_grounding(self):
        from conversation_plan import grounded_advice,progress_issue
        f=dict(goal='Learn printmaking',followups=['only on Fridays','under $20'],broad=False)
        keep='On Friday, try making a stamp from a potato.'
        for extra in ('You must buy a carving kit.', 'Finish by 10:00 AM.', 'Spend $200.', 'Practice for 45 minutes.', 'Try again on Saturday.'):
            self.assertEqual(grounded_advice(keep+' '+extra,f),'')
            self.assertTrue(progress_issue(extra,[],f))
        self.assertEqual(grounded_advice('Keep it under $20.',f),'Keep it under $20.')
        self.assertTrue(progress_issue('Set clear goals and track your progress.',[],f))

    def test_rejected_assumptions_in_either_attempt(self):
        from conversation_plan import grounded_advice, concise_focus
        f=dict(goal='Try a new sport',followups=['after work','without a new racket'],broad=False)
        for draft in ("You can't carry a bag.", "You need a trainer.", "Buy a racket.", "Try a 40-minute session.", "They must join."):
            self.assertEqual(grounded_advice(draft,f),'')
        advice='Try without a racket. Borrow a ball.'
        self.assertEqual(grounded_advice(advice,f),advice)
        self.assertEqual(concise_focus(advice+'\n3.'),advice)

    def test_availability_is_not_a_theme(self):
        from conversation_plan import focus_prompt,grounded_advice
        for time in ('on weekends','only after school','just before dinner'):
            f=dict(goal='Sell pottery',followups=[time,'without a storefront'],broad=False)
            self.assertIn('time to work on this '+time,focus_prompt(f))
            self.assertEqual(grounded_advice('Make '+time.split()[-1].removesuffix('s')+'-themed pottery.',f),'')
            self.assertTrue(grounded_advice('Offer a sample at a market '+time+'.',f))
        self.assertNotIn('time to work',focus_prompt(dict(f,followups=['on paper'])))

    def test_separate_day_from_subject_and_scope_negation(self):
        from conversation_plan import grounded_advice, focus_prompt, scope_advice
        f=dict(goal='Launch a workshop',followups=['only on Tuesdays','without paid promotion'],broad=False)
        self.assertNotIn('Tuesday',focus_prompt(f))
        self.assertIn('Tuesdays',scope_advice('Invite a neighbor.',f))
        self.assertFalse(grounded_advice('Launch a "Tuesdays Only" series.',f))
        self.assertFalse(grounded_advice("Use paid promotion that doesn't need much work.",f))
        self.assertTrue(grounded_advice("Try personal introductions instead of paid promotion.",f))
        self.assertEqual(scope_advice('Try it.',dict(f,followups=['on paper'])),'Try it.')

    def test_recover_independent_action_from_either_draft(self):
        from conversation_plan import recover_advice
        facts=dict(goal='I want to show my paintings',followups=['only on Fridays','without renting space'],broad=False)
        action='Ask the library about displaying a piece in its lobby.'
        bad='You must rent a gallery by noon.'
        for drafts in ([action+' '+bad], [bad,action+' '+bad], [action+' '+bad,bad]):
            self.assertEqual(recover_advice(drafts,[],facts),(action,False))
        self.assertTrue(recover_advice([bad+' Then you can sell it there.'],[],facts)[1])
        self.assertTrue(recover_advice([action],[exchange('hi',action)],facts)[1])

    def test_recovery_uses_only_user_context(self):
        from conversation_plan import recover_advice
        f=dict(goal='I want to learn a language',followups=['without classes'],broad=False)
        draft='You must pay a tutor $200.'
        question,waiting=recover_advice([draft],[],f)
        self.assertTrue(waiting)
        self.assertIn('classes',question)
        self.assertIn('learn a language',question)
        self.assertNotIn('tutor',question)
        self.assertNotEqual(question,recover_advice([draft],[exchange('hi',question)],f)[0])
        self.assertNotIn('classes',recover_advice([draft],[],dict(f,followups=[]))[0])

    def test_short_advice_can_end_without_another_question(self):
        from conversation_plan import progress_issue,retry_task
        f=dict(goal='I want to learn Spanish',followups=[],broad=False)
        self.assertTrue(progress_issue("I'd love to help you learn Spanish. What specific approach would you prefer?",[],f))
        self.assertNotIn("choose between",retry_task(f))
        self.assertIsNone(progress_issue("Play a radio interview and stop after the first exchange. Repeat the greeting and reply in your own words. Listen again and compare the way the speakers run the sounds together with the way you said them.",[],f))

    def test_inline_code_keeps_requirements_in_either_pane(self):
        import engine
        h=[exchange("Preserve punctuation.","```js\nfunction split(s) { return [s]; }\n```")]
        for lane in ('chat','side'):
            with patch('engine.local_chat',return_value=dict(answer='ok')) as local:
                result=engine.handle(dict(self.req,history=h,operation=lane,instruction="Now compare by length. Give me the updated function in chat."))
                self.assertEqual(result.get('answer'),'ok',result)
                req=local.call_args.args[0]
                self.assertTrue(req['_inline_code'])
                self.assertIn('Preserve punctuation.',req['instruction'])
                self.assertIn('function split',req['instruction'])
                self.assertFalse(req['network_allowed'])

    def test_advance_under_an_exclusion(self):
        from conversation_plan import progress_issue,recover_advice,scope_advice
        f=dict(goal="I want to host a reading",followups=['only after lunch','without a venue'],broad=False)
        h=[exchange('only after lunch','Gather scripts in a folder and sort them into categories.')]
        self.assertTrue(progress_issue('Start sorting the scripts into categories in a shared folder.',h,f))
        good='Invite readers to a group call and share the opening lines.'
        self.assertEqual(recover_advice([good],h,f),(good,False))
        self.assertIn('lunch',scope_advice(good,f))
        self.assertTrue(progress_issue('Rent a venue for your guests after lunch.',h,f))

    def test_existing_file_side_preview(self):
        from pathlib import Path
        import engine,tempfile
        with tempfile.TemporaryDirectory() as folder:
            path=Path(folder)/'settings.py'
            path.write_text('LEVEL = 12\nSCALE = 3\n')
            result=engine.handle(dict(self.req,operation='side',root=str(path.resolve().parent),permissions='Auto',
                instruction='Set LEVEL to 19 in settings.py'))
            self.assertEqual(result.get('candidate'),'LEVEL = 19\nSCALE = 3\n',result)
            self.assertEqual(path.read_text(),'LEVEL = 12\nSCALE = 3\n')

    def test_reused_example_inside_longer_draft(self):
        from conversation_plan import progress_issue,recover_advice
        f=dict(goal='I want to teach a class',followups=['without slides'],broad=False)
        h=[exchange('Teach a class','Ask the group to write a letter to an imaginary guest.')]
        text='Begin by asking everyone to write a letter to an imaginary guest before sharing their work aloud.'
        self.assertTrue(progress_issue(text,h,f))
        self.assertTrue(recover_advice([text],h,f)[1])

    def test_repeat_action_across_rewording(self):
        from conversation_plan import progress_issue
        f=dict(goal='I want to learn animation',followups=['without a coach'],broad=False)
        h=[exchange('Start','Start by installing a drawing app and importing a photograph.')]
        self.assertTrue(progress_issue('You can begin by installing a free app for sketches on your tablet.',h,f))
        self.assertTrue(progress_issue('Open your tablet. Install a drawing app to get started.',h,f))
        self.assertIsNone(progress_issue('Draw a bouncing ball at three different heights and flip between the drawings.',h,f))

    def test_detached_reference_does_not_survive_recovery(self):
        from conversation_plan import recover_advice,progress_issue
        facts=dict(goal='Learn to sketch',followups=['after lunch','without classes'],broad=False)
        dangling='Repeat that same exercise in the morning.'
        self.assertTrue(recover_advice([dangling],[],facts)[1])
        self.assertIsNone(progress_issue('Use pencil strokes to shade a sphere from dark to light.',[],facts))
        self.assertTrue(progress_issue('Download a free painting program on your tablet.',[],facts))

    def test_retry_separates_exclusions_and_goal(self):
        from conversation_plan import retry_task,advice_retry
        f=dict(goal='Learn to sing',followups=['after lunch','without a recording','with friends'],broad=False)
        self.assertIn('with friends',retry_task(f))
        self.assertNotIn('recording',retry_task(f))
        self.assertIn('recording',advice_retry(f,'Show the action.'))

    def test_group_constraints_survive_retry(self):
        from conversation_plan import retry_task
        task=retry_task(dict(goal='Learn harmony',followups=['with my band','without lessons'],broad=False))
        self.assertIn('with my band',task)
        self.assertNotIn('solo',task)

    def test_recovery_retains_exercise_guard(self):
        from conversation_plan import recover_advice
        f=dict(goal='Learn to paint',followups=['after lunch','without lessons'],broad=False)
        self.assertTrue(recover_advice(['Download a free app to practice brush strokes.'],[],f)[1])

    def test_scope_and_optional_handoff(self):
        from conversation_plan import progress_issue,concise_focus,scope_advice
        f=dict(goal='Organize a market',followups=['after work'],broad=False)
        action='Sketch a floor plan with space for stalls and an aisle.'
        self.assertEqual(concise_focus(action+' Want me to help?'),action)
        self.assertIsNone(progress_issue(action,[],f,attach_scope=True))
        self.assertIn('After work',scope_advice(action,f))
        self.assertEqual(concise_focus('Read aloud. Can you hear the rhythm?'),'Read aloud. Can you hear the rhythm?')

    def test_shared_subject_is_not_a_repeated_step(self):
        from conversation_plan import progress_issue
        f=dict(goal='Learn to sketch trees',followups=['before work'],broad=False)
        h=[exchange(f['goal'],'Sketch trees as a cluster of circles with a trunk below.')]
        self.assertIsNone(progress_issue('Sketch trees in silhouette against a bright sky.',h,f))

    def test_recovery_keeps_action_and_check_in_one_passage(self):
        from conversation_plan import recover_advice
        f=dict(goal='Learn rhythm',followups=['with friends','without a metronome'],broad=False)
        example='Tap a steady pulse on the table. Have your friends clap between taps and switch roles.'
        bad='You must buy a metronome.'
        self.assertEqual(recover_advice([bad+' '+example],[],f),(example,False))
        self.assertTrue(recover_advice([bad+' Then use it with friends to compare your timing.'],[],f)[1])

    def test_available_day_does_not_imply_duration(self):
        from conversation_plan import grounded_advice
        f=dict(goal='Start a discussion group',followups=['only on Fridays'],broad=False)
        self.assertFalse(grounded_advice('Use that single hour to compare your notes.',f))
        f['followups'].append('for two hours')
        self.assertTrue(grounded_advice('Use those two hours to compare your notes.',f))

    def test_exclusion_inflections(self):
        from conversation_plan import grounded_advice
        for limit,action in [('recordings','Record a sample.'),('classes','Attend a class.'),('a screen','Use two screens.')]:
            f=dict(goal='Learn a skill',followups=['without '+limit],broad=False)
            self.assertFalse(grounded_advice(action,f))
            self.assertTrue(grounded_advice('Practice without '+limit+'.',f))

    def test_exclusion_connects_edits(self):
        import reply_quality
        req=dict(mode='Automatic',_interactive=True,operation='side',history=[
            exchange('Suggest a pattern from dots, stripes and stars.','Combine all three.'),
            exchange('No stripes.','Keep the other two.')])
        self.assertTrue(reply_quality.applies(req,'Make it simpler using dots.'))
        self.assertFalse(reply_quality.applies(dict(req,history=[]),'No stripes.'))
