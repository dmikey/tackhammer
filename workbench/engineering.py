"""Turn direct engineering requests into bounded, reviewable work."""
from pathlib import Path
import re
import tempfile

import workspace

ACTION = re.compile(
    r"^(?:(?:can|could|would|will) you |please |let['’]s |go ahead and |i (?:want|need) you to )*"
    r"(?P<verb>fix|repair|implement|refactor|rewrite|change|update|edit|modify|replace|set|add|"
    r"write|create|generate|build|make|scaffold|improve|optimize|rename|remove|port)\s+", re.I)
FILE = re.compile(r'(?<![\w/.-])([\w@+-][\w./@+-]*\.[a-zA-Z]{1,8})\b')
CODE = re.compile(r'\b(?:bug|function|class|method|module|api|endpoint|script|cli|app|project|component|'
                  r'code|test|tests|file|website|page|readme|implementation|parser|handler|route|'
                  r'python|javascript|typescript|rust|react|nodejs|ruby|html|css|swift|server)\b', re.I)


def edit(request, progress, ask, provider, context):
    text = request['instruction'].strip()
    action = ACTION.match(text)
    if not action or re.search(r"\b(?:do not|don['’]t|never|explain only|without editing|example only|tutorial|plan only)\b", text, re.I):
        return
    paths = list(dict.fromkeys(p for p in FILE.findall(text) if Path(p).suffix.lower() in workspace.EXTENSIONS))
    verb = action['verb'].lower()
    if not paths and not CODE.search(text) and verb not in ('refactor','implement','repair','fix'):
        return
    def note(message, **extra):
        return dict(answer=message, route='Project agent', **extra)
    if not request.get('root'):
        return note('Choose a folder to inspect and prepare changes.', need_project=True)
    root = Path(request['root']).resolve(strict=True)
    progress('Inspecting workspace for edit targets')
    if (root/'.git').exists():
        status = workspace.tools(root,'/status')
        progress('Git status · '+str(max(0,len(status.splitlines())-1))+' entries')
    site = None
    if verb in ('fix','repair') and ('File "' in text or '+++ b/' in text):
        from repair_context import explicit_location
        try:
            allowed = (root/p for p in workspace.source_paths(root) if p.endswith('.py')
                       and not any(part in workspace.EXCLUDE for part in Path(p).parts))
            site = explicit_location(root,text,allowed)
        except (OSError,ValueError):
            site = None
        if site and (not paths or all(p==site[0] or site[0].endswith('/'+p) for p in paths)):
            paths = [site[0]]
            progress('Matched project source · '+site[0])
    targets = []
    create = verb in ('write','create','generate','build','make','scaffold','add')
    for name in paths:
        if any(part.startswith('.') or part in workspace.EXCLUDE for part in Path(name).parts):
            return note('Choose a regular project source file.')
        if (root/name).is_file():
            targets.append(name)
        else:
            matches = [p for p in workspace.source_paths(root) if p.endswith('/'+name)]
            if not matches and create and len(paths)==1:
                return new_file(root,name,text,request,progress,ask,provider)
            targets.extend(matches)
    cycle = None
    if not paths and verb in ('fix','repair') and 'RecursionError' in text:
        cycle = diagnose_recursion(root,text,request,progress,ask)
    if not paths:
        progress('Ranking project symbols and code')
        if cycle:
            site = cycle[:2]
        elif verb in ('fix','repair'):
            from repair_context import operator_sites, notation_sites, layout_sites, grouping_sites
            def paths_in_project():
                return (root/p for p in workspace.source_paths(root) if p.endswith('.py'))
            if not request.get('handoffs') and request.get('mode','Automatic')=='Automatic':
                from swe.recovery import coordinated_sources
                anchors=coordinated_sources(root,text,(p for p in paths_in_project()
                    if not set(p.relative_to(root).parts).intersection(workspace.EXCLUDE)))
                if anchors:
                    return joint_edit(root,list(anchors),text,request,progress,ask,anchors=anchors)
            sites = (grouping_sites(root,text,paths_in_project()) or operator_sites(root,text,paths_in_project()) or notation_sites(root,text)
                     or layout_sites(root,text,paths_in_project()))
            if len(sites)==1:
                site = sites[0]
            elif not sites:
                from swe.focus import grounded_site
                site=grounded_site(root,text,(p for p in paths_in_project()
                    if p.resolve()==p and p.is_file() and p.stat().st_size<=128000
                    and not any(part in workspace.EXCLUDE or part.startswith(('.', 'test'))
                                for part in p.relative_to(root).parts)))
            if site:
                progress('Found implementation in '+site[0])
        targets = [site[0]] if site else list(dict.fromkeys(hit['path'] for hit in context(request)))
    if not targets:
        return note('I couldn’t identify an editable source. Name the file to create or change, or attach it with +.')
    if (verb in ('fix','repair') and 2<=len(paths)<=4 and targets==paths
            and all(name.endswith('.py') for name in paths)
            and re.search(r'\b(?:both|together|across|all|and)\b',text,re.I)
            and not request.get('handoffs') and request.get('mode','Automatic') in ('Automatic','4B local','0.6B local')):
        return joint_edit(root,paths,text,request,progress,ask)
    if len(targets)>1:
        if not request.get('_interactive'):
            return note('Choose a file to edit first.\n'+'\n'.join(targets[:5]))
        selected = ask('Which file should I edit first?',targets[:5],source='Project agent',free=False)
        if selected not in targets[:5]: return note('Edit skipped.')
    else:
        selected = targets[0]
    focused_python = selected.endswith('.py') and verb in ('fix','repair')
    source = workspace.read(root,selected,128000 if focused_python else 16000)
    instruction = text[action.start('verb'):].rstrip('?.')
    if len(paths)==1:
        instruction = re.sub(r'\s+(?:in|inside|within)\s+[`"]?'+re.escape(paths[0])+r'[`"]?$','',instruction,flags=re.I)
    from plan_review import check as review_step
    review_step('Plan · edit '+selected+' with mini-SWE, validate and show the diff')
    progress('Plan · edit '+selected+' with mini-SWE, validate and show the diff')
    if use_focused(selected,source,instruction,request):
        suggestion = cycle[2] if cycle and cycle[3]==source else None
        if not suggestion and not paths and selected.endswith('.py') and len(targets)==1:
            from repair_context import inherited_layout
            try:
                parent = inherited_layout(root,selected,source,instruction)
                if parent:
                    parent_path,proposal = parent
                    parent_source = workspace.read(root,parent_path,16000)
                    selected,source,suggestion = parent_path,parent_source,proposal
                    progress('Found inherited class layout in '+selected)
            except (OSError,SyntaxError):
                progress('Could not inspect inherited class layout')
        return focused_edit(root,selected,source,instruction,request,progress,ask,suggestion=suggestion,site=site)
    from mini_bridge import run
    result = run(dict(root=str(root),relative=selected,mode=request.get('mode','Automatic'),instruction=instruction),
                 lambda *args:provider(*args,root=str(root),handoffs=request.get('handoffs')))
    progress(result['validation'])
    result['answer'] = f"Prepared a patch for `{selected}`. {result['validation']} passed. Review it before applying."
    return result


