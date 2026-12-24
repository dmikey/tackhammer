"""Local full-stack playbooks and supervised examples. Never grant permissions."""
import re

# Each row pairs a concrete failure with a repair principle and an observable check.
CASES = [
("JavaScript","commonjs module.exports require nodejs node.js cli argv parser undefined","CLI crashes without arguments","Check argv before parsing and handle null before reading properties. Keep parsing pure and export the exact names the entry imports.","Exercise empty, invalid and valid input in separate processes. Check stdout and exit status."),
("JavaScript","javascript esm import require package.json cjs mjs","Module loads in tests but fails under Node","Check package type and file extensions. Align default and named imports with the actual exports. Isolate side effects behind the entry point.","Import the library in a fresh process and run the packaged entry."),
("TypeScript","typescript tsconfig discriminated union strict unknown variants states","An API change passed type checking and broke the UI","Parse unknown data at the boundary. Model success and failure as a discriminated union and exhaust variants with never.","Run tsc --noEmit and test malformed payloads and every discriminant."),
("React","react useeffect fetch race stale search hook rerender usestate jsx tsx","An older fetch overwrites a newer result","Key reads by identity. Abort obsolete requests in effect cleanup and ignore stale completions. Derive display state from one source.","Resolve two requests in reverse order and unmount during loading."),
("React","react hydration nextjs suspense next.js","Hydration mismatch after a refresh","Keep the first render deterministic. Pass serializable server data and isolate browser-only effects behind a small client boundary.","Reload with differing locales and verify console and keyboard navigation."),
("TanStack","tanstack query queryclient usequery usemutation invalidatequeries","Cached lists show another tenant after switching accounts","Include tenant, filters and cursor in query keys. Clear private caches on logout. Enforce access on the server.","Switch accounts with cached pages and test denied reads."),
("TanStack","tanstack mutation optimistic onmutate rollback react-query","An optimistic update loses concurrent edits","Cancel conflicting reads, snapshot the affected key, apply immutable updates and roll back only the failed change. Revalidate after settling.","Simulate overlapping mutations with one rejected response."),
("Design","shadcn radix dialog popover tailwind focus","A modal cannot be dismissed by keyboard","Compose existing primitives with accessible titles, descriptions and focus restoration. Keep visible focus and responsive spacing.","Test Tab, Escape, trigger focus and narrow layouts at high zoom."),
("Design","layout typography responsive css grid tailwind dashboard","The dashboard overflows on small screens","Prioritize the main task, use a consistent type and spacing scale, minmax(0,1fr) tracks and local scrolling for wide tables.","Test long labels, empty and error states, reduced motion and phone widths."),
("Node","nodejs node.js inspector event loop latency perf_hooks","Tail latency spikes under parallel requests","Reproduce at fixed concurrency. Correlate event loop delay with CPU profiles and downstream spans. Bound CPU work or move it to a worker pool.","Compare p50, p95, throughput, memory and errors under identical load."),
("Node","nodejs node.js heap memory leak listener garbage collection","Memory keeps growing after requests finish","Track heap, external buffers and RSS separately. Compare retained objects after repeated workloads. Release listeners and timers on close.","Repeat load and idle cycles and check for a stable retained baseline."),
("Node","nodejs node.js stream backpressure pipeline writable","Large uploads exhaust memory","Use stream.pipeline with byte limits and cancellation. Respect backpressure and remove incomplete temporary files on failure.","Throttle the destination, abort midway and check RSS and cleanup."),
("API","fastify express nodejs rest endpoint schema","Retries create duplicate records","Validate inputs, authorize the resource and scope an idempotency key to the principal. Persist the result atomically with the write.","Retry after a simulated lost response and verify a single committed record."),
("SQL","sql postgres postgresql mysql explain index query plan","A filtered list is slow on later pages","Inspect the query plan and cardinality. Match a composite index to equality filters and stable ordering. Use keyset pagination with a unique tie breaker.","Check representative plans, duplicate sort values and write overhead."),
("SQL","sql migration transaction database schema rollout","A schema change breaks older workers","Expand with compatible columns, backfill in resumable batches, switch readers and retire old fields only after rollback windows close.","Test mixed versions and interrupted backfills on a copy."),
("MongoDB","mongo mongodb mongoose aggregation compound index","A tenant collection scan grows with traffic","Scope filters to the tenant. Match a compound index to filter and sort, project only required fields and bound arrays.","Compare executionStats documents examined to returned and verify tenant isolation."),
("Docker","docker dockerfile container compose buildkit","The image builds but fails at runtime","Use a multi-stage build, lockfile install, non-root runtime and explicit entry point. Keep secrets outside layers. Bind the intended interface.","Run the final image with minimal permissions and test readiness and SIGTERM."),
("AWS","aws lambda sqs visibility timeout dlq","A queue consumer repeats work after timeouts","Design for repeated delivery, persist deduplication keys, align visibility with processing time and bound retries with a dead-letter queue.","Replay a fixture twice and verify one effect and observable failed messages."),
("AWS","aws ecs fargate alb load balancer health checks","A deployment stalls at readiness","Trace listener, target group, container port, health path and startup grace. Keep task and execution roles separate.","Inspect health events and rehearse rollback with a staging revision."),
("GCP","gcp cloud run google cloud cloudrun","A container passes locally but the revision never serves","Listen on the injected PORT and expected interface. Check startup logs, service identity and downstream pool limits under concurrency.","Smoke test a tagged revision before moving traffic and retain a rollback target."),
("DevOps","devops ci cd deploy pipeline canary rollback","A release regresses production latency","Promote one immutable artifact. Define health thresholds and a rollback target. Separate deployment credentials from build jobs.","Rehearse a failed canary in staging and verify rollback and alert delivery."),
("Arch","pacman archlinux arch linux keyring mirrorlist","Packages conflict during an Arch upgrade","Inspect package ownership, mirror sync, keyring and repository state. Plan a full supported upgrade with a recovery snapshot. Preserve signature checks.","Verify installed versions and service health in a disposable guest first."),
("AppleVM","applevm applevms apple virtualization virtualisation vzvirtualmachine virtio macos vm","A service inside the Apple VM cannot be reached","Distinguish guest loopback from host loopback. Check guest architecture, listener, virtual network and explicit forwarding. Minimize shared paths.","Probe inside the guest then the host mapping and verify teardown closes it."),
("SecOps","secops iam least privilege credentials secrets audit","A service has excessive privileges","Inventory required operations against audit logs. Scope identities to resources and keep credentials in a managed secret store. Redact sensitive logs.","Test permitted and denied operations with synthetic identities in staging."),
("SecOps","secops dependency sbom supply chain provenance signature","A build includes an unreviewed dependency","Review the lockfile diff, inventory transitive dependencies and verify signed provenance. Pin a supported version and isolate build permissions.","Rebuild from a clean checkout and compare the dependency inventory."),
("Architecture","architecture system design mermaid flowchart diagram","A full stack design lacks clear service boundaries","Describe the critical user flow, data ownership, trust boundaries, failure modes and scaling assumptions. Prefer a modular service until independent scaling is justified.","Include a fenced mermaid flowchart with stable IDs and labeled edges. Trace one failure and its recovery."),
("Architecture","mermaid sequence diagram sequencediagram distributed tracing","Async work is difficult to trace","Show caller, API, durable store and worker in a fenced mermaid sequenceDiagram. Mark acceptance separately from completion and show retry semantics.","Trace a lost acknowledgement and confirm duplicate delivery is harmless."),
]
def guidance(text,relative='',source=''):
    def words(s):
        return set(re.findall(r'[a-z0-9]+(?:[.-][a-z0-9]+)*',s.lower()))
    query=words(text[:1800])
    if 'node' in query:query.add('nodejs')
    context=words(source[:1200]+' '+relative.replace('.',' '))
    ranked=[]
    for domain,terms,issue,action,check in CASES:
        cues=words(terms)
        hits=query & cues
        if not hits and not (context & cues and query & words(issue)):continue
        score=3*len(hits)+len(context & cues)+2*len(query & (words(issue)-cues-set('a an the is in with after and on to'.split())))
        # A technology name alone doesn't identify a failure mode.
        if len(hits)<2 and score<5 and not hits.intersection({'mermaid','sequencediagram','flowchart'}):continue
        if hits <= {'apple','google','cloud','run','linux','system','design','node','nodejs'} and not (
            {'cloud','run'} <= hits or {'system','design'} <= hits or score>6
        ):continue
        ranked.append((score,domain,action,check))
    ranked.sort(key=lambda row:-row[0])
    return '\n'.join(f'{d}: {a} {c}' for score,d,a,c in ranked[:2] if score>=max(3,ranked[0][0]*0.65))

if __name__=='__main__':
    import json,sys,random,pathlib
    path=pathlib.Path(sys.argv[1])
    path.mkdir(parents=True,exist_ok=True)
    rng=random.Random(17)
    for split,rows in [('train',[row for i,row in enumerate(CASES) if i not in (4,10,18)]),('valid',[CASES[i] for i in (4,10,18)])]:
        examples=[]
        for domain,terms,issue,action,check in rows:
            for prefix in (['Diagnose','Review this incident','Plan a minimal fix for','Investigate'] if split=='train' else ['How would you resolve','Troubleshoot']):
                for what,answer in [('Give a repair and verification plan.',action+' '+check),('How do we verify the fix?',check),('Suggest a minimal correction.',action)]:
                    examples.append(dict(messages=[dict(role='user',content=f'{prefix} ({domain}): {issue}. {what}'),dict(role='assistant',content=answer)]))
        rng.shuffle(examples)
        (path/(split+'.jsonl')).write_text(''.join(json.dumps(row)+'\n' for row in examples))
