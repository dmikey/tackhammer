"""Probe only fresh, isolated copies. Never trust a page to issue repair commands."""
from pathlib import Path
import subprocess,json

class InvalidPage(ValueError):
    """A generated document failed a check that another draft may fix."""


DIAGNOSIS={
    'mismatch':'Interaction did not produce the expected result.',
    'skipped':'Interaction could not be uniquely replayed.',
    'error':'Script exception on load or interaction. Check DOM references and event bindings.',
    'blank':'Empty page. Initialize visible content.',
    'inert':'Buttons produced no visible change. Wire actions to visible results.',
    'state':'A tab or disclosure did not update its selected or expanded state and controlled panel together.',
    'invalid':'An interaction produced an invalid output value. Validate input and handle empty states.',
    'overflow':'Horizontal overflow on desktop or mobile.'
}

CHECK=Path(__file__).resolve().parents[3]/'MacOS'/'TackhammerHTMLCheck'
FIT="""<style data-tackhammer="fit">@media(max-width:640px){
body,main,section,form,article,header,footer,aside,div,fieldset{box-sizing:border-box;min-width:0;max-width:100%}
body{margin-inline:0;overflow-wrap:anywhere}img,video,canvas,input,button,textarea,svg{max-width:100%}
pre,table{display:block;max-width:100%;overflow:auto}
}</style>"""


def check(page,scenario=None):
    if not CHECK.is_file():
        if Path(__file__).resolve().parents[2].name=='Resources':
            raise ValueError('The HTML checker is missing. Rebuild Tackhammer to verify previews.')
        return set()
    try:
        cmd=[str(CHECK)]
        if scenario:
            cmd.append('--scenario')
            page=json.dumps(scenario)+'\n'+page
        result=subprocess.run(cmd,input=page,text=True,capture_output=True,timeout=10)
    except (OSError,subprocess.TimeoutExpired) as exc:
        raise ValueError('The isolated preview could not finish testing.') from exc
    flags=set(result.stdout.strip().split(','))
    if result.returncode or flags-{'ok'}-DIAGNOSIS.keys():
        raise ValueError('The isolated preview could not finish testing.')
    return flags-{'ok'}


def verify(page):
    flags=check(page)
    if 'overflow' in flags and FIT not in page:
        import re
        page=re.sub(r'(?i)</head\s*>',lambda m:FIT+m[0],page,count=1) if '</head>' in page.lower() else FIT+page
        flags=check(page)
    if flags:
        reason=' '.join(DIAGNOSIS[k] for k in sorted(flags))
        raise InvalidPage('Preview failed after checking desktop and mobile layouts ('+reason+'). Previous version preserved.')
    return page