def draft_file(root,name,text,request,progress,provider):
    from mini_bridge import run
    if (root/name).resolve()!=root/name or (root/name).exists():
        raise ValueError('Choose an unused, direct project path.')
    from plan_review import check as review_step
    review_step('Plan · generate '+name+' in scratch space and validate it before saving')
    progress('Plan · generate '+name+' in scratch space and validate it before saving')
    with tempfile.TemporaryDirectory() as scratch:
        path = Path(scratch)/name
        path.parent.mkdir(parents=True,exist_ok=True)
        path.touch()
        result = run(dict(root=scratch,relative=name,mode='4B local',instruction=text),
                     lambda *args:provider(*args,root=str(root),handoffs=request.get('handoffs')))
    return result['candidate']


def new_file(root,name,text,request,progress,ask,provider):
    from project_agent import create
    candidate = draft_file(root,name,text,request,progress,provider)
    mode = request.get('permissions')
    approved = mode=='Auto' or (mode=='Ask first' and request.get('_interactive') and
        ask('Save new file '+name+'?\n'+candidate[:1800],['Save','Cancel'],source='Project agent',free=False)=='Save')
    if approved:
        create(root,{name:candidate.encode()})
        progress('Created '+name)
    return dict(answer=('Created' if approved else 'Preview only · did not save')+' `'+name+'`.\n\n```'+Path(name).suffix[1:]+'\n'+candidate+'\n```',
                route='mini-SWE · new file', outputs=[name] if approved else [],created=[name] if approved else [])


class VerificationFailure(ValueError):
    """Only an actual test failure can start another joint attempt."""

