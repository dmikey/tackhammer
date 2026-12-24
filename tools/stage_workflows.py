"""Make a diagnostic clone. Never change the installed app or its feed."""
import shutil,subprocess,sys
from pathlib import Path

def stage(output):
    app=output/'Tackhammer.app'
    output.mkdir(mode=0o700)
    source=Path.home()/'Applications/Tackhammer.app'
    subprocess.run(['cp','-cR',source,app],check=True)
    runtime=app/'Contents/Resources/Runtime/workbench'
    engine=runtime/'engine.py'
    text=engine.read_text()
    pos=text.index('    from profiles import resolve_command',text.index('def handle(request,'))
    hook="""    if (request.get('operation')=='chat' and os.environ.get('TACKHAMMER_SPECIALIST_CHECK')
            and os.environ.get('TACKHAMMER_TEST_PROJECT_GOAL') and os.environ.get('TACKHAMMER_VERIFY_LANES')):
        from native_specialist_check import compare
        return compare(request,sys.modules[__name__])
"""
    if hook not in text:
        engine.write_text(text[:pos]+hook+text[pos:])
    shutil.copyfile(Path(__file__).with_name('specialist_workflows.py'),runtime/'native_specialist_check.py')
    subprocess.run(['codesign','-f','-s','-',app],check=True)
    subprocess.run(['codesign','--verify','--strict',app],check=True)

if __name__=='__main__':stage(Path(sys.argv[1]).resolve())
