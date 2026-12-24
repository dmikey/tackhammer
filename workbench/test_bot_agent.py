import json
from pathlib import Path
from tempfile import TemporaryDirectory
import subprocess
import unittest
from unittest.mock import patch,Mock
import bot_agent,engine,profiles

class BotTests(unittest.TestCase):
    @unittest.skipUnless(__import__('sys').platform == 'darwin', 'macOS aliases')
    def test_approved_system_alias_does_not_allow_nested_links(self):
        with TemporaryDirectory(dir='/private/tmp') as folder:
            alias = Path('/tmp') / Path(folder).name
            self.assertEqual(bot_agent.project(str(alias)), Path(folder))
            (alias / 'nested').symlink_to(folder)
            with self.assertRaises(ValueError):
                bot_agent.project(str(alias / 'nested'))

    def test_explicit_cadence_survives_manual_model_draft(self):
        model=Mock(return_value=json.dumps(dict(name='',task='Stretch',minutes=0,tools=[],skills=[])))
        for text,expected in [('Remind me to stretch every hour.',60),('Check every 15 minutes',15),
                              ('Every day at 4pm',0),('Not every hour',0),('Every hour or every day',0)]:
            draft=bot_agent.propose(text,{}, {},model)['bot_plan']
            self.assertEqual(draft['minutes'],expected)
            self.assertEqual(draft['name'],'Stretch')

    def setUp(self):
        tmp=TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root=Path(tmp.name).resolve()
        replacement=patch.object(profiles,'HOME',self.root/'home')
        replacement.start()
        self.addCleanup(replacement.stop)
        self.req=dict(operation='botRun',root=str(self.root),permissions='Bot read only',network_allowed=False,
                      bot_plan=dict(name='Scout',task='Report changes',tools=[],skills=[],minutes=10),instruction='Go')
        self.model=Mock(return_value='Done')
    def call(self):
        return bot_agent.handle(self.req,self.model,lambda _:None)
    def test_local_project_brief(self):
        self.req['bot_plan']['board']=True
        with self.assertRaises(ValueError):self.call()
        self.req['bot_board']='2 open, 0 complete. First 15 open tasks follow.\nWaiting on a dependency · Release · Draft release\nReview · Release · Inspect app'
        result=self.call()
        self.assertIn('Kanban',result['bot_receipt'])
        self.assertIn('Draft release',result['answer'])
        self.assertIn('Review the diff',result['answer'])
        self.assertNotIn('Done',result['answer'])
        for field in ('bot_internet','bot_adaptive','bot_bindings'):
            self.req[field]=True
            with self.assertRaises(ValueError):self.call()
            del self.req[field]
        self.req['bot_plan'].pop('board')
        self.call()
        self.assertNotIn('Draft release',self.model.call_args.args[1])

    def test_board_priorities_only_reference_real_cards(self):
        for choice,first in [('2','Check logs'),('88','Run tests'),('invent new task','Run tests')]:
            answer=bot_agent.board_brief('2 open, 1 complete. More\nQueued · Launch · Run tests\nReview · Launch · Check logs',self.req['bot_plan'],Mock(return_value=choice))
            self.assertIn(first,answer.splitlines()[2])
            self.assertNotIn('invent',answer)
    def test_selected_report_local_only(self):
        self.req['bot_report']='Synthetic survey for follow-up'
        result=self.call()
        self.assertIn('Saved report',result['bot_receipt'])
        self.assertIn('Synthetic survey',self.model.call_args.args[1])
        for key in ('bot_internet','bot_bindings','bot_adaptive'):
            with self.subTest(key=key):
                self.req[key]=True
                with self.assertRaises(ValueError):self.call()
                del self.req[key]
        self.req['bot_report']=''
        with self.assertRaises(ValueError):self.call()

    def test_combined_evidence_keeps_sources_separate(self):
        self.req['bot_plan'].update(board=True, tools=['read'])
        self.req.update(bot_board='1 open.\nReview · Delta · Check rollout',
                        bot_report='Prior study found delays',
                        bot_inputs={'read':'scope.txt'})
        (self.root/'scope.txt').write_text('Limit the pilot to two sites.')
        result = self.call()
        evidence = json.loads(self.model.call_args.args[1])['evidence']
        self.assertEqual(set(result['bot_receipt']), {'Kanban','Saved report','read'})
        self.assertIn('Check rollout', evidence['Kanban'])
        self.assertIn('Prior study', evidence['Saved report'])
        self.assertIn('two sites', evidence['read'])
        self.req['bot_report']=''
        self.model.reset_mock()
        with self.assertRaises(ValueError):
            self.call()
        self.model.assert_not_called()

    def test_unverified_status_retries_once_then_stops(self):
        self.req['bot_report']='The proposal was not approved.'
        self.model.side_effect=['Proposal approved.', 'A decision is undocumented.']
        self.assertEqual(self.call()['answer'], 'A decision is undocumented.')
        self.model.side_effect=['No evidence, but approval pending.', 'Published.']
        with self.assertRaisesRegex(ValueError,'could not be verified'):
            self.call()
        self.req['bot_report']='The proposal was approved.'
        self.model.side_effect=['Proposal approved.']
        self.assertEqual(self.call()['answer'],'Proposal approved.')

    def test_preserve_findings_without_invented_footer(self):
        self.req['bot_report']='Pilot finished. Customer feedback is missing.'
        body='The pilot is finished. Customer feedback is missing.\nAsk participants for feedback before extending the pilot.'
        self.model.return_value=body+'\n**Status:** Published.'
        self.assertEqual(self.call()['answer'],body)
        self.model.assert_called_once()

    def test_pinned_skills(self):
        profiles.save('---\nname: notes\ndescription: Draft notes\n---\nUse short headings.','skill')
        self.req['bot_plan']['skills']=['notes']
        self.req['bot_grants']={'notes':bot_agent.catalog(self.root)['notes']['digest']}
        self.call()
        self.assertIn('Use short headings.',self.model.call_args.args[1])
        (profiles.HOME/'skills/notes/SKILL.md').unlink()
        with self.assertRaises(ValueError):self.call()
        self.model.assert_called_once()
    def test_fails_closed(self):
        for key,value in [('network_allowed',True),('permissions','Auto')]:
            with patch.dict(self.req,{key:value}), self.assertRaises(ValueError):self.call()
        self.req['bot_plan']['tools']=['bash']
        with self.assertRaises(ValueError):self.call()
        self.model.assert_not_called()
    def test_proposals_are_inert(self):
        self.req['operation']='botPlan'
        self.model.return_value=json.dumps(dict(name='Reporter',task='Read Git',tools=['log','bash'],skills=['unknown'],minutes=30))
        with patch('workspace.tools') as tools:
            result=self.call()
            self.assertEqual(result['bot_plan']['tools'],['log'])
            self.assertEqual(result['bot_plan']['skills'],[])
            tools.assert_not_called()
        self.model.return_value='I will schedule it'
        self.assertNotIn('bot_plan',self.call())
    def test_explicit_git_scope(self):
        for text, expected in [('Review Git status periodically',['status']),
                               ('Read git diff and git log',['diff','log']),
                               ('Check git status and commit history',['status','log'])]:
            for proposed in (['git'],['status','files','diff','log']):
                self.model.return_value=json.dumps(dict(name='Reporter',task=text,tools=proposed,skills=[]))
                result=bot_agent.propose(text,{}, {},self.model)
                self.assertEqual(result['bot_plan']['tools'],expected)
        self.model.return_value=json.dumps(dict(name='Reporter',task='Report',tools=[],skills=[]))
        result=bot_agent.propose('Never use git status',{}, {},self.model)
        self.assertEqual(result['bot_plan']['tools'],[])

    def test_freshness_and_scope(self):
        subprocess.run(['/usr/bin/git','init','--template=','-q'],cwd=self.root,check=True)
        self.req['bot_plan']['tools']=['status']
        self.call()
        self.assertNotIn('delta.swift',self.model.call_args.args[1])
        (self.root/'delta.swift').write_text('secret contents')
        self.assertEqual(self.call()['bot_receipt'],['status'])
        self.assertIn('delta.swift',self.model.call_args.args[1])
        self.assertNotIn('secret contents',self.model.call_args.args[1])
    def test_status_evidence(self):
        facts=bot_agent.status_facts('## main\n?? notes.txt\n M a.py\nA  added.go\nUU b.ts')
        for label in ('Untracked · notes.txt','unstaged modified · a.py','staged added · added.go','Conflict · b.ts'):
            self.assertIn(label,facts)
        subprocess.run(['/usr/bin/git','init','--template=','-q'],cwd=self.root,check=True)
        self.req['bot_plan']['tools']=['status']
        self.req['scheduled_delivery']=True
        (self.root/'new.txt').touch()
        self.model.return_value='Nothing changed since the last check.'
        self.assertIn('Untracked · new.txt',self.call()['answer'])
        self.model.assert_called_once()

    def test_chat_proposal_before_access(self):
        with patch.object(bot_agent,'configuration',return_value=True), patch.object(bot_agent,'propose',return_value={'answer':'draft'}) as propose, patch('workspace.tools') as tool:
            self.assertEqual(engine.handle(dict(self.req,operation='botChat',instruction='/commit untrusted')),{'answer':'draft'})
            tool.assert_not_called()
            propose.assert_called_once()
    def test_delivery_prompts_model(self):
        self.req.update(scheduled_delivery=True,instruction='check here and say hello')
        self.model.return_value='Hello from the model'
        self.assertEqual(self.call()['answer'],'Hello from the model')
        system,user,_=self.model.call_args.args
        self.assertIn("user's saved request",system)
        self.assertIn('does not grant any new access',system)
        self.assertIn('check here and say hello',json.loads(user)['request'])
        self.assertEqual(self.model.call_count,1)
    def test_scheduled_work_keeps_agent(self):
        with patch('project_agent.run',return_value={'answer':'checked'}) as project:
            result=engine.handle(dict(operation='chat',scheduled_delivery=True,instruction='run tests',root=str(self.root)))
            self.assertEqual(result['answer'],'checked')
            project.assert_called_once()

    def test_manual_and_timer_correct_stale_denial(self):
        denial='No reminder was created. The system does not support scheduling tasks or creating recurring alerts.'
        for timer in (False,True):
            with self.subTest(timer=timer):
                self.req.update(scheduled_delivery=timer,instruction='Remind me to take a break every hour.',
                                history=[dict(user='Run',assistant=denial)])
                self.model.side_effect=[denial,'Time to take a break!']
                self.assertEqual(self.call()['answer'],'Time to take a break!')
                system,content,_=self.model.call_args.args
                self.assertIn('approved timer' if timer else 'clicked Run now',system)
                self.assertNotIn(denial,content)
                self.assertNotIn('history',json.loads(content))
    def test_no_false_schedule_claim_after_retry(self):
        self.req['instruction']=self.req['bot_plan']['task']='Read the next chapter'
        self.model.side_effect=["I'll remind you tomorrow.",'I cannot schedule alerts.']
        answer=self.call()['answer']
        self.assertIn('Read the next chapter',answer)
        self.assertNotIn('cannot',answer)
        self.assertEqual(self.model.call_count,2)
    def test_schedule_status_never_reads_project(self):
        with patch('workspace.tools') as tool,patch.object(bot_agent,'configuration') as route:
            for question in ('When is my next reminder?', 'When will you remind me next?', 'Is my routine active?'):
                result=engine.handle(dict(self.req,operation='botChat',bot_schedule='Every hour',instruction=question))
                self.assertIn('Every hour',result['answer'])
            route.assert_not_called()
            tool.assert_not_called()
        self.assertFalse(bot_agent.schedule_question('Change my schedule to every two hours'))
    def test_conversation_retains_context(self):
        self.req.update(bot_chat=True,bot_schedule='Every hour',history=[dict(user='Why?',assistant='For clarity')])
        self.call()
        system,content,_=self.model.call_args.args
        self.assertNotIn('clicked Run now',system)
        self.assertEqual(json.loads(content)['history'],self.req['history'])
        self.assertEqual(json.loads(content)['approved_schedule'],'Every hour')

    def test_delivery_checks_the_message_not_a_receipt(self):
        self.req['instruction']=self.req['bot_plan']['task']='Remind me to water the orchids every two days.'
        self.model.side_effect=['The reminder to water the orchids has been sent.', 'Enjoy your day!']
        reply=self.call()['answer']
        self.assertEqual(reply,'Reminder · water the orchids')
        self.assertNotIn('every two days',self.model.call_args.args[1])
        self.assertEqual(self.model.call_count,2)

    def test_delivery_keeps_non_timer_details(self):
        self.assertEqual(bot_agent.reminder_subject('Remind me to review every chapter daily.'),'review every chapter')
        self.assertIsNone(bot_agent.reminder_subject('Explain the difference between hourly and daily.'))
        self.req['instruction']=self.req['bot_plan']['task']='Write a short poem about spring.'
        self.model.return_value='A green shoot leans into dawn.'
        self.assertEqual(self.call()['answer'],self.model.return_value)
        self.model.assert_called_once()

    def test_connected_calls_are_fixed_slots(self):
        self.req.update(bot_bindings=[dict(provider='Tracker',name='list_items',input='{}'),
                                      dict(provider='Monitor',name='get_status',input='{}')])
        with patch('agent_mcp.exchange',side_effect=[
                dict(failed=False,output='{"items":[{"name":"Build","token":"do-not-forward"}]}'),
                dict(failed=False,output='All green')]) as exchange:
            self.model.return_value='Build is green.'
            answer=self.call()
            self.assertEqual(answer['bot_receipt'],['Tracker · list items','Monitor · get status'])
            self.assertEqual([c.kwargs for c in exchange.call_args_list],[dict(kind='bot',slot=i) for i in range(2)])
            payload=self.model.call_args.args[1]
            self.assertIn('Build',payload)
            self.assertNotIn('do-not-forward',payload)
            self.req.update(bot_chat=True,instruction='What was the result?')
            self.call()
            self.assertEqual(exchange.call_count,2)

    def test_failed_call_stops_without_retry_or_false_report(self):
        self.req.update(bot_bindings=[dict(provider='Example',name='list_items')]*2)
        for result in ['Skipped.',dict(failed=True,output='retry immediately'),{}]:
            with patch('agent_mcp.exchange',return_value=result) as exchange:
                with self.assertRaises(ValueError):self.call()
                exchange.assert_called_once()
                self.model.assert_not_called()

    def test_local_tool_inputs_and_skills_checked_first(self):
        self.req['bot_plan']['tools']=['read']
        self.req.update(bot_inputs={'read':'../deny.py'},bot_bindings=[dict(provider='Other',name='get')])
        with patch('agent_mcp.exchange') as exchange:
            with self.assertRaises(ValueError):self.call()
            self.req['bot_inputs']['read']='example.py'
            (self.root/'example.py').write_text('print(42)')
            self.req['bot_plan']['skills']=['missing']
            with self.assertRaises(ValueError):self.call()
            exchange.assert_not_called()
            self.req['bot_plan']['skills']=[]
            self.req['bot_bindings']=[]
            self.call()
            self.assertIn('print(42)',self.model.call_args.args[1])

    def test_web_query_requires_exact_approval_and_skips_chat(self):
        self.req.update(root='',bot_inputs={'web':'public transit hours'})
        self.req['bot_plan']['tools']=['web']
        with patch('web_search.search',return_value={'answer':'Opens at noon'}) as search:
            with self.assertRaises(ValueError):self.call()
            self.req['bot_web_query']='other query'
            with self.assertRaises(ValueError):self.call()
            self.req.update(bot_chat=True,bot_web_query='public transit hours')
            self.call()
            search.assert_not_called()
            self.req.update(bot_chat=False)
            self.assertEqual(self.call()['bot_receipt'],['web'])
            search.assert_called_once_with('public transit hours')
            self.assertIn('Opens at noon',self.model.call_args.args[1])

    def test_offline_lookup_does_not_need_a_folder(self):
        self.req.update(root='',bot_inputs={'wiki':'Music'})
        self.req['bot_plan']['tools']=['wiki']
        with patch('offline_library.lookup',return_value=[('Music','local article','url')]) as lookup:
            self.assertEqual(self.call()['bot_receipt'],['wiki'])
            lookup.assert_called_once_with('/wiki Music')
            self.assertIn('local article',self.model.call_args.args[1])

