"""One offline guest per preview. Relay bounded GETs and opt-in local form and counter actions via virtio serial."""
from contextlib import closing
import base64
import hashlib
import http.client
import io
import os
from pathlib import Path
import re
import secrets
import select
import subprocess
import tempfile
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import site_preview
import tool_guest as vm

COMMANDS = {'python':'python3 main.py', 'javascript':'node .', 'go':'GOTOOLCHAIN=local GOPROXY=off GOMAXPROCS=2 go run .',
            'rust':'cargo run --offline -j 1 --quiet'}
RELAY = br"""
    ip link set lo up
    stty raw -echo </dev/hvc0
    su -s /bin/sh nobody -c 'export HOME=/tmp; sh /task' </dev/null >/output 2>&1 &
    pid=$!
    echo READY
    while IFS= read -r query; do
        if ! kill -0 "$pid" 2>/dev/null; then
            wait "$pid"
            printf 'EXIT %s ' "$?"
            tail -c 1200 /output | base64 | tr -d '\n'
            echo
            break
        fi
        if [ "$query" = STATUS ]; then
            echo ALIVE
            continue
        fi
        printf DATA
        printf %s "$query" | base64 -d | timeout 6 nc 127.0.0.1 PORTNUM 2>/dev/null | head -c 2097153 | base64 | tr -d '\n'
        echo
    done
else
    tail -c 1000 /setup
fi
poweroff -f
"""

class ServerExited(RuntimeError):
    def __init__(self, status, output):
        self.status=status
        reason=('The command finished without leaving a server running.' if status==0
                else f'The server stopped with exit code {status}.')
        super().__init__(reason+' '+output[:1200])


def wait_ready(guest, progress, *, seconds=90, clock=time.monotonic, sleep=time.sleep):
    started=clock()
    delay=.25
    report_at=5
    while True:
        code,_,body=guest.get('/')
        if code not in (502,503,504) and not (code==202 and not body):
            if not 200<=code<300 or not body:
                raise ValueError(f'Guest returned HTTP {code} without a usable preview at /.')
            return code,body
        elapsed=clock()-started
        if elapsed>=seconds:
            raise RuntimeError(f'Guest port {guest.port} not ready after {seconds}s (HTTP {code}). Check PORT and the listener.')
        if elapsed>=report_at:
            progress(f'Still waiting for port {guest.port} · {int(elapsed)}s · HTTP {code}')
            report_at=elapsed+10
        sleep(min(delay,seconds-elapsed))
        delay=min(2,delay*1.5)


