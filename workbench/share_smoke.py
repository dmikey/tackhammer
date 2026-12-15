"""Exercise live host updates, write protection and isolation on Apple Silicon."""
import os
from pathlib import Path
import select
import subprocess
import sys
import tempfile
import time

from guest_check import check

with tempfile.TemporaryDirectory() as temp:
    base = Path(temp).resolve()
    root = base/'chosen folder'
    root.mkdir()
    note = root/'note'
    note.write_text('before')
    (base/'outside').write_text('private')
    (root/'link').symlink_to(base/'outside')
    answer = check(b'cat note && test ! -r link && test ! -e /sys/class/net/eth0 && ! touch other', '', bash=True,shared=str(root))
    print(answer)
    assert answer['answer'].startswith('Exit 0\nbefore') and not (root/'other').exists()
    process = subprocess.Popen([sys.executable,'-B',str(Path(__file__).with_name('terminal_session.py')),temp,'','offline',str(root)],
                               stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=subprocess.STDOUT)
    def wait_for(marker):
        data=b''
        deadline=time.monotonic()+20
        while time.monotonic()<deadline and select.select([process.stdout],[],[],10)[0]:
            chunk=os.read(process.stdout.fileno(),4096)
            if not chunk:break
            data+=chunk
            if marker in data:return
        raise AssertionError(data[-500:])
    try:
        wait_for(b'TACK_READY')
        process.stdin.write(b'cat note; echo\n')
        process.stdin.flush()
        wait_for(b'before')
        note.write_text('after')
        process.stdin.write(b'sleep 2; cat note; echo; echo bad >note || echo blocked\n')
        process.stdin.flush()
        wait_for(b'after')
        process.stdin.write(b'echo bad >note || echo protected\n')
        process.stdin.flush()
        wait_for(b'protected')
        assert note.read_text()=='after'
        print('Live read-only VM checks passed')
    finally:
        process.terminate()
        process.wait(timeout=8)
