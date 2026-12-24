import json,os,unittest
from pathlib import Path
from unittest.mock import patch
import action_design as action, game_artifact as game, html_checks

class ActionGames(unittest.TestCase):
    config=dict(title="High tide",sky="#234678",floor="#213344",hero="#ffbb56",accent="#83ffce",danger="#e43358",theme="ocean",speed=6,goal=10)

    def test_contract(self):
        titles=['Make a 3D runner','Build a WebGL platformer','Write a Three.js shooter']
        for genre,brief in zip(action.GENRES,titles):
            self.assertEqual(game.kind(brief),'three')
            self.assertEqual(action.family(brief,['collect']),genre)
            output=action.compile_design(json.dumps(self.config),genre)
            self.assertEqual(action.previous(output)['genre'],genre)
            self.assertIsNone(action.previous(output+'// handwritten'))
        self.assertIsNone(action.family('Create a two player platformer',['jump']))
        self.assertIsNone(action.family('Build a first person shooter',['shoot']))
        self.assertIsNone(action.family('Build a custom physics game',['jump']))
        self.assertEqual(action.family('Leap between floating islands',['jump']),'platformer')
        self.assertIsNone(action.family('Collect shells',['collect']))

    def test_polish_keeps_user_colors_and_edits(self):
        raw=json.dumps(dict(self.config,hero='#213345',danger='#213346'))
        code=action.compile_design(raw,'runner','A #213345 robot',polish=True)
        spec=action.previous(code)
        self.assertEqual(spec['hero'],'#213345')
        self.assertGreaterEqual(action.contrast(spec['danger'],spec['floor']),3)
        edited=action.previous(action.compile_design('{"lighting":"dawn"}','runner',prior=spec,polish=True))
        self.assertEqual(edited,dict(spec,lighting='dawn'))

    def test_recover_unknown_theme_from_landscape(self):
        for landscape in action.ART['landscape']:
            raw=json.dumps(dict(self.config,theme='unsupported',landscape=landscape))
            result=action.previous(action.compile_design(raw,'shooter',polish=True))
            self.assertIn(result['theme'],action.THEMES)
            self.assertEqual(result['landscape'],landscape)
            self.assertEqual(result['sky'],self.config['sky'])
            with self.assertRaises(ValueError):
                action.compile_design(raw,'shooter',prior=result,polish=True)

    def test_invalid(self):
        for changes in [dict(speed=100),dict(goal=True),dict(floor='red'),dict(hero=self.config['danger']),dict(theme='bad')]:
            with self.assertRaises(ValueError):
                action.compile_design(json.dumps({**self.config,**changes}),'runner')
        code=action.compile_design(json.dumps(dict(self.config,title='</script>')),'runner')
        self.assertNotIn('</script>',code)

    @unittest.skipUnless(os.getenv('TACK_CHECK'),'native WebKit required')
    def test_native_progress(self):
        with patch.object(html_checks,'CHECK',Path(os.environ['TACK_CHECK'])):
            self.assertTrue(html_checks.CHECK.is_file())
            for genre in action.GENRES:
                code=action.compile_design(json.dumps(self.config),genre)
                self.assertFalse(html_checks.check(game.assemble('three',code,True,True)),genre)

    def test_partial_edit_and_preservation(self):
        old=dict(self.config,landscape='city',lighting='dusk',motif='sun',focal='left')
        old=action.previous(action.compile_design(json.dumps(old),'runner','endless'))
        edited=action.compile_design('{"motif":"halo","lighting":"night"}','runner',prior=old)
        self.assertEqual(action.previous(edited),{**old,'motif':'halo','lighting':'night'})
        with self.assertRaises(ValueError):
            action.compile_design('{"landscape":"unsupported"}','runner',prior=old)
        self.assertIsNone(action.previous(edited.replace('const pi=', 'const myPi=')))

    def test_repair_feedback(self):
        turns=[]
        def chat(req):
            turns.append(req)
            return dict(answer='',truncated=True,design_error='Invalid lighting.')
        with self.assertRaises(html_checks.InvalidPage):
            game.build(dict(mode='Automatic',instruction='Make a 3D runner'),chat,'three')
        self.assertEqual(turns[1]['_feedback'],'Invalid lighting.')
        self.assertEqual(len(turns),3)

    def test_live_edit_decode_contract(self):
        from unittest.mock import Mock
        tok=Mock()
        tok.decode.side_effect=lambda ids: ''.join(ids)
        tok.encode.side_effect=lambda s,**kw:list(s)
        prior=dict(self.config,genre='runner',endless=True,lighting='dawn')
        def decode(model,tokenizer,messages,mode,limit,emit,**kw):
            self.assertIn('High tide',messages[-1]['content'])
            self.assertNotIn('stale',messages[0]['content'])
            self.assertLess(limit,500)
            self.assertIsNone(emit(list('"title":"A } B",')))
            ids=list('"lighting":"night"} trailing text')
            self.assertFalse(emit(ids))
            return dict(ids=ids)
        with patch('run.encode',return_value=[]),patch('run.generate',side_effect=decode),patch('telemetry.file_stream'),patch('telemetry.decode_monitor'):
            result=game.generate(dict(_game_script='three',_action_spec=prior,_brief='Turn it to night',
                                      _guidance='stale',instruction='edit'),None,tok)
        self.assertEqual(action.previous(result['answer']),{**prior,'lighting':'night'})

    def test_failed_script_feedback(self):
        draft="g.title(MyGame,'Tilt');const angle=0;angle+=dt;"
        hint=game.repair_hint(draft,'scene',{'error'})
        self.assertIn('quoted',hint)
        self.assertIn('angle',hint)
        self.assertNotIn('angle',game.repair_hint('const angle=0;obj.angle+=dt;', 'scene',{'error'}))

    @unittest.skipUnless(os.getenv('TACK_CHECK'),'native WebKit required')
    def test_independent_scene_motion_and_input(self):
        with patch.object(html_checks,'CHECK',Path(os.environ['TACK_CHECK'])):
            template="""function createGame(g){
              const part=g.mesh('box',0xff2222,0,0,0,4,2,2);
              return dt=>{part.rotation.y+=dt*(RATE);};
            }"""
            for rate,passed in [('1',False),('g.x',False),('1+g.x',True)]:
                html=game.assemble('scene',template.replace('RATE',rate),True,motion=True,controls=True)
                self.assertEqual(not html_checks.check(html),passed,rate)

    def test_initialize_optional_scene_fog(self):
        js='  g.scene.fog.color = c;'
        fixed=game.scene_properties(js)
        self.assertIn('g.scene.fog??=new THREE.Fog',fixed)
        self.assertTrue(fixed.endswith('g.scene.fog.color= c;'))
        self.assertEqual(game.scene_properties('other.fog.color=c;'),'other.fog.color=c;')

    def test_fit_scope(self):
        script='function createGame(g){\n  const root=new THREE.Group();\n  g.scene.add(root);return dt=>{};}'
        self.assertIn(game.SCENE_FIT, game.assemble('scene',script))
        self.assertNotIn(game.SCENE_FIT, game.assemble('three',script))
        explicit=script.replace('return dt', 'g.camera.position.z=10;return dt')
        self.assertNotIn(game.SCENE_FIT, game.assemble('scene',explicit))
