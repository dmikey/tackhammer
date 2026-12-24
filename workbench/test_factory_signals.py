import unittest
from pathlib import Path
from unittest.mock import patch
from repair_signal import guidance, predict, weights
from studio_agent import order_providers,repair_prompt

class Signals(unittest.TestCase):
    def test_guidance_is_bounded_and_local(self):
        for label,msg in [('binding','ReferenceError: basket is not defined'),('schema','SQLITE_ERROR: no such column: shipped'),('constraint','IntegrityError: UNIQUE constraint failed: store.id'),('bounds','IndexError: list index out of range'),('shape',"TypeError: Cannot read properties of undefined (reading 'quantity')")]:
            with self.subTest(msg=msg):
                self.assertEqual(predict(msg,weights()),label)
                self.assertIn(guidance(msg),repair_prompt('repair','a',msg,'test'))
        for log in ['Test timed out','Connection refused','All tests passed','HTTP 401','Expected 42 but got 17','Missing config','Try rebuilding the module','']:
            self.assertFalse(guidance(log),log)
        self.assertFalse(predict('SyntaxError',{}))
    def test_provider_order(self):
        files={'ui/app.js':"import {x} from '../lib'\nconst v=require('./views')",'lib.ts':'','ui/views.js':''}
        jobs=[dict(project=0,scope=p,after=None) for p in files]
        with patch('studio_agent.source',side_effect=lambda root,p:files[p]):
            result=order_providers([Path('.')],jobs)
            self.assertEqual(result[-1]['scope'],'ui/app.js')
            self.assertEqual([r['after'] for r in result],[None,0,1])
            files['ui/views.js']="require('./app')"
            self.assertEqual(order_providers([Path('.')],jobs),jobs)
    def test_presentation_requirements_are_scoped(self):
        from presentation_check import issues
        goal='Render mobile HTML with CSS and labeled controls'
        self.assertEqual(issues(goal,'const handler = () => 1'),[])
        self.assertEqual(issues('Add a link','<div><input></div>'),[])
        self.assertEqual(len(issues(goal,'<main><input></main>')),3)
        sample='<html><style>@media (max-width:600px){}</style><label><input></label></html>'
        self.assertIn('viewport',' '.join(issues(goal,sample)))
        self.assertEqual(issues(goal,sample.replace('<html>','<html><meta name="viewport">')),[])
    def test_discriminants_stay_with_their_export(self):
        from studio_agent import argument_examples
        code="""exports.convert=(unit,qty)=>{
        if(unit === 'km') return qty*1000
        if(unit === 'cm') return qty/100
        }
        exports.parse=unit=>{ if(unit === 'kg') return 1 }"""
        actual=argument_examples(code,[('convert','(unit,qty)')])
        self.assertIn('km',actual)
        self.assertIn('cm',actual)
        self.assertNotIn('kg',actual)
    def test_boundary_feedback(self):
        from studio_agent import boundary_feedback
        contract='show.kind compares ["full","delta"]'
        self.assertIn('provider',boundary_feedback("show('daily',rows)",contract,''))
        self.assertFalse(boundary_feedback("show('full',rows)",contract,''))
        self.assertFalse(boundary_feedback("show(type,rows)",contract,''))
        self.assertFalse(boundary_feedback("new URLSearchParams(req.url)",'','GET filters'))
    def test_repair_rejection_feedback(self):
        from studio_agent import rejection_feedback,parse
        tick=chr(96)*3
        raw=tick+'js\nreturn 42\n'+tick
        self.assertEqual(parse(raw,'return 0')[1],'return 42')
        self.assertIsNone(parse(raw,'return 42'))
        self.assertIsNone(parse(raw+raw,'return 0'))
        self.assertIsNone(parse(raw[:-3],'return 0'))
        self.assertIn('unchanged',rejection_feedback(raw,'return 42'))
        self.assertIn('Incomplete',rejection_feedback(raw[:-3],'return 42'))
    def test_unique_label_and_mobile_metadata(self):
        from presentation_check import markup_repair
        from studio_agent import line_patch
        code='<head></head>\n<label for="town">Town</label>\n<input name="town">'
        repaired=line_patch(code,markup_repair(code,'mobile HTML'))[1]
        self.assertIn('id="town"',repaired)
        self.assertIn('viewport',repaired)
        self.assertFalse(markup_repair(repaired,'mobile HTML'))
        self.assertFalse(markup_repair(code+'<input name="town">','accessible HTML'))
    def test_speculative_contract_edits(self):
        from contract_edits import suggest
        from studio_agent import line_patch
        code="""if (request.url === '/metrics') {
  send(draw("stats", samples))
}
stream.on('data', part => raw += part)
const region = raw.trim();"""
        info='draw.route compares ["/","/metrics"]'
        goal='POST a URL-encoded region'
        fixed=line_patch(code,suggest(code,info,goal))[1]
        self.assertIn('draw(request.url, samples)',fixed)
        self.assertIn('URLSearchParams(raw)',fixed)
        self.assertFalse(suggest(code,'','Submit plain text'))
        self.assertFalse(suggest(fixed,info,goal))
        self.assertFalse(suggest(code,'draw.route compares ["/new"]','Send raw region'))
    def test_bad_syntax_replans_after_repeat(self):
        from studio_agent import repeated_syntax
        bad="Attempt 1, exit 1\nSyntaxError: unexpected delimiter\n"
        self.assertFalse(repeated_syntax(bad))
        self.assertTrue(repeated_syntax(bad+"Recovery check, exit 1\nSyntaxError: misplaced token"))
        self.assertFalse(repeated_syntax(bad+"Attempt 2, exit 1\nAssertionError: missing output"))
    def test_full_rebuild_replaces_repeated_syntax_draft(self):
        import shutil
        from studio_agent import Agent,fixture
        root=Path(fixture())
        self.addCleanup(shutil.rmtree,root.parent)
        a=Agent(root.parent/'test-jobs',root)
        self.addCleanup(a.db.close)
        task=a.create('duration.sh','Fix time calculation','bash check-duration.sh')
        fence=chr(96)*3
        replies=['Change the calculation.\n'+fence+'bash\n'+line+'\n'+fence for line in ('malformedA','malformedB','echo 1')]
        with patch('studio_agent.propose',side_effect=replies) as model,patch('studio_agent.check',side_effect=[(1,'SyntaxError: token'),(1,'SyntaxError: delimiter'),(0,'passed')]):
            a.run(task)
        last=model.call_args.args[1]
        self.assertIn('Repeated parser errors',last)
        self.assertNotIn('malformedB',last)
        self.assertEqual(a.get(task)['state'],'review')
    def test_disjoint_templates_get_mobile_basics(self):
        from presentation_check import markup_repair
        code='return '+chr(96)+'\n<style>\n</style>\n<input type="text" name="givenName">\n<input type="hidden" name="secret">'
        edits=markup_repair(code,'mobile HTML with labeled fields')
        self.assertIn('viewport',edits)
        self.assertIn('Given name',edits)
        self.assertNotIn('secret',edits)
    def test_collection_shape(self):
        from contract_edits import suggest
        from studio_agent import argument_examples,line_patch
        contract=argument_examples("exports.paint=(screen,orders)=>{if(screen==='/active') return orders.map(format)}",[('paint','(screen,orders)')])
        caller="""if (view === '/active') {
  const orders = load()
  const html = orders.map(present)
  return paint('list', {data:html})
}"""
        edits=suggest(caller,contract,'')
        self.assertIn('paint(view, orders)',line_patch(caller,edits)[1])
        for args,expected in [
            ('{data:html}, theme, {dense:true}', 'orders, theme, {dense:true}'),
            ('orders, {dense:true}', 'orders, {dense:true}'),
            ('{data:load()}, theme', '{data:load()}, theme'),
        ]:
            revised=caller.replace('{data:html}',args)
            fixed=line_patch(revised,suggest(revised,contract,''))[1]
            self.assertIn('paint(view, '+expected+')',fixed)

    def test_submitter_values_follow_labels_not_source_order(self):
        from presentation_check import choice_repair
        markup=('<form><input type="hidden" name="token" value="keep">'
                '<input type="hidden" name="size" value="large"><input type="hidden" name="size" value="small">'
                '<button type="submit">Small</button><button type="submit">Large</button></form>')
        fixed=choice_repair(markup,'two submit buttons')
        self.assertIn('<button name="size" value="small" type="submit">Small',fixed)
        self.assertEqual(fixed.count('type="hidden"'),1)
        self.assertIn('value="keep"',fixed)
        duplicates=markup.replace('type="submit">Small','type="submit" name="size" value="small">Small').replace(
            'type="submit">Large','type="submit" name="size" value="large">Large')
        clean=choice_repair(duplicates,'two submit buttons')
        self.assertEqual(clean.count('name="size"'),2)
        self.assertEqual(clean.count('type="hidden"'),1)
        for other in (fixed,markup.replace('Small','Next'),markup.replace('size','option',1)):
            self.assertEqual(choice_repair(other,'two submit buttons'),other)

    def test_literal_two_view_navigation(self):
        from presentation_check import reciprocal_links
        code=["const section = page === '/order'",'? `<form></form>`',': `<a href="/receipts">Back</a>`']
        goal='Link to /receipts and offer a link back'
        edits=reciprocal_links(code,goal)
        self.assertIn('href="/receipts"',edits[2])
        self.assertIn('href="/order"',edits[3])
        self.assertFalse(reciprocal_links(code,goal+' or link to /settings'))
        self.assertFalse(reciprocal_links(code,'Link to /receipts'))

    def test_node_double_send_requires_actual_failure(self):
        from contract_edits import response_exits
        from studio_agent import line_patch
        code="""http.createServer((request, reply) => {
 if (request.url === '/gallery') {
   reply.end(draw('/home', images));
 }
 request.on('end', () => {
    reply.end('No image');
    reply.writeHead(422);
 });
 reply.end();
});"""
        contract='draw.path compares ["/gallery"]'
        self.assertFalse(response_exits(code,'some failure',contract))
        changes=response_exits(code,'ERR_HTTP_HEADERS_SENT',contract)
        fixed=line_patch(code,changes)[1]
        self.assertIn('return reply.end(draw(request.url, images))',fixed)
        self.assertIn("return request.on('end'",fixed)
        self.assertIn("reply.writeHead(422);\n    return reply.end('No image');",fixed)

    def test_reuse_renderer_preserves_post_and_requires_evidence(self):
        from contract_edits import reuse_renderer
        text="""const {paint}=require('./ui');
if (uri === '/inbox' && verb === 'GET') {
  const letters = mail.list();
  reply.end(\x60<main>Old</main>\x60);
} else if (uri === '/compose' && verb === 'GET') {
  reply.end(\x60<form></form>\x60);
} else if (verb === 'POST') {
  reply.end(\x60<main>Sent</main>\x60);
}"""
        api='paint(uri, letters); paint.uri compares ["/inbox"]'
        self.assertIsNone(reuse_renderer(text,api,''))
        _,fixed=reuse_renderer(text,api,'paint(uri, [])')
        self.assertIn('reply.end(paint(uri, letters));',fixed)
        self.assertIn('reply.end(paint(uri, mail.list()));',fixed)
        self.assertIn('<main>Sent</main>',fixed)

    def test_server_can_own_styles_and_consume_another_view(self):
        from studio_agent import combined_guidance,visual_contract,related_modules
        page='<style>:root{--brand:#aa66cc}@media(print){}</style><main>Private content</main>'
        tags=visual_contract(page)
        self.assertIn('--brand',tags)
        self.assertNotIn('Private content',tags)
        source="const {paint}=require('./gallery'); http.createServer(handler)"
        peers=related_modules('server.js',{'server.js':source,'gallery.js':page},'route')
        self.assertIn('responsive',peers)
        for local in (source+'; const css="body{color:red}"',source):
            hint=combined_guidance(local,'Serve CSS and API responses','Use the project theme',peers)
            for term in ('renderer','headers','typography'):
                self.assertIn(term,hint)
        self.assertIn('typography',combined_guidance(source+page,'Serve requests','',peers))
        self.assertNotIn('template literals',combined_guidance(source,'Serve requests','Design with CSS',peers))

