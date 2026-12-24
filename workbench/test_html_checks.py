import os,sys,unittest
from pathlib import Path
from unittest.mock import patch,Mock
from types import SimpleNamespace
import html_checks,artifact_tool

class Tests(unittest.TestCase):
    def test_reflow_once(self):
        with patch.object(html_checks,'check',side_effect=[{'overflow'},set()]) as verify:
            result=html_checks.verify('<html><head></head><body>demo</body></html>')
            self.assertIn(html_checks.FIT,result)
            self.assertEqual(verify.call_count,2)

    def test_no_redraw_on_validation_failure(self):
        req=dict(artifact_format='html',mode='Automatic',instruction='make a portfolio')
        chat=Mock(return_value={'answer':'<html>draft</html>'})
        with patch.object(html_checks,'check',return_value={'error'}):
            with self.assertRaisesRegex(ValueError,'Previous version'):
                artifact_tool.run(req,chat)
            self.assertEqual(chat.call_count,1)
            self.assertEqual(chat.call_args_list[0].args[0]['_design_brief'],req['instruction'])


    @unittest.skipUnless(os.getenv('TACK_CHECK'),'Set TACK_CHECK to built native helper')
    def test_native_click_and_repair(self):
        import engine
        tok=SimpleNamespace(decode=lambda ids:''.join(map(chr,ids)))
        src='<html><body><button id="go">Go</button><script>document.querySelector("button").onclick=()=>missing()</script></body></html>'
        good='document.querySelector("button").onclick=e=>e.target.textContent="Done"'
        fake=SimpleNamespace(generate=Mock(side_effect=[dict(ids=list(map(ord,x))) for x in (src,good)]),encode=lambda *_:[9],mx=None)
        with patch.object(html_checks,'CHECK',Path(os.environ['TACK_CHECK'])),patch.dict(sys.modules,{'run':fake}),patch.object(engine,'resident',return_value=(None,tok)):
            result=artifact_tool.run(dict(instruction='Make a working button',artifact_format='html',mode='Automatic'),engine.local_chat)
            self.assertIn(good,result['artifact']['source'])
            self.assertEqual(fake.generate.call_count,2)
            self.assertEqual(html_checks.check('<html><body></body></html>'),{'blank'})
            self.assertEqual(html_checks.check('<html><body><div style="width:1500px">wide</div></body></html>'),{'overflow'})

    def test_large_style_does_not_starve_script_repair(self):
        import engine
        tok=SimpleNamespace(decode=lambda ids:''.join(map(chr,ids)))
        page='<html><head><style>'+'.box{color:red}'*800+'</style></head><body><button id="go">Go</button><script>eval("run")</script></body></html>'
        fixed='document.getElementById("go").onclick=e=>e.target.textContent="Done"'
        fake=SimpleNamespace(generate=Mock(side_effect=[dict(ids=list(map(ord,x))) for x in (page,fixed)]),encode=lambda _,messages:[0]*len(str(messages)),mx=None)
        with patch.dict(sys.modules,{'run':fake}),patch.object(engine,'resident',return_value=(None,tok)):
            result=artifact_tool.run(dict(instruction='Create a button',artifact_format='html',mode='Automatic'),engine.local_chat)
            self.assertIn(fixed,result['artifact']['source'])
            self.assertEqual(result['artifact']['source'].count('.box{color:red}'),800)

    def test_replan_keeps_existing_artifacts_closed(self):
        req=dict(artifact=dict(title='Existing',format='html',source='<html>Original</html>'),artifact_format='html',mode='Automatic',instruction='Revise')
        chat=Mock(return_value={'answer':'<html>invalid'})
        with self.assertRaises(html_checks.InvalidPage):
            artifact_tool.run(req,chat)
        self.assertEqual(chat.call_count,1)
        self.assertEqual(req['artifact']['source'],'<html>Original</html>')

    def test_scope_and_budget(self):
        from html_behavior import Document,repair_page
        src='<html><head><style>/*bad()*/</style></head><body><script type="application/json">{"v":2}</script><script>bad()</script></body></html>'
        doc=Document(src)
        new=doc.apply(doc.target(['bad()']),'good()')
        self.assertEqual(new,src.replace('>bad()<','>\ngood()\n<'))
        self.assertEqual(doc.apply(doc.target([]),'</script><style>'),src)
        self.assertIsNone(Document(src.replace('</body>','<script>other()</script></body>')).target([]))
        patcher=Mock(return_value='bad()')
        with patch.object(html_checks,'check',return_value={'inert'}):
            with self.assertRaises(html_checks.InvalidPage):repair_page(src,patcher,lambda _:None)
        self.assertEqual(patcher.call_count,2)
        self.assertEqual(patcher.call_args.args[2],'')

    @unittest.skipUnless(os.getenv('TACK_CHECK'),'Set TACK_CHECK to built native helper')
    def test_semantics(self):
        with patch.object(html_checks,'CHECK',Path(os.environ['TACK_CHECK'])):
            for body,flag in [
                ('<button>Show</button>','inert'),
                ('<button role="tab" aria-selected="false">Two</button>','state'),
                ('<button aria-expanded="false" aria-controls="x">Show</button><p hidden id="x">Hidden</p>','state'),
                ('<button onclick="this.nextSibling.value=NaN">Run</button><output>0</output>','invalid'),
                ('<button onclick="this.textContent=42">Run</button>',None),
                ('<details><summary>Info</summary>More</details>',None),
                ('<p>Static document</p>',None)]:
                with self.subTest(body=body):
                    flags=html_checks.check('<html><body>'+body+'</body></html>')
                    if flag:self.assertIn(flag,flags)
                    else:self.assertFalse(flags)

    def test_design_is_independent_from_behavior(self):
        from design_lora import apply_style
        from html_behavior import Document
        style=dict(font='sans',paper='#fafafa',ink='#111111',accent='#008866',
                   card='#ffffff',radius=8,onAccent='#ffffff')
        page=('<html><head><style>:root{--bg:#222;--primary:#7777ff;--danger:#ff0000}</style></head>'
              '<body><button>Go</button><script>let text="--primary:#7777ff;"</script></body></html>')
        self.assertEqual(apply_style(page,style,'Use my palette'),page)
        styled=apply_style(page,style,'Choose a useful visual direction')
        self.assertEqual(styled.split('<body>')[1],page.split('<body>')[1])
        self.assertIn('--danger:#ff0000',styled)
        self.assertIn('data-tackhammer="direction"',styled)
        doc=Document(styled)
        repaired=doc.apply(doc.target([]),'const count=1')
        self.assertEqual(repaired.split('<script>')[0],styled.split('<script>')[0])
        self.assertEqual(Document(repaired).contract(),doc.contract())

    def test_data_blocks_stay_frozen_when_adding_behavior(self):
        from html_behavior import Document
        page='<html>🌲\n<body><script type="application/json">{"label":"</body>"}</script><button>Go</button></body></html>'
        doc=Document(page)
        fixed=doc.apply(doc.target([]),'listen()')
        self.assertEqual(fixed.replace('<script>\nlisten()\n</script>',''),page)
        self.assertIn('</button><script>',fixed)

    def test_repair_does_not_regenerate_after_a_second_failure(self):
        from html_behavior import repair_page
        page='<html><body><button>Show</button><script>first()</script></body></html>'
        patcher=Mock(side_effect=['second()','third()'])
        with patch.object(html_checks,'check',side_effect=[{'error'},{'inert'},set()]) as check:
            out=repair_page(page,patcher,lambda _:None)
        self.assertEqual(check.call_count,3)
        self.assertEqual(patcher.call_args.args[2],'')
        self.assertEqual(out['answer'],page.replace('first()','\nthird()\n'))