class Guest:
    def __init__(self,language,port,snapshot):
        if not 1024 <= port <= 65535:
            raise ValueError('Choose a guest port from 1024 through 65535.')
        self.port=port
        self.lock=threading.Lock()
        for name,digest in vm.DIGESTS.items():
            if hashlib.sha256((vm.GUEST/name).read_bytes()).hexdigest()!=digest:
                raise ValueError('VM image integrity check failed.')
        boot,extra=vm.payload(language,snapshot)
        extra['task']=f'export PORT={port} HOST=127.0.0.1\n{COMMANDS[language]}\n'.encode()
        self.tmp=tempfile.TemporaryDirectory()
        image=Path(self.tmp.name)/'init.gz'
        vm.archive(b'',False,image,boot=boot+RELAY.replace(b'PORTNUM',str(port).encode()),extra=extra,compression=0)
        self.proc=subprocess.Popen([os.environ['TACKHAMMER_GUEST'],vm.GUEST/'Image',image,image.parent/'log','--preview'],
                                   stdin=subprocess.PIPE,stdout=subprocess.PIPE,bufsize=0)
        try:
            if not self.line(60).endswith(b'READY'):
                raise ValueError('Guest setup failed.')
        except BaseException:
            self.close()
            raise

    def close(self):
        if self.proc.poll() is None:
            self.proc.kill()
        self.proc.wait()
        self.proc.stdin.close()
        self.proc.stdout.close()
        self.tmp.cleanup()

    def line(self,seconds):
        end=time.monotonic()+seconds
        data=bytearray()
        while len(data)<2800000 and select.select([self.proc.stdout],[],[],max(0,end-time.monotonic()))[0]:
            part=os.read(self.proc.stdout.fileno(),65536)
            if not part:break
            data.extend(part)
            if data.endswith(b'\n'):return bytes(data).strip()
        raise RuntimeError('Guest preview relay unavailable or timed out.')

    def exchange(self, query):
        with self.lock:
            self.proc.stdin.write(query+b'\n')
            line=self.line(10)
        if line.startswith(b'EXIT '):
            _,status,*log=line.split(b' ',2)
            raise ServerExited(int(status),base64.b64decode(log[0] if log else b'').decode(errors='replace'))
        return line

    def get(self,path,method='GET',*,form=None,redirects=None):
        if not re.fullmatch(r'/(?!/)[!-~]{0,2048}',path):
            raise ValueError('Invalid local path')
        headers=''
        if form is not None:
            if method!='POST' or len(form)>8192:
                raise ValueError('Invalid form')
            headers=f'Content-Type: application/x-www-form-urlencoded\r\nContent-Length: {len(form)}\r\n'
        elif method!='GET' and (method!='POST' or path not in ('/api/increment','/api/decrement')):
            raise ValueError('Unsupported preview operation')
        query=f'{method} {path} HTTP/1.1\r\nHost: 127.0.0.1:{self.port}\r\nConnection: close\r\n{headers}\r\n'
        line=self.exchange(base64.b64encode(query.encode('ascii') + (form or b'')))
        if not line.startswith(b'DATA'):raise RuntimeError('Invalid guest framing.')
        raw=base64.b64decode(line[4:],validate=True)
        if not raw:return 503,'text/plain',b''
        if len(raw)>2097152:raise ValueError('Preview response exceeds 2 MiB.')
        class Socket:
            def makefile(self,*args):return io.BytesIO(raw)
        with http.client.HTTPResponse(Socket()) as response:
            response.begin()
            size=response.length
            data=response.read(2097152)
            if size is not None and len(data)!=size:raise ValueError("Incomplete HTTP response.")
            if redirects is not None and response.status in (301,302,303,307,308):
                target=response.getheader('Location','')
                if not re.fullmatch(r'/(?!/)[!-~]{0,2048}',target) or chr(92) in target:
                    raise ValueError('Only local redirects are supported')
                redirects.append(target)
            return response.status,response.headers.get_content_type(),data


