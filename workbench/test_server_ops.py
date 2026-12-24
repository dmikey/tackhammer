import os, unittest, tempfile, subprocess, http.client
from pathlib import Path
from urllib.parse import urlsplit
import project_agent as agent, site_preview, vm_preview

@unittest.skipUnless(os.getenv('TACKHAMMER_GUEST'),'needs signed guest')
class Live(unittest.TestCase):
    def test_servers(self):
        for lang,files in {
            'javascript':{'package.json':b'{}','index.js':b'require("http").createServer((q,r)=>r.end("ok"+q.url)).listen(+process.env.PORT,"127.0.0.1")'},
            'go':{'go.mod':b'module preview\ngo 1.20\n','main.go':b'package main\nimport ("net/http";"os";"fmt")\nfunc main(){http.HandleFunc("/",func(w http.ResponseWriter,r *http.Request){fmt.Fprint(w,"ok"+r.URL.Path)});http.ListenAndServe("127.0.0.1:"+os.Getenv("PORT"),nil)}'},
            'rust':{'Cargo.toml':b'[package]\nname="preview"\nversion="0.1.0"\nedition="2021"','src/main.rs':br'''use std::io::{Read,Write};
fn main(){for c in std::net::TcpListener::bind(format!("127.0.0.1:{}",std::env::var("PORT").unwrap())).unwrap().incoming(){
let mut c=c.unwrap();let mut b=[0;4096];let n=c.read(&mut b).unwrap();
let p=std::str::from_utf8(&b[..n]).unwrap().split_whitespace().nth(1).unwrap();
write!(c,"HTTP/1.1 200 OK\r\nConnection: close\r\n\r\nok{}",p).unwrap();}}'''}
        }.items():
            with self.subTest(lang=lang):
                try:
                    url=urlsplit(vm_preview.start(lang,3123,agent.snapshot(files),print))
                    for path,expected in [(url.path+'foo',b'ok/foo'),('/',None)]:
                        c=http.client.HTTPConnection(url.hostname,url.port,timeout=12)
                        c.request('GET',path)
                        r=c.getresponse()
                        if expected:self.assertEqual(r.read(),expected)
                        else:self.assertEqual(r.status,404)
                        c.close()
                finally:site_preview.stop()

class Policies(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root=Path(tmp.name).resolve()
        self.git('init','--template=','-q')
        self.git('config','user.name','Test')
        self.git('config','user.email','local@example.invalid')
        (self.root/'a.txt').write_text('one')
        (self.root/'other').write_text('unrelated')
        self.git('add','a.txt')
    def git(self,*args):
        return subprocess.check_output(['/usr/bin/git',*args],cwd=self.root,text=True).strip()
    def request(self,prompt,policy='Preview only',ask=None):
        return agent.run(dict(root=str(self.root),instruction=prompt,permissions=policy,network_allowed=True,_interactive=True),
                         lambda _:None,ask,None,lambda:None)
    def test_versions(self):
        self.assertIn('No commit',self.request('/commit save')['answer'])
        self.assertIn('No commit',self.request('/commit save','Ask first',lambda *a,**k:'Cancel')['answer'])
        for text in ('one','two'):
            (self.root/'a.txt').write_text(text)
            self.git('add','a.txt')
            self.assertIn('Committed',self.request('/commit '+text,'Auto')['answer'])
        self.assertEqual(self.git('log','--format=%s'),'two\none')
        self.assertEqual(self.git('status','--porcelain'),'?? other')
        with self.assertRaisesRegex(ValueError,'No staged'):self.request('/commit empty','Auto')
    def test_approval_race(self):
        def change(*args,**kwargs):
            self.git('add','other')
            return 'Run plan'
        with self.assertRaisesRegex(ValueError,'changed'):self.request('/commit save','Ask first',change)
    def test_permissions(self):
        from unittest.mock import patch
        (self.root/'go.mod').write_text('module example')
        with patch('vm_preview.start') as start:
            self.request('/serve 7000')
            self.request('/serve 7000','Ask first',lambda *a,**k:'Cancel')
            self.request('/serve 65536','Auto')
            self.assertIsNone(self.request('do not start the server on port 8080','Auto'))
            start.assert_not_called()
        self.assertEqual(agent.intent('start the Go server on port 7000'),'server')

class NodeArtifact(unittest.TestCase):
    def test_preserve(self):
        import node_artifact
        page='<h1>Example</h1><script>let x = 9; doSomething();</script>'
        self.assertEqual(node_artifact.bind_counter(page),(page,None))

    def test_counter(self):
        import node_artifact
        page='<script>let total = 12; function paint(){ el.innerText = total; }\nbtn.onclick=()=>{\n total++;\n paint();\n};</script>'
        html,start=node_artifact.bind_counter(page)
        self.assertEqual(start,12)
        self.assertIn('syncCounter(1)',html)
        self.assertIn('total = data.count',html)

    def test_denied(self):
        import node_artifact
        for policy in ('Preview only','Ask first'):
            req=dict(artifact=dict(title='Demo',format='html',source='<p>Example</p>'),permissions=policy)
            reply=node_artifact.run(req,lambda *_:None,lambda *a,**kw:'Cancel',self.fail)
            self.assertNotIn('artifact',reply)
            self.assertNotIn('preview_url',reply)
