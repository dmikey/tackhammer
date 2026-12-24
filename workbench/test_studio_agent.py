import unittest
import shutil
from pathlib import Path
from unittest.mock import patch
from studio_agent import Agent,fixture,git,LIMIT

def proposal(content):
    fence=chr(96)*3
    return f'Adjust the calculation.\n{fence}bash\n{content}\n{fence}'

class Coding(unittest.TestCase):
    def setUp(self):
        self.root=Path(fixture())
        self.addCleanup(shutil.rmtree,self.root.parent)
        self.home=self.root.parent/'tasks'
        self.agent=Agent(self.home,self.root)
        self.addCleanup(self.agent.db.close)
        self.task=self.agent.create('duration.sh','Fix conversion','bash check-duration.sh')
        self.old=(self.root/'duration.sh').read_bytes()

    def ready(self):
        with patch('studio_agent.propose',side_effect=[proposal('wrong'),proposal('correct')]) as model, \
             patch('studio_agent.check',side_effect=[(1,'mismatch'),(0,'ok')]):
            self.agent.run(self.task)
            self.assertIn('mismatch',model.call_args.args[1])
        self.assertEqual((self.root/'duration.sh').read_bytes(),self.old)
        row=self.agent.get(self.task)
        self.assertEqual(row['attempt'],2)
        self.assertEqual(row['state'],'review')
        return row['digest']

    def test_unchanged_draft_needs_failing_baseline_and_verified_alternative(self):
        original='def total(price, discount):\n    return price + discount\n'
        (self.root/'cart.py').write_text(original)
        (self.root/'test_cart.py').write_text('from cart import total\nassert total(9,2)==7\n')
        git(self.root,'add','cart.py','test_cart.py')
        git(self.root,'-c','user.name=Test','-c','user.email=test@example.invalid','commit','-qm','cart')
        task=self.agent.create('cart.py','Apply the discount','python3 test_cart.py')
        def validate(root,command):
            if 'price - discount' in (root/'cart.py').read_text():return 0,'ok'
            return 1,'AssertionError'
        with patch('studio_agent.LIMIT',1),patch('studio_agent.propose',return_value=proposal(original.rstrip())) as model, \
             patch('studio_agent.check',side_effect=validate) as check:
            self.agent.run(task)
        model.assert_called_once()
        self.assertEqual(check.call_count,3)
        self.assertEqual(self.agent.get(task)['state'],'review')
        self.assertIn('price - discount',self.agent.get(task)['patch'])
        self.assertEqual((self.root/'cart.py').read_text(),original)

    def test_last_generation_gets_checked_repair_without_extra_inference(self):
        (self.root/'card.js').write_text('exports.card=()=>""\n')
        (self.root/'test-card.js').write_text('require("./card").card()\n')
        git(self.root,'add','card.js','test-card.js')
        git(self.root,'-c','user.name=Test','-c','user.email=test@example.invalid','commit','-qm','card')
        task=self.agent.create('card.js','Make a mobile HTML card','node test-card.js')
        draft='exports.card=()=>\x60<html><head></head><body>Card</body></html>\x60'
        def validate(root,command):
            return (0,'ok') if 'viewport' in (root/'card.js').read_text() else (1,'missing viewport')
        with patch('studio_agent.LIMIT',1),patch('studio_agent.propose',return_value=proposal(draft)) as model, \
             patch('studio_agent.check',side_effect=validate),patch('studio_agent.probe_assertion',return_value=''):
            self.agent.run(task)
        model.assert_called_once()
        self.assertEqual(self.agent.get(task)['state'],'review')
        self.assertIn('viewport',self.agent.get(task)['patch'])
        self.assertEqual((self.root/'card.js').read_text(),'exports.card=()=>""\n')

    def test_board_recovery_rechecks_and_limits_after_restart(self):
        with patch('studio_agent.propose',side_effect=[proposal(str(i)) for i in range(20)]), patch('studio_agent.check',return_value=(1,'wrong')):
            self.agent.run(self.task)
            self.assertTrue(self.agent.can_recover(self.agent.get(self.task)))
            self.agent.run(self.task,recover=True)
        second=Agent(self.home,self.root)
        self.addCleanup(second.db.close)
        self.assertFalse(second.can_recover(second.get(self.task)))
        with self.assertRaises(ValueError):second.run(self.task,recover=True)
        self.assertEqual((self.root/'duration.sh').read_bytes(),self.old)

    def test_recovered_task_still_requires_review(self):
        with patch('studio_agent.propose',side_effect=[proposal(str(i)) for i in range(20)]), patch('studio_agent.check',return_value=(1,'wrong')):
            self.agent.run(self.task)
        with patch('studio_agent.check',return_value=(0,'ok')),patch('studio_agent.propose') as model:
            self.agent.run(self.task,recover=True)
            model.assert_not_called()
        self.assertEqual(self.agent.get(self.task)['state'],'review')
        self.assertEqual((self.root/'duration.sh').read_bytes(),self.old)

    def test_restart_approval(self):
        digest=self.ready()
        new=Agent(self.home,self.root)
        self.addCleanup(new.db.close)
        with self.assertRaises(ValueError):new.apply(self.task,'invalid')
        new.apply(self.task,digest)
        self.assertEqual((self.root/'duration.sh').read_text(),'correct\n')
        self.assertFalse(git(self.root,'diff','--cached'))
        with self.assertRaises(ValueError):new.apply(self.task,digest)

    def test_stale(self):
        digest=self.ready()
        (self.home/self.task/'duration.sh').write_text('other')
        with self.assertRaises(ValueError):self.agent.apply(self.task,digest)
        self.assertEqual((self.root/'duration.sh').read_bytes(),self.old)

    def test_dirty(self):
        digest=self.ready()
        (self.root/'duration.sh').write_text('my edit')
        with self.assertRaises(ValueError):self.agent.apply(self.task,digest)
        self.assertEqual((self.root/'duration.sh').read_text(),'my edit')

    def test_repair_preserves_contract_and_changes_strategy(self):
        with patch('studio_agent.propose',side_effect=[
                proposal('broken_interface'),proposal('second_draft'),proposal('fixed')]) as model, \
             patch('studio_agent.check',side_effect=[(1,'wrong input'),(1,'wrong output'),(0,'ok')]):
            self.agent.run(self.task)
        first,second,last=[call.args[1] for call in model.call_args_list]
        for prompt in (second,last):
            self.assertIn(self.old.decode(),prompt)
            self.assertIn('Fix conversion',prompt)
            self.assertIn('wrong input',prompt)
            self.assertNotIn('broken_interface',prompt)
        self.assertNotIn('wrong output',second)
        self.assertIn('wrong output',last)
        self.assertNotEqual(second.splitlines()[-1],last.splitlines()[-1])
        self.assertEqual(self.agent.get(self.task)['state'],'review')
        self.assertEqual((self.root/'duration.sh').read_bytes(),self.old)

    def test_more_budget_only_for_new_assertions(self):
        with patch('studio_agent.propose',side_effect=[proposal(str(i)) for i in range(4)]), \
             patch('studio_agent.check',side_effect=[(1,'Error: first'),(1,'Error: first'),(1,'Error: second'),(0,'ok')]):
            self.agent.run(self.task)
        self.assertEqual(self.agent.get(self.task)['state'],'review')
        self.assertEqual(self.agent.get(self.task)['attempt'],4)

    def test_same_error_does_not_extend(self):
        with patch('studio_agent.propose',side_effect=[proposal(str(i)) for i in range(3)]), \
             patch('studio_agent.check',return_value=(1,'Error: first')):
            self.agent.run(self.task)
        self.assertEqual(self.agent.get(self.task)['state'],'failed')
        self.assertEqual(self.agent.get(self.task)['attempt'],3)

    def test_bounded(self):
        with patch('studio_agent.propose',return_value='no edit') as model:
            self.agent.run(self.task)
        self.assertEqual(model.call_count,LIMIT)
        self.assertEqual(self.agent.get(self.task)['state'],'failed')
        with self.assertRaises(ValueError):self.agent.apply(self.task,'')

    def test_paths(self):
        for path in ('../escape','.git/config','/tmp','./labels.sh'):
            with self.assertRaises(ValueError):self.agent.create(path,'task','true')

    def verified_pair(self):
        task=self.agent.create('time/','Convert units and update view','bash check-time.sh')
        with patch('studio_agent.propose',side_effect=list(map(proposal,['v1','header','v2','header']))) as model, \
             patch('studio_agent.check',side_effect=[(1,'incorrect units'),(0,'passed')]):
            self.agent.run(task)
        row=self.agent.get(task)
        self.assertIn('incorrect units',model.call_args.args[1])
        self.assertEqual(row['state'],'review')
        self.assertEqual(row['patch'].count('diff --git'),2)
        return task,row['digest']

    def test_multifile_stale_checkout(self):
        task,digest=self.verified_pair()
        backend=self.root/'time/backend.sh'
        original=backend.read_bytes()
        (self.root/'time/view.sh').write_text('local')
        with self.assertRaises(ValueError): self.agent.apply(task,digest)
        self.assertEqual(original,backend.read_bytes())

    def test_multifile_changed_draft(self):
        task,digest=self.verified_pair()
        (self.home/task/'time/view.sh').write_text('tampered')
        with self.assertRaises(ValueError): self.agent.apply(task,digest)
        self.assertFalse(git(self.root,'status','--short'))

    def test_multifile_apply(self):
        task,digest=self.verified_pair()
        self.agent.apply(task,digest)
        self.assertEqual((self.root/'time/backend.sh').read_text(),'v2\n')
        self.assertEqual((self.root/'time/view.sh').read_text(),'header\n')
        with self.assertRaises(ValueError): self.agent.apply(task,digest)

    def test_targeted_repair(self):
        task=self.agent.create('time/','Update backend. Change view. Keep the API.','bash check-time.sh')
        with patch('studio_agent.propose',side_effect=list(map(proposal,[
            'transform() { echo result; }','render() { echo output; }','transform() { echo fixed; }']))) as model, \
             patch('studio_agent.check',side_effect=[(1,'transform returned wrong value'),(0,'passed')]):
            self.agent.run(task)
        self.assertEqual(model.call_count,3)
        self.assertNotIn('Change view.',model.call_args_list[0].args[1])
        self.assertIn('Keep the API.',model.call_args_list[1].args[1])
        self.assertEqual(self.agent.get(task)['state'],'review')

    def test_first_rejection_keeps_later_files_in_scope(self):
        task=self.agent.create('time/','Update both files','bash check-time.sh')
        replies=['Plan\n```sh\npartial',proposal('transform() { echo result; }'),proposal('render() { echo output; }')]
        with patch('studio_agent.propose',side_effect=replies) as model, patch('studio_agent.check',return_value=(0,'ok')) as check:
            self.agent.run(task)
        self.assertIn('Incomplete file',model.call_args_list[1].args[1])
        self.assertEqual(self.agent.get(task)['patch'].count('diff --git'),2)
        check.assert_called_once()

    def test_retry_only_incomplete_peer(self):
        task=self.agent.create('time/','Update both files','bash check-time.sh')
        replies=[proposal('transform() { echo first; }'),'bad reply',proposal('render() { echo second; }')]
        with patch('studio_agent.propose',side_effect=replies) as model, patch('studio_agent.check',return_value=(0,'ok')) as check:
            self.agent.run(task)
        row=self.agent.get(task)
        self.assertEqual(row['state'],'review')
        self.assertEqual(model.call_count,3)
        self.assertEqual(row['patch'].count('diff --git'),2)
        check.assert_called_once()
        self.assertFalse(git(self.root,'status','--short'))

    def test_cross_file_copy_rejected(self):
        task=self.agent.create('time/','Make a change','bash check-time.sh')
        with patch('studio_agent.propose',return_value=proposal('render() { echo duplicate; }')), \
             patch('studio_agent.check') as check:
            self.agent.run(task)
        check.assert_not_called()
        self.assertEqual(self.agent.get(task)['state'],'failed')

    def test_large_scope_narrow_edit(self):
        folder=self.root/'src'
        folder.mkdir()
        for i in range(12):
            (folder/f'library{i}.ts').write_text(f'export const value{i} = {i};\n')
        prefix=''.join(f'export const metric{i} = {i};\n\n' for i in range(700))
        suffix='\n\nexport const tail = 99;\n'
        file=folder/'rate.ts'
        file.write_text(prefix+'export function dollars(x:number){return x}'+suffix)
        git(self.root,'add','src')
        git(self.root,'-c','user.name=Test','-c','user.email=test@example.invalid','commit','-qm','large')
        task=self.agent.create('src/','In rate.ts convert dollars to cents','true')
        new='export function dollars(x:number){return x*100}'
        with patch('studio_agent.propose',return_value=proposal(new)) as model,patch('studio_agent.check',return_value=(0,'ok')):
            self.agent.run(task)
        self.assertEqual(model.call_count,1)
        self.assertNotIn('metric699',model.call_args.args[1])
        self.agent.apply(task,self.agent.get(task)['digest'])
        self.assertEqual(file.read_text(),prefix+new+suffix)
        self.assertEqual(git(self.root,'diff','--name-only'),b'src/rate.ts\n')

    def test_large_source_rejects_late_secret(self):
        from studio_agent import source
        (self.root/'duration.sh').write_text('safe\n'*3000+'password=example\n')
        with self.assertRaises(ValueError):source(self.root,'duration.sh')

    def test_board_restart_and_approval_inheritance(self):
        digest=self.ready()
        self.agent.apply(self.task,digest)
        key='1'*32
        next_id=self.agent.create('labels.sh','normalize','bash check-labels.sh',key=key,parents=[self.task])
        self.assertEqual(key,next_id)
        self.assertEqual((self.home/key/'duration.sh').read_text(),'correct\n')
        restored=Agent(self.home,self.root)
        self.addCleanup(restored.db.close)
        with patch('studio_agent.propose',return_value=proposal('normalize() { echo "$1"; } # edited')),patch('studio_agent.check',return_value=(0,'')):
            restored.run(key)
        row=restored.get(key)
        self.assertEqual(row['state'],'review')
        self.assertNotIn('duration.sh',row['patch'])
        (self.root/'duration.sh').write_text('modified by user')
        with self.assertRaises(ValueError):restored.apply(key,row['digest'])

    def test_board_idempotent_dispatch(self):
        from studio_agent import dispatch
        request=dict(repo=str(self.root),file='labels.sh',goal='Edit',command='true',id='2'*32,action='board',test='1')
        first=dispatch(request)
        self.assertEqual(first,dispatch(request))
        self.assertEqual(len(self.agent.rows()),2)
        with self.assertRaises(ValueError):dispatch(dict(request,goal='other'))

    def test_explicit_scope_excludes_other_sources(self):
        from studio_agent import plan_feature
        with patch('studio_agent.propose',return_value='[{"file":1,"after":0,"goal":"Normalize"}]') as choose:
            job,=plan_feature(self.home,[self.root],'Edit only labels.sh. Normalize spaces.')
            self.assertEqual(job['scope'],'labels.sh')
            self.assertNotIn('duration.sh',choose.call_args.args[1])
            with self.assertRaises(ValueError):
                plan_feature(self.home,[self.root],'Edit only missing.sh. Normalize spaces.')
            choose.assert_called_once()

    def test_plan_selection_and_graph_bounds(self):
        from studio_agent import plan_feature
        import json
        def choose(home,prompt,planning):
            self.assertTrue(planning)
            n=next(int(s.split()[0]) for s in prompt.splitlines() if 'repo/duration.sh ' in s)
            return json.dumps([dict(file=n,after=0,goal='Convert hours',check='do not execute')])
        with patch('studio_agent.propose',side_effect=choose):
            job,=plan_feature(self.home,[self.root],'Convert duration')
        self.assertEqual((job['scope'],job['check']),('duration.sh','bash check-duration.sh'))
        for n,dep in [(0,0),(1,1),(1000,0)]:
            with patch('studio_agent.propose',return_value=json.dumps([dict(file=n,after=dep,goal='Bad plan')])):
                with self.assertRaises(ValueError):plan_feature(self.home,[self.root],'Convert duration')

    def test_plan_matches_named_sources_and_covers_explicit_starters(self):
        from studio_agent import plan_feature,starter_coverage
        repo=self.root.parent/'catalog'
        repo.mkdir()
        git(repo,'init','-q')
        for name,body in [('catalog','require("./prices");require("./rows")'),('prices',''),('rows','')]:
            (repo/(name+'.js')).write_text(body+'\nexports.load=()=>null\n')
            (repo/('test-'+name+'.js')).write_text('require("./'+name+'").load()\n')
        git(repo,'add','.')
        git(repo,'-c','user.name=Test','-c','user.email=test@example.invalid','commit','-qm','catalog')
        reply='[{"file":"rows.js","after":0,"goal":"Implement catalog.js for preview"},{"file":"catalog.js","after":1,"goal":"Implement prices.js for local prices"}]'
        with patch('studio_agent.propose',return_value=reply):
            jobs=plan_feature(self.home,[repo],'Complete the three starter files for a catalog.')
            self.assertEqual([j['scope'] for j in jobs],['prices.js','rows.js','catalog.js'])
            self.assertEqual([j['after'] for j in jobs],[None,0,1])
            self.assertTrue(all(j['scope'] in j['goal'] and j['scope'] in j['check'] for j in jobs))
            with self.assertRaises(ValueError):plan_feature(self.home,[repo],'Fix the local prices')
        self.assertFalse(starter_coverage('Complete all starter files except rows.js',jobs,3))
        self.assertFalse(starter_coverage('Complete all starter files',jobs,4))

    def test_route_alignment_requires_independent_evidence(self):
        from contract_edits import align_title,route_patch
        goal='HTTP GET /browse and /history'
        title='Show /items and /history'
        checks="fetch('/browse'); fetch('/history')"
        self.assertEqual(align_title(title,goal,checks),'Show /browse and /history')
        self.assertEqual(align_title(title,goal,''),title)
        self.assertEqual(align_title(title,goal,checks+";fetch('/items')"),title)
        self.assertEqual(align_title('Show /items',goal,checks),'Show /items')
        code="if (path === '/items') {\n  const label='/items'\n}"
        self.assertEqual(route_patch(code,title,goal,checks),"1|if (path === '/browse') {")

    def test_only_inference_timeout_is_retryable_once(self):
        import subprocess
        from studio_agent import GenerationTimeout
        with patch('studio_agent.propose',side_effect=GenerationTimeout('Local generation timed out.')):
            self.agent.run(self.task)
            self.assertTrue(self.agent.can_recover(self.agent.get(self.task)))
            self.agent.run(self.task,recover=True)
            self.assertFalse(self.agent.can_recover(self.agent.get(self.task)))
        with patch('studio_agent.propose',return_value=proposal('one')),patch('studio_agent.check',side_effect=subprocess.TimeoutExpired('test',1)):
            with self.assertRaises(subprocess.TimeoutExpired):self.agent.run(self.task)
        self.assertEqual(self.agent.get(self.task)['state'],'paused')

    def test_inspect_only_returns_owned_task(self):
        from studio_agent import dispatch
        request=dict(repo=str(self.root),action='inspect',id=self.task,test='1')
        original=self.agent.get(self.task)['state']
        result=dispatch(request)
        self.assertEqual([r['id'] for r in result['rows']],[self.task])
        self.assertEqual(Path(result['root']),self.home/self.task)
        self.assertEqual(self.agent.get(self.task)['state'],original)
        for key in ['../repo','a'*32]:
            with self.assertRaises(ValueError):dispatch(dict(request,id=key))

    def test_interrupted_draft_verified_before_regeneration(self):
        with patch('studio_agent.propose',return_value=proposal('valid')),patch('studio_agent.check',side_effect=KeyboardInterrupt):
            with self.assertRaises(KeyboardInterrupt):self.agent.run(self.task)
        restored=Agent(self.home,self.root)
        self.addCleanup(restored.db.close)
        with patch('studio_agent.propose') as generate,patch('studio_agent.check',return_value=(0,'passed')):
            restored.run(self.task)
            generate.assert_not_called()
        self.assertEqual(restored.get(self.task)['state'],'review')
        self.assertEqual((self.root/'duration.sh').read_bytes(),self.old)

    def test_recovery_rejects_changed_draft(self):
        with patch('studio_agent.propose',return_value=proposal('valid')),patch('studio_agent.check',side_effect=KeyboardInterrupt):
            with self.assertRaises(KeyboardInterrupt):self.agent.run(self.task)
        restored=Agent(self.home,self.root)
        self.addCleanup(restored.db.close)
        (self.home/self.task/'duration.sh').write_text('changed')
        with patch('studio_agent.check') as verify:
            with self.assertRaises(ValueError):restored.run(self.task)
            verify.assert_not_called()

    def test_feature_contract_survives_reopen_and_repair(self):
        task=self.agent.create('labels.sh','Normalize value','bash check-labels.sh',
                               brief='Read value from payload.displayName')
        restored=Agent(self.home,self.root)
        self.addCleanup(restored.db.close)
        with patch('studio_agent.propose',side_effect=[proposal('first'),proposal('second')]) as model,patch('studio_agent.check',side_effect=[(1,'wrong field'),(0,'ok')]):
            restored.run(task)
            self.assertEqual(model.call_count,2)
            for call in model.call_args_list:self.assertIn('payload.displayName',call.args[1])
        self.assertEqual(restored.get(task)['state'],'review')