def start(language,port,snapshot,progress,*,counter=None,expected_body=None,expose=True,checks=(),expect_json=False,forms=False):
    if expose:site_preview.stop()
    guest=Guest(language,port,snapshot)
    prefix='/'+secrets.token_hex(16)
    class Handler(BaseHTTPRequestHandler):
        def log_message(self,*args):pass
        def do_POST(self):
            if forms:
                if (not self.path.startswith(prefix+'/') or self.headers.get('Transfer-Encoding') or
                    self.headers.get_content_type()!='application/x-www-form-urlencoded' or
                    self.headers.get('Origin') not in ('null', f'http://127.0.0.1:{self.server.server_port}')):
                    return self.send_error(405)
                length=self.headers.get('Content-Length','')
                if not re.fullmatch('[0-9]{1,4}',length) or int(length)>8192:
                    return self.send_error(413)
                self.connection.settimeout(5)
                self.form=self.rfile.read(int(length))
                if len(self.form)!=int(length):return self.send_error(400)
                return self.do_GET()
            if counter is None or self.path not in (prefix+'/api/increment',prefix+'/api/decrement') or self.headers.get('Content-Length','0')!='0' or self.headers.get('Transfer-Encoding'):
                return self.send_error(405)
            self.do_GET()
        def do_GET(self):
            path=self.path[len(prefix):]
            if (self.headers.get('Host')!=f'127.0.0.1:{self.server.server_port}' or
                not self.path.startswith(prefix+'/') or not re.fullmatch(r'/(?!/)[!-~]{0,2048}',path)):
                return self.send_error(404)
            redirects=[]
            try:
                if forms:
                    code,mime,data=guest.get(path,self.command,form=getattr(self,'form',None),redirects=redirects)
                    if mime=='text/html':
                        data=re.sub(rb"""(?i)(\b(?:href|action|src|formaction)\s*=\s*["']?)/(?!/)""",
                                    lambda m:m[1]+prefix.encode()+b'/',data)
                else:
                    code,mime,data=guest.get(path,self.command)
            except Exception:return self.send_error(502)
            self.send_response(code)
            if redirects:self.send_header('Location',prefix+redirects[0])
            self.send_header('Content-Type',mime if re.fullmatch(r'[\w.+-]+/[\w.+-]+',mime) else 'text/plain')
            self.send_header('Content-Length',str(len(data)))
            self.send_header('Cache-Control','no-store')
            self.send_header('Referrer-Policy','no-referrer')
            connect=''
            if counter is not None:
                connect=f' connect-src http://127.0.0.1:{self.server.server_port}{prefix}/api/;'
                if path.startswith('/api/'):self.send_header('Access-Control-Allow-Origin','null')
            sandbox="sandbox allow-scripts"
            if forms:
                sandbox+=f' allow-forms; form-action http://127.0.0.1:{self.server.server_port}{prefix}/'
            self.send_header('Content-Security-Policy',sandbox+"; default-src 'none'; script-src 'self' 'unsafe-inline'; style-src 'self' 'unsafe-inline'; img-src 'self' data:; frame-ancestors 'none';"+connect)
            self.end_headers()
            self.wfile.write(data)
    class Server(ThreadingHTTPServer):
        def watch(self):
            # Probe only the owned process. Background checks never hit application routes.
            while not self.done.wait(5):
                try:
                    if guest.exchange(b'STATUS')!=b'ALIVE':
                        raise RuntimeError('Unexpected status response.')
                except (OSError,RuntimeError,ValueError):
                    site_preview.stop(expected=self)
                    return

        def server_close(self):
            self.done.set()
            super().server_close()
            guest.close()
    try:
        progress('Waiting for guest HTTP on port '+str(port))
        code,body=wait_ready(guest,progress)
        if expected_body is not None and (code!=200 or body!=expected_body):
            raise ValueError('The guest response did not match the requested text.')
        if checks:
            from behavior_checks import verify_http
            verify_http(guest,checks,expect_json)
        if not expose:
            guest.close()
            return None
        if counter is not None:
            import json
            for method,path,expected in [('GET','count',counter),('POST','increment',counter+1),('POST','decrement',counter),('GET','count',counter)]:
                status,_,data=guest.get('/api/'+path,method)
                if status!=200 or json.loads(data)!={'count':expected}:raise ValueError('Counter verification failed.')
            progress('Verified server counter and restored the initial value')
        server=Server(('127.0.0.1',0),Handler)
    except BaseException:
        guest.close()
        raise
    server.done=threading.Event()
    site_preview.publish(server)
    try:
        with closing(http.client.HTTPConnection('127.0.0.1',server.server_port,timeout=12)) as conn:
            conn.request('GET',prefix+'/')
            response=conn.getresponse()
            data=response.read()
            if expected_body is not None and (response.status!=200 or data!=expected_body):raise ValueError("Loopback response mismatch.")
            if not 200<=response.status<300 or not data:raise ValueError('Loopback preview failed.')
    except BaseException:
        site_preview.stop(expected=server)
        raise
    threading.Thread(target=server.watch,daemon=True).start()
    return f'http://127.0.0.1:{server.server_port}{prefix}/'


def console_preview(files):
    """Serve an unambiguous constant-output Node entry point in a disposable snapshot."""
    import json
    if any(name.endswith(('.js','.cjs','.mjs','.ts')) and name not in ('index.js','index.test.js')
           for name in files):return
    try:
        package=json.loads(files.get('package.json',b'{}'))
        if not isinstance(package,dict) or package.get('main','index.js') not in ('index.js','./index.js'):return
        scripts=package.get('scripts',{})
        if not isinstance(scripts,dict) or scripts.get('start','node index.js') not in ('node index.js','node .'):return
        source=files.get('index.js',b'').decode().strip()
        match=re.fullmatch(r'console\.log\(\s*(".*")\s*\);?',source)
        if not match:return
        text=json.loads(match[1])
        if not isinstance(text,str) or not text or len(text)>4096:return
        body=text.encode()
    except (ValueError,RecursionError):
        return
    # No project code or log output is interpolated into executable source.
    script=b"""const http = require('node:http');
const body = require('node:fs').readFileSync(__dirname + '/output.txt');
http.createServer((req, res) => {
  res.writeHead(req.url === '/' ? 200 : 404, {'Content-Type':'text/plain'});
  res.end(req.url === '/' ? body : '');
}).listen(Number(process.env.PORT), '127.0.0.1');
"""
    return {'package.json':b'{}','index.js':script,'output.txt':body},body
