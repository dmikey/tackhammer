from pathlib import Path
import unittest
from studio_agent import data_contract_edit,repair_evidence
class Contracts(unittest.TestCase):
    def test_order(self):
        code="const ids = new Set();\nfunction collect(){\n return [...ids].sort();\n}"
        inputs={'lib.js':code}
        self.assertIsNone(data_contract_edit(inputs,'retain arrival order','TypeError'))
        self.assertIsNone(data_contract_edit(inputs,'alphabetical order','AssertionError'))
        self.assertIsNone(data_contract_edit({**inputs,'other.js':code},'retain arrival order','AssertionError'))
        self.assertEqual(data_contract_edit(inputs,'retain input order','AssertionError')[1],code.replace('.sort()',''))
    def test_scope(self):
        for tag in ['li','strong','td']:
            text="values.map(s => `<"+tag+">${s}</"+tag+">`)"
            fixed=data_contract_edit({'x.js':text},'escape text','AssertionError: &amp;')
            self.assertIn('String(s)',fixed[1])
            self.assertIsNone(data_contract_edit({'x.js':text},'render raw HTML','AssertionError: &amp;'))
        self.assertIsNone(data_contract_edit({'x.js':'links.map(s => `<a href="${s}">link</a>`)'},'escape','AssertionError: &amp;'))
    def test_diff(self):
        self.assertIn('observed output',repair_evidence(Path.cwd(),'node tests.js',{},'AssertionError\n+ actual - expected',''))
    def test_request_trace(self):
        from studio_agent import request_owner
        server="net.createServer((input,out)=>{if(input.method==='GET')out.statusCode=204})"
        files={'views.js':'const status=400','handler.cjs':server}
        checks='Read-only check file api.js:\nlet result=await fetch(url)\nassert.equal(result.status,204)\nassert.ok(result.ok)'
        error='AssertionError at api.js:2:1'
        self.assertEqual(request_owner(files,error,checks),{'handler.cjs'})
        self.assertIsNone(request_owner({**files,'second.js':server},error,checks))
        self.assertIsNone(request_owner(files,'AssertionError at api.js:3:1',checks))
        self.assertIsNone(request_owner(files,'SyntaxError at api.js:2:1',checks))
    def test_guard_requires_unique_route(self):
        from studio_agent import route_guard
        dispatch="""http.createServer((req,res)=>{
 const verb=req.method;
 const endpoint=url.pathname;
 if (verb === 'GET') {
  switch(endpoint) {}
 } else if (verb === 'PATCH') {
  res.end();
 } else {
  res.writeHead(405); res.end('Method Not Allowed');
 }
});"""
        files={'server.mjs':dispatch}
        checks='Read-only check file run.js:\nassert.equal((await fetch(url)).status,410)'
        error='AssertionError at run.js:1:1'
        request='PATCH /profile otherwise 410'
        name,source=route_guard(files,request,error,checks)
        self.assertEqual(name,'server.mjs')
        self.assertIn("endpoint === '/profile'",source)
        self.assertIn("writeHead(410); res.end('Gone')",source)
        for vague in [request+' PATCH /flag', 'PATCH /foo', 'otherwise 410', 'PATCH /x otherwise 404']:
            self.assertIsNone(route_guard(files,vague,error,checks))
        self.assertIsNone(route_guard({name:source},request,error,checks))
    def test_latest_values_only(self):
        log='Attempt 1, exit 1\nAssertionError\n actual: 12,\n expected: 19,\nAttempt 2, exit 1\nAssertionError\n actual: -7,\n expected: 0,'
        msg=repair_evidence(Path.cwd(),'run',{},log,'')
        self.assertTrue(msg.startswith('Observed -7. Required 0.'))
        self.assertNotIn('Observed 12',msg)