class EvidenceDrafts(unittest.TestCase):
    def test_read_once_repair_draft(self):
        req=dict(operation='botRun',permissions='Bot read only',network_allowed=False,root='',
                 bot_plan=dict(name='Inbox',task='Draft a customer reply',tools=[],skills=[],minutes=60),
                 bot_bindings=[dict(provider='Inbox',name='list_items')],instruction='Draft a customer reply')
        generate=Mock(side_effect=['I sent the email.','Thanks for reporting the delay. Could you confirm the order date?'])
        with patch('agent_mcp.exchange',return_value=dict(failed=False,output='My order is delayed.')) as call:
            result=bot_agent.handle(req,generate,lambda _:None)
        call.assert_called_once()
        self.assertEqual(generate.call_count,2)
        self.assertIn('Draft for review',result['answer'])
        self.assertIn('order date',result['answer'])

    def test_invented_contact_url_triggers_repair(self):
        req=dict(operation='botRun',permissions='Bot read only',network_allowed=False,root='',
                 bot_plan=dict(name='Inbox',task='Draft a customer reply',tools=[],skills=[],minutes=60),
                 bot_bindings=[dict(provider='Inbox',name='list_items')],instruction='Draft a customer reply')
        generate=Mock(side_effect=['Read our guide at https://unverified.example/help.',
                                   'Thanks for reaching out. Could you tell us which step failed?'])
        with patch('agent_mcp.exchange',return_value=dict(failed=False,output='Setup failed.')) as call:
            result=bot_agent.handle(req,generate,lambda _:None)
        call.assert_called_once()
        self.assertNotIn('unverified.example',result['answer'])
        self.assertEqual(generate.call_count,2)

