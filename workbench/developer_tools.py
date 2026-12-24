"""Advisory engineering guidance and deterministic, bounded inspection."""
import json
from pathlib import Path
import re

ADVICE={
    'environment':'Use /environment to check the offline tool cache. Separate missing compilers from project defects.',
    'modules':'Trace imports and actual exports before editing. Put shared logic in one module, compose it from the entry point and run an integration check.',
    'format':'Inspect repository style and formatter configuration. Keep formatting separate from behavioral changes. Check the diff and run the project formatter in check mode.',
    'files':'Resolve the workspace-relative path first. Check for missing parents, case mismatches and symlinks. Preserve unrelated edits.',
    'tests':'Reproduce the failure first. Add a minimal regression case. Compare the observed and expected behavior, repair and rerun.',
    'server':'Check the guest listener and PORT, then verify the forwarded URL and response body in the browser.'}


def guidance(prompt,loader,home):
    from specialists import predict
    if not re.search(r'(?i)\b(?:project|compiler|toolchain|sdk|debug|error|build|module|import|formatter|lint|code|runtime|tests?|stack trace|symlink|dependency|refactor)\b',prompt):
        return ''
    label=predict('developer','Developer triage: '+prompt[:220],loader,home)
    return ADVICE.get(label,'')


def environment():
    import tool_guest
    rows=['Offline VM tool cache']
    for language,packages in tool_guest.PACKAGES.items():
        pkg=packages.split()[0]
        try:
            entries=json.loads(tool_guest.manifest(language).read_text())
            version=next((m[1] for item in entries if (m:=re.fullmatch(
                re.escape(pkg)+r'-([0-9][\w.+-]{0,60})\.apk',item))),None)
            state='cached '+version if version else 'version unknown'
        except FileNotFoundError:
            state='not cached'
        except (OSError,ValueError,TypeError):
            state='unreadable manifest'
        rows.append(f'- {language} ({pkg}) · {state}')
    return '\n'.join(rows)


def style(files):
    from workspace import EXTENSIONS
    warnings=[]
    checked=0
    for name,data in files.items():
        if Path(name).suffix not in EXTENSIONS or not data or len(data)>256000 or b'\0' in data:
            continue
        checked+=1
        if not data.endswith(b'\n'):
            warnings.append(f'{name} · missing final newline')
        for line,row in enumerate(data.splitlines(),1):
            if row.endswith((b' ',b'\t')) and not name.endswith('.md'):
                warnings.append(f'{name}:{line} · trailing whitespace')
            if len(warnings)>=20:
                return '\n'.join(warnings[:20])
    return '\n'.join(warnings) or f'No whitespace warnings in {checked} text files.'
