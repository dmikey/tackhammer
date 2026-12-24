import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import Mock
from artifact_tool import run


class ArtifactTests(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.table=Path(tmp.name)/'sales.csv'
        self.table.write_text('Date,Region,Sales\n2025-01-02,West,15\n2025-01-05,East,5\n2025-02-10,</script><script>alert(1)</script>,8\n')
        self.req=dict(root=tmp.name,relative='sales.csv',instruction='Build a dashboard from this CSV',
                      artifact_format='dashboard',mode='Automatic')

    def test_revision(self):
        chat=Mock(side_effect=AssertionError('Data must not go through a model'))
        draft=run(self.req,chat)['artifact']
        self.assertNotIn('</script><script>alert',draft['source'])
        self.table.unlink()
        result=run(dict(self.req,artifact=draft,instruction='Make it dark, add a monthly breakdown and export a PDF.'),chat)
        self.assertTrue(result['artifact_pdf'])
        data=json.loads(result['artifact']['source'].split('application/json">')[1].split('</script>')[0])
        self.assertEqual(('dark',-1,['2025-01','2025-01','2025-02']),(data['theme'],data['group'],data['months']))
        self.assertEqual(data['numbers']['2'],[15,5,8])
        self.assertIn('"theme":"light"',draft['source'])

    def test_missing_dates_and_boundaries(self):
        self.table.write_text('Region,Amount\nWest,30\n')
        with self.assertRaisesRegex(ValueError,'date'):
            run(dict(self.req,instruction='Monthly chart'),None)
        with self.assertRaises(ValueError):
            run(dict(self.req,relative='../sales.csv'),None)

    def test_generation(self):
        def generate(request):
            self.assertFalse(request['network_allowed'])
            self.assertTrue(request['_conversation_only'])
            return dict(answer='<svg></svg>')
        self.assertEqual(run(dict(self.req,artifact_format='svg'),generate)['artifact']['source'],'<svg></svg>')
        with self.assertRaises(ValueError):
            run(dict(self.req,artifact_format='svg'),lambda r:dict(answer='Sorry.'))

    def test_export_only_preserves_source(self):
        draft=dict(title='Notes',format='md',source='Remember this')
        result=run(dict(self.req,artifact=draft,instruction='Export it as a PDF.'),None)
        self.assertTrue(result['artifact_pdf'])
        self.assertNotIn('artifact',result)

    def test_project_snapshot_keeps_files(self):
        draft=dict(title='Demo',format='project',source='{"first":"a","second":"b"}')
        with self.assertRaisesRegex(ValueError,'Incomplete'):
            run(dict(self.req,artifact=draft,instruction='Edit first'),lambda req:dict(answer='{"first":"new"}'))

    def test_template_placeholders_are_data(self):
        self.table.write_text('Category,Amount\n__TITLE__,12\n')
        html=run(self.req,None)['artifact']['source']
        self.assertIn('["__TITLE__","12"]',html)

    def test_html_at_limit_is_kept_only_when_complete(self):
        page='<html><body><button>Go</button><output>0</output><script>let x=1;document.querySelector("button").onclick=()=>{document.querySelector("output").textContent=String(x++)}</script></body></html>'
        req=dict(self.req,artifact_format='html',instruction='Design an interactive page')
        chat=Mock(return_value=dict(answer=page,truncated=True))
        self.assertEqual(run(req,chat)['artifact']['source'],page)
        self.assertFalse(chat.call_args.args[0]['network_allowed'])
        for bad in (page[:-4],page+page,page.replace('</script>',''),page.replace('let x=1','eval("2")')):
            with self.assertRaises(ValueError):
                run(req,lambda _:dict(answer=bad))

    def test_html_continuation_uses_original_tokens(self):
        import engine,sys
        from unittest.mock import patch
        from types import SimpleNamespace
        tok=SimpleNamespace(encode=lambda *a,**kw:[],decode=lambda ids:''.join(map(chr,ids)))
        start='<html><body><p>Weather</p><script>const x="☀'
        end='";</script></body></html>'
        def attempt(*args,**kw):
            self.assertEqual(kw['prompt_ids'],[9]+(list(map(ord,start)) if len(calls) else []))
            calls.append(True)
            return dict(ids=list(map(ord,start if len(calls)==1 else end)))
        calls=[]
        fake=SimpleNamespace(generate=attempt,encode=lambda *_:[9],mx=None)
        with patch.dict(sys.modules,{'run':fake}),patch.object(engine,'resident',return_value=(None,tok)):
            out=run(dict(self.req,artifact_format='html'),engine.local_chat)
        self.assertEqual(len(calls),2)
        self.assertIn((start+end)[6:],out['artifact']['source'])

    def test_html_repair_changes_only_failing_script(self):
        import engine,sys
        from unittest.mock import patch
        from types import SimpleNamespace
        tok=SimpleNamespace(encode=lambda *a,**kw:[],decode=lambda ids:''.join(map(chr,ids)))
        page='<html><body><output>1</output><script>eval("2")</script></body></html>'
        good='document.querySelector("output").value=2;'
        fake=SimpleNamespace(generate=Mock(side_effect=[dict(ids=list(map(ord,x))) for x in (page,good)]),
                             encode=lambda *_:[9],mx=None)
        with patch.dict(sys.modules,{'run':fake}),patch.object(engine,'resident',return_value=(None,tok)):
            out=run(dict(self.req,artifact_format='html'),engine.local_chat)
        self.assertIn(page[6:].replace('eval("2")','\n'+good+'\n'),out['artifact']['source'])

    @unittest.skipUnless(__import__('sys').platform=='darwin','uses native JavaScriptCore')
    def test_invalid_script_fails_closed(self):
        from artifact_tool import html_problem
        self.assertIn('syntax',html_problem('<html><script>const x=;</script></html>'))

    def test_html_styles_are_portable_and_overridable(self):
        from artifact_tool import styled_page, PAGE_STYLE
        for page in ('<html><body>Hi</body></html>',
                     '<HTML lang="en"><HEAD><meta name="viewport" content="width=device-width"><style>body{background:gold}</style></HEAD><body>Hi</body></HTML>'):
            styled=styled_page(page)
            self.assertEqual(styled_page(styled),styled)
            self.assertEqual(styled.count(PAGE_STYLE),1)
            self.assertEqual(styled.count('name="viewport"'),1)
            self.assertLess(styled.index(PAGE_STYLE),styled.index('<body>'))
            self.assertNotIn('http',PAGE_STYLE)
            self.assertIn('@layer',PAGE_STYLE)

    def test_html_revision_does_not_reprompt_shared_css(self):
        from artifact_tool import styled_page, PAGE_STYLE
        body='<html><head><style>body{background:gold}</style></head><body>one</body></html>'
        draft=dict(source=styled_page(body),format='html',title='A')
        chat=Mock(return_value=dict(answer=body.replace('one','two'),page_style=True))
        revised=run(dict(self.req,artifact=draft,instruction='Change one to two'),chat)['artifact']
        prompt=chat.call_args.args[0]['instruction']
        self.assertNotIn(PAGE_STYLE,prompt)
        self.assertIn('background:gold',prompt)
        self.assertEqual(revised['source'].count(PAGE_STYLE),1)
        self.assertIn('<body>two',revised['source'])

    def test_document_storage_only_when_used(self):
        from artifact_tool import styled_page, PAGE_STORAGE
        simple='<html><body><p>plain</p></body></html>'
        self.assertNotIn(PAGE_STORAGE,styled_page(simple))
        dynamic=simple.replace('plain','Saved report<script>sessionStorage.setItem("last","42")</script>')
        page=styled_page(dynamic)
        self.assertEqual(page.count(PAGE_STORAGE),1)
        self.assertLess(page.index(PAGE_STORAGE),page.index('sessionStorage.setItem'))
        self.assertEqual(page,styled_page(page))
        chat=Mock(return_value=dict(answer=dynamic,page_style=True))
        run(dict(self.req,artifact=dict(format='html',source=page,title='Example')),chat)
        self.assertNotIn(PAGE_STORAGE,chat.call_args.args[0]['instruction'])

    def test_missing_handler_repair(self):
        import engine,sys
        from unittest.mock import patch
        from types import SimpleNamespace
        tok=SimpleNamespace(encode=lambda *a,**kw:[],decode=lambda ids:''.join(map(chr,ids)))
        page='<html><body><button onclick="togglePanel()">Show</button></body></html>'
        good='function togglePanel(){document.body.classList.toggle("open")}'
        fake=SimpleNamespace(generate=Mock(side_effect=[dict(ids=list(map(ord,x))) for x in (page,good)]),
                             encode=lambda *_:[9],mx=None)
        with patch.dict(sys.modules,{'run':fake}),patch.object(engine,'resident',return_value=(None,tok)):
            out=run(dict(self.req,artifact_format='html'),engine.local_chat)
        self.assertIn(good,out['artifact']['source'])
        self.assertIn('togglePanel',fake.generate.call_args.args[2][-1]['content'])

    def test_erased_child(self):
        from artifact_tool import html_problem
        bad='<html><script>row.appendChild(button);if(active)row.classList.add("on");row.textContent=title;</script></html>'
        self.assertIn('erases',html_problem(bad))
        self.assertIsNone(html_problem(bad.replace('row.textContent','label.textContent')))

    def test_script_replacement_backreferences_are_strings(self):
        from artifact_tool import html_problem
        page='<html><script>text.replace(/(a)(b)/,$2$1)</script></html>'
        self.assertIn('replacement',html_problem(page))
        self.assertIsNone(html_problem(page.replace('$2$1','"$2$1"')))

    def test_html_publishes_live_counts_before_preview(self):
        import engine,os,sys
        from unittest.mock import patch
        from types import SimpleNamespace
        dest=self.table.with_suffix('.json')
        tok=SimpleNamespace(encode=lambda *a,**kw:[],decode=lambda ids:''.join(map(chr,ids)))
        def generate(*args,**kwargs):
            ids=list(map(ord,'<html><body>'))
            kwargs['emit'](ids)
            metrics=json.loads(dest.read_text())
            self.assertEqual(metrics['tokens'],len(ids))
            self.assertEqual(metrics['usage_output'],80+len(ids))
            self.assertEqual(metrics['stage'],'Decoding')
            return dict(ids=ids+list(map(ord,'ok</body></html>')))
        fake=SimpleNamespace(generate=generate,encode=lambda *_:[9],mx=None,usage=[100,92])
        modules={'run':fake,'runtime_metrics':SimpleNamespace(memory=lambda *_:0)}
        with patch.dict(os.environ,IMPULSE_STUDIO_TELEMETRY=str(dest)),patch.dict(sys.modules,modules),patch.object(engine,'resident',return_value=(None,tok)):
            run(dict(self.req,artifact_format='html'),engine.local_chat)

    def test_document_boundary_is_not_a_script_string(self):
        from artifact_tool import complete_document
        partial='<html>\n<!-- </html> -->\n<script>const s="</html>'
        self.assertIsNone(complete_document(partial))
        source=partial+'";</script>\n<body>日本</body></HTML>'
        self.assertEqual(complete_document(source+' And here is why'),source)
        self.assertIsNone(complete_document('Only prose </html>'))

    def test_stop_at_verified_document_end(self):
        import engine,sys
        from unittest.mock import patch
        from types import SimpleNamespace
        tok=SimpleNamespace(decode=lambda ids:''.join(map(chr,ids)))
        def generate(*args,**kw):
            ids=[]
            for c in '<html><body><p>Visible text</p><script>let s="</html>";</script></body></html>trailing text':
                ids.append(ord(c))
                if kw['emit'](ids) is False:break
            self.assertEqual(tok.decode(ids),'<html><body><p>Visible text</p><script>let s="</html>";</script></body></html>')
            return dict(ids=ids)
        fake=SimpleNamespace(generate=generate,encode=lambda *_:[9],mx=None)
        with patch.dict(sys.modules,{'run':fake}),patch.object(engine,'resident',return_value=(None,tok)):
            run(dict(self.req,artifact_format='html'),engine.local_chat)

    def test_stream_stops_before_closing_fence(self):
        from artifact_tool import complete_document
        page='<!doctype html><html><body><code>```</code></body></html>'
        for opening in ('```html\n','```HTML\r\n','```\n'):
            self.assertEqual(complete_document(opening+page),page)
            self.assertEqual(complete_document(opening+page+'\n```'),page)

class ReviewCopyTests(unittest.TestCase):
    def setUp(self):
        self.html = ('<!doctype html><html><head><title>Start</title><style>h2{color:red}</style></head>'
                     '<body>\n<p title="Start">  Start </p><a href="#other">Read</a>'
                     '<script>const message="<p>Start</p>"</script></body></html>')
        self.request = dict(mode='Automatic', instruction='Revise the current file.',
                            artifact=dict(format='html', title='Guide', source=self.html))

    def test_direct_edit_is_literal(self):
        result = run(dict(self.request, artifact_copy=['Start','Open <a> & "Go"']), None)
        self.assertEqual(result['artifact']['source'], self.html.replace('  Start ', '  Open &lt;a&gt; &amp; "Go" '))

    def test_ambiguous_and_non_text_rejected(self):
        from artifact_tool import replace_copy
        for fragment in ['<p>Start</p>', '<p>Start </p>']:
            with self.assertRaises(ValueError):
                replace_copy(self.html.replace('</body>', fragment+'</body>'), 'Start', 'Stop')
        for target in ['title','Sta','red','other','message','', ' Start']:
            with self.assertRaises(ValueError):
                replace_copy(self.html, target, 'Stop')

    def test_review_checks_direction_and_content(self):
        req = dict(self.request,review_notes=['Change the button label “Read” to “Discover”.'])
        for reply in ['["Discover","Read"]','["Read","Other"]','[]','invalid']:
            with self.assertRaises(ValueError):
                run(req,Mock(return_value=dict(answer=reply)))
        chat = Mock(return_value=dict(answer='["Read","Discover"]'))
        result = run(req, chat)
        self.assertEqual(result['artifact']['source'], self.html.replace('>Read<','>Discover<'))
        self.assertFalse(chat.call_args.args[0]['network_allowed'])
        self.assertNotIn(self.html, str(chat.call_args))

    def test_compound_notes_keep_full_planner(self):
        from artifact_tool import copy_revision
        for notes in [['Change "Read" to "Go" and add help'],['Replace "Read" with "Go"','Add help']]:
            self.assertIsNone(copy_revision(dict(self.request,review_notes=notes),None))

