"""Plan from project evidence, run only typed actions and report verified outcomes."""
import html
import io
import os
from pathlib import Path
import re
import stat
import tarfile

import profiles
import tool_guest

MANIFESTS = {'rust':('Cargo.toml',),'python':('pyproject.toml','setup.py','requirements.txt','pytest.ini'),
             'javascript':('package.json',),'ruby':('Gemfile','Rakefile')}
IGNORE = {'node_modules','target','build','dist','__pycache__','venv','coverage'}
PRIVATE = {'.pem','.key','.p12','.pfx','.jks','.kdbx'}


def intent(text):
    text = re.sub(r'^(?:[$@][\w-]+\s+)+','',text.strip().lower()).rstrip('?.! ')
    if text in ('/skills','/agents','/instructions','/tools','/stop-preview'):return text
    if re.search(r"\b(?:not|never|don.t|without|explain|instructions|tutorial|instead|pretend|simulate|hypothetical)\b",text):
        return
    text = re.sub(r'^(?:(?:can|could|would|will) (?:you|we) )?(?:please )?', '',text)
    if re.fullmatch(r'/(?:build|check|test)(?: (?:rust|python|ruby|javascript))?',text):
        return text[1:].split()[0]
    if re.fullmatch(r'(?:run )?cargo (build|check|test)(?: --(?:offline|release))*', text):
        return text.split('cargo ')[1].split()[0]
    if re.fullmatch(r'(?:run (?:the )?)?(?:tests?|test suite)(?: (?:for|on) (?:this|the) (?:project|repo))?',text):return 'test'
    if re.fullmatch(r'(?:build|compile|check|test|fix|repair)(?: (?:and|then) (?:test|build))? (?:this |the |my |our )?(?:(?:rust|python|ruby|javascript|cargo) )?(?:project|repo|workspace|crate|app|build|build errors|tests|code)(?: in release mode)?',text):
        return 'test' if 'test' in text else 'check' if text.startswith('check') else 'build'
    if re.fullmatch(r'(?:make|create|build|initialize|scaffold|start|set up) (?:me )?(?:a |an |new |a new )*(?:rust|cargo) (?:project|app|crate|cli|binary)(?: (?:called|named) [\w-]+)?',text):
        return 'new-rust'
    if re.fullmatch(r'(?:make|create|build|serve|start|preview|show|open|host) (?:me )?(?:a |an |the |new |simple |basic |local )*(?:web ?page|website|site|index\.html|html page|web server)(?: (?:that serves|to serve|serving|for|with|and serve) (?:an? )?index\.html)?(?: locally)?',text):
        return 'serve' if text.startswith(('serve','preview','open','show','host')) else 'page'
    if text=='/serve':return 'serve'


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


def run(request, progress, ask, repair, release_model):
    prompt = request['instruction'].strip()
    task = intent(prompt)
    if not task:return None
    root = Path(request['root']).resolve() if request.get('root') else None
    policy = request.get('permissions','Preview only')
    auto = policy == 'Auto'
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
    if task == '/tools':
        return result('\n'.join(lang.title()+(' · cached' if tool_guest.manifest(lang).is_file() else ' · available on demand') for lang in tool_guest.PACKAGES))
    if task=='/stop-preview':
        import site_preview
        site_preview.stop()
        return result('Local preview stopped.')
    if not root or not root.is_dir():
        return result('Choose a project folder to continue this task.',need_project=True)
    progress('Inspecting project files and instructions')
    notes, names, role = profiles.context(root,prompt)
    if names:progress('Guidance · '+', '.join(names))
    def approve(plan, needs_access):
        progress('Plan · '+plan)
        if auto or (policy=='Allow offline checks' and not needs_access):return True
        return (policy=='Ask first' or policy=='Allow offline checks') and request.get('_interactive') and ask(
            f'{root.name}\n{plan}\nThis approval covers verification and one isolated retry.',
            ['Run plan','Cancel'],source='Project agent',free=False)=='Run plan'
    def skipped(plan):
        return result(('Preview only' if policy=='Preview only' else 'Plan skipped')+' · '+plan)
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
        else:return result('No supported manifest at the project root. Choose a folder containing Cargo.toml, pyproject.toml, package.json or Gemfile.')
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
    if task not in tool_guest.COMMANDS[language]:
        return result(f'{language.title()} supports '+', '.join(tool_guest.COMMANDS[language])+'. No build was run.')
    release_mode = '--release' in prompt or 'release mode' in prompt or bool(re.search(r'(?m)^\s*`?cargo '+task+r' --release\b',notes))
    cmd=tool_guest.command(language,task,release_mode)
    missing=not tool_guest.manifest(language).is_file()
    plan=('Download '+tool_guest.PACKAGES[language]+' and dependencies from Alpine. ' if missing else '')+(
        'Stage Cargo.toml and src/main.rs, save only on success. ' if new else '')+f'Run {cmd} on a copy in the offline VM.'
    if not approve(plan,missing or bool(new)):return skipped(plan)
    release_model()
    if missing:tool_guest.setup(language,progress)
    files = dict(new) if new else project_files(root)
    progress(f'Snapshot · {len(files)} files')
    def execute():
        return tool_guest.run(language,task,snapshot(files),progress,release_mode)
    status,log=execute()
    progress(f'{task.title()} · exit {status}')
    def receipt():
        return f'`{cmd}` · exit {status}\n\n```text\n{log[-3500:]}\n```'
    if status==0:
        if new:
            create(root,new)
            progress('Saved Cargo.toml and src/main.rs')
        return result(('Created and tested a Rust starter.\n\n' if new else 'Verified in the offline VM.\n\n')+receipt(),outputs=list(new),created=list(new))
    if 'no matching package' in log or 'failed to download' in log or 'offline mode' in log:
        return result('A dependency is unavailable offline. Vendor the dependencies in this project and retry.\n\n'+receipt())
    # Diagnostics are data. Limit a corrective attempt to one source from the exact snapshot.
    target = re.search(r'-->\s+((?:src/)[\w/.-]+\.rs):\d+',log)
    if language=='rust' and not new and target and target[1] in files and len(files[target[1]])<=3500:
        path=target[1]
        progress('Proposing one compiler-guided repair · '+path)
        try:
            patch=repair(root,path,log,files[path])
            files[path]=patch['candidate'].encode()
            release_model()
            retry,second=execute()
            progress(f'Recheck · exit {retry}')
            if retry==0:
                patch['validation']='Passed '+cmd+' in the offline VM. Review before applying.'
                patch['answer']='The original build failed. The proposed fix passed in the VM. Review the diff in Changes.'
                return patch
            log+='\nRetry failed · '+second[-1200:]
        except Exception as exc:
            log+='\nRepair unavailable · '+str(exc)[:350]
    return result('The VM check failed. No project files were changed.\n\n'+receipt())