class ProjectContext(unittest.TestCase):
    def test_select_matching_offline_verifier(self):
        from studio_agent import project_check
        tests=['test_service.py','service.test.js','tests/service.rs','service_test.go','test_service.rb','test/service_test.exs']
        paths=tests+['go.mod','mix.exs','Cargo.toml']
        for ext,runner in [('go','go test'),('rs','cargo test'),('py','python3'),('rb','ruby'),('js','node'),('ex','mix test')]:
            with self.subTest(ext=ext):
                self.assertTrue(project_check('service.'+ext,tests,paths).startswith(runner))
        self.assertIsNone(project_check('service.go',['service.test.js'],paths))
    def test_large_project_preserves_caller_and_provider(self):
        from studio_agent import related_modules
        files={f'library{i}.py':f'def unrelated{i}(): pass' for i in range(120)}
        files.update({'format.py':'def render(): return transform()',
                      'api.py':'def get(): return render()','data.py':'def transform(): pass'})
        result=related_modules('format.py',files,'repair the response',110)
        self.assertIn('api.py',result)
        self.assertIn('data.py',result)
        self.assertNotIn('library85.py',result)

class LogRouting(unittest.TestCase):
    def test_stack_frame_large_scope(self):
        from diagnosis import excerpt,locations
        from studio_agent import targets,region
        text=''.join(f'export const n{i} = {i};\n' for i in range(1000))
        files={f'module{i}/logic.ts':text for i in range(120)}
        log=''.join(f'info {i}\n' for i in range(4000))+'TypeError: missing\n at relay (/tmp/module95/logic.ts:704:11)\n'+'done\n'*1000
        brief=excerpt(log)
        self.assertIn('TypeError',brief)
        self.assertEqual(targets(files,'fix it',brief),{'module95/logic.ts'})
        self.assertEqual(locations(files,'logic.ts:42:11'),{})
        first,body,last=region(text,'n999',locations(files,brief)['module95/logic.ts'])
        self.assertIn('n703 =',body)
        self.assertEqual(first+body+last,text)

    def test_delayed_log_and_paths(self):
        import tempfile,workspace
        with tempfile.TemporaryDirectory() as d:
            root=Path(d).resolve()
            log=root/'deploy.log'
            log.write_text('waiting\n'*20000)
            self.assertIn('waiting',workspace.tools(root,'/read deploy.log'))
            with log.open('a') as f:f.write('fatal: worker timeout token=neverprint\nFile "src/api.py", line 22\n')
            brief=workspace.tools(root,'/read deploy.log')
            self.assertIn('worker timeout',brief)
            self.assertNotIn('neverprint',brief)
            (root/'link.log').symlink_to(log)
            with self.assertRaises(ValueError):workspace.tools(root,'/read link.log')

