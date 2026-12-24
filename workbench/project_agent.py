"""Plan from project evidence, run only typed actions and report verified outcomes."""
import html
import json
import io
import os
from pathlib import Path
import re
import stat
import tarfile

import console_starter
import project_creation
import profiles
import tool_guest

MANIFESTS = {'rust':('Cargo.toml',),'python':('pyproject.toml','setup.py','requirements.txt','pytest.ini'),
             'go':('go.mod',),'elixir':('mix.exs',),'javascript':('package.json',),'ruby':('Gemfile','Rakefile')}
IGNORE = {'node_modules','target','build','dist','__pycache__','venv','coverage'}
PRIVATE = {'.pem','.key','.p12','.pfx','.jks','.kdbx'}


def grounded_project(request):
    """Only an immediately preceding, evidenced project turn can supply a missing target."""
    history = request.get('history') or []
    if not history or not request.get('root'):
        return False
    last = history[-1]
    if last.get('outcome') == 'needs-work' or last.get('timer_setup'):
        return False
    root = Path(request['root'])
    # Never execute text from the assistant, a retrieved note or a tool response.
    if not any((root/name).is_file() for names in MANIFESTS.values() for name in names):
        return False
    previous = last.get('user') or ''
    if intent(previous) in ('build','check','test','run','new-rust','new-console','new-source','new-web'):
        return True
    return bool(last.get('source_paths') and
                re.search(r'(?i)\b(?:fix|repair|edit|implement|refactor|debug)\b',previous))


def intent(text, request=None):
    original=text
    text = re.sub(r'^(?:[$@][\w-]+\s+)+','',text.strip().lower()).rstrip('?.! ')
    if re.fullmatch(r'/commit [^\n]+',text):return 'commit'
    if text in ('/debug','/format-check','/environment'):return text
    if re.fullmatch(r'(?:what|which) (?:runtimes|compilers|toolchains|tools) (?:are|do i have) (?:available offline|cached|installed in the vm)',text):return '/environment'
    if text in ('/skills','/agents','/instructions','/tools','/stop-preview'):return text
    if re.search(r"\b(?:not|never|don.t|without|explain|instructions|tutorial|instead|pretend|simulate|hypothetical)\b",text):
        return
    text = re.sub(r'^(?:(?:can|could|would|will) (?:you|we) )?(?:please )?', '',text)
    text = re.sub(r"^(?:i (?:want|need) you to |let['’]s |go ahead and )", "", text)
    if request and not request.get('pending_tool'):
        from preview_state import followup
        action = followup(text,request)
        if action:return action
    if re.fullmatch(r'(?:stop|shut down|close) (?:the |this |my )?(?:local |current )?(?:server|preview|preview server)',text):return '/stop-preview'
    if re.fullmatch(r'(?:start|restart|launch|run|preview) (?:the |this |my )?(?:local |current )?(?:server|preview server)(?: on port [0-9]{1,5})?',text):return 'server'
    if re.fullmatch(r'(?:/serve|(?:run|launch|preview|start) (?:the |my |this )?(?:(?:node\.?js|go|golang|rust|local|web) )?server on port) [0-9]{1,5}',text):return 'server'
    if re.fullmatch(r'(?:launch|run|start) (?:this |the |my |our )?(?:it|app|application|project|program|cli)',text):return 'run'
    if console_starter.match(text):
        if text.startswith('build ') and re.fullmatch(r'build (?:node\.?js|python|rust|go|golang|elixir|javascript) (?:app|project)',text):
            return 'build'
        return 'new-console'
    if re.match(r'^(?:create|build|make|scaffold|generate|start|set up)\b', text) and re.search(r'\b(?:tanstack|react)\b', text) and re.search(r'\b(?:app|application|project|webpage|site|website|starter|demo)\b', text):
        return 'new-web'
    # Separate the requested operation from evidence of a target. Politeness,
    # punctuation and the presence of a folder alone supply neither.
    match = re.fullmatch(
        r'(?P<execute>run )?(?:the )?(?P<action>build and test|build|compile|tests?|check)'
        r'(?P<target> (?:the |this |my |our )?(?:app|code|project|repo|workspace|package))?'
        r'(?: (?:for me|now|please))?', text)
    if match:
        action = match['action']
        task = 'test' if action.startswith('test') else 'check' if action=='check' else 'build'
        if match['execute'] or match['target'] or action=='build and test':
            return task
        if request is not None:
            if grounded_project(request):
                return task
            request['_ambiguous_project_action'] = task
        return None
    if re.fullmatch(r'/(?:(?:build|check)(?:\+test)?|test|run)(?: (?:rust|python|ruby|javascript|go|elixir))?',text):
        return text[1:].split()[0]
    if re.fullmatch(r'(?:run )?cargo (build|check|test)(?: --(?:offline|release))*', text):
        return text.split('cargo ')[1].split()[0]
    if re.fullmatch(r'(?:run (?:the )?)?(?:tests?|test suite)(?: (?:for|on) (?:this|the) (?:project|repo))?',text):return 'test'
    if re.fullmatch(r'(?:build|compile|check|test|fix|repair)(?: (?:and|then) (?:test|build))? (?:this |the |my |our )?(?:(?:rust|python|ruby|javascript|cargo|node\.?js|go|golang|elixir) )?(?:project|repo|workspace|crate|app|build|build errors|tests|code)(?: in release mode)?',text):
        return 'test' if 'test' in text else 'check' if text.startswith('check') else 'build'
    if re.fullmatch(r'(?:make|create|build|initialize|scaffold|start|set up) (?:me )?(?:a |an |new |a new )*(?:rust|cargo) (?:project|app|crate|cli|binary)(?: (?:called|named) [\w-]+)?',text):
        return 'new-rust'
    if re.fullmatch(r'(?:make|create|build|serve|start|preview|show|open|host) (?:me )?(?:a |an |the |new |simple |basic |local )*(?:web ?page|website|site|index\.html|html page|web server)(?: (?:that serves|to serve|serving|for|with|and serve) (?:an? )?index\.html)?(?: locally)?',text):
        return 'serve' if text.startswith(('serve','preview','open','show','host')) else 'page'
    if text=='/serve':return 'serve'
    if project_creation.plan(original):return 'new-source'



