"""Opt-in public probes. Never register a client, sign in or run provider tools."""
import json
from pathlib import Path
import ssl
from urllib.parse import urlparse
import http.client

def request(url, body=None):
    parts=urlparse(url)
    assert parts.scheme=='https' and not parts.username
    conn=http.client.HTTPSConnection(parts.hostname,timeout=12,context=ssl.create_default_context())
    try:
        conn.request('GET' if body is None else 'POST',parts.path,body,
                     {'Accept':'application/json, text/event-stream','Content-Type':'application/json'})
        r=conn.getresponse()
        return r.status,r.getheader('WWW-Authenticate',''),r.read(200000)
    finally:
        conn.close()

def probe(entry):
    url=entry['address']
    base=url.rsplit('/',1)[0]
    status,_,data=request(base+'/.well-known/oauth-authorization-server')
    assert status==200,status
    oauth=json.loads(data)
    assert oauth['issuer'].rstrip('/')==base
    assert all(oauth[k].startswith(base+'/') for k in ['authorization_endpoint','token_endpoint','registration_endpoint'])
    assert 'S256' in oauth['code_challenge_methods_supported']
    assert 'none' in oauth['token_endpoint_auth_methods_supported']
    assert {'authorization_code','refresh_token'}<=set(oauth['grant_types_supported'])
    print(entry['name'],'public OAuth metadata OK',flush=True)
    body=json.dumps(dict(jsonrpc='2.0',id=1,method='initialize',params=dict(protocolVersion='2025-06-18',
        capabilities={},clientInfo=dict(name='Tackhammer',version='1'))))
    status,header,_=request(url,body)
    print(entry['name'],'initialize',status,'Bearer challenge',header.lower().startswith('bearer'))
    assert status==401 and header.lower().startswith('bearer')

if __name__=='__main__':
    failures=[]
    for entry in json.loads((Path(__file__).resolve().parents[1]/'mcp-registry.json').read_text())['servers']:
        if entry['id'] in ('kody','linear','notion','sentry'):
            try:probe(entry)
            except Exception as exc:failures.append((entry['name'],repr(exc)))
    assert not failures,failures