class ScenarioTests(unittest.TestCase):
    def test_plan_is_data(self):
        from html_scenario import plan
        markup='<button>Read</button>'
        for result in ('no','{}','{"steps":[true],"expect":"x"}','{"steps":[5],"expect":"x"}','{"steps":[[0,"bad"]],"expect":"x"}','{"steps":["alert(1)"],"expect":"x"}'):
            self.assertIsNone(plan('Example',markup,lambda *_:result))
        self.assertIsNone(plan('Static','<h1>Only text</h1>',lambda *_:self.fail()))

    @unittest.skipUnless(os.getenv('TACK_CHECK'),'native checker required')
    def test_wrong_visible_result_is_repaired_without_redraw(self):
        from html_scenario import plan
        from html_behavior import Document,repair_page
        src='<html><head><style>output{color: navy}</style></head><body><input id="name"><button>Greet</button><output></output><script>document.querySelector("button").onclick=()=>document.querySelector("output").value="Hello stranger"</script></body></html>'
        scenario=plan('Greet by name',Document(src).contract(),lambda *_:'{"steps":[[0,"Mia"],1],"expect":"Hello Mia"}')
        patcher=Mock(return_value='document.querySelector("button").onclick=()=>document.querySelector("output").value="Hello "+document.querySelector("input").value')
        with patch.object(html_checks,'CHECK',Path(os.environ['TACK_CHECK'])):
            self.assertFalse(html_checks.check(src))
            self.assertEqual(html_checks.check(src,scenario),{'mismatch'})
            result=repair_page(src,patcher,lambda _:None,scenario)['answer']
            self.assertEqual(patcher.call_count,1)
            self.assertEqual(Document(result).contract(),Document(src).contract())
            scenario['actions'][0][-1]='Nia'
            scenario['expect']='Hello Nia'
            self.assertFalse(html_checks.check(result,scenario))

    @unittest.skipUnless(os.getenv('TACK_CHECK'),'native checker required')
    def test_ambiguity_skips_and_preexisting_text_is_not_evidence(self):
        from html_scenario import plan
        for body in ('<button>Next</button><button>Next</button>', '<button>Next</button><div>July</div>'):
            # Ambiguous labels require the indexed input form.
            reply='{"steps":[0],"expect":"July"}' if body.count('<button>')>1 else '{"steps":["Next"],"expect":"July"}'
            case=plan('Calendar',body,lambda *_:reply)
            self.assertIsNotNone(case)
            with patch.object(html_checks,'CHECK',Path(os.environ['TACK_CHECK'])):
                self.assertEqual(html_checks.check(body,case),{'skipped'})

    def test_script_cannot_redraw_document(self):
        from html_behavior import Document
        page='<html><body><script>run()</script></body></html>'
        doc=Document(page)
        for code in ('document.body.innerHTML = "new"', 'document.write("new")','document.documentElement.replaceChildren()', 'document.head.textContent="style"'):
            self.assertEqual(doc.apply(doc.target([]),code),page)
        self.assertIn('row.innerHTML',doc.apply(doc.target([]),'row.innerHTML="new"'))

    def test_followup_edits_only_script(self):
        import engine
        source='<html><head><style>.a{color:red}</style></head><body><button>Go</button><script>old()</script></body></html>'
        req=dict(artifact=dict(title='Existing',format='html',source=source),mode='Automatic',instruction='Fix the button behavior')
        tok=SimpleNamespace(decode=lambda ids:''.join(map(chr,ids)))
        js='document.querySelector("button").onclick=e=>e.target.textContent="Next"'
        fake=SimpleNamespace(generate=Mock(side_effect=[dict(ids=list(map(ord,x))) for x in ('JS','{}','{}','{}',js)]),encode=lambda *_:[9],mx=None)
        with patch.dict(sys.modules,{'run':fake}),patch.object(engine,'resident',return_value=(object(),tok)):
            result=artifact_tool.run(req,engine.local_chat)
            self.assertEqual(result['artifact']['source'],artifact_tool.styled_page(source.replace('old()','\n'+js+'\n')))
            self.assertEqual(req['artifact']['source'],source)

    def test_recompute_numeric_expectation(self):
        from html_scenario import expression_result
        self.assertEqual(expression_result(list('8+6×3='),'42'),'26')
        self.assertEqual(expression_result(list('8÷4−5='),'wrong'),'-3')
        self.assertIsNone(expression_result(list('1÷3='),'0'))
        self.assertEqual(expression_result(['Start','Next'],'Done'),'Done')

    def test_separate_cases_replayed_on_every_repair(self):
        from html_behavior import repair_page
        src='<html><body><script>first()</script></body></html>'
        cases=[dict(actions=[['button','','Run',None]],expect=s) for s in ['a','b']]
        with patch.object(html_checks,'check',side_effect=[set(),set(),{'mismatch'},set(),set(),set()]) as checker:
            result=repair_page(src,lambda *_:'second()',lambda _:None,cases)
        self.assertIn('second()',result['answer'])
        self.assertEqual([args.args[1] for args in checker.call_args_list if len(args.args)>1],cases*2)

    def test_distinct_plans(self):
        from html_scenario import scenarios
        complete=Mock(side_effect=['{"steps":["Open"],"expect":"Visible"}','{}','{"steps":["Close"],"expect":"Hidden"}'])
        self.assertEqual(len(scenarios('Make a viewer','<button>Open</button><button>Close</button>',complete)),2)

    def test_generated_inputs_are_grounded(self):
        from html_scenario import expression_cases
        keys='1469+−×='
        cases=expression_cases(''.join('<button>'+s+'</button>' for s in keys))
        self.assertGreaterEqual(len(cases),4)
        for case in cases:
            self.assertTrue(all(step[2] in keys for step in case['actions']))
        self.assertEqual(expression_cases('<button>Mail</button>'),[])

    @unittest.skipUnless(os.getenv('TACK_CHECK'),'native checker required')
    def test_independent_interactions_start_from_clean_state(self):
        from html_behavior import repair_page
        from html_scenario import scenarios
        page="""<html><body><button onclick="choose(this)">Day</button>
        <button onclick="choose(this)">Night</button><output></output>
        <script>function choose(el){document.querySelector('output').value+=el.textContent+' selected'}</script></body></html>"""
        complete=Mock(side_effect=['{"steps":["Day"],"expect":"Day selected"}',
            '{"steps":["Night"],"expect":"Night selected"}',
            '{"steps":["Day","Night"],"expect":"Day selectedNight selected"}'])
        cases=scenarios('Choose a display mode',page,complete)
        events=[]
        with patch.object(html_checks,'CHECK',Path(os.environ['TACK_CHECK'])):
            out=repair_page(page,lambda *_:self.fail('unexpected repair'),events.append,cases)
        self.assertEqual(out['answer'],page)
        self.assertIn('3 passed · 0 failed · 0 inconclusive',events)

    def test_layout_predictions_do_not_touch_script(self):
        import design_lora
        style=dict(font='sans',paper='#fafafa',ink='#111111',accent='#008866',
                   card='#ffffff',radius=8,onAccent='#ffffff',layout=[680,25,12,48,52,10])
        src='<html><head></head><body><main><header><h1>Recipe</h1></header></main><script>start()</script></body></html>'
        out=design_lora.apply_style(src,style,'Design a reading page')
        self.assertIn('--measure:680px',out)
        self.assertEqual(src.split('<body>')[1],out.split('<body>')[1])

    @unittest.skipUnless(os.getenv('TACK_CHECK'),'native checker required')
    def test_formula_helper_is_independent_of_page_controls(self):
        from html_behavior import FORMULA_JS
        page='<html><body><input id="source"><button>Compute</button><output></output><script>'+FORMULA_JS+"""
        document.querySelector("button").onclick=()=>{
            document.querySelector("output").value=evaluateExpression(document.querySelector("input").value)
        }</script></body></html>"""
        with patch.object(html_checks,'CHECK',Path(os.environ['TACK_CHECK'])):
            for expr,expected in [('(18−2)÷4+2^3','12'),('75%×16','12'),('1/(3-3)','Error'),('alert(1)','Error')]:
                case=dict(actions=[['input','source','',expr],['button','','Compute',None]],expect=expected)
                self.assertFalse(html_checks.check(page,case))