def offline_test(root, selected, request, progress, ask, *, group=None, issue="", reproduction=None):
    """One permission decision for repeated offline checks of the same file."""
    from project_agent import project_files, snapshot
    import tool_guest
    language = {'.py':'python','.js':'javascript','.mjs':'javascript','.rs':'rust',
                '.go':'go','.ex':'elixir','.exs':'elixir','.rb':'ruby'}.get(Path(selected).suffix)
    scope = ', '.join(group) if group else selected
    mode = request.get('permissions')
    if not language or mode not in ('Auto','Allow offline checks','Ask first'):
        return
    if not tool_guest.manifest(language).is_file():
        progress('Tests skipped · '+language+' is not cached')
        return
    if mode == 'Ask first' and (not request.get('_interactive') or ask(
            f'Run {language} tests on proposed edits to {scope} in an offline VM until this repair ends?',
            ['Run tests','Skip'],source='Project agent',free=False) != 'Run tests'):
        return
    try:
        files = project_files(root)
    except ValueError as exc:
        progress('Tests skipped · '+str(exc))
        return
    has_tests = any(
            re.search(r'(^|/)(tests?|spec)/|(^|/)test_|[._](test|spec)\.|_test\.',name)
            or name in ('Cargo.toml','mix.exs') for name in files)
    if selected not in files:
        return
    from repair_reproduction import extract,script,receipt,reproduced,observation
    code=extract(issue) if language=='python' else None
    if not has_tests and not code:
        return
    baseline=None
    probe_name='.tackhammer_repro.py'
    def probe(project):
        _,output=tool_guest.run('python','reproduce',snapshot({
            **project,probe_name:script(code).encode()}),progress,network=False)
        return receipt(output)
    if code and probe_name not in files and not (root/probe_name).exists():
        try:
            result=probe(files)
            if reproduced(result,issue):
                baseline=result
                progress('Reproduced the issue in the offline VM')
                if reproduction is not None:
                    reproduction.append(observation(result))
        except (OSError,RuntimeError,ValueError):
            progress('Issue example could not run in the offline VM')
    if not has_tests and baseline is None:
        return

    from repair_feedback import diagnostic, proposal_id
    rejected = {}
    originals = {name:files[name] for name in (group or [selected]) if name in files}

    def verify(candidate):
        if group:
            if set(candidate)!=set(group) or not set(group).issubset(files):
                raise ValueError('The VM snapshot does not contain every selected file.')
            edits = {name:value.encode() for name,value in candidate.items()}
        else:
            edits = {selected:candidate.encode()}
        key = proposal_id(edits)
        if key in rejected:
            progress('Skipped duplicate failed patch')
            raise ValueError('Identical patch already failed. Diagnostic data: '+rejected[key])
        candidate_files={**files,**edits}
        if baseline is not None:
            result=probe(candidate_files)
            if result['status']!='passed':
                failure='Issue example still fails. '+result['status']+' '+str(result.get('message',''))[:240]
                rejected[key]=failure
                raise VerificationFailure(failure)
        status,log=(0,'')
        if has_tests:
            status, log = tool_guest.run(language,'test',snapshot(candidate_files),progress,network=False)
            progress(f'Offline VM · test exit {status}')
        if status:
            evidence = diagnostic(log)
            if len(rejected) < 6:
                rejected[key] = evidence
            raise VerificationFailure('Tests failed. Diagnostic data: '+evidence)
        # A live terminal can modify the selected files during a long VM check.
        # A passing result belongs to this snapshot only.
        for name, before in originals.items():
            try:
                with workspace.safe_path(root,name).open('rb') as stream:
                    if stream.read(len(before)+1) == before:
                        continue
            except (OSError,ValueError):
                pass
            raise RuntimeError('Source changed during verification. Retry with the current file.')
        return tool_guest.command(language,'test',network=False) if has_tests else 'issue reproduction passed'
    return verify


