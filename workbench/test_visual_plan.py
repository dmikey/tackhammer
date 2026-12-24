import unittest
from xml.etree import ElementTree
from visual_plan import document,edit,validate
import artifact_tool

class Diagrams(unittest.TestCase):
    def test_local_grammar(self):
        for kind in ['flowchart','state diagram','cycle','hierarchy','timeline','sequence diagram','pie chart','line chart','bar chart']:
            for fmt in ['svg','mmd']:
                for n in range(2,9):
                    data=(', '.join(f'Lane {i}: {3*i+1}' for i in range(n)) if 'chart' in kind and kind!='flowchart' else ' -> '.join(f'Lane {i}' for i in range(n)))
                    request=dict(instruction=f'Draw a {fmt} {kind}: {data}',artifact_format=fmt)
                    a=artifact_tool.run(request,lambda _:self.fail(request))['artifact']
                    if fmt=='svg': ElementTree.fromstring(a['source'])
                    self.assertEqual(a['format'],fmt)
                    after=artifact_tool.run(dict(request,artifact=a,instruction='Rename Lane 1 to Test'),lambda _:self.fail())['artifact']
                    self.assertIn('Test',after['source'])
                    self.assertIn('Lane 0',after['source'])
                    self.assertEqual(edit(after,'Change Test to Lane 1'),a)

    def test_keyboard(self):
        a=artifact_tool.run(dict(instruction='Draw an SVG piano diagram: Dm7 G7 Cmaj7',artifact_format='svg'),lambda _:self.fail())['artifact']
        self.assertIn('F  ·  A',a['source'])
        self.assertIn('C7',edit(a,'Change Cmaj7 to C7')['source'])

    def test_bounds(self):
        for v in [['<script>','b'],['a','b']*8,['a',3]]:
            with self.assertRaises(ValueError):validate('flow',v)
        for v in [float('nan'),float('inf'),-3,False,'4']:
            with self.assertRaises(ValueError):validate('pie',[['First',v],['Second',2]])

    def test_stale_metadata(self):
        s=document('bars',[['A',1],['B',2]],'svg')
        self.assertIsNone(edit(dict(format='svg',source=s+' '),'Change B to 5'))

    def test_extraction(self):
        req=dict(instruction='Create a flowchart showing Intake then Packing',artifact_format='mmd')
        result=artifact_tool.run(req,lambda task:dict(answer='["Intake","Packing"]'))
        self.assertIn('N0 --> N1',result['artifact']['source'])