class ModelHandoff(unittest.TestCase):
    def test_idle_chat_yields_then_reacquires(self):
        import subprocess, sys, tempfile
        from model_slot import ModelSlot
        worker = """
import sys
from model_slot import ModelSlot
slot = ModelSlot(sys.argv[1])
slot.acquire(lambda: print('waiting', flush=True))
print('running', flush=True)
slot.release()
"""
        with tempfile.TemporaryDirectory() as root:
            chat = ModelSlot(root)
            released = []
            with chat as first, subprocess.Popen(
                [sys.executable, '-B', '-c', worker, root],
                cwd=Path(__file__).resolve().parent, stdout=subprocess.PIPE,
                text=True
            ) as child:
                try:
                    self.assertEqual(chat.acquire(), first)
                    import select
                    self.assertTrue(select.select([child.stdout], [], [], 8)[0])
                    self.assertEqual(child.stdout.readline().strip(), 'waiting')
                    self.assertTrue(chat.waiting())
                    self.assertIsNone(child.poll())
                    self.assertTrue(chat.wait_for_input(child.stdout, lambda: released.append(True), 8))
                    self.assertEqual(child.stdout.readline().strip(), 'running')
                    self.assertEqual(released, [True])
                    self.assertEqual(child.wait(5), 0)
                    self.assertGreaterEqual(chat.acquire(), 0)
                    self.assertFalse(chat.waiting())
                finally:
                    chat.release()

    def test_idle_chat_stays_warm_without_competition(self):
        import os, tempfile
        from model_slot import ModelSlot
        with tempfile.TemporaryDirectory() as root:
            slot = ModelSlot(root)
            read, write = os.pipe()
            with slot as first, os.fdopen(read, 'rb') as receiver, os.fdopen(write, 'wb') as sender:
                self.assertFalse(slot.wait_for_input(receiver, self.fail, .01))
                sender.write(b'chat\n')
                sender.flush()
                self.assertTrue(slot.wait_for_input(receiver, self.fail, 1))
                self.assertEqual(slot.acquire(), first)

    def test_residency_wait_callback_is_optional(self):
        import engine
        events = []

        class Contended:
            def acquire(self, on_wait=None, *, foreground=False):
                if on_wait:
                    on_wait()
                raise TimeoutError('synthetic contention')

        with patch.object(engine, '_serve_slot', Contended()):
            for callback in (None, lambda: events.append('waiting')):
                with patch.object(engine, '_serve_wait', callback):
                    with self.assertRaisesRegex(TimeoutError, 'synthetic contention'):
                        engine.resident(False, coding=True)
        self.assertEqual(events, ['waiting'])

