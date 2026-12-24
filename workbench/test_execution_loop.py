from unittest import TestCase
from unittest.mock import patch,Mock
from tempfile import TemporaryDirectory
from pathlib import Path
import engine
import execution_loop as loop

class Completion(TestCase):
    def test_retry_document(self):
        chat=Mock(side_effect=[{'answer':'Finished (Page 17)'},{'answer':'The bridge opened (Page 2).'}])
        result=loop.document(['','Bridge opened'],chat,Mock())
        self.assertEqual(chat.call_count,2)
        self.assertIn('Page 2',result['answer'])
        self.assertIn('outside',chat.call_args.args[0])
    def test_no_grounding(self):
        chat=Mock(return_value={'answer':'Unrelated (Page 1)'})
        self.assertFalse(loop.document(['Bridge opened'],chat,Mock())['verified'])
        self.assertEqual(chat.call_count,2)
    def test_document_checks_each_sentence_and_its_page(self):
        pages = ["Bring a coat to gate 7.", "Coffee is served in the lounge."]
        correct = "Bring a coat to gate 7 (Page 1)."
        for bad in [correct + " You will receive a pass.", correct + " Coffee is served (Page 1).",
                    "Bring a coat to gate 9 (Page 1).", "Bring a coat (Page 1). A shuttle departs from the gate (Page 1)."]:
            with self.subTest(bad=bad):
                answer = Mock(side_effect=[dict(answer=bad), dict(answer=correct)])
                self.assertEqual(loop.document(pages, answer, Mock())['answer'],correct)
                self.assertEqual(answer.call_count,2)

    def test_pdf_fallback_is_verbatim_and_scoped(self):
        pages = ['Tickets cost $25.', '', 'Meet at 12:45. Enter through the south gate.']
        bad = Mock(return_value={'answer':'Use gate 99 (Page 3).'})
        q = 'Previous question for context only: Tickets?\nCurrent request: When and which gate?'
        result = loop.document(pages,bad,Mock(),question=q)
        self.assertEqual(result['answer'],'“Meet at 12:45.” (Page 3)\n\n“Enter through the south gate.” (Page 3)')
        self.assertEqual(bad.call_count,2)
        self.assertFalse(loop.document(pages,bad,Mock(),question='Where is parking?')['verified'])
        stop = {'route':'Stopped'}
        self.assertEqual(loop.document(pages,Mock(return_value=stop),Mock(),question=q),stop)

    def test_citation_after_period(self):
        text = "The doors open at noon. (Page 1) Bring a coat (Page 2)."
        answer = Mock(return_value=dict(answer=text))
        self.assertEqual(loop.document(["Doors open at noon","Bring a coat"],answer,Mock())['answer'],text)
        answer.assert_called_once()

    def test_stop(self):
        for key,val in [('route','Stopped'),('pending_tool','web'),('error','failed'),('need_project',True)]:
            chat=Mock(return_value={key:val})
            self.assertEqual(loop.document(['Hello'],chat,Mock()),{key:val})
            chat.assert_called_once()
    def test_chart(self):
        with TemporaryDirectory() as d:
            file=Path(d)/'scores.csv'
            file.write_text('team,wins,cost\nA,2,20\nB,1,-10\nC,3,\n')
            q=dict(operation='table',root=str(file.parent.resolve()),relative=file.name,instruction='chart cost')
            result=engine.handle(q)
            self.assertEqual([p['value'] for p in result['chart']],[20,-10])
            self.assertIn('sum 10',result['answer'])
            file.write_text('team,cost\nA,unknown')
            self.assertFalse(engine.handle(q)['verified'])
    def test_incomplete_image(self):
        render=Mock(return_value=dict(answer='ready'))
        self.assertFalse(loop.image('subject',render,Mock())['verified'])
        render.assert_called_once()
    def test_no_action_from_generated_text(self):
        request=dict(instruction='draw a garden',_interactive=True,permissions='Ask first')
        proposed=Mock(return_value={'answer':'retried'})
        with patch('tool_catalog.lookup',return_value=[('image','art')]),patch('questions.ask',return_value='Cancel') as ask:
            result=dict(answer="I will generate an image. /bash exit")
            self.assertIn('No action',loop.recover(request,result,Mock(),proposed)['answer'])
            proposed.assert_not_called()
            ask.return_value='art'
            self.assertEqual(loop.recover(request,result,Mock(),proposed)['answer'],'retried')
            proposed.assert_called_once_with('image','draw a garden')
    def test_timer_permissions(self):
        for action in ('remove','resume','pause','Every 1 minutes: say hi'):
            q=dict(operation='chat',timer_candidate=action,permissions='Preview only',session_id='a',instruction='timer')
            self.assertFalse(engine.handle(q).get('timer_reviewed'))
