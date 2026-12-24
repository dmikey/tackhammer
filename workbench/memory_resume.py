"""Wait at a model admission point, never by replaying an agent request."""
import os
import time
from pathlib import Path


def wait_ready(request, ready, label, report, *, slot=None, on_wait=None, timeout=180, clock=time.monotonic, sleep=time.sleep):
    if (not request.get('_interactive') or request.get('conserve_energy')
            or request.get('scheduled_delivery') or request.get('operation',request.get('_chat_operation')) not in ('chat','side')):
        return False
    telemetry=os.getenv('IMPULSE_STUDIO_TELEMETRY')
    steer=Path(telemetry+'.steer') if telemetry and request.get('steerable') else None
    end=float('inf') if timeout is None else clock()+timeout
    if slot is not None:slot.release()
    report('Waiting for memory · '+label)
    stable=0
    last=None
    next_probe=clock()
    def reacquire():
        def cancelled():
            return clock()>=end or bool(steer and steer.exists())
        if steer is None and timeout is None:
            slot.acquire(on_wait,foreground=True)
        else:
            slot.acquire(on_wait,foreground=True,cancelled=cancelled)
        if cancelled():
            slot.release()
            report(('Memory wait timed out · ' if clock()>=end else 'Memory wait interrupted · ')+label)
            return False
        return True
    while clock()<end:
        if steer and steer.exists():
            report('Memory wait interrupted · '+label)
            return False
        sample=ready()
        # A resident background model can itself keep headroom below the
        # threshold. Request a handoff, then measure again without its weights.
        if (not sample and timeout is None and slot is not None
                and clock()>=next_probe and slot.occupied()):
            if not reacquire():return False
            admitted=False
            try:
                if ready():
                    sleep(.25)
                    if ready() and not (steer and steer.exists()):
                        report('Memory available · resuming '+label)
                        admitted=True
                        return True
            finally:
                if not admitted:slot.release()
            next_probe=clock()+7
        stable=(stable+1 if sample==last else 1) if sample else 0
        last=sample
        if stable>=2 and slot is not None:
            if not reacquire():return False
            try:
                if steer and steer.exists():
                    slot.release()
                    report('Memory wait interrupted · '+label)
                    return False
                if clock()<end and ready()==sample:
                    report('Memory available · resuming '+label)
                    return True
            except BaseException:
                slot.release()
                raise
            slot.release()
            stable=0
        if stable>=2:
            report('Memory available · resuming '+label)
            return True
        delay=.25 if slot is not None and (sample or timeout is not None) else 1
        sleep(min(delay,max(0,end-clock())))
    report('Memory wait timed out · '+label)
    return False


def wait_choice(request, choose, label, report, **options):
    """Keep the model admitted by the last sample. Do not resample after reporting resume."""
    admitted=None
    def ready():
        nonlocal admitted
        admitted=choose()
        return admitted
    return admitted if wait_ready(request,ready,label,report,**options) else None


def admission_probe(measure, *, required, preferred, grace=5, clock=time.monotonic):
    """Allow a short recovery window for preferred weights. Never waive a requirement."""
    until=clock()+grace
    def probe():
        limits=measure()
        if limits.defer:return False
        if not limits.lean:return '4B'
        if required or (preferred and clock()<until):return False
        return 'compact'
    return probe
