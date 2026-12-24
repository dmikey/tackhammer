import tempfile,pathlib,subprocess,http.server,threading
class Fixture(http.server.BaseHTTPRequestHandler):
    def do_GET(self):
        self.send_response(200)
        self.send_header('Content-Type','text/html')
        self.end_headers()
        self.wfile.write(b"""<title>Demo</title><button onclick="document.querySelector('p').textContent='Changed successfully'">Toggle test</button><button>Cancel test</button><input type=text placeholder="Value"><input type=password placeholder="hiddenPassword"><label>Email<input type=email></label><div role="textbox" aria-label="Message" contenteditable="true"></div><p>Initial view</p>""")
with tempfile.TemporaryDirectory() as d,http.server.HTTPServer(('127.0.0.1',0),Fixture) as server:
    tmp=pathlib.Path(d)
    # Compile the complete worker and its actual dependencies, swapping only @main.
    source=pathlib.Path('EditLab.swift').read_text()
    (tmp/'Worker.swift').write_text(source.replace('@main\nenum TackhammerEntry','enum TackhammerEntry',1))
    files=['Transcript','Browser','Extensions','WorkspacePane','ScheduledTasks','Bots','LocalMedia','Recordings','Artifacts','SandboxCleanup','BrowserSmoke']
    subprocess.run(['swiftc','-parse-as-library','-module-cache-path',tmp/'modules',tmp/'Worker.swift',*[name+'.swift' for name in files],'-o',tmp/'test'],check=True)
    threading.Thread(target=server.serve_forever,daemon=True).start()
    subprocess.run([tmp/'test',f'http://127.0.0.1:{server.server_port}/'],timeout=80,check=True)
