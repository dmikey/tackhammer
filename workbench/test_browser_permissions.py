"""Exercise the production permission predicate with Swift, without opening a site."""
import shutil,subprocess,tempfile,unittest
from pathlib import Path

class Permissions(unittest.TestCase):
    @unittest.skipUnless(shutil.which("swift"),"Swift required")
    def test_auto_scope(self):
        s=Path(__file__).with_name('Browser.swift').read_text()
        body=s[s.index('    nonisolated static func allowed'):s.index('    func go()')]
        body+=s[s.index('    struct Grant:'):s.index('    private var grants')]
        with tempfile.TemporaryDirectory() as tmp:
            src=Path(tmp)/'AutoScope.swift'
            src.write_text('import Foundation\nenum Browser {\n'+body+''' }
let results="https://www.google.com/search?q=public+topic"
var count=0
func check(_ expected:Bool,_ operation:String,_ target:String="",_ origin:String=results,_ background:Bool=true,_ policy:String="Auto"){
    let query=Browser.Grant(page:URL(string:origin)!,operation:operation,target:target)
    precondition(Browser.searchRead(query,background:background,policy:policy)==expected)
    count+=1
}
check(true,"open")
check(true,"open","",results,false)
check(true,"click","https://example.org/article")
check(true,"click","https://www.google.com/url?q=entry")
for op in ["type","hover","scroll","submit"] {check(false,op,"https://example.org/")}
for bad in ["http://localhost/","https://127.0.0.1/","https://host.internal/","https://example.org/logout","https://example.org/download","https://example.org:9443/","https://www.google.com/account"] {check(false,"click",bad)}
check(false,"click","https://example.org/",results,false)
check(false,"open","","https://www.google.com.evil.org/search?q=foo")
check(false,"open","","https://www.google.com/search?q=a&redirect=b")
check(false,"open","","https://www.google.com/")
for policy in ["Ask first","Preview only"] {
    check(false,"open","",results,true,policy)
    check(false,"click","https://example.org/",results,true,policy)
}
print(count,"checks passed")
''')
            subprocess.run(['swift',str(src)],check=True,timeout=90)
