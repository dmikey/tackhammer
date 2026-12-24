import unittest
from studio_agent import parse,rejection_feedback,needs_continuation

class DraftFormat(unittest.TestCase):
    def test_duplicate_blocks(self):
        from studio_agent import invalid_selection_prefix
        block="```js\nlet x = 3;\n```\n"
        repeated="Prepare the source.\n"*3
        self.assertTrue(invalid_selection_prefix(repeated))
        self.assertFalse(invalid_selection_prefix("Plan.\n```txt\n"+repeated*30))
        self.assertTrue(invalid_selection_prefix("Fix.\n"+block*2))
        self.assertTrue(invalid_selection_prefix(block+"Wait, reconsider."))
        self.assertFalse(invalid_selection_prefix(block))
        self.assertIsNone(parse("Fix.\n"+block*2,""))
        self.assertTrue(invalid_selection_prefix(block+block[:-3]))
        self.assertTrue(invalid_selection_prefix(block+block.replace("3","5")))
        self.assertFalse(invalid_selection_prefix(chr(96)*4+"md\n"+block*2+chr(96)*4))

    def test_windows(self):
        self.assertEqual(parse("Plan.\r\n```js\r\nexport const n = 0;\r\n```\r\n","")[1],"export const n = 0;")
    def test_fences(self):
        draft="Plan.\n````js\nexport const marker = '\x60\x60\x60';\n"
        self.assertTrue(needs_continuation(draft,False))
        self.assertFalse(needs_continuation(draft+'````',False))
        self.assertIsNotNone(parse(draft+'````',''))
        self.assertIsNone(parse(draft+'```',''))
    def test_ambiguity(self):
        for reply in ['Plan\n```js\nx\n```\nTests passed.', 'Plan\n```js\nx\n```\n```js\ny\n```','Plan\n```js\ntoken=private\n```']:
            self.assertIsNone(parse(reply,''))
            self.assertNotIn('private',rejection_feedback(reply,''))
    def test_feedback(self):
        self.assertIn('plan',rejection_feedback('p'*700+'\n```js\nx\n```','').lower())
        self.assertIn('trailing',rejection_feedback('Plan\n```js\nx\n```\nDone','').lower())

class RetryStrategy(unittest.TestCase):
    def test_specific_to_current_file(self):
        from studio_agent import retry_direction
        log='Attempt 1: screen.ts: Incomplete file.\n'
        self.assertEqual(retry_direction('screenXts',log),'')
        self.assertEqual(len({retry_direction('screen.ts',log*n) for n in range(4)}),4)

class RawModules(unittest.TestCase):
    def test_interface(self):
        from studio_agent import recover_module
        orig='function greet(n) {}\nmodule.exports={greet};\n'
        valid="const prefix = 'Hi ';\nfunction greet(n) {return prefix+n;}\nmodule.exports = { greet };"
        for plan in ['', 'Implement the greeting.\n\n']:
            self.assertEqual(recover_module(plan+valid,orig)[1],valid+'\n')
        for invalid in ['~~~\n'+valid,valid+'\nDone.',valid.replace('greet','hello'),valid.replace('function greet','function welcome'),valid+'\n'+valid,'\x60\x60\x60js\n'+valid,valid.replace('Hi','\x00')]:
            self.assertIsNone(recover_module(invalid,orig))

class RepairHints(unittest.TestCase):
    def test_scoped_hints(self):
        from studio_agent import module_repair_hint
        prior='module.exports={calculate};'
        hint=module_repair_hint('model.js','',prior,'Identifier has already been declared')
        self.assertIn('private state',hint)
        self.assertIn(prior,hint)
        self.assertNotIn('response per path',hint)
        self.assertIn('response per path',module_repair_hint('main.js','','','ERR_HTTP_HEADERS_SENT'))
        self.assertNotIn('response per path',module_repair_hint('main.py','','','ERR_HTTP_HEADERS_SENT'))

    def test_standard_library_server(self):
        from studio_agent import module_repair_hint
        for lib in ('http','node:https','express'):
            text=f"const net = require('{lib}'); const svc=net.createServer();"
            self.assertEqual('HTTP request listener' in module_repair_hint('index.js',text,'','failure'),lib!='express')

    def test_directs_to_local_frame(self):
        from studio_agent import module_repair_hint
        text='init()\nservice.work()\n'
        trace='TypeError: work is not a function\n at app (/project/pkg/main.js:2:5)'
        self.assertIn('service.work()',module_repair_hint('pkg/main.js',text,'',trace))
        self.assertNotIn('service.work()',module_repair_hint('other.js',text,'',trace))

