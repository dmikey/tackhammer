"""Live, public network smoke test. Run with the desktop app closed."""
from pathlib import Path
import subprocess
import tempfile
import time

APP=Path.home()/'Applications/Tackhammer.app'
BINARY=APP/'Contents/MacOS/Tackhammer'

def run():
    running=subprocess.check_output(['ps','-axo','command='],text=True)
    if any(line.strip()==str(BINARY) for line in running.splitlines()):
        raise RuntimeError('Close the normal window before the isolated test.')
    with tempfile.TemporaryFile(mode='w+') as log:
        child=subprocess.Popen([str(BINARY),'--verify-background-search',
            '-ApplePersistenceIgnoreState','YES','-memoryEnabled','NO',
            '-idleSuggestions','NO','-projectRecall','NO','-workOffline','NO',
            '-approvals','Auto','-workspace',''],stdout=log,stderr=subprocess.STDOUT)
        start=time.monotonic()
        activated=False
        try:
            while child.poll() is None:
                elapsed=time.monotonic()-start
                if elapsed>270:raise TimeoutError('Search test did not finish')
                if not activated and elapsed>3:
                    # Read without changing the child's file offset.
                    import os
                    output=os.pread(log.fileno(),8192,0)
                    if b'Submitting ' in output:
                        activated=True
                    elif b'ApplePersistenceIgnoreState:' in output or elapsed>60:
                        if child.poll() is None:
                            subprocess.run(['open',str(APP)],check=True,timeout=10)
                        activated=True
                time.sleep(.25)
        finally:
            if child.poll() is None:
                child.terminate()
                child.wait(timeout=10)
            log.seek(0)
            report=log.read()
            print(report)
        if child.returncode or not report.count('Submitting ') or report.count('Submitting ')!=report.count('Browser observed'):
            raise RuntimeError(f'Incomplete browser run ({child.returncode})')

if __name__=='__main__':run()
