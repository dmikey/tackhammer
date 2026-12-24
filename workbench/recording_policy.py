"""Offline memory decisions using Impulse's local policy-lab budget."""
import ctypes
import os
import sys
import re

try:
    from impulse_media_plan import plan, MIB
except ImportError:
    from experiments.policy_lab.policies import plan, MIB


def estimated_headroom(free, inactive, file_backed):
    # Called only at normal OS pressure with no process limit. Inactive and
    # file-backed are overlapping pools, never add them together. A large
    # file cache permits a modestly smaller discount on inactive pages.
    estimate=free+inactive*3//5
    if inactive>=5*1024*MIB and file_backed>=inactive:
        estimate+=min(inactive//10,512*MIB)
    return estimate


def _host_headroom(libc):
    """Darwin VM_STATISTICS64 starts with free, active, inactive and wired pages."""
    try:
        # Oversize the buffer so future fields need no ABI changes.
        fields = (ctypes.c_uint32 * 128)()
        count = ctypes.c_uint32(len(fields))
        host = libc.mach_host_self()
        try:
            if libc.host_statistics64(host, 4, fields, ctypes.byref(count)) or count.value < 4:
                return 0
            # Inactive pages may require eviction. Discount them, and never
            # add speculative pages separately (already counted as free).
            size=os.sysconf('SC_PAGE_SIZE')
            # external_page_count follows throttled_count in vm_statistics64.
            external=fields[34] if count.value>=35 else 0
            return estimated_headroom(fields[0]*size,fields[2]*size,external*size)
        finally:
            task = ctypes.c_uint32.in_dll(libc, 'mach_task_self_')
            libc.mach_port_deallocate(task, host)
    except (AttributeError, OSError, ValueError):
        return 0


def _available(libc, pressure, resident_bytes=0, *, reuse=False):
    amount = 0
    if hasattr(libc, 'os_proc_available_memory'):
        libc.os_proc_available_memory.restype = ctypes.c_uint64
        amount = libc.os_proc_available_memory()
    if reuse:
        # No invented headroom on a failed reading. A resident checkpoint
        # only needs room for new work, not a second copy of its weights.
        return amount or _host_headroom(libc)
    if not amount and pressure == 1:
        amount = _host_headroom(libc)
        # The host estimate excludes resident weights. Count only reusable
        # allocations, capped to reserve at least 1.5 GiB of actual headroom.
        if amount >= 1536 * MIB:
            amount += min(2048 * MIB, max(0, resident_bytes))
    return amount or 1536 * MIB


def capped(available):
    """An optional live test ceiling can only reduce measured headroom."""
    cap=os.getenv('TACKHAMMER_MEMORY_BUDGET_MIB','')
    if cap.isascii() and cap.isdecimal() and len(cap)<=6:
        available=min(available,int(cap)*MIB)
    path=os.getenv('TACKHAMMER_MEMORY_CEILING_FILE')
    if path:
        try:
            import stat
            if not stat.S_ISREG(os.lstat(path).st_mode):
                return 0
            with open(path,'rb') as stream:
                value=stream.read(12).strip()
            if not value.isdigit() or len(value)>6:
                return 0
            available=min(available,int(value)*MIB)
        except OSError:
            return 0
    return available


def chat_capacity(large, available, pressure, repeated, heavy):
    choice=plan(large,available,pressure,repeated)
    # Explicit Heavy chat can spend 128 MiB of the normal 384 MiB margin.
    # Keep the 3200 MiB working estimate plus 256 MiB, without extra cache
    # retention or concurrent delegation. Never relax an OS pressure warning.
    if (heavy and large and pressure==1 and choice.model=='0.8B'
            and available >= (3200+256)*MIB):
        from dataclasses import replace
        return replace(choice,model='4B',retain=0,delegate=False)
    return choice


def foreground_chat(request):
    return bool(request.get('_interactive') and request.get('mode') in ('Automatic','4B local')
                and request.get('operation',request.get('_chat_operation')) in ('chat','side')
                and not request.get('scheduled_delivery') and not request.get('conserve_energy'))


def _reuse(pressure, resident_bytes, required):
    # Only a verified resident model can ride through a warning. Honour
    # explicit test ceilings even when the model is already in memory.
    return bool(resident_bytes and pressure in (1,2) and capped(required)>=required)


def budget(large=False, repeated=False, *, resident_bytes=0, heavy=False, foreground=False):
    pressure = ctypes.c_int(2)
    available = 1536 * MIB
    if sys.platform == 'darwin':
        libc = ctypes.CDLL(None)
        length = ctypes.c_size_t(ctypes.sizeof(pressure))
        status=libc.sysctlbyname(b'kern.memorystatus_vm_pressure_level',ctypes.byref(pressure),
                                 ctypes.byref(length),None,0)
        reuse=(foreground and large and not status and
               _reuse(pressure.value,resident_bytes,(3456 if heavy else 3584)*MIB))
        available=_available(libc,pressure.value,resident_bytes,reuse=reuse)
        if reuse:
            from dataclasses import replace
            choice=plan(False,capped(available),pressure.value,False)
            if choice.model=='defer':return choice
            return replace(choice,model='4B',retain=0,delegate=False)
    # A caller sharing the machine may lower the admission budget. This
    # never overrides OS pressure or grants additional memory.
    available = capped(available)
    return chat_capacity(large,available,pressure.value,repeated,heavy)


def answer(request, chat, release):
    rows = request.get('media_notes',[])
    conserve = request.get('conserve_energy',False)
    decision = budget(not conserve and request.get('mode') in ('Automatic','4B local') and len(rows)>4)
    if decision.model == 'defer':
        release()
        return dict(answer='Memory is tight. The transcript is available for search and playback.',route='Local recordings')
    # Keep verified observations apart from instructions and never enter action dispatch.
    notes = '\n'.join(' '.join(row[:450].splitlines()) for row in rows[:decision.lines])[:4800]
    if not notes:
        return dict(answer='No matching segment found.',route='Local recordings')
    payload = dict(instruction=request['instruction'],mode='Automatic',root='',network_allowed=False,
                     _media_context=notes,_media_small=decision.model != '4B',
                     spoken_style=request.get('spoken_style'),history=[],_fixture_hits=[],_conversation_only=True)
    stamps = set(re.findall(r'^\[([0-9:]+)\]',notes,re.M))
    # The UI always links the supplied cues. A missing inline citation is fine.
    def valid_timestamps(result):
        text = result.get('answer') or ''
        cited = re.findall(r'\[(\d{1,2}:\d{2}(?::\d{2})?)\]',text)
        return bool(text.strip()) and all(t.lstrip('0') in valid for t in cited)
    valid = {t.lstrip('0') for t in stamps}
    result = chat(payload)
    if result.get('error') or result.get('route') in ('Stopped','Redirected'):
        return result
    uncertain = not valid_timestamps(result) or result.get('truncated')
    if uncertain and not conserve and budget().delegate:
        result = chat(dict(payload,_media_context=notes+
            '\nUse only the timestamps above. Give a short answer, or say what evidence is missing.'))
    if result.get('error') or result.get('route') in ('Stopped','Redirected'):
        return result
    if not valid_timestamps(result) or result.get('truncated'):
        return dict(answer='I couldn’t verify that answer. Select a timestamp below to check the recording.',route='Local recordings')
    return result


def admits_middle(request, *, resident_bytes=0):
    """Reserve for a cold load or reuse a resident foreground checkpoint."""
    if sys.platform != 'darwin' or request.get('conserve_energy') or request.get('mode') != 'Automatic':
        return False
    libc = ctypes.CDLL(None)
    pressure = ctypes.c_int(2)
    length = ctypes.c_size_t(ctypes.sizeof(pressure))
    if libc.sysctlbyname(b'kern.memorystatus_vm_pressure_level', ctypes.byref(pressure),
                         ctypes.byref(length), None, 0):
        return False
    if foreground_chat(request) and _reuse(pressure.value,resident_bytes,2816*MIB):
        room=_available(libc,pressure.value,reuse=True)
        return plan(False,capped(room),pressure.value,False).model!='defer'
    if pressure.value != 1:return False
    available = _available(libc, pressure.value, resident_bytes)
    available = capped(available)
    return available >= 2816 * MIB
