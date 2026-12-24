from unittest import TestCase
from unittest.mock import patch,Mock
from types import SimpleNamespace
import json
import browser_agent as b
import compare_sources as cs

class Discovery(TestCase):
    def test_retains_new_fact(self):
        history=[dict(observation='BROWSER',assistant='The service creates a record by combining the matching fields from both documents.'),dict(observation='BROWSER',assistant='No.')]
        text='It creates a record by combining the matching fields from both documents.'
        self.assertEqual(b.trim_repeat(text,history,'What is the result?'),'It creates a record.')
        self.assertEqual(b.trim_repeat(text,history,'How?'),text)
        self.assertEqual(b.trim_repeat(text,history+[dict(observation='FILES')],'What is the result?'),text)

    def test_scope(self):
        self.assertEqual(cs.intent('Compare two sources on migratory birds',[]),'migratory birds')
        for q in ['Verify that','Do not compare two results','Compare two sources on https://example.com','Write a poem about two sources','Compare my documents']:
            self.assertFalse(cs.intent(q,[]))
        self.assertFalse(cs.intent('Verify it',[dict(observation='FILES',user='What did I write?')]))

    def test_disagreement(self):
        records=[('one.example','It has 6 lanes.','6 lanes'),('two.example','It has 8 lanes.','8 lanes')]
        self.assertIn('differ',cs.compare('How many?',records,None))
        self.assertIn('couldn’t verify',cs.compare('How many?',records[:1],None))
        self.assertIn('conflict',cs.compare('Open?',[('a','Yes.','Open'),('b','No.','Closed')],None))

    def test_return_and_reread(self):
        c=Mock()
        result=dict(host='google.com',passages=[dict(kind='H3',body='Forest canopy'),dict(kind='H3',body='Forest life'),dict(kind='H3',body='Forest walk')])
        snap=Mock(side_effect=[dict(host='alpha.org'),result,dict(host='www.alpha.org'),result,dict(host='beta.org')])
        with patch.object(b,'result_link',side_effect=[dict(id=1),dict(id=22),dict(id=47)]),patch.object(cs,'supported',side_effect=[('a','one'),('b','two')]) as checked,patch.object(cs,'compare',return_value='ok'):
            self.assertEqual(cs.research('forest',c,snap,None,result),'ok')
            self.assertEqual(checked.call_count,2)
            self.assertEqual([x.kwargs.get('id') for x in c.call.call_args_list],[1,None,22,None,47])

    def test_snapshot_timeout_doesnt_repeat_click(self):
        c=Mock()
        c.rpc.return_value=dict(tools=[])
        c.call.side_effect=[ValueError('Browser script timed out.'),json.dumps(dict(title='News',text='Headlines',controls=[]))]
        with patch('time.sleep'):
            self.assertIn('Headlines',b.browse('snapshot',None,c)['answer'])
        self.assertEqual([x.args[0] for x in c.call.call_args_list],['browser_snapshot']*2)

    def test_factual_search_followup(self):
        prior=[dict(observation='BROWSER',user='Open Google and search for monarch butterflies')]
        self.assertEqual(cs.intent('Where do monarch butterflies migrate?',prior),'Where do monarch butterflies migrate?')
        for text in ['Where are my files?', 'What are the first monarch results?', 'What is a gazelle?', 'Write a song about monarch butterflies']:
            self.assertFalse(cs.intent(text,prior))

    def test_supporting_excerpt_must_cover_numbers(self):
        tok=Mock()
        tok.decode.return_value='1'
        with patch.dict('sys.modules',run=SimpleNamespace(generate=lambda *args:dict(ids=[]))),patch.object(cs,'passages',return_value=['The bridge has 4 lanes.']),patch.object(b,'page_reply',return_value='The bridge has 6 lanes.'):
            self.assertIsNone(cs.supported('How many lanes?',{},lambda _:(None,tok)))

    def test_corroboration_needs_common_claim(self):
        tok=Mock()
        tok.decode.return_value='SAME'
        rows=[('a.example','It is copper.','Made from copper.'),('b.example','It is chrome.','Made from chrome.')]
        with patch.dict('sys.modules',run=SimpleNamespace(generate=lambda *args:dict(ids=[]))):
            self.assertNotIn('Both sources',cs.compare('What is the material?',rows,lambda _:(None,tok)))
            rows[1]=('b.example','It is mostly copper.','The material is copper.')
            self.assertIn('Both sources',cs.compare('What is the material?',rows,lambda _:(None,tok)))

    def test_keep_comparison_subject(self):
        history=[dict(observation='BROWSER',user='Compare two sources on what foxes collect',assistant='Foxes collect berries.\nBoth sources support this · news.example and other.example')]
        page=dict(text='',passages=[dict(kind='P',body='The foxes store their berries underground near the den.')])
        tok=Mock()
        tok.decode.return_value='1'
        with patch.dict('sys.modules',run=SimpleNamespace(generate=lambda *args:dict(ids=[]))),patch.object(b,'page_reply',return_value='They store them underground.') as reply:
            b.read_page('Where do they store them?',page,lambda _:(None,tok),history)
            self.assertEqual(reply.call_args.args[3],dict(question='what foxes collect',answer='Foxes collect berries.'))

    def test_unsupported_definition(self):
        tok=Mock()
        tok.decode.return_value='1'
        with patch.dict('sys.modules',run=SimpleNamespace(generate=lambda *args:dict(ids=[]))),patch.object(cs,'passages',return_value=['A crane is a bird with long legs.']),patch.object(b,'page_reply',return_value='A crane is a nocturnal bird.'):
            self.assertEqual(cs.supported('What is a crane?',{},lambda _:(None,tok))[0],'A crane is a bird with long legs.')

    def test_dead_end_and_elliptical_question(self):
        page=dict(title='Archive',passages=[dict(kind='H1',body='Error 404'),dict(kind='P',body='Unrelated article links should never be returned as evidence.')])
        self.assertIsNone(cs.supported('What is a crane?',page,None))
        self.assertIn('unavailable',b.read_page('What is a crane?',page,None))
        prior=[dict(observation='BROWSER',user='How does the filter work?',assistant='It removes particles.')]
        self.assertTrue(b.page_followup('What happens to the sediment?',prior))
        self.assertTrue(b.page_followup('Where are particles stored?',prior))
        self.assertFalse(b.page_followup('What is an armadillo?',prior))

    def test_definition_subject_must_match(self):
        q='What is a glider?'
        self.assertIsNone(cs.direct_definition(q,'Building a glider is an exciting project.'))
        self.assertIsNone(cs.direct_definition(q,'A toy glider is a small model.'))
        self.assertEqual(cs.direct_definition(q,'A glider is an unpowered aircraft.'),'A glider is an unpowered aircraft.')

    def test_late_back_navigation(self):
        c=Mock()
        c.call.side_effect=[None,ValueError('Navigation failed or is still loading.'),None]
        result=dict(host='google.com',passages=[dict(kind='H3',body='Forest birds'),dict(kind='H3',body='Forest life')])
        snap=Mock(side_effect=[dict(host='one.test'),dict(host='one.test'),result,dict(host='two.test')])
        with patch('time.sleep'),patch.object(b,'result_link',side_effect=[dict(id=2),dict(id=7)]),patch.object(cs,'supported',side_effect=[('a','one'),('b','two')]),patch.object(cs,'compare',return_value='ok'):
            self.assertEqual(cs.research('forest',c,snap,None,result),'ok')
            self.assertEqual([x.args[0] for x in c.call.call_args_list],['browser_click','browser_return_results','browser_click'])

    def test_restored_titles_require_one_fresh_link(self):
        title='Where forest birds migrate'
        titles=[dict(kind='H3',body=name) for name in ['Forest study',title]]
        first=dict(host='google.com',passages=[dict(kind='H1',body='Search Results')]+titles)
        for labels,expected in [([title],[4,18]),([title,title],[4]),([title+' sponsored'],[4]),(['A different article'],[4])]:
            c=Mock()
            back=dict(host='google.com',passages=titles,controls=[dict(id=18+i,label=s,role='link') for i,s in enumerate(labels)])
            snap=Mock(side_effect=[dict(host='a.test'),back,dict(host='b.test')])
            with patch.object(b,'result_link',side_effect=[dict(id=4),ValueError('no order')]),patch.object(cs,'supported',side_effect=[('a','one'),('b','two')]),patch.object(cs,'compare',return_value='ok'):
                cs.research('forest',c,snap,None,first)
                self.assertEqual([x.kwargs['id'] for x in c.call.call_args_list if x.args[0]=='browser_click'],expected)

    def test_process_excerpt_must_be_literal_and_new(self):
        previous=dict(question='What do they collect?',answer='They collect paper.')
        step='Machines shred the paper into narrow strips.'
        lines=['They collect paper.', 'Click here to download a free paper.',step]
        tok=Mock()
        tok.decode.return_value='1'
        self.assertEqual(b.process_excerpt('How?',previous,lines,None,tok,Mock(return_value=dict(ids=[]))),step)
        tok.decode.return_value='invented'
        self.assertIsNone(b.process_excerpt('How?',previous,lines,None,tok,Mock(return_value=dict(ids=[]))))

    def test_history_fallback_is_scoped_and_temporary(self):
        failed=dict(host='gone.example',title='404 Not Found')
        article=dict(host='study.example',title='Carbon capture')
        prior=[dict(observation='BROWSER',user='Compare two sources on carbon capture',assistant='study.example — Carbon is collected.')]
        b.remember_article('s1',article,failed,50)
        self.assertIsNone(b.previous_article('s2',failed,'How is it stored?',prior,51))
        self.assertIsNone(b.previous_article('s1',failed,'How is it stored on this page?',prior,52))
        self.assertIsNone(b.previous_article('s1',failed,'How is it stored?',[],53))
        self.assertEqual(b.previous_article('s1',failed,'How is it stored?',prior,54),article)
        self.assertIsNone(b.previous_article('s1',failed,'How is it stored?',prior,351))

    def test_next_action_over_setup(self):
        previous=dict(question='What is collected?',answer='The workers collect wool from sheep.')
        step='Processing the wool starts with removing debris and washing it.'
        lines=['The workers collect fresh wool during the spring.',step]
        tok=Mock()
        tok.decode.return_value='1'
        self.assertEqual(b.process_excerpt('How do they process it?',previous,lines,None,tok,Mock(return_value=dict(ids=[]))),step)

    def test_plain_research_scope(self):
        req=dict(operation='chat',browser_page=False,network_allowed=True,permissions='Ask first')
        for q in ['How do volcanoes form?', 'What is a light year?', 'Who invented radar?', 'Which country produces the most coffee?', 'How do bees make honey?']:
            self.assertEqual(cs.public_question(dict(req,instruction=q)),q[:-1])
        for q in ['What is my password?', 'Who is our client?', 'How do I write an app?', 'What is it made of?', 'What is on this page?', 'What is a moth without internet?', 'What is the project timeline?', 'Write an article about caves']:
            self.assertFalse(cs.public_question(dict(req,instruction=q)))
        for change in [dict(network_allowed=False),dict(permissions='Preview only'),dict(attachments=['doc']),dict(relative='draft'),dict(browser_page=None)]:
            self.assertFalse(cs.public_question(dict(req,instruction='How do volcanoes form?',**change)))

    def test_prior_invention_cannot_become_evidence(self):
        tok=Mock()
        tok.decode.return_value='The engine uses a vortexometer.'
        answer=b.page_reply('What does it use?','Machine','The engine uses a cooling fan.',dict(answer='Check the vortexometer.'),None,tok,lambda *args:dict(ids=[]))
        self.assertNotIn('vortexometer',answer)

    def test_no_clipped_fallback(self):
        tok=Mock()
        tok.decode.return_value='UNKNOWN'
        for line in ['The vessel carries water to','But did you know water is wet.']:
            answer=b.page_reply('What happens to water?','Text',line,{},None,tok,lambda *args:dict(ids=[]))
            self.assertNotIn(line,answer)

    def test_named_followup_beats_neighbor(self):
        prior=[dict(observation='BROWSER',user='How does the machine work?',assistant='It separates different materials.')]
        sentence='The sediment settles at the bottom of the tank.'
        page=dict(text='',passages=[dict(kind='P',body='The machine works by spinning its blades.'),dict(kind='P',body=sentence)])
        tok=Mock()
        tok.decode.return_value='1'
        with patch.dict('sys.modules',run=SimpleNamespace(generate=lambda *args:dict(ids=[]))),patch.object(b,'page_reply',return_value='The sediment spins its blades.'):
            self.assertIn(sentence,b.read_page('What happens to the sediment?',page,lambda _:(None,tok),prior))

    def test_related_comment_is_not_a_definition(self):
        tok=Mock()
        tok.decode.return_value='1'
        line='That combination is why stained glass has become a beloved art form.'
        with patch.dict('sys.modules',run=SimpleNamespace(generate=lambda *args:dict(ids=[]))),patch.object(cs,'passages',return_value=[line]),patch.object(b,'page_reply',return_value='On this page · '+line):
            self.assertIsNone(cs.supported('What is stained glass?',{},lambda _:(None,tok)))