def diagnostic(language, log, files):
    """Only offer repairs for locations in the submitted source snapshot."""
    patterns = {
        'rust': r'--> (src/[\w/.-]+\.rs):(\d+):\d+',
        'python': r'(?:File "(?:/project/)?|^)([\w/.-]+\.py)(?:", line |:)(\d+)',
        'javascript': r'(?:/project/|^)([\w/.-]+\.[cm]?js):(\d+)',
        'go': r'^(?:\./)?([\w/.-]+\.go):(\d+):',
        'elixir': r'(?:^|\s)(?:/project/)?([\w/.-]+\.exs?):(\d+)',
    }
    if language not in patterns:
        return
    for match in re.finditer(patterns[language],log,re.M):
        name = match[1]
        if name not in files or name.startswith('test') or re.search(
                r'(^|/)(tests?|vendor|deps)/|(^|/)test_|[._]test\.|\.spec\.|^mix\.exs$',name):
            continue
        return name,int(match[2])


def project_files(root):
    files = {}
    size = 0
    for folder,dirs,names in os.walk(root,followlinks=False):
        dirs[:] = [d for d in dirs if (not d.startswith('.') or d=='.cargo') and d not in IGNORE]
        for name in names:
            path = Path(folder)/name
            if '.cargo' in path.relative_to(root).parts and name not in ('config','config.toml'):continue
            if (name.startswith('.') and name!='.cargo-checksum.json') or path.suffix.lower() in PRIVATE or name.lower() in ('credentials','secrets.json','id_rsa'):
                continue
            attrs = path.lstat()
            if not stat.S_ISREG(attrs.st_mode):continue
            size += attrs.st_size
            if size>32000000 or len(files)>=5000:
                raise ValueError('Select a smaller package folder. VM snapshots are limited to 32 MB and 5,000 files.')
            if path.resolve()!=path:raise ValueError('Project path changed during snapshot.')
            files[str(path.relative_to(root))] = path.read_bytes()
    return files


