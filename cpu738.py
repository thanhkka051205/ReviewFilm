"""CPU-only resource policy for Studio. Separate heavy inference lanes stay serialized.
Use bounded pools, not one process per scene. No quality changes are made here.
"""
from contextlib import contextmanager
from contextvars import copy_context
from concurrent.futures import ThreadPoolExecutor
import os
import threading
import time


def enabled():
    return os.environ.get('REVIEW_CPU_ONLY') == '1'


def setup():
    global _START_THREADS, _START_SLOTS
    if _START_THREADS is None:
        _START_SLOTS=capacity()
        _START_THREADS=max(1,min(8,cores()//_START_SLOTS))
    os.environ['REVIEW_CPU_ONLY']='1'
    os.environ['REVIEW_CPU_THREADS']=str(_START_THREADS)
    os.environ['CUDA_VISIBLE_DEVICES']='-1'
    os.environ['HIP_VISIBLE_DEVICES']='-1'
    os.environ['ROCR_VISIBLE_DEVICES']='-1'
    # Avoid nested BLAS/OpenMP thread pools; engines with explicit thread settings
    # can still use their configured CPU budget.
    for name in ('OMP_NUM_THREADS','OPENBLAS_NUM_THREADS','MKL_NUM_THREADS','NUMEXPR_NUM_THREADS'):
        os.environ[name]=str(inference_threads())


def cores():
    try:n=max(1,len(os.sched_getaffinity(0)))
    except (AttributeError,OSError):n=max(1,os.cpu_count() or 1)
    if os.name!='nt':
        try:
            from pathlib import Path
            quota,period=Path('/sys/fs/cgroup/cpu.max').read_text(encoding="utf-8").split()
            if quota!='max':n=min(n,max(1,int(quota)//int(period)))
        except (OSError,ValueError,ZeroDivisionError):pass
    return n


def available_gib():
    try:
        import psutil
        return psutil.virtual_memory().available / 1024**3
    except (ImportError,OSError,AttributeError):
        if os.name=='nt':
            try:
                import ctypes
                class Memory(ctypes.Structure):
                    _fields_=[('length',ctypes.c_ulong),('load',ctypes.c_ulong)]+[(x,ctypes.c_ulonglong) for x in ('total','available','page','page_available','virtual','virtual_available','extended')]
                m=Memory();m.length=ctypes.sizeof(m)
                if ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(m)):return m.available/1024**3
            except (AttributeError,OSError):pass
        return None


def capacity(n=None, ram=None):
    n=cores() if n is None else max(1,int(n))
    ram=available_gib() if ram is None else ram
    # Leave enough RAM for inference weights, OS and frame buffers.
    if n<6 or ram is None or ram<5:return 1
    if n<12 or ram<10:return 2
    return 3


_START_THREADS=None
_START_SLOTS=None

def inference_threads():
    inherited=os.environ.get("REVIEW_CPU_THREADS","")
    return _START_THREADS or (max(1,min(8,int(inherited))) if enabled() and inherited.isdecimal() else max(1,min(8,cores()//max(1,capacity()))))

def active_slots():
    return min(_START_SLOTS or 3,capacity())


def render_workers():
    return active_slots() if enabled() else 3


def episode_workers(requested,count):
    return max(1,min(int(requested),int(count),active_slots()))


_COND=threading.Condition()
_running=0
_local=threading.local()

@contextmanager
def slot(stop=None):
    """Bound total CPU-heavy stages across independent jobs. Reentrant in one thread."""
    from config import check_cancelled
    global _running
    if not enabled() or getattr(_local,'held',False):
        check_cancelled(stop);yield;return
    with _COND:
        while _running>=active_slots():
            check_cancelled(stop);_COND.wait(.2)
        check_cancelled(stop);_running+=1;_local.held=True
    try:yield
    finally:
        with _COND:
            _running-=1;_local.held=False;_COND.notify_all()


def pair(first,second,stop=None):
    """Run independent tasks with inherited quota/log context. Results keep input order.
    No parent slot: tasks may acquire their own slot/engine lock safely.
    """
    from config import check_cancelled
    check_cancelled(stop)
    if not enabled() or active_slots()<2:
        return first(),second()
    with ThreadPoolExecutor(max_workers=2,thread_name_prefix='cpu738') as pool:
        a=pool.submit(copy_context().run,first)
        b=pool.submit(copy_context().run,second)
        return a.result(),b.result()


def info():
    return {'cpu_only':enabled(),'logical_cores':cores(),'available_ram_gib':available_gib(),
            'heavy_slots':active_slots(),'inference_threads':inference_threads(),'render_workers':render_workers()}


# Separate stage wall-time accounting: parallel intervals may overlap.
from contextvars import ContextVar
_book=ContextVar('cpu738_book',default=None)
class StageBook:
    def __init__(self):self.rows=[];self.lock=threading.Lock();self.start=time.monotonic()
    def snapshot(self):
        with self.lock:return {'wall_seconds':round(time.monotonic()-self.start,3),'intervals':list(self.rows),'note':'Intervals can overlap; do not sum as total wall time.'}
@contextmanager
def stage(name):
    b=_book.get()
    if b is None:yield;return
    start=time.monotonic();ok=False
    try:yield;ok=True
    finally:
        with b.lock:b.rows.append({'stage':name,'start_sec':round(start-b.start,3),'elapsed_sec':round(time.monotonic()-start,3),'ok':ok})