class DiagnosticFocus(unittest.TestCase):
    def test_focus_current_assertion_only(self):
        from studio_agent import failure_focus
        focus=failure_focus('Attempt 1, exit 1\nold error\nAttempt 2, exit 1\nAssertionError: missing output\n at /project/tests/view.js:2:10\n at node:internal/main',
                            'Read-only check file tests/view.js:\nconst data=[]\nsetup(); assert.ok(count>0)')
        self.assertIn('assert.ok(count>0)',focus)
        for noise in ['old error','node:internal','setup()']:self.assertNotIn(noise,focus)

class LocalRepair(unittest.TestCase):
    def test_partitions_without_changing_other_branches(self):
        from studio_agent import branch_repairs,line_patch
        for file,body,expected in [
            ('people.ts','return flag ? people : people.filter(p => !p.active);','people.filter(p => p.active) :'),
            ('sale.js','let x = on ? offers.filter((o) => o.price.allowed) : offers;',': offers.filter(o => !o.price.allowed)')]:
            original='// untouched\n'+body+'\n'
            edit,=branch_repairs(file,original)
            result=line_patch(original,edit)[1]
            self.assertIn(expected,result)
            self.assertTrue(result.startswith('// untouched\n'))
            self.assertTrue(result.endswith('\n'))
        for body in ('return all ? x.filter(p => p.k) : y;', 'return open ? x.filter(p => p.k()) : x;'):
            self.assertFalse(list(branch_repairs('x.js',body)))

    def test_invalid_model_edit_is_atomic(self):
        from studio_agent import line_patch
        for reply in ('2|b\n4|c','1|b\n1|c','0|c','explanation\n1|c','1|a','1|b\n2|'):
            self.assertIsNone(line_patch('a\nb\n',reply))

    def test_diagnostics_isolate_conjuncts(self):
        from studio_agent import probe_assertion
        with patch('studio_agent.source',return_value="assert.ok(val.includes('alpha') && !val.includes('beta'));"), \
             patch('studio_agent.git'),patch('studio_agent.toolchain_check',return_value=(1,'CHECK_0 true\nCHECK_1 false')) as vm:
            out=probe_assertion(None,'node sample.js','at /project/sample.js:1:8')
            self.assertIn("PASS, preserve: val.includes('alpha')",out)
            self.assertIn("FAIL, fix: !val.includes('beta')",out)
            self.assertEqual(probe_assertion(None,'node sample.js','at other.js:1:2'),'')
            vm.assert_called_once()

