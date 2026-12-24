import os
from pathlib import Path
import unittest
from unittest.mock import patch

import html_checks
import print_composition as prints

PLAN = 'bottom mono #ffffff #eeeeee #fd1273 square 1 0'


class CompositionTests(unittest.TestCase):
    def test_region_allocation(self):
        for clause,side in [
            ('Allocate the lower band to the visual.', 'bottom'),
            ('In the right column, put the title.', 'left'),
            ('The text block belongs in the upper area.', 'bottom'),
            ('The sketch sits below the prose.', 'bottom'),
            ('Title "Reserve the right panel for the graphic".', None),
            ('A portrait of a person with a raised left hand.', None),
            ('The headline is left-aligned.', None),
        ]:
            with self.subTest(clause=clause):
                self.assertEqual(prints.placement_request(clause),side)

    def test_library(self):
        for tags,primary,name,svg in prints.library():
            self.assertIn('xmlns="http://www.w3.org/2000/svg"',svg)
            self.assertNotRegex(svg,r'<script|href=|url\(|\son\w+=')
            self.assertTrue(tags and primary and name)

    def test_unrelated_or_interactive(self):
        for q in ['an illustration of a quokka','a chart in columns','a drawing of a form',
                  'a tea illustration without a cup','a stacked button','a photo of an owl']:
            self.assertIsNone(prints.select('Print "Whale" with '+q))

    def test_art(self):
        q='Poster with a trumpet illustration on the right, headed “Notes & <More>”'
        asset=prints.select(q)
        self.assertIn('trumpet',asset[0])
        page=prints.render(q,PLAN,asset)
        for value in ['Notes &amp; &lt;More&gt;', 'data:image/svg+xml;base64,','row-reverse',
                      'color:#000000','</body></html>']:
            self.assertIn(value,page)
        self.assertIsNone(prints.render(q,PLAN+'<script>',asset))

    def test_type(self):
        q='Print “Sun” and “Moon” in columns with a solid line'
        page=prints.render(q,PLAN,prints.select(q))
        self.assertIn('repeat(2,',page)
        self.assertIn('border-left:3px solid',page)

    @unittest.skipUnless(os.getenv('TACK_CHECK'),'Requires native helper')
    def test_rendered(self):
        with patch.object(html_checks,'CHECK',Path(os.environ['TACK_CHECK'])):
            q='Poster titled “Quay” with an illustration of a sailboat'
            test=prints.scenario(q)
            self.assertFalse(html_checks.check(prints.render(q,PLAN,prints.select(q)),test))
            self.assertIn('mismatch',html_checks.check('<body><h1>Quay</h1></body>',test))
            for css in ['opacity:0','color:transparent','display:none',
                        '@media(max-width:500px){h1{display:none}}']:
                with self.subTest(css=css):
                    rule=css if css.startswith('@') else 'h1{'+css+'}'
                    page='<style>'+rule+'</style><body><h1>Quay</h1><p>Elsewhere</p></body>'
                    self.assertIn('mismatch',html_checks.check(page,dict(test,art=False)))

    def test_color_hierarchy(self):
        _,svg=prints.select('Poster "A" with a trumpet illustration')
        for paper,ink in [('#ffffff','#111111'),('#121212','#fefefe')]:
            bg,fg=prints.coordinated_colors(paper,ink,svg)
            self.assertGreaterEqual(prints.ratio(bg,fg),4.5)
            self.assertEqual(bg>fg,paper>ink)
        brief='Print “Test” with a whale illustration on #223344 paper with #fefefe ink'
        result=prints.render(brief,PLAN,prints.select(brief))
        self.assertIn('background:#223344;color:#fefefe',result)

    def test_plan_space(self):
        import itertools
        from print_layout import missing_copy
        q='Print with an illustration of a waterfall, “First & Last” and “A journal”'
        asset=prints.select(q)
        for plan in itertools.product(*prints.choices()):
            with self.subTest(plan=plan):
                page=prints.render(q,' '.join(plan),asset)
                self.assertFalse(missing_copy(page,q))
                self.assertIn(prints.FACES[plan[1]][0],page)
                self.assertTrue(page.endswith('</html>'))

    def test_reject_arbitrary_css(self):
        for plan in ['right modern light overflow','top sans dark','top modern url(test)','left ; dark']:
            self.assertIsNone(prints.render('“One”',plan,('','')))

    def test_brief_precedence(self):
        q='Print “A” with a lighthouse drawing on the left, in condensed type with dark paper'
        page=prints.render(q,'bottom classic warm',prints.select(q))
        self.assertIn('flex-direction:row;',page)
        self.assertIn('Avenir Next Condensed',page)
        self.assertIn('text-align:center',page)
        self.assertEqual(prints.typography('sans-serif','classic'),'modern')

    def test_copy_not_style(self):
        q='Typographic print “Editorial Mono” and “Left Align” stacked'
        page=prints.render(q,'top classic warm',prints.select(q))
        self.assertIn('text-align:center',page)
        self.assertIn('font-family:Georgia,serif',page)

    def test_coordinated_adjectives(self):
        for q in ['Typographic print “Ink”, dark and bold.', 'Stacked type “Ink”, elegant and dark.']:
            self.assertIn('background:'+prints.coordinated_colors(*prints.TONES['dark'],'')[0],prints.render(q,'left classic cool',('','')))
        self.assertIn('background:#e3f2f5',prints.render('“Dark” with dark ink','top modern cool',('','')))

    def test_palette_first_roundtrip(self):
        import itertools
        self.assertEqual(
            {prints.normalize_prediction(' '.join(p)) for p in itertools.product(*prints.prediction_fields())},
            {' '.join(p) for p in itertools.product(*prints.choices())})
        for p in ['warm classic', 'cool mono top extra', 'x classic bottom', 'warm x bottom']:
            self.assertFalse(prints.normalize_prediction(p))

    def test_illustrated_palette_contrast(self):
        for tone in ('warm','cool'):
            colors={prints.illustrated_palette(tone,svg) for *_,svg in prints.library()}
            self.assertGreater(len(colors),1)
            for paper,ink in colors:
                self.assertGreaterEqual(prints.ratio(paper,ink),4.5)

    def test_uncertain_cues_keep_the_plan(self):
        self.assertEqual(prints.style_hint('a page','tone','warm'),'warm')
        self.assertEqual(prints.style_hint('soft','face','classic'),'classic')
        self.assertEqual(prints.typography('rounded lettering','display'),'rounded')
        self.assertEqual(prints.typography('editorial serif','mono'),'editorial')

    def test_artwork_temperature(self):
        self.assertEqual(prints.artwork_tone('', 'light'),'light')
        for rgb,tone in [('080606','light'),('fffefa','dark'),('b84914','warm'),('3266aa','cool')]:
            self.assertEqual(prints.artwork_tone(f'<rect fill="#{rgb}"/>','dark'),tone)
        self.assertEqual(prints.artwork_tone('<rect fill="#888888"/>','warm'),'warm')

    def test_relative_placement(self):
        for q,answer in [('put the copy below the drawing','top'),('text above the picture','bottom'),
                         ('artwork beneath the lettering','bottom'),('picture on the right','right'),
                         ('illustration directly above the title','top'),('copy to the left','right'),
                         ('move the words to the right','left'),('heading under the image','top'),
                         ('“Image at the top” in an inset','inset'),('title left aligned',None)]:
            self.assertEqual(prints.placement_request(q),answer,q)

    def test_open_choices(self):
        import random
        rng=random.Random(42)
        scores={k:(40.0 if k=='left' else -10.0) for k in prints.LAYOUTS}
        for q in ['words at the bottom','image under the title','two columns','a banner']:
            self.assertIsNone(prints.sample_layout(q,scores,rng))
        layouts=[prints.sample_layout('Poster “Left and Right”',scores,rng) for _ in range(512)]
        self.assertEqual(set(layouts),set(prints.LAYOUTS))
        self.assertLess(layouts.count('left'),400)
        self.assertIsNone(prints.sample_layout('Open',{},rng))

    def test_relative_subject(self):
        for q,side in [('An image of a long stone bridge above the wording','top'),
                       ('Drawing of two commuters below the headline','bottom'),
                       ('Illustration of a landscape with title below the artwork','top')]:
            self.assertEqual(prints.placement_request(q),side)

    def test_open_type_balances_even_extreme_scores(self):
        import random
        scores={face:(70 if face=='mono' else -50) for face in prints.FACES}
        choose=prints.style_sampler('Poster titled "Serif on the Left"',random.Random(218))
        faces=[choose(scores) for _ in range(800)]
        self.assertEqual(set(faces),set(prints.FACES))
        self.assertLess(faces.count('mono'),360)
        self.assertIsNone(choose({'mono':1.0}))
        self.assertIsNone(choose(dict(scores,modern=float('nan'))))

    def test_independent_style_constraints(self):
        import random
        faces=dict.fromkeys(prints.FACES,1.)
        layouts=dict.fromkeys(prints.LAYOUTS,1.)
        for face in faces:
            choose=prints.style_sampler(face+' type',random.Random(42))
            self.assertIsNone(choose(faces),face)
            self.assertIn(choose(layouts),layouts)
            self.assertEqual(prints.typography(face+' type',''),face)
        choose=prints.style_sampler('picture on the left')
        self.assertIsNone(choose(layouts))
        self.assertIn(choose(faces),faces)
        self.assertIsNone(choose(dict.fromkeys(prints.TONES,1.)))

    def test_reference_first(self):
        for text,expected in [
            ('Beneath the artwork, center the caption','top'),
            ('Over the headline, place a graphic','top'),
            ('On the right of the artwork, put the text','left'),
            ('The artwork is on the left.','left'),
            ("The title on the picture's left",'right'),
            ('Position the visual to the heading’s right','right'),
            ('Artwork left. Image right.',None),
            ('"Below the picture, set the words"','')]:
            self.assertEqual(prints.placement_request(text),expected or None,text)

    def test_history_is_bounded_and_redacted(self):
        import tempfile
        with tempfile.TemporaryDirectory() as d:
            path=Path(d)/'subdir'/'layouts.json'
            for name in prints.LAYOUTS:
                prints.remember_layout(path,name)
            prints.remember_layout(path,'User copy')
            self.assertNotIn('User copy',path.read_text())
            self.assertEqual(prints.recent_layouts(path),prints.LAYOUTS[-6:])
            for invalid in ('{','[null,{}]','1'):
                path.write_text(invalid)
                self.assertEqual(prints.recent_layouts(path),[])

    def test_recency_is_soft_only_for_open_positions(self):
        import random
        scores=dict.fromkeys(prints.LAYOUTS,-20.)
        scores['top']=20.
        rng=random.Random(21)
        recent=['top']
        first=[prints.sample_layout('Poster',scores,rng,recent) for _ in range(1000)]
        self.assertLess(first.count('top'),35)
        self.assertIn('top',first)
        self.assertIsNone(prints.sample_layout('Art above text',scores,rng,recent))


    def test_subject_context_and_relation(self):
        for s in ('a kite above a pine forest','an apple under a tree','the valley below the ridge'):
            brief='A drawing of '+s+'. Place the caption on the left.'
            self.assertEqual(prints.spatial_roles(brief),{('copy','left')})
            self.assertEqual(prints.placement_request(brief),'right')
            self.assertIn('copy is left',prints.design_brief(brief))
        self.assertEqual(prints.spatial_roles('Drawing of a cloud above the words'),{('art','top')})
        for s in ('Image left, art right','"Words at the top"','An inset poster','Headline left aligned'):
            self.assertEqual(prints.design_brief(s),s)

    def test_matching_and_inverse_directions(self):
        for side,inverse in [('left','right'),('right','left'),('bottom','top'),('top','bottom')]:
            for role,expected in [('illustration',side),('caption',inverse)]:
                s='Set the '+role+' at the '+side+'.'
                self.assertEqual(prints.placement_request(s),expected)
                self.assertIn(' is '+side+'.',prints.design_brief(s))
