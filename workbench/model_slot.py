"""Share model residency across local workers, independently of task execution."""
import fcntl
import os
from pathlib import Path
import tempfile
import select
import time


class ChatInterrupted(Exception):
    """The user redirected the pending turn before model admission."""


class ModelSlot:
    def __init__(self, directory=None):
        self.directory=Path(directory or tempfile.gettempdir())/('tackhammer-model-'+str(os.getuid()))
        self.active=None
        self.steer_path=None

    def _open(self,name):
        self.directory.mkdir(mode=0o700,exist_ok=True)
        info=self.directory.lstat()
        if self.directory.is_symlink() or info.st_uid!=os.getuid() or info.st_mode & 0o077:
            raise PermissionError('Unsafe model coordination directory')
        return os.fdopen(os.open(self.directory/name,os.O_CREAT|os.O_RDWR|os.O_NOFOLLOW,0o600),'r+b')

    def acquire(self, on_wait=None, *, foreground=False, cancelled=None):
        if self.active is None:
            with self._open('waiting') as waiting, self._open('foreground') as priority:
                if foreground:
                    fcntl.flock(priority, fcntl.LOCK_SH)
                fcntl.flock(waiting,fcntl.LOCK_SH)
                handle=self._open('resident')
                try:
                    # Never enqueue background inference ahead of future chat.
                    # Serialize background contenders, rechecking chat admission
                    # on every resident probe without holding the priority gate.
                    with self._open('batch') as batch:
                        if not foreground:
                            fcntl.flock(batch,fcntl.LOCK_EX)
                        while True:
                            if foreground and self.steer_path and self.steer_path.exists():
                                raise ChatInterrupted()
                            try:
                                if not foreground:
                                    fcntl.flock(priority,fcntl.LOCK_EX|fcntl.LOCK_NB)
                                try:
                                    fcntl.flock(handle,fcntl.LOCK_EX|fcntl.LOCK_NB)
                                finally:
                                    if not foreground:
                                        fcntl.flock(priority,fcntl.LOCK_UN)
                                break
                            except BlockingIOError:
                                if on_wait is not None:
                                    on_wait()
                                    on_wait=None
                                if foreground and cancelled is None and self.steer_path is None:
                                    fcntl.flock(handle,fcntl.LOCK_EX)
                                    break
                                if cancelled is not None and cancelled():
                                    handle.close()
                                    return None
                                time.sleep(.04)
                except BaseException:
                    handle.close()
                    raise
                self.active=handle
        return self.active.fileno()

    def occupied(self):
        return self.active is None and self._contended('resident')

    def waiting(self):
        if self.active is None:return False
        return self._contended('waiting')

    def foreground_waiting(self):
        return self._contended('foreground')

    def _contended(self, name):
        with self._open(name) as handle:
            try:fcntl.flock(handle,fcntl.LOCK_EX|fcntl.LOCK_NB)
            except BlockingIOError:return True
        return False

    def wait_for_input(self, stream, unload, timeout=90):
        """Yield idle model memory to contenders while keeping chat reachable."""
        deadline = time.monotonic() + timeout
        while True:
            if self.waiting():
                # A queued message is ready work, not an idle session. Avoid
                # reloading the model between consecutive interactive turns.
                # Let a just-completed foreground turn hand its warm state to
                # the next queued message. Never delay another foreground app.
                grace=0 if self.foreground_waiting() else min(.35,max(0,deadline-time.monotonic())*0.25)
                if select.select([stream], [], [], grace)[0]:
                    return True
                unload()
                self.release()
            remaining = max(0, deadline - time.monotonic())
            delay = min(0.06, remaining) if self.active is not None else remaining
            if select.select([stream], [], [], delay)[0]:
                return True
            if time.monotonic() >= deadline:
                return False

    def release(self):
        if self.active is not None:
            self.active.close()
            self.active=None

    def __enter__(self):return self.acquire()
    def __exit__(self,*args):self.release()