class FactoryTests(unittest.TestCase):
    def test_sync_contract(self):
        from studio_agent import synchronous_factory
        files={'resource.js':'async function make(){ return new Client(async () => {}); }'}
        base={'resource.js':'function make(){}'}
        test="const x=require('./resource').make(); x.run();"
        log="TypeError: x.run is not a function"
        self.assertEqual(synchronous_factory(files,base,log,test),('resource.js',files['resource.js'][6:]))
        self.assertIsNone(synchronous_factory(files,files,log,test))
        self.assertIsNone(synchronous_factory(files,base,log,test.replace('resource','elsewhere')))
        self.assertIsNone(synchronous_factory(files,base,log,test.replace('x.run','y.run')))

class DebugTests(unittest.TestCase):
    def test_caller(self):
        from studio_agent import debug_context,missing_peer_method
        old={'lib.js':'function count(){}\nmodule.exports={count};'}
        files={'lib.js':'function getCount(){return 1;}\nmodule.exports={getCount};',
               'src/app.js':"const data=require('../lib');\nreturn data.count();"}
        trace="TypeError: data.count is not a function\n at app (/project/src/app.js:2:5)"
        self.assertIn('count: getCount',missing_peer_method(files,old,trace)[1])
        self.assertIn('src/app.js:2',debug_context(files,trace))
        self.assertIsNone(missing_peer_method(files,files,trace))
        self.assertEqual(debug_context(files,trace.replace('app.js','unknown.js')),'')

class InputContracts(unittest.TestCase):
    def test_discarded_boolean(self):
        from studio_agent import unchecked_input
        data={'a.js':"function store(n){\n if(!Number.isInteger(n) || n <= 0) return false;\n return true;\n}",
              'b.js':"""const queue = require('./a');
const fields = new URLSearchParams(input);
let units = parseInt(fields.get('units'), 10);
  if (isNaN(units) || units < 0) { reject(); return; }
  queue.store(units);
  done();"""}
        name,code=unchecked_input(data,'integer quantities')
        self.assertEqual(name,'b.js')
        self.assertEqual(code.count('queue.store(units)'),1)
        self.assertIn('|| !queue.store(units)',code)
        self.assertIn("Number(fields.get('units'))",code)
        self.assertIsNone(unchecked_input(data,'display format'))
        self.assertIsNone(unchecked_input({'b.js':data['b.js']},'integer quantities'))

class ToolContext(unittest.TestCase):
    def test_multi_file_runtime_lookup(self):
        from unittest.mock import patch
        from studio_agent import repair_evidence
        files={'entry.js':"const x=require('node:fs');\nx.readIt();",'lib.js':'function readIt() {}'}
        with patch('studio_agent.builtin_context',return_value='runtime exports') as tool:
            detail=repair_evidence(None,'node run.js',files,'TypeError: x.readIt is not a function\n/project/entry.js:2:1','')
            self.assertIn('lib.js:1',detail)
            self.assertIn('runtime exports',detail)
            self.assertFalse(repair_evidence(None,'node run.js',files,'',''))
            tool.assert_called_once()

class SmallRepairAlternatives(unittest.TestCase):
    def proposals(self, name, source):
        from studio_agent import local_alternatives, line_patch
        return [line_patch(source, edit)[1] for edit in local_alternatives(name, source)]

    def test_discriminator_order_and_identity(self):
        source = """mode = mode ?? 'zz';
if (mode[1] === 'r') return 2;
if (other[0] === 'x') return 3;
if (mode[0] === 'w') return 4;"""
        self.assertEqual(self.proposals("io.ts", source), [source.replace("'zz'", "'wr'")])
        self.assertFalse(self.proposals("io.ts", source + "\nif (mode[1] === 'b') return 5;"))
        self.assertFalse(self.proposals("io.ts", source.split("if (other")[0]))

    def test_return_operator_scope(self):
        src = "def balance(credit, fee):\n    return credit + fee"
        self.assertEqual(self.proposals("ledger.py", src), [src.replace("+", "-")])
        for expr in ["log() + fee", "'tax' + label", "x / count", "value - 1"]:
            self.assertFalse(self.proposals("ledger.py", "def f():\n    return " + expr))
