import json
import os
from pathlib import Path
import unittest
from unittest.mock import patch

import action_design as action
import game_artifact as game
import game_requirements as req
import html_checks


class Requirements(unittest.TestCase):
    def test_objectives_and_population(self):
        brief = 'Five orange drones, a silver ship. Destroy ten targets.'
        self.assertEqual(req.fields(brief, 'shooter'),
                         dict(danger='#ffa500', hero='#c0c0c0', goal=10, population=5))
        self.assertEqual(req.fields('Make the sky #abc. Hero in hot pink.', 'runner'),
                         dict(sky='#aabbcc', hero='#ff69b4'))
        self.assertEqual(req.fields('Avoid red barriers. No green hero. Blue sky.', 'runner'),
                         dict(sky='#0000ff', danger='#ff0000'))
        self.assertEqual(req.fields('Red hero or blue hero', 'runner'), {})
        self.assertEqual(req.fields('About six drones', 'shooter'), {})

    def test_prior_and_model_defaults(self):
        base = dict(title='Tide', sky='#234678', floor='#213344', hero='#ffbb56',
                    accent='#83ffce', danger='#e43358', theme='ocean', speed=6, goal=10)
        code = action.compile_design(json.dumps(base), 'platformer',
                                     'Cyan rails. Collect eight golden crystals.')
        prior = action.previous(code)
        self.assertEqual(prior, dict(base, genre='platformer', accent='#00ffff',
                                    reward='#ffd700', goal=8))
        changed = action.compile_design('{"hero":"#222222"}', 'platformer',
                                        'Turn the hero violet', prior)
        self.assertEqual(action.previous(changed), dict(prior, hero='#ee82ee'))
        with self.assertRaises(ValueError):
            action.compile_design(json.dumps(base), 'shooter', '18 drones')

    def test_routes(self):
        self.assertEqual(game.kind('Create a kinetic sculpture of four red hoops'), 'scene')
        self.assertEqual(game.kind('Build a Three.js runner'), 'three')

    @staticmethod
    def cubes(n, color='0xff0000', extra=''):
        return """function createGame(g){
          for(let i=0;i<%d;i++){
            const cube=g.mesh('box',%s,(i-1)*2,0,0,1.5,1.5,1.5);
            if(i===2){%s}
          }
          return dt=>{};
        }""" % (n, color, extra)

    @unittest.skipUnless(os.getenv('TACK_CHECK'), 'native WebKit required')
    def test_visibility_and_repair(self):
        brief = 'Create a Three.js scene with three red cubes'
        shapes = req.shapes(brief)
        self.assertEqual(shapes, [dict(geometry='BoxGeometry', count=3, color='#ff0000')])
        with patch.object(html_checks, 'CHECK', Path(os.environ['TACK_CHECK'])):
            for code in [self.cubes(3,'0x00ff00'), self.cubes(4),
                         self.cubes(3,extra='cube.visible=false'),
                         self.cubes(3,extra='cube.position.x=0'),
                         self.cubes(3,extra='cube.position.x=1000')]:
                self.assertFalse(html_checks.check(game.assemble('scene', code, True)))
                self.assertIn('error', html_checks.check(game.assemble('scene', code, True, shapes=shapes)))
            turns = []
            def chat(request):
                turns.append(request)
                return dict(answer=self.cubes(1+len(turns)))
            result = game.build(dict(mode='Automatic', instruction=brief), chat, 'scene')
            self.assertEqual(len(turns), 2)
            self.assertIn('mesh count', turns[-1]['_feedback'])
            self.assertNotIn('Geometry or material mismatch', result['artifact']['source'])