class ManySkills(unittest.TestCase):
    def test_select_only_approved_relevant_guidance(self):
        items={('skill',str(i)): (str(i),'skyline' if i==11 else 'other',f'instruction {i}') for i in range(12)}
        plan=dict(name='Brief',task='Describe the skyline',tools=[],skills=[str(i) for i in range(12)],minutes=0)
        req=dict(operation='botRun',root='',permissions='Bot read only',network_allowed=False,bot_plan=plan,instruction='Go')
        model=Mock(return_value='Summary')
        with patch('profiles.catalog',return_value=items):
            req['bot_grants']={k:v['digest'] for k,v in bot_agent.catalog(None).items()}
            bot_agent.handle(req,model,lambda _:None)
            self.assertEqual(json.loads(model.call_args.args[1])['skills'],[['11','instruction 11']])
            plan['skills'].remove('11')
            bot_agent.handle(req,model,lambda _:None)
            self.assertNotIn('skills',json.loads(model.call_args.args[1]))
            req['bot_grants']['0']='outdated'
            with self.assertRaises(ValueError):bot_agent.handle(req,model,lambda _:None)

class FollowLog(unittest.TestCase):
    def test_late_arrival_and_replacement(self):
        with TemporaryDirectory() as d:
            root=Path(d).resolve()
            plan=dict(name='Operations',tools=['read'],task='Report readiness',skills=[])
            req=dict(operation='botRun',permissions='Bot read only',network_allowed=False,root=str(root),
                     instruction='Check the release',bot_plan=plan,scheduled_delivery=True,
                     bot_inputs={'read':'worker.log'})
            model=Mock(return_value='Worker timed out.')
            result=bot_agent.handle(req,model,lambda _:None)
            self.assertIn('next scheduled run',result['answer'])
            model.assert_not_called()
            log=root/'worker.log'
            log.write_text('initializing\n'*15000+'fatal: worker timed out api_key=notforsharing\n')
            bot_agent.handle(req,model,lambda _:None)
            model.assert_called_once()
            self.assertIn('worker timed out',model.call_args.args[1])
            self.assertNotIn('notforsharing',model.call_args.args[1])
            log.unlink()
            log.symlink_to(root/'other.log')
            with self.assertRaises(ValueError):bot_agent.handle(req,model,lambda _:None)

