import unittest,tempfile
from pathlib import Path
from unittest.mock import patch
import project_creation as pc
class TestStack(unittest.TestCase):
 def test_approval_and_scope(self):
    goal='Build a Node.js app with TanStack Query to store project notes'
    spec=pc.plan(goal)
    self.assertEqual(spec.entry,'server.cjs')
    self.assertIsNone(pc.plan('Explain how to '+goal))
    with tempfile.TemporaryDirectory() as tmp,patch('tanstack_project.build') as build:
        root=Path(tmp).resolve()
        call=lambda:pc.execute(spec,root,dict(instruction=goal),print,lambda *_:False,lambda p:'skip',lambda:None,False)
        self.assertEqual(call(),'skip')
        (root/'existing').touch()
        self.assertIn('already',call()['answer'])
        build.assert_not_called()
 def test_other_frameworks(self):
    from tanstack_project import supports
    for task in ['Build a node app to add events','Build a TanStack router app with Node to store notes','Build an OAuth NodeJS app with TanStack Query to add books']:
        self.assertFalse(supports(task))
 def test_expression_surface(self):
    from html_scenario import expression_surface
    panel='<output></output>'+''.join('<button>'+key+'</button>' for key in '234+=÷')
    self.assertTrue(expression_surface(panel))
    for extra in ['<button>Rate</button>','<script></script>','<output/>','<form>','<button>4</button>','<div onclick="f()">']:
        self.assertFalse(expression_surface(panel+extra))
 def test_clickable_span(self):
    from html_behavior import native_actions
    source="""<span id="example" class="action">Act</span><span>Text</span><script>const b=document.getElementById('example');b.addEventListener('click',act)</script>"""
    output=native_actions(source)
    self.assertIn('<button type="button" id="example" class="action">Act</button><span>Text</span>',output)
    self.assertEqual(source.split('<script>')[1],output.split('<script>')[1])
    self.assertEqual(native_actions(output),output)
