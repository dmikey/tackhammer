import unittest
from print_layout import render,close_wrappers,missing_copy,eligible,SHAPES

class PrintTests(unittest.TestCase):
    def test_copy(self):
        q='Poster saying “A & <B>” and “Section 5” with three rings'
        s=render(q,'bottom mono #112233 #ffffff #eeffff ring 1 0')
        self.assertEqual(s.count('<i>'),3)
        self.assertIn('A &amp; &lt;B&gt;',s)
        self.assertFalse(missing_copy(s,q))
        self.assertTrue(missing_copy('<title>A &amp; &lt;B&gt;</title><body>Section 5</body>',q))

    def test_scope(self):
        for tail in [' a photo',' a form',' a grid',' a star',' nine circles',' a chart',' a link']:
            self.assertFalse(eligible('Print “Today” with two bars and'+tail))
        self.assertFalse(render('“Y” with an arch','left sans #123456 #ffffff #ffdeff arch 2 0 <script>'))
        self.assertFalse(render('“Y” with an arch','left sans #123456 #ffffff #ffdeff arch 20 0'))

    def test_geometry(self):
        for form in SHAPES:
            for layout in ['left','right','center','bottom','top']:
                for n in range(1,9):
                    page=render(f'Print "Lights" with {form}',f'{layout} serif #222222 #eeeeee #ffcc22 {form} {n} 15')
                    self.assertEqual(page.count('<i>'),n)
                    self.assertTrue(page.endswith('</html>'))

    def test_recovery(self):
        head='<html><head></head><body><main>'
        self.assertEqual(close_wrappers(head+'<p>X</p>'),head+'<p>X</p></main></body></html>')
        for value in ('','<h1>Partial','<script>unfinished','<div>X</section>','<div></div>','<p>w</p><style>'):
            self.assertIsNone(close_wrappers(head+value))

    def test_field_choices(self):
        from print_layout import choose_fields,ratio
        from unittest.mock import patch
        with patch('print_layout.palette',return_value=(['#ffffff','#eeeeee'],['#ffffff','#111111','#eeeeee'])):
            slots=choose_fields('generic poster')
            self.assertIn('top',next(slots))
            self.assertIn('mono',slots.send('top'))
            self.assertIn('#ffffff',slots.send('mono'))
            self.assertEqual(['#111111'],slots.send('#ffffff'))
            self.assertEqual(['#111111'],slots.send('#111111'))
            self.assertIn('arch',slots.send('#111111'))
            self.assertIn('2',slots.send('arch'))
            self.assertIn('30',slots.send('2'))
            with self.assertRaises(StopIteration):slots.send('30')

    def test_roles(self):
        q='Poster “Space & Light” on black with white text. Put seven orange stars right of the words.'
        page=render(q,'center sans #dddddd #111111 #aa1122 ring 4 45')
        self.assertIn('background:#000000;color:#ffffff',page)
        self.assertIn('--accent:#ffa500',page)
        self.assertIn('flex-direction:row-reverse',page)
        self.assertEqual(page.count('<i>'),7)
        self.assertIn('rotate(0deg)',page)
        self.assertIn(SHAPES['star'],page)
    def test_explicit_tones(self):
        page=render('Banner “Friday” on #ffeedd with #113344 text. One #990055 arch above the headline.',
                    'bottom mono #dddddd #111111 #990055 arch 1 0')
        self.assertIn('#ffeedd',page)
        self.assertIn('#113344',page)
        self.assertIn('flex-direction:column;',page)
    def test_palette_qualifier(self):
        from print_layout import literal_roles
        result=literal_roles('Red bars on pale blue with navy text')
        self.assertEqual(result,dict(paper='#bfbfff',ink='#000080',accent='#ff0000'))