class EvidenceQuality(TestCase):
    def test_preserves_ordinals(self):
        headings=['Orbit motion Reddit','Orbit motion University','Orbit motion museum']
        self.assertEqual([r for r,_ in cs.source_plan('Orbit motion',headings,[])],['second','third','first'])
        self.assertEqual(cs.source_plan('Orbit motion discussion',headings,[])[0][0],'first')

    def test_quote_boundary(self):
        a='A passage with enough text to cross the normal limit. '*7
        end='The linked observation follows the final complete sentence.'
        blocks=b.page_blocks(dict(passages=[dict(kind='P',body=a+end)]),'quote')
        self.assertEqual(' '.join(x for _,x in blocks),a+end)
        self.assertTrue(b.incomplete('It was made of , which is unusual.'))
        self.assertFalse(b.incomplete('It was made of wax, which is unusual.'))

    def test_refuse_cut_quote(self):
        page=dict(text='',passages=[dict(kind='P',body='The survey reported a sharp increase in')])
        with patch.dict('sys.modules',run=SimpleNamespace(generate=Mock())):
            self.assertIn('complete quotation',b.read_page('Quote the survey',page,None))

    def test_pronoun_stays_in_context(self):
        prior=[dict(observation='BROWSER',user='How do sea turtles migrate?',assistant='They follow ocean currents.')]
        q='What causes them to turn?'
        self.assertTrue(b.page_followup(q,prior))
        self.assertFalse(cs.public_question(dict(operation='chat',browser_page=False,network_allowed=True,permissions='Auto',instruction=q)))

    def test_late_timeout_does_not_erase_verified_source(self):
        c=Mock()
        results=dict(host='google.com',passages=[dict(kind='H3',body='Transit report'),dict(kind='H3',body='Transit map')])
        snap=Mock(side_effect=[dict(host='rail.example'),results,ValueError('Open a page and wait for it to load.')])
        with patch.object(b,'result_link',side_effect=[dict(id=1),dict(id=2)]),patch.object(cs,'supported',return_value=('The service starts in April.','Service starts in April.')):
            answer=cs.research('transit',c,snap,None,results)
        self.assertIn('April',answer)
        self.assertIn('second source',answer)
        self.assertEqual([x.args[0] for x in c.call.call_args_list],['browser_click','browser_return_results','browser_click'])

    def test_rejects_unsupported_shared_details(self):
        tok=Mock()
        tok.decode.return_value='SAME'
        rows=[('a','The unit uses cold water under pressure.','Cold water under pressure.'),
              ('b','The unit uses cold water from a tank.','Cold water from a tank.')]
        with patch.dict('sys.modules',run=SimpleNamespace(generate=lambda *args:dict(ids=[]))):
            self.assertNotIn('Both sources',cs.compare('What does the unit use?',rows,lambda _:(None,tok)))

    def test_look_past_video_results(self):
        headings=['News item '+str(i) for i in range(6)]
        controls=[dict(label=h+' www.youtube.com') for h in headings[:5]]
        self.assertEqual(cs.source_plan('News item',headings,controls),[('sixth',headings[-1])])

    def test_quote_request_is_a_read(self):
        prior=[dict(observation='BROWSER',user='How does a periscope work?',assistant='Mirrors reflect light.')]
        self.assertTrue(b.page_followup('Quote the sentence about mirrors.',prior))

    def test_exercise_is_not_a_finding(self):
        with patch.dict('sys.modules',run=SimpleNamespace(generate=Mock())),patch.object(cs,'passages',return_value=['Community Answer Describe two processes that cause erosion.']),patch.object(b,'page_reply',return_value='Community Answer Describe two processes that cause erosion.'):
            self.assertIsNone(cs.supported('How does erosion occur?',{},lambda _:(None,None)))

    def test_quote_target_not_instruction(self):
        q='Quote the sentence about pressure.'
        relevant='The pressure rises when the valve closes.'
        promo=dict(kind='P',body='Contact us for a quote today.')
        with patch.dict('sys.modules',run=SimpleNamespace(generate=Mock())):
            for available in (True,False):
                blocks=[promo]+([dict(kind='P',body='The system is sealed. '+relevant)] if available else [])
                answer=b.read_page(q,dict(text='',passages=blocks),None)
                self.assertEqual(answer,relevant if available else 'I couldn’t verify that sentence on this page.')

    def test_mechanism_excludes_unrelated_subclause(self):
        q='How do crystals form?'
        distractor='Crystals form large structures, but these break because of vibration.'
        answer='A crystal is created when molecules arrange themselves in a repeating pattern.'
        self.assertEqual(cs.mechanism(q,[distractor,answer]),(answer,answer))

    def test_causal_direction(self):
        question='How do gears turn?'
        consequence='When gears turn, they cause the lamp to flash.'
        cause='The motor causes the gears to turn.'
        self.assertEqual(cs.mechanism(question,[consequence,'What happens?'+cause]),(cause,'What happens?'+cause))

    def test_back_interstitial_keeps_verified_article_without_interaction(self):
        home=dict(host='www.google.com',passages=[dict(kind='H3',body='Harbor depth')])
        doc=dict(host='port.example',title='Harbor',passages=[dict(kind='P',body='The harbor is deep.')])
        blocked=dict(host='www.google.com',title='Google',text='Verifying your request\nContinue')
        c=Mock()
        prior=[dict(observation='BROWSER',user='How deep is the harbor?',assistant='port.example — The harbor is deep.')]
        def save(article,page):
            b.remember_article('harbor',article,page,5)
        with patch.object(b,'result_link',return_value=dict(id=1)),patch.object(cs,'supported',return_value=('The harbor is deep.','The harbor is deep.')):
            cs.research('harbor',c,Mock(side_effect=[doc,blocked]),None,home,retain=save)
        self.assertEqual([x.args[0] for x in c.call.call_args_list],['browser_click','browser_return_results'])
        self.assertEqual(b.previous_article('harbor',blocked,'How deep is it?',prior,6)['host'],'port.example')
        self.assertIsNone(b.previous_article('different',blocked,'How deep is it?',prior,6))

    def test_copied_coverage_is_not_corroboration(self):
        first = 'The bridge will open on December 14 with two lanes in each direction after the final inspection is completed.'
        second = first + ' The mayor spoke at the site.'
        rows = [('a.example',first,first),('b.example',first,second)]
        self.assertIn('independent sources',cs.compare('When does the bridge open?',rows,None))
        self.assertFalse(cs.independent('news.example','Distinct findings.','data.news.example','Other evidence.'))

    def test_social_monitoring_needs_dated_content(self):
        self.assertEqual(cs.social_platform('What are the latest NASA posts on X?'),'x.com')
        self.assertEqual(cs.social_platform('What recent astronomy discussions are on Reddit?'),'reddit.com')
        self.assertIsNone(cs.social_platform('How do I organize bookmarks on Reddit?'))
        page=dict(host='x.com',title='NASA',text='Log in to X',passages=[])
        self.assertIsNone(cs.dated_social_evidence(page,'Latest NASA posts on X'))
        page.update(text='',passages=[dict(kind='P',body='NASA posts images from its research missions for the public.')])
        self.assertIsNone(cs.dated_social_evidence(page,'Latest NASA posts on X'))
