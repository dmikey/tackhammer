"""One expiring loopback preview. Serve only an immutable snapshot, never a folder."""
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import http.client
import secrets
import threading

_current = None
_guard = threading.RLock()


def stop(expected=None):
    global _current
    with _guard:
        if not _current or (expected is not None and _current[0] is not expected):return
        server, timer = _current
        _current = None
    timer.cancel()
    server.shutdown()
    server.server_close()


def serve(data, *, scripts=()):
    global _current
    stop()
    path = '/'+secrets.token_hex(16)+'/index.html'

    policy = "default-src 'none'; style-src 'unsafe-inline'; img-src data:; sandbox"
    if scripts:
        import base64, hashlib
        hashes = [base64.b64encode(hashlib.sha256(script).digest()).decode() for script in scripts]
        policy += " allow-scripts; script-src " + ' '.join("'sha256-"+digest+"'" for digest in hashes)

    class Handler(BaseHTTPRequestHandler):
        def log_message(self,*args): pass
        def do_GET(self):
            if self.path!=path or self.headers.get('Host')!=f'127.0.0.1:{self.server.server_port}':
                self.send_error(404)
                return
            self.send_response(200)
            self.send_header('Content-Type','text/html; charset=utf-8')
            self.send_header('Content-Length',str(len(data)))
            self.send_header('Cache-Control','no-store')
            self.send_header('Content-Security-Policy',policy)
            self.end_headers()
            self.wfile.write(data)
    server = ThreadingHTTPServer(('127.0.0.1',0),Handler)
    publish(server)
    conn = http.client.HTTPConnection('127.0.0.1',server.server_port,timeout=4)
    try:
        conn.request('GET',path)
        response = conn.getresponse()
        if response.status!=200 or response.read()!=data:
            raise ValueError('The preview did not match index.html.')
    except Exception:
        stop()
        raise
    finally:
        conn.close()
    return f'http://127.0.0.1:{server.server_port}'+path


def publish(server):
    global _current
    threading.Thread(target=server.serve_forever,daemon=True).start()
    timer = threading.Timer(600,lambda: stop(expected=server))
    timer.daemon = True
    with _guard:
        old=_current
        _current = server,timer
        timer.start()
    if old:
        old[1].cancel()
        old[0].shutdown()
        old[0].server_close()
