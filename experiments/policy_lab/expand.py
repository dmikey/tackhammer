"""Second pass with retention examples and more varied repair operations."""
import json
from pathlib import Path
import random
import sys

from adapter_curriculum import TASKS, NAMES, samples

# Keep the previous test wording and all its holdout operations out of training.
EXTRA = {
'coding': [
('Keep all values except None','Preserve falsy entries other than None','return list(filter(bool, {x}))','return [v for v in {x} if v is not None]'),
('Avoid a default mutable argument','Use a None sentinel for the optional list','def parse({x}=[]):','def parse({x}=None):'),
('Split only once on equals','Keep additional equals signs in the value','return {x}.split("=")','return {x}.split("=", 1)'),
('Return zero for a missing count','Default the absent count key to zero','return {x}["count"]','return {x}.get("count", 0)'),
('Find the largest value or None if empty','Handle empty input by returning None','return max({x})','return max({x}, default=None)'),
('Match the entire string','Reject trailing unmatched characters','return re.match(pattern, {x})','return re.fullmatch(pattern, {x})'),
('Avoid truncation when lists differ in length','Raise on unequal iterator lengths','return zip({x}, other)','return zip({x}, other, strict=True)'),
('Remove the exact prefix only','Drop at most one leading api/','return {x}.lstrip("api/")','return {x}.removeprefix("api/")'),
('Make an independent deep copy','Avoid sharing nested lists','return {x}.copy()','return copy.deepcopy({x})'),
('Preserve order when dropping duplicate strings','Keep the first occurrence of each string','return sorted(set({x}))','return list(dict.fromkeys({x}))'),
('Sort descending without mutating','Return a descending sorted copy','return {x}.sort(reverse=True)','return sorted({x}, reverse=True)'),
('Await the coroutine result','Resolve the async call before returning','return {x}()','return await {x}()')],
'bash': [
('Test for a regular file','Check that this is a file rather than a directory','[[ -d "${x}" ]]','[[ -f "${x}" ]]'),
('Preserve array boundaries','Pass each array item as one argument','run "${{{x}[*]}}"','run "${{{x}[@]}}"'),
('Exit if the pipeline fails','Propagate failures of earlier pipeline stages','set -e # {x}','set -eo pipefail # {x}'),
('Default unset or empty values to local','Use local when missing or blank','mode="${x}"','mode="${{{x}:-local}}"'),
('Match literal strings','Disable regex interpretation of this pattern','grep "${x}" input','grep -F -- "${x}" input'),
('Use numeric equality','Compare the integer numerically','[[ ${x} == {k} ]]','[[ ${x} -eq {k} ]]'),
('Write the warning to stderr','Send diagnostics to the error stream','echo "{x}"','echo "{x}" >&2'),
('Capture output using modern substitution','Replace legacy backticks','value=`{x}`','value=$({x})')],
'docker': [
('Install without recommended extras','Omit optional recommended packages','RUN apt-get install -y {x}','RUN apt-get install -y --no-install-recommends {x}'),
('Assign copied files to app','Set app ownership at copy time','COPY {x} /app/','COPY --chown=app:app {x} /app/'),
('Exclude the directory from build context','Ignore this directory in .dockerignore','!{x}/','{x}/'),
('Declare a build argument only','Keep this setting build-time only','ENV NAME={x}','ARG NAME={x}'),
('Name the build stage','Assign alias build to this stage','FROM {x}:1','FROM {x}:1 AS build'),
('Use the production dependency subset','Skip npm development packages','RUN npm ci --prefix {x}','RUN npm ci --omit=dev --prefix {x}'),
('Keep the environment value with spaces','Quote the full label value','ENV TITLE={x} app','ENV TITLE="{x} app"'),
('Pin the base tag to 1.2','Select image version 1.2','FROM {x}:latest','FROM {x}:1.2')],
'devops': [
('Render the chart locally','Preview Helm manifests without deploying','helm install {x} .','helm template {x} .'),
('Verify module checksums','Check downloaded Go modules','go mod download # {x}','go mod verify # {x}'),
('Require the existing lockfile','Disallow Rust dependency resolution changes','cargo build -p {x}','cargo build --locked -p {x}'),
('Run tests using the race detector','Enable Go race checks','go test ./{x}/...','go test -race ./{x}/...'),
('Check staged changes only','Show the index diff for this path','git diff -- {x}','git diff --cached -- {x}'),
('Validate Terraform configuration','Check Terraform syntax and consistency','terraform -chdir={x} plan','terraform -chdir={x} validate'),
('Show resource differences','Preview Kubernetes changes as a diff','kubectl apply -f {x}.yaml','kubectl diff -f {x}.yaml'),
('Build without using cache','Bypass Docker build cache','docker build -t {x} .','docker build --no-cache -t {x} .')],
'sre': [
('Show pod events and details','Describe this pod for diagnosis','kubectl get pod {x}','kubectl describe pod {x}'),
('Follow the log stream','Keep watching this pod output','kubectl logs {x}','kubectl logs -f {x}'),
('Display pod resource usage','Inspect current pod CPU and memory','kubectl get pod {x}','kubectl top pod {x}'),
('Bound the request to {n} seconds','Limit overall curl duration to {n} seconds','curl {x}','curl --max-time {n} {x}'),
('Read logs for the last hour','Limit this unit journal to one hour','journalctl -u {x}','journalctl -u {x} --since "1 hour ago"'),
('Measure the counter increase over one hour','Report total events in the last hour','{x}_total','increase({x}_total[1h])'),
('Count counter resets over one hour','Find restarts from the counter in the last hour','{x}_total','resets({x}_total[1h])'),
('Show namespace-specific events','List events only for namespace {x}','kubectl get events','kubectl get events -n {x}')],
}


def expanded(domain, split):
    rows = samples(domain,split)
    for j,(goal,valid,old,new) in enumerate(EXTRA[domain]):
        for i,x in enumerate(NAMES if split=='train' else ['crane','oak']):
            fields=dict(x=x,k=11+i,n=2+i)
            task = goal if split=='train' else valid
            prompt=f'Repair one {domain} line. Output only the corrected line.\nTask: {task}\nSource: {old}'
            rows.append(dict(messages=[dict(role='user',content=prompt.format(**fields)),
                                       dict(role='assistant',content=new.format(**fields))]))
    random.Random(403).shuffle(rows)
    return rows


def prepare(old,root):
    root.mkdir(exist_ok=False)
    (root/'base.sha256').write_bytes((old/'base.sha256').read_bytes())
    for d in TASKS:
        dest=root/d
        dest.mkdir()
        for split in ('train','valid'):
            rows=expanded(d,split)
            (dest/(split+'.jsonl')).write_text(''.join(json.dumps(r)+'\n' for r in rows))
        cfg=json.loads((old/d/'run.yaml').read_text())
        cfg.update(data=str(dest),adapter_path=str(dest/'adapter'),learning_rate=.000075,
                   iters=len(expanded(d,'train'))//2,seed=403,
                   resume_adapter_file=str(old/d/'adapter'/'adapters.safetensors'))
        (dest/'run.yaml').write_text(json.dumps(cfg))


if __name__=='__main__':
    prepare(*map(Path,sys.argv[1:]))
