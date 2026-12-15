"""Build a self-contained arm64 app from an existing local installation."""
import ctypes,os,shutil,subprocess,sys
from pathlib import Path
from tempfile import TemporaryDirectory
from notices import notices
from model_bundle import bundle as bundle_models

ROOT=Path(__file__).resolve().parents[1]
PY=Path(sys.base_prefix)
LIB=ctypes.CDLL(None,use_errno=True)

def copy(src,dst):
    src,dst=Path(src),Path(dst)
    dst.parent.mkdir(parents=True,exist_ok=True)
    if src.stat().st_size<100_000_000:
        with src.open("rb") as reader,dst.open("xb") as writer:
            shutil.copyfileobj(reader,writer)
        shutil.copymode(src,dst)
        return str(dst)
    if LIB.clonefile(os.fsencode(src.resolve()),os.fsencode(dst),0):
        raise OSError(ctypes.get_errno(),str(src))
    return str(dst)

def tree(src,dst):
    shutil.copytree(src,dst,copy_function=copy,ignore=shutil.ignore_patterns('__pycache__','.cache','*.pyc','test','tests'))

def portable_python(root):
    assert sys.version_info[:2]==(3,12)
    home=root/'.venv'
    lib=home/'lib/python3.12'
    exe=home/'bin/python'
    copy(PY/'Resources/Python.app/Contents/MacOS/Python',exe)
    copy(PY/'Python',home/'Python')
    for item in (PY/'lib/python3.12').iterdir():
        if item.name in ('sitecustomize.py','site-packages','__pycache__','test','idlelib','tkinter','ensurepip') or item.is_symlink():continue
        (tree if item.is_dir() else copy)(item,lib/item.name)
    pending=[exe,*list((lib/'lib-dynload').glob('*.so'))]
    while pending:
        file=pending.pop()
        links=subprocess.check_output(['otool','-L',file],text=True).splitlines()[1:]
        args=[]
        for link in links:
            dep=link.strip().split(' (compatibility')[0]
            if not dep.startswith('/opt/homebrew/'):continue
            dest=home/Path(dep).name
            if not dest.exists():
                copy(Path(dep).resolve(),dest)
                pending.append(dest)
            rel='@loader_path/'+os.path.relpath(dest,file.parent)
            args.extend(['-id',rel] if dest==file else ['-change',dep,rel])
        if args:
            file.chmod(0o755)
            subprocess.run(['install_name_tool',*args,file],check=True)
            subprocess.run(['codesign','--force','--sign','-',file],check=True)
    tree(ROOT/'.venv/lib/python3.12/site-packages',lib/'site-packages')

def install(app):
    if app.exists():raise FileExistsError(app)
    app.parent.mkdir(parents=True,exist_ok=True)
    with TemporaryDirectory(dir=app.parent) as tmp:
        bundle=Path(tmp)/app.name
        shutil.copytree(ROOT/'Tackhammer.app',bundle,copy_function=copy,ignore=shutil.ignore_patterns('Runtime','Licenses.txt'))
        stage=bundle/'Contents/Resources/Runtime'
        portable_python(stage)
        tree(ROOT/'.mcp-sdk',stage/'MCP')
        for directory in ('model','model-fast','workbench/guest','workbench/embedding','workbench/web-runtime'):
            tree(ROOT/directory,stage/directory)
        for folder in (ROOT,ROOT/'inference',ROOT/'workbench',ROOT/'exact-edit'):
            for pattern in ('*.py','*.json','*-cost.jsonl'):
                for file in folder.glob(pattern):
                    if file.name != 'coding-model.json' and not file.name.startswith('browser-test'):
                        copy(file,stage/file.relative_to(ROOT))
        for name in ('attached.py','evidence_edits.py','train_repairs.py','mutations.py','router.json','locate.py'):
            copy(ROOT/'workbench/swe'/name,stage/'workbench/swe'/name)
        for directory in [ROOT/'exact-edit',*(ROOT/'workbench').glob('lora-*')]:
            for filename in ('adapter_config.json','adapters.safetensors'):
                file=directory/'adapter'/filename
                if file.is_file():copy(file,stage/file.relative_to(ROOT))
        bundle_models(stage)
        notices(bundle)
        bundle.rename(app)
    print(app)

if __name__=='__main__':
    install(Path(sys.argv[1]).absolute())