class ModuleHints(unittest.TestCase):
    def test_named_and_approved_only(self):
        from studio_agent import interface_context
        root=Path(fixture())
        self.addCleanup(shutil.rmtree,root.parent)
        for name in ['ledger','table','other']:
            (root/(name+'.js')).write_text('exports.'+name+' = path => ({\n  read: (key) => path[key]\n});\n')
        git(root,'add','ledger.js','table.js','other.js')
        hint=interface_context(root,dict(file='router.js',goal='Use ./ledger and ignore ../other',paths='["table.js"]'))
        self.assertIn('ledger(path)',hint)
        self.assertIn('read(key)',hint)
        self.assertIn("require('./table.js')",hint)
        self.assertNotIn('other',hint)

    def test_wrapped_suite_preserves_original_checks(self):
        from studio_agent import verification_context,failure_focus
        root=Path(fixture())
        self.addCleanup(shutil.rmtree,root.parent)
        (root/'test-detail.js').write_text('assert.ok(value.includes(label))')
        (root/'test-all.js').write_text("require('./test-detail');require('./unrelated')")
        (root/'unrelated.js').write_text('should be excluded')
        git(root,'add','test-all.js','test-detail.js','unrelated.js')
        evidence=verification_context(root,'node test-all.js','format.js')
        self.assertNotIn('should be excluded',evidence)
        result=failure_focus('at /repo/test-detail.js:1:1\nat /repo/test-all.js:1:1',evidence)
        self.assertIn('Failing check: assert.ok(value.includes(label))',result)

    def test_wiring_requires_contract_and_unique_symbols(self):
        from studio_agent import wiring_edits,line_patch
        code="function buildChart(points) {\n const scale = points.length;\n return draw(points, 'fixed');\n}\nmodule.exports = { build };"
        why='ReferenceError: build is not defined'
        delta=wiring_edits('plot.js',code,'Use draw(data.values(), scale)',why)
        result=line_patch(code,delta)[1]
        self.assertIn('build: buildChart',result)
        self.assertIn('draw(points, scale)',result)
        self.assertFalse(wiring_edits('plot.js',code,'Use draw(data, unknown)',''))
        self.assertFalse(wiring_edits('plot.js','function buildMap(){}\n'+code,'',why))

    def test_long_failure_keeps_attempt_and_rejects_cut_line(self):
        from studio_agent import recovery_feedback,line_patch
        log='Attempt 1, exit 1\nolder\nAttempt 2, exit 1\nAssertionError\n'+('x'*4500)+'\nat test.js:1:1'
        result=recovery_feedback(log)
        self.assertTrue(result.startswith('Attempt 2, exit 1\nAssertionError'))
        self.assertTrue(result.endswith('at test.js:1:1'))
        self.assertLessEqual(len(result),1800)
        self.assertIsNone(line_patch(' writer.finish();\n','1| writer'))

