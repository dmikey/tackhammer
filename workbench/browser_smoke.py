import tempfile,pathlib,subprocess,http.server,threading
class Fixture(http.server.BaseHTTPRequestHandler):
    def do_GET(self):
        self.send_response(200)
        self.send_header('Content-Type','text/html')
        self.end_headers()
        self.wfile.write(b"""<title>Demo</title><button onclick="document.querySelector('p').textContent='Changed successfully'">Toggle test</button><button>Cancel test</button><input type=text placeholder="Value"><input type=password placeholder="hiddenPassword"><p>Initial view</p>""")
with tempfile.TemporaryDirectory() as d,http.server.HTTPServer(('127.0.0.1',0),Fixture) as server:
    tmp=pathlib.Path(d)
    (tmp/'Worker.swift').write_text(pathlib.Path('EditLab.swift').read_text().split('@main')[0])
    subprocess.run(['swiftc','-parse-as-library','-module-cache-path','/private/tmp/editlab-swift-modules',tmp/'Worker.swift','Browser.swift','BrowserSmoke.swift','-o',tmp/'test'],check=True)
    threading.Thread(target=server.serve_forever,daemon=True).start()
    subprocess.run([tmp/'test',f'http://127.0.0.1:{server.server_port}/'],timeout=80,check=True)
