"""Offline generated one-line edit exercises. No repository or benchmark inputs."""
import hashlib
import json
from pathlib import Path
import random
import sys

# Each family has an independent validation instruction and unseen operands.
TASKS = {
'bash': [
('Preserve spaces in the file name','Pass the path as a single argument','cat ${x}','cat -- "${x}"'),
('Read a line without consuming backslashes','Keep literal escape characters and whitespace','read {x}','IFS= read -r {x}'),
('Preserve each script argument separately','Forward arguments intact to this program','{x} $*','{x} "$@"'),
('Print a value without interpreting it as a format string','Write the variable followed by a newline literally','printf "${x}"',"""printf '%s\\n' "${x}" """.strip()),
('Use arithmetic expansion to increment the counter','Add one numerically instead of appending a string','{x}=${x}+1','{x}=$(({x} + 1))'),
('Stop the script if changing directory fails','Exit with status 1 when the requested directory is inaccessible','cd "${x}"','cd -- "${x}" || exit 1'),
('Only run the second command on success','Skip the follow-up command if the first exits nonzero','{x} ; verify_{x}','{x} && verify_{x}'),
('Redirect stderr as well as stdout to the log','Capture both output streams in this log','{x} > {x}.log','{x} > {x}.log 2>&1'),
],
'docker': [
('Switch to the stage based on the slim tag','Use the slim variant for the final image','FROM python:3.{n} AS {x}','FROM python:3.{n}-slim AS {x}'),
('Use the exec form of CMD','Run the binary directly without a command shell','CMD /opt/{x} serve','CMD ["/opt/{x}", "serve"]'),
('Copy the binary from the build stage','Use the artifact from the stage named build','COPY /out/{x} /bin/{x}','COPY --from=build /out/{x} /bin/{x}'),
('Set the working directory for subsequent layers','Persist this directory across build instructions','RUN cd /opt/{x}','WORKDIR /opt/{x}'),
('Persist the variable at runtime','Make the environment value available in the running container','RUN export APP={x}','ENV APP={x}'),
('Run the process as the existing application account {x}','Drop runtime privileges to the named user {x}','USER root # {x}','USER {x}'),
('Avoid storing the pip cache in this layer','Do not retain downloaded wheels in the resulting image','RUN pip install {x}','RUN pip install --no-cache-dir {x}'),
('Copy local files without archive expansion','Transfer the local directory using the plain copy directive','ADD {x}/ /app/','COPY {x}/ /app/'),
],
'devops': [
('Install exactly the locked npm dependencies','Use a clean reproducible npm install from the lockfile','npm install --prefix {x}','npm ci --prefix {x}'),
('Preview the infrastructure changes','Show the Terraform plan without applying it','terraform -chdir={x} apply','terraform -chdir={x} plan'),
('Wait for the deployment rollout','Observe rollout completion for this deployment','kubectl get deployment/{x}','kubectl rollout status deployment/{x}'),
('Validate the manifest locally without persisting changes','Use a client-side dry run for the manifest','kubectl apply -f {x}.yaml','kubectl apply --dry-run=client -f {x}.yaml'),
('Check formatting without modifying files','Fail if Terraform formatting is needed without writing','terraform fmt {x}','terraform fmt -check {x}'),
('Check the chart for lint errors','Validate Helm chart conventions without rendering','helm template {x}','helm lint {x}'),
('Use a module-scoped pytest invocation','Use the current Python interpreter for the test runner','pytest tests/test_{x}.py','python -m pytest tests/test_{x}.py'),
('Disable dependencies when starting this service','Start just this compose service with no linked services','docker compose up {x}','docker compose up --no-deps {x}'),
],
'sre': [
('Limit the log query to the last {k} lines','Show only the newest {k} entries for this pod','kubectl logs {x}','kubectl logs --tail={k} {x}'),
('Show the previous container logs','Retrieve output from the last terminated container','kubectl logs {x}','kubectl logs --previous {x}'),
('Use a five minute per-second rate for this counter','Calculate events per second over the previous five minutes','{x}_total','rate({x}_total[5m])'),
('Set the HTTP timeout to {n} seconds','Bound the client request to {n} seconds','requests.get({x})','requests.get({x}, timeout={n})'),
('Use a monotonic clock for elapsed time','Prevent clock adjustments from affecting this timer','{x} = time.time()','{x} = time.monotonic()'),
('Keep at most {k} measurements in the deque','Bound this in-memory sample queue to {k} entries','{x} = deque()','{x} = deque(maxlen={k})'),
('Detect missing series','Report 1 when this metric does not exist','{x}_up','absent({x}_up)'),
('Count errors by service','Aggregate this metric separately for each service label','sum({x}_errors)','sum by (service) ({x}_errors)'),
],
'coding': [
('Preserve insertion order while deduplicating','Remove duplicates without changing the order','return list(set({x}))','return list(dict.fromkeys({x}))'),
('Ignore case using Unicode case folding','Normalize case for multilingual matching','return {x}.lower()','return {x}.casefold()'),
('Avoid changing the input list when sorting','Return a new sorted sequence','return {x}.sort()','return sorted({x})'),
('Use a shallow copy for the snapshot','Prevent later mutation from affecting this list snapshot','snapshot = {x}','snapshot = {x}.copy()'),
('Include the final integer in the range','Make the upper endpoint inclusive','return range({x})','return range({x} + 1)'),
('Handle only invalid numeric values','Narrow the handler to ValueError','except Exception as {x}:','except ValueError as {x}:'),
('Materialize an immutable tuple','Return an immutable sequence','return list({x})','return tuple({x})'),
('Use integer floor division','Keep the result integral and round down','return {x} / {n}','return {x} // {n}'),
]}
NAMES = ('client jobs stage runner config items result payload reader counter report metric events samples limit cache').split()
EVAL = ('harbor lantern orchard quartz').split()


def samples(domain, split):
    rows=[]
    names=NAMES if split=='train' else (['crane','oak'] if split=='valid' else EVAL)
    for j,family in enumerate(TASKS[domain]):
        for i,x in enumerate(names):
            fields=dict(x=x,n=10+(i+j)%5,k=21+i*5+j)
            goal,source,answer=[family[k].format(**fields) for k in (int(split!='train'),2,3)]
            prompt=f'Repair one {domain} line. Output only the corrected line.\nTask: {goal}\nSource: {source}'
            rows.append(dict(messages=[dict(role='user',content=prompt),dict(role='assistant',content=answer)]))
    random.Random(732).shuffle(rows)
    return rows


if __name__=='__main__':
    root,model=map(Path,sys.argv[1:])
    root.mkdir(exist_ok=False)
    with (model/'model.safetensors').open('rb') as f:
        digest=hashlib.file_digest(f,'sha256').hexdigest()
    (root/'base.sha256').write_text(digest)
    for domain in TASKS:
        directory=root/domain
        directory.mkdir()
        for split in ('train','valid','test'):
            data=samples(domain,split)
            (directory/(split+'.jsonl')).write_text(''.join(json.dumps(x)+'\n' for x in data))
        config=dict(model=str(model),data=str(directory),train=True,fine_tune_type='lora',num_layers=8,
            lora_parameters=dict(rank=8,scale=16.0,dropout=0.0,keys=['self_attn.q_proj','self_attn.v_proj','mlp.up_proj']),
            batch_size=2,iters=64,learning_rate=.00012,max_seq_length=128,mask_prompt=True,grad_checkpoint=True,
            steps_per_report=16,steps_per_eval=64,val_batches=4,save_every=64,seed=42,adapter_path=str(directory/'adapter'))
        (directory/'run.yaml').write_text(json.dumps(config))