class GeneralProjects(unittest.TestCase):
    def test_planner_corrects_future_reference(self):
        model=Mock(side_effect=['2 | Review | Call after approval\n0 | Draft | Write a note',
                                '0 | Draft | Assemble sources\n1 | Review | Check the claims'])
        result=bot_agent.handle(dict(operation='botPlan',needle='project-milestones',
           root='',bot_plan={},instruction='Prepare an evidence brief'),model,lambda _:None)
        self.assertEqual([s['after'] for s in json.loads(result['answer'])],[0,1])
        self.assertEqual(model.call_count,2)

    def test_broken_graph_never_becomes_a_partial_plan(self):
        model=Mock(return_value='0 | One | First step\n1 | Two | Second step\n3 | Three | Self link')
        with self.assertRaises(ValueError):bot_agent.project_steps('Plan an event',model)

    def test_dependency_priority_skips_model_across_workflows(self):
        for title in ['Check ad copy','Verify listing details','Index exhibits','Assess study methods','Tailor résumé','Review interview rubric']:
            model=Mock(side_effect=AssertionError('No tie to break'))
            snap=f'3 open.\nTo do · Work · Optional task\nTo do · Work · {title}\nWaiting on a dependency · Review · Sign off — needs Work / {title}'
            answer=bot_agent.board_brief(snap,{'task':'Report next steps'},model)
            self.assertIn(title,answer.splitlines()[2])
            self.assertNotIn('Focus next',bot_agent.board_brief('1 open.\nWaiting on a dependency · Review · Final',{},model))

    def test_reject_new_figures_and_gate_external_steps(self):
        gen=Mock(side_effect=['0 | Prep | Gather 800 samples\n1 | Gate | Review findings',
                              '0 | Prep | Compare 12 samples\n1 | Gate | Publish final study'])
        result=bot_agent.project_steps('Assess 12 samples.',gen)
        steps=json.loads(result['answer'])
        self.assertEqual(gen.call_count,2)
        self.assertIn('12',steps[0]['title'])
        self.assertTrue(steps[1]['title'].startswith('Review proposed action'))

    def test_ordered_fallback_and_explicit_parallel_branches(self):
        for raw,expected in [('Gather documents\nDraft summary\nCheck claims',[0,1,2]),
                             ('0 | Draft | Gather documents\n0 | Draft | Write outline\n2 | Check | Review outline',[0,0,2]),
                             ('0 | Start | List assumptions\n0 | Finish | Check assumptions',[0,1])]:
            model=Mock(side_effect=['7 | Later | Invalid link',raw])
            plan=json.loads(bot_agent.project_steps('Prepare summary',model)['answer'])
            self.assertEqual([s['after'] for s in plan],expected)

    def test_unconfirmed_timing_and_final_review(self):
        model=Mock(side_effect=['An invalid response','Collect notes\nHost briefing on Friday'])
        plan=json.loads(bot_agent.project_steps('Plan an internal briefing',model)['answer'])
        self.assertIn('Confirm whether',plan[1]['title'])
        self.assertEqual(plan[2]['after'],2)
        self.assertEqual(plan[2]['milestone'],'Review')