def snapshot(files):
    buf=io.BytesIO()
    with tarfile.open(mode='w',fileobj=buf) as archive:
        for name,data in files.items():
            info=tarfile.TarInfo(name)
            info.size=len(data)
            archive.addfile(info,io.BytesIO(data))
    return buf.getvalue()


def create(root, files):
    # No replacing files, even if an editor saved during the approval step.
    made=[]
    try:
        for rel,data in files.items():
            path=root/rel
            if path.resolve()!=path or not path.is_relative_to(root):
                raise ValueError('Use a direct project path.')
            path.parent.mkdir(parents=True,exist_ok=True)
            with path.open('xb') as out:
                made.append(path)
                out.write(data)
    except Exception:
        for path in made:
            if not path.is_symlink() and path.read_bytes()==files[str(path.relative_to(root))]:
                path.unlink()
        raise


def starter(name):
    return {'Cargo.toml':f'[package]\nname = "{name}"\nversion = "0.1.0"\nedition = "2021"\n'.encode(),
            'src/main.rs':b'''fn greeting(name: &str) -> String {
    format!("Hello, {name}!")
}

fn main() {
    println!("{}", greeting("world"));
}

#[test]
fn greets_by_name() {
    assert_eq!(greeting("Rust"), "Hello, Rust!");
}
'''}


def page(root):
    title=html.escape(root.name.replace('-',' ').replace('_',' ').title() or 'Welcome')
    return f'''<!doctype html>
<html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{title}</title>
<style>
body {{ margin:0; min-height:100vh; display:grid; place-items:center; background:#102923; color:#f6fff9; font:17px system-ui }}
main {{ padding:8vw; max-width:46rem }} small {{ color:#99e7bf; letter-spacing:.16em }}
h1 {{ font-size:clamp(2.6rem,9vw,7rem); line-height:1; letter-spacing:-.05em; margin:.35em 0 }}
p {{ color:#c6dbd1; line-height:1.6 }}
</style></head><body><main><small>LOCAL PREVIEW</small><h1>{title}</h1>
<p>Your page is running. Edit <code>index.html</code> to make it yours.</p></main></body></html>
'''.encode()