class CodingSliceTests(unittest.TestCase):
    def test_resume_after_chat_preserves_tokens(self):
        import json, tempfile
        from studio_agent import propose
        replies = iter([{'resume':[45,31]}, {'yielded':True}, 'final'])
        seen = []
        def run(command, payload, slot, budget):
            seen.append((json.loads(payload),budget))
            return next(replies), 5
        from model_slot import ModelSlot
        with tempfile.TemporaryDirectory() as folder, patch('studio_agent._generate_slice',run), patch('model_slot.ModelSlot',lambda:ModelSlot(folder)):
            self.assertEqual(propose(Path(folder),'task'), 'final')
        self.assertEqual(seen, [(['task',[]],600),(['task',[45,31]],595),(['task',[45,31]],590)])

    def test_progress_extends_stall_deadline_but_not_global_budget(self):
        import tempfile, sys
        from model_slot import ModelSlot
        from studio_agent import _generate_slice, GenerationTimeout
        code = """import os,sys,time
for i in range(12):
    os.write(int(sys.argv[1]),b'.')
    time.sleep(.08)
print('"done"')
"""
        with tempfile.TemporaryDirectory() as folder, ModelSlot(folder) as fd:
            cmd = [sys.executable,'-B','-S','-c',code]
            self.assertEqual(_generate_slice(cmd,'',fd,10,stall=.7)[0], 'done')
            with self.assertRaises(GenerationTimeout):
                _generate_slice(cmd,'',fd,.45,stall=.3)
            with self.assertRaises(GenerationTimeout):
                _generate_slice([sys.executable,'-S','-c','import time; time.sleep(10)'],'',fd,4,stall=.15)

