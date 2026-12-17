"""Distinct server triage requests. Do not use for fitting or selection."""
import json
from pathlib import Path
import os
import engine
from specialists import predict
cases={
'http':['My Express site is completely white even though the server answers 200','Our Go service responds with a 502 at /account','Rust backend sends text/plain for the CSS','The preview loads but only shows an empty document'],
'stop':['Node keeps running after I press Ctrl-C','How do I wait for in-flight HTTP calls before exiting?','Rust child process is still there after I close the app','Go http.Server should finish outstanding work when SIGTERM arrives'],
'health':['The load balancer keeps timing out checking /ready','Our server never reaches ready state','Local dev server accepts a socket and hangs forever','How can I tell when a slow web service has finished booting?'],
'build':['npm cannot resolve the import for express','cargo says no matching package named tokio found','go build fails with undefined symbol','The VM cannot fetch dependencies offline'],
'busy':['The address is already taken by my old development server','Port 3000 is in use by a different app','Another Node instance has claimed the socket','Go reports bind: address already in use'],
'bind':['Preview expects 8080 but Rust listens on 9000','The app accepts IPv6 connections but refuses IPv4','My Node listener is on the wrong network adapter','How do I get Go to listen on the port assigned by the VM?']}
engine.HOME=Path(os.environ['rt'])
rows=[]
for expected,qs in cases.items():
    for q in qs:
        actual=predict('server-ops','Server diagnosis: '+q,engine.resident,engine.HOME)
        rows.append(dict(expected=expected,actual=actual,question=q))
        if expected!=actual:print(rows[-1])
print('Fresh checks',sum(r['expected']==r['actual'] for r in rows),len(rows))
(Path(os.environ['roles'])/'server-ops/holdout.json').write_text(json.dumps(rows,indent=2))