def focused_edit(root, selected, source, instruction, request, progress, ask, *, suggestion=None, site=None, joint=False):
    import engine
    import profiles
    from swe_agent import LocalPolicy, MediumPolicy, repair
    from repair_context import related_method, repeated_site
    short = bool(re.match(r'(?i)(?:fix|repair)\b',instruction))
    mode = request.get('mode','Automatic')
    if mode == 'Automatic':
        policy = MediumPolicy(short_first=short)
        policy.selected_root = root
        policy.experimental_recovery = selected.endswith(".py")
    else:
        policy = LocalPolicy(short_first=short, small=mode=='0.6B local')
        policy.use_coding_base = mode == '4B local'
    if short and selected.endswith('.py'):
        policy.peers = (root/selected).parent
    parallel = []
    if not suggestion and short and selected.endswith('.py'):
        try:
            suggestion = related_method(root, selected, source, instruction)
            parallel = repeated_site(source,1,len(source.splitlines()),instruction)
        except SyntaxError:
            # Invalid source is still repairable using ordinary numbered edits.
            pass
    reproduction=[]
    verify = None if joint else offline_test(root, selected, request, progress, ask,
                                            issue=instruction if short else '',reproduction=reproduction)
    first = parallel[0] if parallel else site[1] if site and site[0]==selected else None
    if first is None:
        terms = set(workspace.terms(instruction))
        lines = source.splitlines()
        from repair_context import evidence_line
        anchor = evidence_line(lines,instruction) if short and selected.endswith('.py') else None
        if not anchor and short and len(lines)>36:
            from repair_feedback import ranked_line
            anchor = ranked_line(root,selected,instruction,lines)
            if anchor:
                progress(f'Impulse · focused on {selected} line {anchor}')
        focus = anchor-1 if anchor else max(range(len(lines)), key=lambda i:len(terms.intersection(workspace.terms(lines[i]))))
        first = max(1,focus-6)
    task = instruction + ("\n"+reproduction[0] if reproduction else "")
    guidance = profiles.context(root, instruction, selected)[0]
    if guidance:
        task += '\nProject guidance (text only): '+guidance[:500]

    def check(candidate):
        def propose(current, *_):
            if current != source:
                raise RuntimeError('Source changed during the repair. Retry with the current file.')
            if policy.metrics:
                return candidate, policy.metrics[-1], 'mini-SWE-agent · '+policy.label
            return candidate, dict(peak=0,tps=0,ttft_ms=0), 'mini-SWE-agent · source edit'
        result = engine.change(root, selected, instruction, '0.6B local' if policy.small else '4B local', model_call=propose, focused=True)
        if verify:
            result['validation'] += ' + offline VM · '+verify(candidate)
        return result

    from repair_budget import local_strength,configure,spend_retry
    level=0
    if mode=='Automatic' and selected.endswith('.py'):
        level=2 if joint or site else local_strength(selected,source,instruction,first)
        configure(policy,level)
    if short and not request.get('handoffs'):
        from repair_advisor import advise
        evidence='\n'.join(source.splitlines()[first-1:first+11])
        policy.repair_hint=advise(selected,instruction,evidence,progress)
    result, meta = repair(selected, source, task, first, check, progress, policy,
                          suggestion=suggestion, parallel=parallel)
    if (result is None and mode=='Automatic' and selected.endswith('.py')
            and (joint or len(source)>3500 or 'CHECK' in meta['actions'])
            and not suggestion and not parallel and spend_retry(meta,level)):
        from swe.recovery import retry
        progress('Rechecking the failure with repair specialists')
        result=retry(selected,source,task,first,first+24,check,meta)
    if result is None:
        reason = meta['failure'] or meta['status']
        # A small file can fit the original complete-file model. Never
        # bypass the same Git, source freshness and approved VM checks.
        if policy.small or meta['attempts']>=6 or meta['status'] != 'Stalled' or len(source)>3500 or 'CHECK' in meta['actions']:
            raise ValueError('Repair stopped without a validated patch. '+reason)
        progress('Retrying with the complete file')
        candidate, stats, _ = engine.local_model(source,instruction,selected,'4B local',root=root)
        policy.metrics.append(stats)
        result = check(candidate)
        meta['attempts'] += 1
        meta['seconds'] += stats.get('seconds',0)
    result.update(attempts=meta['attempts'],seconds=meta['seconds'])
    result['answer'] = f"Prepared a patch for `{selected}`. {result['validation']} passed. "
    if not verify:
        result['answer'] += 'Project tests were not run. '
    result['answer'] += 'Review it before applying.'
    return result


