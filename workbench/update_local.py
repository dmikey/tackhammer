"""Publish a verified local build at one stable path on macOS."""
import ctypes
import os
import plistlib
import subprocess
from pathlib import Path
from tempfile import TemporaryDirectory

ROOT = Path(__file__).resolve().parents[1]
APP = Path.home() / 'Applications' / 'Tackhammer.app'


def identity(app):
    if app.is_symlink():
        raise ValueError(f'Refusing symlink at {app}')
    with (app / 'Contents/Info.plist').open('rb') as stream:
        meta = plistlib.load(stream)
    if (meta.get('CFBundleIdentifier'), meta.get('CFBundleExecutable')) != ('com.radninja.editlab', 'Tackhammer'):
        raise ValueError(f'Unexpected application at {app}')
    binary = app / 'Contents/MacOS/Tackhammer'
    return app.stat().st_ino, binary.stat().st_ino, binary.stat().st_mtime_ns


def publish(candidate, target, original):
    identity(candidate)
    subprocess.run(['codesign', '--verify', '--strict', candidate], check=True)
    if original is None:
        mode = 4  # RENAME_EXCL prevents overwriting a concurrent installation.
    else:
        if identity(target) != original:
            raise RuntimeError('Tackhammer changed during the build. Keeping the newer installation.')
        mode = 2  # RENAME_SWAP leaves the old app in the temporary directory.
    libc = ctypes.CDLL(None, use_errno=True)
    if libc.renamex_np(os.fsencode(candidate), os.fsencode(target), mode):
        code = ctypes.get_errno()
        raise OSError(code, os.strerror(code), str(target))


def preflight(app):
    print('Preparing Tackhammer for first launch…', flush=True)
    result = subprocess.run([app / 'Contents/MacOS/Tackhammer', '--preflight-launch'],
                            check=True, capture_output=True, text=True, timeout=180)
    if result.stdout.strip() != 'Tackhammer ready':
        raise RuntimeError('Tackhammer did not finish its launch check.')


def update():
    APP.parent.mkdir(parents=True, exist_ok=True)
    original = identity(APP) if APP.exists() else None
    with TemporaryDirectory(dir=APP.parent, prefix='.tack-build-', suffix='.noindex') as folder:
        candidate = Path(folder) / APP.name
        if original:
            subprocess.run(['/bin/cp', '-cR', APP, candidate], check=True)
        subprocess.run(['zsh', 'workbench/build.sh', '--stage', candidate], cwd=ROOT, check=True)
        subprocess.run(['codesign', '--force', '--sign', '-', candidate], check=True)
        staged = identity(candidate)
        publish(candidate, APP, original)
        try:
            preflight(APP)
        except Exception:
            # Restore the previous bundle only if the installed copy is still ours.
            if original and identity(candidate) == original and identity(APP) == staged:
                publish(candidate, APP, staged)
            raise
    print(f'Installed {APP}. Relaunch Tackhammer to use this build.')


if __name__ == '__main__':
    update()
