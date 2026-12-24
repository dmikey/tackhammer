import unittest
from reply_quality import applies, higher, issue

class ReplyQuality(unittest.TestCase):
    def setUp(self):
        self.chat=dict(_interactive=True,_chat_operation='chat',mode='Automatic')

    def test_scope(self):
        self.assertTrue(applies(self.chat,'Recommend a low-cost weekend activity.'))
        for text in ('Ask me questions, then suggest a project.', 'Give me a quiz on trees.',
                     'Give me a detailed plan.', 'Make it cheaper.', 'Recommend one of these.',
                     'Suggest a script to delete files.', 'What is the capital of France?'):
            with self.subTest(text=text):
                self.assertFalse(applies(self.chat,text))

    def test_revision_chain(self):
        self.chat['history']=[dict(user='Propose a title for a gallery.',assistant='North'),
                              dict(user='Make it shorter.',assistant='N')]
        self.assertTrue(applies(self.chat,'Give me another.'))
        self.chat['history'].append(dict(user='Explain erosion.',assistant='Water wears away rock.'))
        self.assertFalse(applies(self.chat,'Make it shorter.'))

    def test_no_tool_replay(self):
        for context in [dict(pending_tool=True),dict(scheduled_delivery=True),dict(root='/tmp'),
                        dict(_chat_operation='botRun'),dict(mode='Literal'),dict(attachments=['doc'])]:
            self.assertFalse(applies(dict(self.chat,**context),'Recommend an easy outing.'))

    def test_review(self):
        for bad in ('', 'ASK_USER\nPreferences', 'What do you like?', 'West.', 'Try a park'):
            self.assertTrue(issue('Try a park',bad,'West'))
        self.assertFalse(issue('Give me another','East','West'))
        self.assertTrue(issue('Without the word old','Old Times'))
        self.assertFalse(issue('Without the word old','Bold Times'))
        self.assertTrue(issue('In one sentence','Open it. Close it.'))

    def test_only_promote_to_admitted_models(self):
        for mid in (False,True):
            for big in (False,True):
                self.assertEqual(higher(0,mid,big),1 if mid else 2 if big else None)
                self.assertEqual(higher(1,mid,big),2 if big else None)
                self.assertIsNone(higher(2,mid,big))

    def test_deflections_and_repetition(self):
        self.assertTrue(issue('Suggest a topic','The user wants to choose a topic.'))
        self.assertTrue(issue('Suggest a pastime','Design a custom box with a custom box.'))
        self.assertTrue(issue('Another name','Comet','I suggest Comet for the team.',phrase=True))
        self.assertTrue(issue('Shorter','Reach for the moon','To the moon'))
        self.assertFalse(issue('Make it warmer','Welcome home, friends.','Welcome home.'))

    def test_constraints_and_context(self):
        from reply_quality import directions, CONSTRAINT
        self.chat['history']=[dict(user='Recommend an activity for a family.',assistant='Play cards.')]
        for text in ('Make it work for two people.', 'Adapt it for a small group.',
                     'Make it possible without props.'):
            self.assertTrue(applies(self.chat,text))
        for text in ('Without screens','Sugar-free','No hats'):
            self.assertTrue(CONSTRAINT.search(text))
        self.assertTrue(directions('Another one.',[('Suggest a tagline for a museum.','See time.')])[0])
        self.assertFalse(directions('What is the first step?',[])[0])

    def test_preserve_long_or_fact_requests(self):
        for text in ('Give me a story about rain.', 'Give me a list of ideas for a reunion.',
                     'What is a neutron star?', 'Give me the current exchange rate.'):
            self.assertFalse(applies(self.chat,text))

    def test_independent_check(self):
        from reply_quality import review_input
        import json
        self.assertEqual(json.loads(review_input('Without tools.',[('Suggest a craft.','Saw wood.')],'Fold paper.')),
                         {'instructions':['Suggest a craft.','Without tools.'],'candidate':'Fold paper.'})

    def test_brief_tracks_original_not_irrelevant_answers(self):
        from reply_quality import brief
        text,turns=brief('Make it funny.',[('Explain bananas.','Old fruit.'),
                          ('Propose a title for a play.','Voyage'),('Make it shorter.','Trip')])
        self.assertIn('Propose a title',text)
        self.assertIn('Trip',text)
        self.assertNotIn('fruit',text)
        self.assertEqual(len(turns),2)

    def test_constraint_preference(self):
        from reply_quality import exclusions
        self.assertEqual(exclusions('A wire-free setup without glue.'),['wire','glue'])
        self.assertEqual(higher(0,True,True,complex_edit=True),2)
        self.assertEqual(higher(0,True,False,complex_edit=True),1)
        self.assertTrue(issue('Suggest a dish','What style? (e.g. Italian)'))

    def test_hidden_preference_request(self):
        for refusal in ('Please provide the intended recipient.', 'Tell me more.', 'I need your preferences.'):
            self.assertTrue(issue('Draft a sentence',refusal))
        self.assertFalse(issue('Draft a sentence','Come join our team.'))

    def test_relative_clause_and_title(self):
        from reply_quality import directions
        self.assertTrue(applies(self.chat,'Suggest a game that requires no props.'))
        self.assertFalse(applies(self.chat,'Can you recommend that?'))
        self.chat['history']=[dict(user='Suggest a club activity.',assistant='Read a book.')]
        self.assertTrue(applies(self.chat,'Give it a funny name.'))
        self.assertTrue(directions('Give it a funny name.',[])[0])

    def test_outgoing(self):
        from reply_quality import outgoing
        request=dict(self.chat,operation='chat',instruction='Adapt it for beginners.',
                     history=[dict(user='Suggest an activity for our club.',assistant='A relay race.')])
        reply=dict(route='Qwen3.5 2B',answer='What do you prefer?')
        self.assertEqual(outgoing(request,reply),'')
        self.assertIsNone(outgoing(request,dict(reply,sources=['file'])))
        self.assertIsNone(outgoing(dict(request,instruction='Ask me a question.'),reply))
        self.assertIsNone(outgoing(dict(request,operation='botRun'),reply))

    def test_keep_complete_prose_only(self):
        from reply_quality import without_optional_question, verdict_status
        body='A moving string pushes and pulls on nearby air, producing a sound wave.'
        self.assertEqual(without_optional_question(body+'\n\nWhich string do you want?'),body)
        self.assertEqual(without_optional_question('What size?'),'What size?')
        self.assertEqual(verdict_status('**REJECT**'),'REJECT')
        self.assertIsNone(verdict_status('PASS or REJECT'))
        self.assertEqual(verdict_status('pass.'),'PASS')

    def test_relative_length_is_grounded(self):
        self.assertIn('2 words', issue('Shorter please','Still quite long','Very very long'))
        self.assertFalse(issue('Shorter please','Much better','Very very long'))

    def test_internal_repeat_does_not_turn_into_a_clarification(self):
        from reply_quality import outgoing
        request=dict(self.chat,operation='chat',instruction='Make it work without a projector.',
                     history=[dict(user='Suggest an activity for a conference.',assistant='Watch a film.')])
        result=dict(route='Tackhammer',answer='The reply repeated. What should I do?')
        self.assertIsNone(outgoing(request,result))
        result['_repeat_model']='Qwen3.5 0.8B'
        self.assertEqual(outgoing(request,result),'')
        self.assertIsNone(outgoing(request,dict(result,pending_tool='mail')))

    def test_choose_alternative(self):
        from reply_quality import select_phrase
        options='Here are ideas:\n1. Dance at Dawn\n2. Dawn dance\n3. A very long description'
        self.assertEqual(select_phrase('Make it shorter.',options,'Dance at Dawn'),'Dawn dance')
        self.assertFalse(select_phrase('Make it shorter.','1. Another long idea','Two words'))

    def test_recovery_task(self):
        from reply_quality import recovery_task
        prompt=recovery_task('Use two people.',[('Choose a quiet activity.','Failed draft.'),('Keep it indoors.','Bad guess.')])
        self.assertIn('quiet',prompt)
        self.assertIn('indoors',prompt)
        self.assertIn('two people',prompt)
        self.assertNotIn('Failed draft',prompt)
        self.assertNotIn('Bad guess',prompt)

    def test_extract_existing_sequence(self):
        from reply_quality import first_action
        prior='Select a quiet space, then read the passage aloud.'
        for prompt in ('What should I do first?', 'How do we begin?', 'What would the first step be?'):
            self.assertEqual(first_action(prompt,prior),'Select a quiet space.')
        self.assertFalse(first_action('How do we begin without a room?',prior))
        self.assertFalse(first_action('How do we begin?','Find an open space, then proceed only when ready.'))
        self.assertFalse(first_action('How do we begin?','Maybe something else.'))

    def test_phrase_alternatives_follow_the_brief(self):
        from reply_quality import phrase_choice
        turns=[('Suggest a tagline for a festival.', 'Summer nights, bright lights.')]
        self.assertEqual(phrase_choice('Make it shorter.', turns,
            'Summer nights, bright lights.\nTonight we dance forever.\nFestival after dark.'),'Festival after dark.')
        turns.append(('Make it shorter.', 'Festival after dark.'))
        self.assertEqual(phrase_choice('Another one without the word dark.',turns,
            'Festival after dark\nMoonlight over the town\nFestival at twilight'),'Festival at twilight')

    def test_resource_constraint_persists(self):
        from reply_quality import resource_free,resource_issue
        self.assertTrue(resource_free('Adapt it for a group.', [('Use no special materials.', 'Try humming.')]))
        self.assertFalse(resource_free('We can use tools now.', [('No tools.', 'Sing.')]))
        self.assertTrue(resource_issue('Go outside, then bring a kite.'))
        self.assertFalse(resource_issue('Walk in pairs and listen for birds.'))

    def test_revision_candidate_specificity(self):
        from reply_quality import phrase_choice
        context=[('Suggest a tagline for a jazz club.', 'Live music every night.')]
        self.assertEqual(phrase_choice('Make it shorter.',context,'Listen.\nJazz after hours.'),'Jazz after hours.')
        self.assertEqual(phrase_choice('Make it shorter.',context,'Listen.'),'')
        self.assertEqual(phrase_choice('Make it shorter, one word.',context,'Listen.'),'Listen.')

    def test_alternate_route_resources(self):
        from reply_quality import outgoing
        request=dict(self.chat, operation='chat',instruction='Adapt it without supplies.',
                     history=[dict(user='Recommend a group activity.',assistant='Paint a mural.')])
        result=dict(route='Qwen3.5 2B',answer='Bring paper for everyone.')
        self.assertEqual(outgoing(request,result),'')
        self.assertIsNone(outgoing(request,dict(result,created=['output'])))

    def test_extract_independent_activity(self):
        from reply_quality import independent_action
        def edit(answer, text='Adapt it without props.',**kwargs):
            return independent_action(dict(self.chat, instruction=text,history=[
                dict(user='Suggest an activity for a group.',assistant=answer)],**kwargs))
        prior='Dance around the room, then grab a scarf.'
        self.assertEqual(edit(prior),'Dance around the room.')
        self.assertFalse(edit(prior,'Adapt it without props and stay still.'))
        self.assertFalse(edit(prior, pending_tool='web'))
        self.assertFalse(edit('Dance with a partner holding a ribbon, then stop.'))
        self.assertFalse(edit('Stand still for a minute, only if safe.'))

    def test_compression_and_category(self):
        from reply_quality import phrase_choice,without_optional_question
        turns=[('Give me a slogan for a climbing club.', 'Climb together, reach the summit.')]
        self.assertEqual(phrase_choice('Shorten it.',turns,'A very long candidate here'),'Climb together')
        self.assertFalse(phrase_choice('Shorten it.',[(turns[0][0],'When we climb, we grow.')],''))
        self.assertTrue(issue('Suggest a name for a shop.', 'Shop', phrase=True))
        body='The bright side faces the light and the other side stays in darkness.'
        self.assertEqual(without_optional_question(body+'\n\n**Want a diagram?**'),body)

    def test_phrase_retry_preserves_user_constraints(self):
        from reply_quality import phrase_retry, phrase_choice
        turns=[('Suggest a motto for a climbing club.', 'Aim for heights.'),('Shorten it.', 'Climb together')]
        latest='Another without the word climb.'
        _,subject=phrase_retry(latest,turns,2)
        self.assertNotIn('word climb',subject)
        self.assertNotIn('Climb together',subject)
        self.assertEqual(phrase_choice(latest,turns,'Climb fast\nGo to\nPush higher,'),'Push higher')
        self.assertTrue(issue('Make it bold.', 'The Peak', 'A Peak', phrase=True))
        self.assertTrue(issue('Name a hiking group.', 'The Hiking Group',phrase=True))

    def test_no_repeated_tagline_or_mid_clause_fragment(self):
        from reply_quality import phrase_choice
        turns=[('Suggest a slogan for local trails.', 'Explore trails, discover beauty.')]
        self.assertEqual(phrase_choice('Make it shorter.',turns,
                                      'Go, go, go.\nTrails, discover beauty.'),'Explore trails')

    def test_creative_distance_and_explicit_synonyms(self):
        from reply_quality import explore_phrase, concept_choice
        prior=[('Suggest a name for a rowing club.', 'The Rowing League')]
        self.assertFalse(explore_phrase('Make it shorter.',prior))
        self.assertFalse(explore_phrase('Try another synonym.',prior))
        self.assertTrue(explore_phrase('Make it lively.',prior))
        self.assertEqual(concept_choice('Make it lively.',prior,
            'The Rowing Association\nOars at Dawn',semantic=False),'Oars at Dawn')
        self.assertFalse(concept_choice('Another without the word dawn.',prior,
            'The Rowing Team\nOars at Dawn',semantic=False))

    def test_lesson_and_preference_distinction(self):
        from reply_quality import learning_followup
        history=[('Explain tides.', 'Gravity drives tides.')]
        self.assertTrue(learning_followup('Quiz me.',history))
        self.assertFalse(learning_followup('Ask me a question about my preferences.',history))
        self.assertFalse(learning_followup('Ask me a question.',[]))

    def test_phrase_about_a_document(self):
        from reply_quality import concept_choice
        self.assertTrue(applies(self.chat,'Give me a title for a travel essay.'))
        self.assertFalse(applies(self.chat,'Write me a story about a title.'))
        topic=[('Give me a name for a club.', 'The Clay Collective')]
        self.assertEqual(concept_choice('Try again.',topic,
            'The long and winding road to making ceramics\nSpinning Earth',semantic=False),'Spinning Earth')

    def test_no_priming_or_plural_escape(self):
        from reply_quality import positive_brief,issue_word
        text='Another option without the word watch.'
        self.assertTrue(issue_word(text,'Classic watches'))
        self.assertFalse(issue_word(text,'Watchful friends'))
        self.assertNotIn('watch',positive_brief(text,[('Name a watch shop.', 'Watches for All')]))

    def test_inline_question_and_grounded_check(self):
        from reply_quality import lesson_end,recall_question
        text='Explain it to a beginner.'
        body='A warmer surface transfers heat to the cooler air that touches it.'
        extra=body+' Which one would you pick?'
        self.assertEqual(lesson_end(text,extra),body)
        self.assertEqual(lesson_end('Explain and ask a question.',extra),extra)
        self.assertEqual(lesson_end(text,'Why? '+body),'Why? '+body)
        self.assertEqual(recall_question([('Explain why leaves change color.',body),(text,body)]),
                         'Can you explain in your own words why leaves change color?')

class CopySelection(unittest.TestCase):
    def test_no_strategy_or_plain_category(self):
        from reply_quality import phrase_choice, concept_choice
        turns=[('Suggest a slogan for a clock workshop.', 'Moments made to last.')]
        self.assertEqual(phrase_choice('Shorten it.',turns,'Clock workshop\nTime restored.'),'Time restored.')
        self.assertFalse(concept_choice('Another.',turns,'Audience benefit\nClock workshop',semantic=False))

class RevisionPreservation(unittest.TestCase):
    def test_localized_correction(self):
        from reply_quality import revision_issue
        before='Meet me at the library on Wednesday at 5 pm by the side entrance.'
        goal='Change it to Friday at 3 pm.'
        after=before.replace('Wednesday at 5','Friday at 3')
        self.assertFalse(revision_issue(goal,after,before))
        self.assertTrue(revision_issue(goal,before,before))
        self.assertTrue(revision_issue(goal,before.replace('Wednesday','Friday'),before))
        self.assertTrue(revision_issue('Give me another idea',after,before))
