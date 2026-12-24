import os
from pathlib import Path
import unittest
from unittest.mock import Mock,patch

import artifact_tool
import game_artifact as game
import html_checks


class Games(unittest.TestCase):
    req=dict(artifact_format='game',mode='Automatic',instruction='Build a Three.js game')
    three="function createGame(g){let o=g.mesh('box',0x40bbbb);return dt=>{o.position.x+=g.x*dt*6}}"
    canvas="""function createGame(g){let x=10;return dt=>{
        x+=g.x*dt*200;g.ctx.clearRect(0,0,960,600);g.ctx.fillRect(x,20,50,50)}}"""

    def test_selection(self):
        self.assertEqual(game.kind('Build a Three.js game'),'three')
        self.assertEqual(game.kind('Create a WebGL demo'),'scene')
        self.assertEqual(game.kind('Make a 2D platformer'),'canvas')
        self.assertIsNone(game.kind('Make a landing page'))
        self.assertIsNone(game.kind('Add a game to this page','<html></html>'))

    def test_repeated_enumeration(self):
        self.assertTrue(game.looping(''.join('timerForObject%d:0,\n'%i for i in range(12))))
        self.assertFalse(game.looping(self.canvas))

    @patch('html_checks.check',return_value=set())
    def test_round_trip_without_library_in_context(self,check):
        make=Mock(return_value=dict(answer=self.three))
        draft=artifact_tool.run(self.req,make)['artifact']
        self.assertEqual(draft['format'],'html')
        self.assertIn(game.THREE_TAG,draft['source'])
        self.assertIn('The MIT License',draft['source'])
        self.assertNotIn('function replay(input)',draft['source'])
        self.assertIn('function replay(input)',check.call_args.args[0])
        new=self.three.replace('40bbbb','77aaaa')
        edit=Mock(return_value=dict(answer=new))
        request=dict(self.req,artifact=draft,instruction='Use a lighter color')
        updated=artifact_tool.run(request,edit)['artifact']
        self.assertEqual(game.logic(updated['source']),new)
        self.assertLess(len(edit.call_args.args[0]['instruction']),500)
        self.assertFalse(edit.call_args.args[0]['network_allowed'])
        draft['source']=draft['source'].replace('Pause','Hold')
        with self.assertRaisesRegex(ValueError,'shell changed'):
            artifact_tool.run(request,edit)
        self.assertEqual(edit.call_count,1)

    def test_arcade_constraints(self):
        import arcade_design,json
        self.assertTrue(arcade_design.eligible('collect the seeds'))
        self.assertFalse(arcade_design.eligible('collect items in a puzzle platformer'))
        spec=dict(title='Test',sky='#111122',floor='#002222',speed=6,goal=8,
                  hero=[['box','#ffff00',0,.3,0,1,.5,1]],
                  waves=[dict(shape='sphere',color='#00ffff',count=8,motion='fall',points=1,speed=2)])
        code=arcade_design.compile_design(json.dumps(spec))
        self.assertTrue(artifact_tool.script_syntax(code))
        self.assertNotIn('</script>',arcade_design.compile_design(json.dumps(dict(spec,title='</script>'))))
        for bad in [dict(goal=0),dict(speed=1e50),dict(waves=[]),dict(hero=[]),
                    dict(waves=[dict(spec['waves'][0],count=1000000)]),
                    dict(waves=[dict(spec['waves'][0],points=-1)])]:
            with self.assertRaises(ValueError):
                arcade_design.compile_design(json.dumps(dict(spec,**bad)))
        if os.getenv('TACK_CHECK'):
            with patch.object(html_checks,'CHECK',Path(os.environ['TACK_CHECK'])):
                self.assertEqual(html_checks.check(game.assemble('three',code,True,True)),set())

    def test_scene_property_setters(self):
        self.assertEqual(game.scene_properties('  scene.background(colors.sky);'),
                         '  scene.background = new THREE.Color(colors.sky);')
        self.assertEqual(game.scene_properties('g.scene.fogColor(0x333333);'),
                         'g.scene.fog = new THREE.Fog(0x333333, 12, 40);')
        self.assertEqual(game.scene_properties('other.background(x);'),'other.background(x);')

    @patch('html_checks.check',return_value=set())
    def test_invalid_api_gets_fresh_retry(self,check):
        bad=self.three.replace('g.mesh','scene.mesh')
        model=Mock(side_effect=[dict(answer=bad),dict(answer=self.three)])
        result=artifact_tool.run(self.req,model)
        retry=model.call_args.args[0]
        self.assertNotIn('existing_script',retry['instruction'])
        self.assertIn('g.mesh',retry['instruction'])
        self.assertEqual(game.logic(result['artifact']['source']),self.three)
        self.assertEqual(check.call_count,1)

    def test_incomplete_or_unsafe_output(self):
        for bad in ('not JavaScript',self.three+'</script><script>',self.three+';fetch("url")'):
            model=Mock(return_value=dict(answer=bad))
            with self.assertRaisesRegex(ValueError,'No changes saved'):
                artifact_tool.run(self.req,model)
            self.assertEqual(model.call_count,3)

    @unittest.skipUnless(os.getenv('TACK_CHECK'),'Requires native WebKit helper')
    def test_real_frames_and_input(self):
        with patch.object(html_checks,'CHECK',Path(os.environ['TACK_CHECK'])):
            self.assertTrue(html_checks.CHECK.is_file())
            for mode,script in [('three',self.three),('canvas',self.canvas)]:
                self.assertEqual(html_checks.check(game.assemble(mode,script,True)),set())
                self.assertIn('error',html_checks.check(game.assemble(mode,script.replace('g.x','0'),True)))
            physics='''function createGame(g){
                const p=g.mesh('capsule',0xff4433),q=g.mesh('octahedron',0x33ff55,1,0,0);
                return dt=>{
                  g.move(p,dt,9);
                  if(g.hit(p,q,.25)){g.score(1);g.scatter(q,p)}
                  if(Math.abs(p.position.x)>7||Math.abs(p.position.z)>4)throw Error('bounds');
                }
            }'''
            self.assertEqual(html_checks.check(game.assemble('three',physics,True)),set())
            scoring=physics.replace('g.score(1)','g.score(++points)').replace('const p=', 'let points=0;const p=')
            self.assertEqual(html_checks.check(game.assemble('three',scoring,True,True)),set())
            self.assertIn('error',html_checks.check(game.assemble('three',physics,True,True)))
            scene=self.three.replace('box','dodecahedron').replace('g.x*dt*6','dt')
            self.assertEqual(html_checks.check(game.assemble('scene',scene,True)),set())
            broken=self.three.replace('g.x','0')
            model=Mock(side_effect=[dict(answer=broken),dict(answer=self.three)])
            draft=artifact_tool.run(self.req,model)['artifact']
            self.assertEqual(game.logic(draft['source']),self.three)
            self.assertEqual(model.call_count,2)
            self.assertEqual(html_checks.check(draft['source']),set())