class BuiltinInspection(unittest.TestCase):
    def test_guest_only_and_no_unverified_method_guidance(self):
        from studio_agent import builtin_context
        with patch('studio_agent.toolchain_check',return_value=(0,'node:events exports: EventEmitter\n')) as vm:
            hint=builtin_context(None,'client.js',"require('node:events');require('./injected')")
            self.assertIn('EventEmitter',hint)
            self.assertNotIn('injected',vm.call_args.args[1])
            self.assertNotIn('prepare(',hint)
            self.assertEqual(builtin_context(None,'lib.py','node:events'),'')
            vm.assert_called_once()

class RecoveryHistory(unittest.TestCase):
    def test_noop_preserves_latest_verified_failure(self):
        from studio_agent import batch_feedback
        log='Attempt 1, exit 1\nold.py:2: error\nAttempt 2, exit 1\nactive.js:9: TypeError: unavailable\nAttempt 3: No usable edit.\nAttempt 4: Duplicate name.'
        text=batch_feedback(log)
        self.assertIn('active.js:9',text)
        self.assertNotIn('old.py',text)
        self.assertIn('Duplicate name',text)

class ScopedBindings(unittest.TestCase):
    def test_js_variables_are_not_peer_implementations(self):
        from studio_agent import definition_conflicts
        peers={'peer.js':{'records','label','mapRow','draw'}}
        code="const records = require('./records');\nfunction run() {\n  const label = input;\n}"
        self.assertFalse(definition_conflicts('server.js',code,set(),peers))
        copied="export const mapRow = x => x;\nfunction draw() {}"
        self.assertEqual(definition_conflicts('service.ts',copied,set(),peers),{'mapRow','draw'})
        self.assertEqual(definition_conflicts('service.py','def draw(): pass',set(),peers),{'draw'})