def run(request, progress, ask, repair, release_model, *, planned_task=None):
    prompt = request['instruction'].strip()
    task = planned_task or intent(prompt, request)
    if not task:return None
    root = Path(request['root']).resolve() if request.get('root') else None
    policy = request.get('permissions','Preview only')
    auto = policy == 'Auto'
    network = request.get('network_allowed') is True and policy in ('Auto','Ask first') and '--offline' not in prompt
    vm = 'an internet-connected VM' if network else 'the offline VM'
    def result(answer, **fields):
        return dict(answer=answer,route='Project agent',**fields)
    if task in ('/skills','/agents'):
        kind = task[1:-1]
        prefix = '$' if kind=='skill' else '@'
        entries = [f'· {prefix}{n} — {desc}' for (k,n),(_,desc,_) in profiles.catalog(root).items() if k==kind]
        return result('\n'.join(entries) or f'No {kind}s found. Use + → Install a skill or agent.')
    if task == '/instructions':
        notes = profiles.context(root,prompt)[0]
        return result(notes or 'No project guidance found in this folder.')
    if task == '/environment':
        from developer_tools import environment
        return result(environment())
    if task == '/tools':
        return result('\n'.join(lang.title()+(' · cached' if tool_guest.manifest(lang).is_file() else ' · available on demand') for lang in tool_guest.PACKAGES))
    if not root and task in ('server','preview-open','preview-status'):
        from preview_state import private_root
        root=private_root(request)
        if root:request=dict(request,root=str(root))
    if task=='/stop-preview':
        import site_preview
        from preview_state import owned
        current=site_preview._current
        if not current:return result('There is no active local preview to stop.')
        server=current[0]
        if getattr(server,'project_owner',None) and owned(request) is not server:
            return result('That preview belongs to another session. Stop it from the original chat.')
        site_preview.stop(expected=server)
        if server.fileno()!=-1:
            return result('I could not confirm the preview listener closed.',verified=False)
        return result('Local preview stopped.',verified=True)
    scratch = not root and task in ('page','new-web','new-rust','new-console','new-source') and re.fullmatch(
        r'[0-9A-Fa-f]{8}(?:-[0-9A-Fa-f]{4}){3}-[0-9A-Fa-f]{12}', request.get('session_id') or '')
    if scratch:
        root = Path.home()/'Library/Application Support/Tackhammer/Sandboxes'/request['session_id']
        if root.resolve()!=root or root.exists() and not root.is_dir():
            return result('Cannot use this session folder.')
    if not root or (not scratch and not root.is_dir()):
        return result('Choose a project folder to continue this task.',need_project=True)
    progress('Inspecting project files and instructions')
    notes, names, role = profiles.context(root,prompt)
    if names:progress('Guidance · '+', '.join(names))
    def approve(plan, needs_access):
        if not confirm(plan, needs_access):return False
        if scratch:
            root.mkdir(mode=0o700,parents=True,exist_ok=True)
            if root.resolve()!=root:raise ValueError('Session folder changed.')
            progress('Using a private folder for this session')
            if not (root/'.git').exists():
                import subprocess
                subprocess.run(['/usr/bin/git','init','--template=','-q'],cwd=root,check=True,timeout=10)
        return True
    def confirm(plan, needs_access):
        from plan_review import check as review_step
        review_step('Plan · '+plan)
        progress('Plan · '+plan)
        if auto or (policy=='Allow offline checks' and not needs_access):return True
        return (policy=='Ask first' or policy=='Allow offline checks') and request.get('_interactive') and ask(
            f'{"Private session folder" if scratch else root.name}\n{plan}\nThis covers verification and isolated retries while compiler errors improve.',
            ['Run plan','Cancel'],source='Project agent',free=False)=='Run plan'
    def skipped(plan):
        progress('Preview only' if policy=='Preview only' else 'Plan skipped')
        return result(('Preview only' if policy=='Preview only' else 'Plan skipped')+' · '+plan)
    if task in ('/debug','/format-check'):
        from developer_tools import style, environment
        plan='Inspect source whitespace in a read-only snapshot.'
        if task=='/debug':plan+=' Check one detected toolchain in the offline VM. No files will be changed.'
        if not approve(plan,False):return skipped(plan)
        files=project_files(root)
        summary=style(files)
        if task=='/format-check':return result(summary)
        targets=[lang for lang,names in MANIFESTS.items() if any(name in files for name in names)]
        summary=environment()+'\n\n'+summary
        if len(targets)!=1 or 'check' not in tool_guest.COMMANDS.get(targets[0],{}):
            return result(summary+'\nNo single supported check target. No code ran.',verified=False)
        language=targets[0]
        if not tool_guest.manifest(language).is_file():
            return result(summary+'\nThe toolchain is not cached. No code ran.',verified=False)
        release_model()
        status,log=tool_guest.run(language,'check',snapshot(files),progress,network=False)
        return result(summary+f'\n{language} check exited {status}.\n'+log[-1800:],verified=status==0)
    if task=='commit':
        from project_version import commit
        return result(commit(root,prompt.split(' ',1)[1].strip(),approve))
    if task in ('preview-status','preview-open','server'):
        import vm_preview
        from preview_state import owned, probe, bind
        if not network:return result('Enable browser access for a local preview. The guest stays offline.')
        current=owned(request)
        if task!='server' or (current and not re.search(r'(?i)\b(?:restart|port|serve)\b',prompt)):
            progress('Checking the active preview for this project')
            live=probe(current)
            if live:
                url,status=live
                return result(f'The current preview responded with HTTP {status} at /.',
                              preview_url=url if task!='preview-status' else None,verified=True)
            if task!='server':
                return result('No responding preview is available for this project in this chat. Ask me to start the server to get a fresh preview.')

        number=re.search(r'(\d+)[?.! ]*$',prompt)
        port=int(number[1]) if number else 3000
        if not 1024<=port<=65535:return result('Choose a guest port from 1024 through 65535.')
        if not network:return result('Enable browser access for a local preview. The guest stays offline.')
        languages=[lang for lang in vm_preview.COMMANDS if (root/MANIFESTS[lang][0]).is_file()]
        entry = None
        if not languages:
            candidates = [name for name in ('app.js','index.js','server.js','app.mjs','server.mjs','index.mjs')
                          if (root/name).is_file() and not (root/name).is_symlink()]
            if len(candidates)==1:
                entry=candidates[0]
                languages=['javascript']
        if len(languages)!=1:return result('Select one server folder containing a supported server manifest or one Node entry point.')
        language=languages[0]
        if not tool_guest.manifest(language).is_file():return result('Install the '+language+' VM tools first.')
        action='Run '+('node '+entry if entry else vm_preview.COMMANDS[language])
        if language=='javascript':
            action+=' (for a constant print-only app, serve its text with a temporary Node server instead)'
        plan=f'{action} in an offline VM with PORT={port}. Replace the current preview and allow local preview reads and small URL-encoded form submissions for 10 minutes.'
        if not approve(plan,True):return skipped(plan)
        files=project_files(root)
        if entry:
            if entry not in files or 'package.json' in files:
                return result('The selected server changed. Try again.')
            files['package.json']=json.dumps({'main':entry}).encode()
        if MANIFESTS[language][0] not in files:return result('The selected server manifest is unavailable.')
        console=vm_preview.console_preview(files) if language=='javascript' else None
        expected=None
        if console:
            progress('Console app detected · serving its output in a temporary Node server')
            files,expected=console
        release_model()
        try:
            url=vm_preview.start(language,port,snapshot(files),progress,expected_body=expected,forms=not console)
        except vm_preview.ServerExited as exc:
            return result(str(exc)+' Check the server entry point and PORT before retrying.',verified=False)
        bind(request,url)
        progress('Verified guest and loopback HTTP responses')
        detail=('The app prints once and exits. I started a temporary Node server for its output. Your files are unchanged. '
                if console else '')
        return result(detail+f'Guest port {port} responded over HTTP. The preview lasts 10 minutes. Use /stop-preview to stop.',preview_url=url,verified=True)
    if task == 'new-source':
        from preview_state import bind
        response=project_creation.execute(project_creation.plan(prompt),root,request,progress,
                                         approve,skipped,release_model,network)
        if response.get('preview_url'):bind(dict(request,root=str(root)),response['preview_url'])
        return response
    if task == 'new-console':
        # Preserve the original case and punctuation of the requested output.
        start = re.search(r'(?i)\b(?:create|make|write|build|generate|initialize|scaffold|start|set up) ', prompt)
        language, command, files, expected = console_starter.project(prompt[start.start():])
        if any((root/name).resolve()!=root/name or (root/name).exists() or (root/name).is_symlink() for name in files):
            from preview_state import matches_files
            if matches_files(root,files):
                if not (scratch and planned_task):
                    return result("The requested files already match. I left them intact.",verified=True,_reused=True)
                return result('Reused the existing project.',verified=True,_reused=True,_console_output=expected)
            return result('The existing project differs from the requested starter. I left it unchanged.',
                          verified=False,need_project=not scratch)
        cached = tool_guest.manifest(language).is_file()
        plan = 'Create '+', '.join(files)+' in '+str(root)+'. '
        if not cached and network: plan += 'Cache '+language+' tools from Alpine. '
        plan += ('Run '+command+' and verify its output in the offline VM.' if cached or network
                 else 'Save without running. The offline VM needs cached tools.')
        if not approve(plan,True):return skipped(plan)
        if not cached and network:
            tool_guest.setup(language,progress)
            cached = tool_guest.manifest(language).is_file()
        if cached:
            release_model()
            status, output = tool_guest.run(language,'console',snapshot(files),progress,network=False)
            if status or output != expected:
                return result('Console verification failed. Nothing saved.\n'+output[-800:],verified=False)
            progress('Verified console output')
        create(root,files)
        progress('Created '+', '.join(files))
        answer = 'Created '+', '.join(files)+' in '+str(root)+'.'
        if cached:
            answer += '\n\nVerified `'+command+'` in the offline VM. Output follows.\n\n    '+output
        else:
            answer += ' Unverified. Cache the runtime to run `'+command+'`.'
        receipt=result(answer,created=list(files),outputs=list(files),verified=cached)
        if planned_task and cached:receipt['_console_output']=expected
        return receipt
    if task == 'new-web':
        import web_starter
        files = web_starter.starter(prompt)
        if any((root/name).exists() or (root/name).is_symlink() for name in files):
            return result('Choose an empty folder for the new web app. Existing files were left intact.',need_project=True)
        missing = not tool_guest.manifest('javascript').is_file()
        preview = network
        plan = ('Create a React app with TanStack Query and bundled dependencies. ' +
                ('Cache Node from Alpine. ' if missing and network else '') +
                ('Check JavaScript in the offline VM. ' if network or not missing else 'Node checks unavailable offline. ') +
                ('Open a verified local preview.' if preview else 'Save the project for review.'))
        if not approve(plan,True): return skipped(plan)
        if missing and network: tool_guest.setup('javascript',progress)
        checked = tool_guest.manifest('javascript').is_file()
        if checked:
            release_model()
            status, log = tool_guest.run('javascript','starter',snapshot(files),progress,network=False)
            if status:
                progress('Verification failed')
                return result('Node rejected the starter. Nothing saved.\n'+log[-800:])
            progress('Node syntax checks passed')
        create(root,files)
        progress('Created '+', '.join(files))
        answer = 'Created a React and TanStack Query app. '+('Node syntax checks passed.' if checked else 'Node is not cached. Syntax checks skipped.')
        url = None
        if preview:
            try:
                url = web_starter.preview(files)
                progress('Verified preview contents over loopback')
                answer += ' The local preview runs for 10 minutes.'
            except Exception as exc:
                answer += ' Preview failed. '+str(exc)
        if (root/'.git').exists():
            from workspace import git
            try:
                status = git(root,'status','--short','--',*files,limit=800)
                progress('Checked Git status')
                if status: answer += '\n\n```text\n'+status+'```'
            except (ValueError,OSError): progress('Git status unavailable')
        return result(answer,outputs=list(files),created=list(files),preview_url=url)
    if task in ('page','serve'):
        import site_preview
        file = root/'index.html'
        create_page = not file.exists()
        if file.is_symlink() or (not create_page and (not file.is_file() or file.stat().st_size>1000000)):
            return result('Choose a regular index.html under 1 MB.')
        if create_page and task=='serve':
            return result('No index.html found. Ask me to create a webpage in this folder.')
        plan = ('Create index.html, ' if create_page else 'Read index.html, ')+'serve just this page on loopback and verify it.'
        if not approve(plan,True):return skipped(plan)
        if file.is_symlink() or file.resolve()!=file:
            return result('The page path changed. Please try again.')
        if create_page:
            progress('Creating index.html')
            create(root,{'index.html':page(root)})
        progress('Checking the local HTTP response')
        try:
            with os.fdopen(os.open(file,os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK),'rb') as source:
                if not stat.S_ISREG(os.fstat(source.fileno()).st_mode):raise ValueError('Expected a regular file.')
                data=source.read(1000001)
                if len(data)>1000000:raise ValueError('Page exceeds 1 MB.')
            url = site_preview.serve(data)
        except Exception as exc:
            return result(f'index.html is on disk. Preview failed · {exc}',outputs=['index.html'],created=['index.html'] if create_page else [])
        progress('Verified HTTP 200 and matching page contents')
        return result(('Created' if create_page else 'Opened')+' `index.html`. The static preview is available for 10 minutes. Use `/serve` to refresh or `/stop-preview` to stop.',outputs=['index.html'],created=['index.html'] if create_page else [],preview_url=url)
    languages = [lang for lang,files in MANIFESTS.items() if any((root/f).is_file() and not (root/f).is_symlink() for f in files)]
    explicit = next((lang for lang in MANIFESTS if re.search(r'\b'+lang+r'\b',prompt,re.I)),None)
    if re.search(r'(?i)\bnode\.?js\b',prompt):explicit='javascript'
    if re.search(r'(?i)\bgolang\b',prompt):explicit='go'
    if 'cargo ' in prompt.lower():explicit='rust'
    if task=='new-rust' and 'rust' in languages:
        if re.search(r'\b(?:new|named|called|create|scaffold)\b',prompt,re.I):
            return result('This folder already has Cargo.toml. Choose an empty folder to create a separate crate.')
        task='build'
    if task!='new-rust' and not languages:
        clues = [f for f in ('README.md','ROADMAP.md','AGENTS.md') if 'rust' in profiles.read(root,f).lower()]
        if (clues or explicit=='rust') and task=='build':
            if policy!='Preview only' and request.get('_interactive') and ask(
                    'No Cargo.toml was found. Create and test a new Rust starter here? This will not implement an existing roadmap.',
                    ['Create starter','Cancel'],source='Project agent',free=False)=='Create starter':
                task='new-rust'
            else:return result('No Cargo.toml found. Select the crate folder or ask me to create a Rust project.')
        else:return result('No supported manifest at the project root. Choose a folder containing Cargo.toml, pyproject.toml, package.json, go.mod, mix.exs or Gemfile.')
    if task=='new-rust':
        language='rust'
    elif explicit and explicit not in languages:
        return result('No '+explicit+' project manifest at the selected root.')
    elif len(languages)>1 and not explicit:
        if not request.get('_interactive') or policy=='Preview only':
            return result('Choose a toolchain · '+', '.join(languages))
        language=ask('Which project should I work on?',languages,source='Project agent',free=False)
        if language not in languages:return result('No project selected.')
    else:
        language=explicit or languages[0]
    new = {}
    if task=='new-rust':
        match=re.search(r'\b(?:called|named) ([\w-]+)',prompt,re.I)
        name=match[1] if match else 'hello-rust'
        if not re.fullmatch(r'[A-Za-z][A-Za-z0-9_-]{0,62}',name):
            return result('Use a Rust package name beginning with a letter.')
        new=starter(name)
        if any((root/path).exists() or (root/path).is_symlink() for path in new) or (root/'src').is_symlink():
            return result('Starter files already exist. Nothing was overwritten.')
        task='test'
    if language == 'javascript' and task == 'build' and all((root/name).is_file() for name in ('vendor.js','app.js')):
        task = 'starter'
    if language=='javascript' and task=='build':task='check'
    if not all(step in tool_guest.COMMANDS[language] for step in task.split('+')):
        return result(f'{language.title()} supports '+', '.join(tool_guest.COMMANDS[language])+'. No build was run.')
    release_mode = '--release' in prompt or 'release mode' in prompt or bool(re.search(r'(?m)^\s*`?cargo '+task+r' --release\b',notes))
    if re.search(r'\b(?:build|compile|check) (?:and|then) test\b',prompt,re.I):
        first = 'check' if re.search(r'\bcheck (?:and|then)',prompt,re.I) else 'build'
        if first not in tool_guest.COMMANDS[language]:
            return result(f'{language.title()} does not support {first}. No steps ran.')
        task = first+'+test'
    cmd=tool_guest.command(language,task,release_mode,network=network)
    missing=not tool_guest.manifest(language).is_file()
    if missing and not network and policy!='Preview only':
        return result(f'{language.title()} is not cached. Turn off Offline for the first toolchain download.')
    plan=('Download '+tool_guest.PACKAGES[language]+' and dependencies from Alpine. ' if missing else '')+(
        'Stage Cargo.toml and src/main.rs, save only on success. ' if new else '')+f'Run {cmd} on a copy in {vm}.' + (' Project code can send files over the network.' if network else '')
    if not approve(plan,missing or bool(new)):return skipped(plan)
    release_model()
    if missing:tool_guest.setup(language,progress)
    files = dict(new) if new else project_files(root)
    progress(f'Snapshot · {len(files)} files')
    def execute():
        return tool_guest.run(language,task,snapshot(files),progress,release_mode,network=network)
    status,log=execute()
    progress(f'{task.title()} · exit {status}')
    def receipt():
        return f'`{cmd}` · exit {status}\n\n```text\n{log[-3500:]}\n```'
    if status==0:
        if new:
            create(root,new)
            progress('Saved Cargo.toml and src/main.rs')
        return result(('Created and tested a Rust starter.\n\n' if new else f'Verified in {vm}.\n\n')+receipt(),outputs=list(new),created=list(new),verified=True)
    if not network and ('no matching package' in log or 'failed to download' in log or 'offline mode' in log):
        return result('A dependency is unavailable offline. Vendor the dependencies in this project and retry.\n\n'+receipt())
    # Keep a single reviewable diff. Continue only with new evidence on the
    # same file, always re-running the full approved plan in a clean guest.
    failure_receipt=receipt()
    seen = set()
    path = None
    original = None
    reason = 'No supported compiler diagnostic.'
    while not new and task != 'run':
        if len(seen)>=3:
            reason = "Three repair attempts exhausted."
            break
        target = diagnostic(language,log,files)
        if not target:
            reason = 'No actionable source location.'
            break
        if path and path != target[0]:
            reason = 'The next error needs a second file. Only single-file repairs are supported.'
            break
        path,line = target
        if len(files[path]) > 3500:
            reason = f'{path} exceeds the small-file repair budget.'
            break
        if original is None:
            original = files[path]
        errors = re.findall(r'^error(?:\[.*?\])?: (.+)',log,re.M)
        failure = (target,tuple(errors))
        if failure in seen or (seen and len(errors) >= previous_count and line <= previous_line):
            reason = 'Compiler diagnostics stopped improving.'
            break
        seen.add(failure)
        previous_count,previous_line = len(errors),line
        progress(f'Repair {len(seen)} · {path}:{previous_line}')
        try:
            patch=repair(root,path,log,original,files[path])
            candidate=patch['candidate'].encode()
            if candidate in (original,files[path]):
                reason = 'No new source change.'
                break
            files[path]=candidate
            release_model()
            status,log=execute()
            progress(f'Recheck {len(seen)} · exit {status}')
            if status==0:
                patch['validation']='Passed '+cmd+f' in {vm}. Review before applying.'
                patch['answer']='The proposed fix passed all planned checks. Review the diff in Changes.\n\nBefore repair\n'+failure_receipt+'\n\nAfter repair\n'+receipt()
                return patch
        except Exception as exc:
            reason='Repair unavailable · '+str(exc)[:350]
            break
    progress('Verification failed')
    return result('The VM check failed. No project files were changed. '+reason+'\n\n'+receipt())