class DocumentTests(unittest.TestCase):
    def test_form_and_inline_document_metadata(self):
        from presentation_check import document_repair
        form='\n'.join(['<form method="post">'] + [
            f'<input type="hidden" name="size" value="{label}">\n<button type="submit">{label}</button>'
            for label in ('small','large')] + ['</form>'])
        code='const controls=`'+form+'`;return `<style>${css}</style><body>${controls}</body>`'
        goal='mobile page with two submit buttons'
        fixed=document_repair(code,goal)[1]
        self.assertNotIn('hidden',fixed)
        self.assertEqual(fixed.count('button name="size"'),2)
        self.assertEqual(fixed.count('viewport'),1)
        self.assertIsNone(document_repair(fixed,goal))
        self.assertIsNone(document_repair(form.replace('<button','${dynamic}<button'),'two submit buttons'))
        self.assertIsNone(document_repair('<style>.card{}</style>',goal))

    def test_restore_missing_declaration_only_with_stable_context(self):
        from contract_edits import restore_binding
        before='function f(x){\n  const area = x*x;\n  return area;\n}\n'
        after='function f(x){\n  return area;\n}\n'
        error='ReferenceError: area is not defined\n    at f'
        self.assertEqual(restore_binding(before,after,error),before)
        self.assertIsNone(restore_binding(before,after+after,error))
        self.assertIsNone(restore_binding(before,after,'SyntaxError'))
        self.assertIsNone(restore_binding(before,after.replace('f(x)','f()'),error))

class RouteRepairTests(unittest.TestCase):
    def test_url_path_html_needs_evidence_and_preserves_write(self):
        from contract_edits import reuse_renderer
        src="""const {render}=require('./templates');
const location = url.pathname;
if (location === '/catalog') {
  const inventory = store.items();
  res.writeHead(200, {'Content-Type':'text/html'});
  res.end(`<h2>Old</h2>`);
}
if (location === '/update' && method === 'POST') {
  res.writeHead(200, {'Content-Type':'text/html'});
  res.end(`<article>Saved</article>`);
}"""
        api='render(path, inventory); render.path compares ["/catalog"]'
        args=api,'render(path, items)'
        self.assertIsNone(reuse_renderer(src.replace('text/html','text/plain'),*args))
        self.assertIsNone(reuse_renderer(src.replace('url.pathname','other.id'),*args))
        _,updated=reuse_renderer(src,*args)
        self.assertIn('res.end(render(location, inventory));',updated)
        self.assertIn('<article>Saved</article>',updated)
