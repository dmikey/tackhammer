"""Read a real local document with the same WebKit scan as the application."""
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

class BrowserQuotes(unittest.TestCase):
    @unittest.skipUnless(sys.platform == 'darwin' and shutil.which('swiftc'), 'macOS WebKit required')
    def test_link_and_inline_punctuation(self):
        browser = Path(__file__).with_name('Browser.swift').read_text()
        scan = browser[browser.index('    private func evaluate('):browser.index('    private let act')]
        with tempfile.TemporaryDirectory() as tmp:
            source = Path(tmp)/'Quote.swift'
            source.write_text('''import AppKit
import WebKit
@main @MainActor final class Quote {
    let world = WKContentWorld.defaultClient
''' + scan + '''
    static func main() async throws {
        _ = NSApplication.shared
        let web = WKWebView(frame:NSRect(x:0,y:0,width:1024,height:800))
        let check = Quote()
        web.loadHTMLString("<p>Made of <a href='/test'>wax</a>, the <em>tiny</em> comb<span hidden>secret</span> holds honey.</p>",baseURL:nil)
        for _ in 0..<100 {
            try await Task.sleep(for:.milliseconds(50))
            if !web.isLoading { break }
        }
        let raw = try await check.evaluate(check.scan,on:web) as! String
        let result = try JSONSerialization.jsonObject(with:Data(raw.utf8)) as! [String:Any]
        let passages = result["passages"] as! [[String:String]]
        precondition(passages.map{$0["body"]!} == ["Made of wax, the tiny comb holds honey."])
    }
}
''')
            binary = Path(tmp)/'Quote'
            subprocess.run(['swiftc','-parse-as-library',str(source),'-o',str(binary)],check=True,timeout=150)
            subprocess.run([str(binary)],check=True,timeout=20)