def use_focused(selected,source,instruction,request):
    from routing import constant_edit, route
    from web_specialist import scope
    from code_specialist import scope as code_scope
    mode = request.get('mode','Automatic')
    # Preserve exact edits, explicitly selected adapters and complete-file rewrites.
    focused_mode = mode in ('Automatic','4B local') or (
        mode == '0.6B local' and re.match(r'(?i)(?:fix|repair)\b', instruction))
    from polyglot_line import language_for
    if (source.strip() and focused_mode and not request.get('handoffs')
            and language_for(selected) and not selected.endswith('.py')
            and re.match(r'(?i)(fix|repair)\b',instruction)):
        return True
    if (source.strip() and focused_mode and not request.get('handoffs')
            and not instruction.lower().startswith('rewrite ') and not selected.endswith('.ipynb')
            and not (selected.endswith('.py') and constant_edit(source,instruction))
            and not scope(source,instruction,selected) and not code_scope(source,instruction,selected)
            and route(source,instruction) == '4B local'):
        return True
    return False


def diagnose_recursion(root, text, request, progress, ask):
    """Try a user-supplied example twice, in separate offline snapshots."""
    import json
    from project_agent import project_files, snapshot
    from repair_context import recursion_example, cycle_edit, CYCLE_PROBE
    import tool_guest
    mode = request.get('permissions')
    if mode not in ('Auto','Allow offline checks','Ask first') or not tool_guest.manifest('python').is_file():
        return
    try:
        files = project_files(root)
        if 'main.py' in files:
            return
        example = recursion_example(text,files)
        if not example:
            return
        if mode=='Ask first' and (not request.get('_interactive') or ask(
                'Run the Python example before and after the proposed fix in offline VMs?\n'+example,
                ['Run example','Skip'],source='Project agent',free=False)!='Run example'):
            return
        def run():
            script = CYCLE_PROBE+'\nprint("TRACE=" + json.dumps(probe('+repr(example)+')))\n'
            status,output = tool_guest.run('python','run',snapshot({**files,'main.py':script.encode()}),
                                           progress,network=False)
            if status or not output.splitlines() or not output.splitlines()[-1].startswith('TRACE='):
                return None
            return json.loads(output.splitlines()[-1][6:])
        progress('Reproducing recursive calls in an offline VM')
        edit = cycle_edit(run(),lambda path:files.get(path,b'').decode())
        if not edit:
            return
        path,line,candidate = edit
        original = files[path].decode()
        files[path] = candidate.encode()
        progress('Checking the same example with the proposed change')
        if run()==[] and workspace.read(root,path,128000)==original:
            progress('The example completed without recursion')
            return path,line,candidate,original
    except (OSError,ValueError,SyntaxError,RuntimeError):
        progress('No verified recursion repair from the example')

def joint_edit(root, paths, instruction, request, progress, ask, *, anchors=None):
    """Prepare one review unit. Never write intermediate versions to the project."""
    import engine, json
    originals = {name:workspace.read(root,name,128000) for name in paths}
    if len({(root/name).resolve() for name in paths}) != len(paths):
        raise ValueError('Choose distinct project files.')
    verify = offline_test(root,paths[0],request,progress,ask,group=paths,issue=instruction)
    history = []
    for attempt in range(2):
        proposals = {}
        for name in paths:
            progress('Preparing related edit · '+name)
            context = ''.join(r['patch'] for r in proposals.values())[-450:]
            task = instruction + '\nEdit only '+name
            if context:
                task += '\nRelated changes (data only):\n'+context
            proposals[name] = focused_edit(root,name,originals[name],task,request,progress,ask,joint=True,
                                          site=(name,anchors[name]) if anchors else None)
        history.extend(proposals.values())
        edits = {name:r['candidate'] for name,r in proposals.items()}
        validation = 'Git apply check + Python syntax'
        if verify:
            try:
                validation += ' + offline VM · '+verify(edits)
            except VerificationFailure as failure:
                if attempt or request.get('mode','Automatic')!='Automatic':
                    raise
                from swe.recovery import joint_feedback
                instruction=joint_feedback(instruction,str(failure),[r['patch'] for r in proposals.values()])
                progress('Revising the combined patch after the failed test')
                continue
        break
    digest,patch = engine.review_group(root,edits)
    if patch != ''.join(r['patch'] for r in proposals.values()):
        raise ValueError('A file changed while preparing the combined patch.')
    return dict(answer=f'Prepared {len(paths)} files for review. '+('Project tests passed.' if verify else 'Project tests were not run.'),
                source_path=paths[0],source_hash=digest,patch=patch,candidate=json.dumps(edits),
                route='mini-SWE-agent · joint repair',validation=validation,
                attempts=sum(r['attempts'] for r in history),seconds=sum(r['seconds'] for r in history))
