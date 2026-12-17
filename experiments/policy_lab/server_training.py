"""Offline server triage adapter. Keep test paraphrases out of model selection."""
import json,os,random
from pathlib import Path
root=Path(os.environ['roles'])
dest=root/'server-ops'
dest.mkdir(parents=True,exist_ok=True)
cases={
'bind':('connection refused|loopback not reachable|listening on wrong interface|port mismatch|cannot connect to localhost|IPv6 only|unreachable listener|socket bound to wrong port|no listener on expected address|ignored PORT variable','refused on 127.0.0.1','only accepts connections on ::1'),
'busy':('address already in use|EADDRINUSE|port occupied|second instance cannot bind|duplicate listener|port conflict|socket in use|address taken|competing service on same port|failed to bind occupied port','another service owns port 8080','port taken by another process'),
'build':('missing dependency|compiler error|module not found|offline install failed|cannot find package|crate unavailable|compile failed|import cannot be resolved|failed to compile crate|missing lock file','dependency resolution fails','package absent from cache'),
'http':('404 at root|500 response|bad status code|wrong MIME type|route missing|HTTP 403|bad content type|blank HTML document|white screen after loading|GET returned empty HTML|page renders nothing|empty body on successful HTTP request|browser shows blank content|wrong response body','returns 503','GET gives a blank page'),
'health':('readiness timeout|slow startup|probe hanging|health check failed|request hangs|server times out|unresponsive process|deadline exceeded waiting for app|service never becomes healthy|probe timed out','startup takes too long','health endpoint never responds'),
'stop':('graceful shutdown|terminate cleanly|leaked process|stop server|drain requests|SIGTERM ignored|release listener|requests still active during termination|process remains after exit|cannot tear down service|orphaned child','process survives shutdown','close all connections on exit')}
for i,name in enumerate(('train','valid','test')):
    rows=[]
    rng=random.Random(904)
    for label,parts in cases.items():
        for runtime in ('Node.js','Golang','Rust','Go','Node','Cargo','JavaScript','local'):
            for symptom in parts[i].split('|'):
                for template in (['{} server: {}','Debug my {} web app, {}','VM preview of {}: {}','{} localhost service reports {}'] if not i else ['Why does my {} server fail? {}'] if i==1 else ['Troubleshoot {} in a VM — {}']):
                    q='Server diagnosis: '+template.format(runtime,symptom)
                    rows.append(json.dumps(dict(messages=[dict(role='user',content=q),dict(role='assistant',content=label)])))
    rng.shuffle(rows)
    if name=='test':
        frozen=Path(__file__).with_name('server_regression.ndjson').read_text().splitlines()
        assert sorted(rows)==sorted(frozen)
        rows=frozen
    (dest/(name+'.jsonl')).write_text('\n'.join(rows)+'\n')
cfg={'train': True, 'fine_tune_type': 'lora', 'num_layers': 8, 'lora_parameters': {'rank': 8, 'scale': 12.0, 'dropout': 0.0, 'keys': ['self_attn.q_proj', 'self_attn.v_proj', 'mlp.up_proj']}, 'batch_size': 4, 'iters': 240, 'learning_rate': 0.00012, 'max_seq_length': 72, 'mask_prompt': True, 'grad_checkpoint': True, 'steps_per_report': 8, 'steps_per_eval': 120, 'val_batches': 4, 'save_every': 240, 'seed': 904}
cfg.update(model=str(Path(os.environ['rt'])/'model-fast'),data=str(dest),adapter_path=str(dest/'adapter'))
(dest/'run.yaml').write_text(json.dumps(cfg))
