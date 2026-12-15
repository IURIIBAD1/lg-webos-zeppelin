"""Volume listener with automatic Magic Remote forwarding."""
import array, fcntl, os, select, struct, time
from pathlib import Path
import renderer, indicator, subprocess, queue, threading

EVENT = struct.Struct('@llHHi')
KEYS = {113,114,115}

def open_remotes():
    fds=[]
    for base in Path('/sys/class/input').glob('event*'):
        fd=None
        try:
            name=(base/'device/name').read_text().strip()
            if not name.startswith(('LGE RCU','LGE M-RCU','LGE W-RCU','LGE Simple Premium')):
                continue
            fd=os.open('/dev/input/'+base.name,os.O_RDONLY|os.O_NONBLOCK|os.O_CLOEXEC)
            caps=bytearray(96)
            fcntl.ioctl(fd,0x80604521,caps,True)   # EVIOCGBIT(EV_KEY)
            if not all(caps[k//8] & (1<<(k%8)) for k in KEYS):continue
            bits=array.array('B',[0]*96)
            for k in KEYS:bits[k//8]|=1<<(k%8)
            # EVIOCSMASK, private to this read-only fd. No grab and no injection.
            fcntl.ioctl(fd,0x40104593,struct.pack('=IIQ',1,len(bits),bits.buffer_info()[0]))
            types=array.array('B',[2,0,0,0])
            fcntl.ioctl(fd,0x40104593,struct.pack('=IIQ',0,len(types),types.buffer_info()[0]))
            fds.append(fd)
            fd=None
        except OSError:
            pass
        finally:
            if fd is not None: os.close(fd)
    return fds

class Filter:
    def __init__(self):
        self.last=(-1,0.)
    def process(self,code,value,now):
        if code not in KEYS or value not in (1,2) or (value==2 and code==113):
            return False
        holdoff=.16 if value==2 else (.25 if code==113 else .07)
        if code==self.last[0] and now-self.last[1]<holdoff:
            return False
        self.last=(code,now)
        return True

def volume_worker(pending,cancel,owned,report,lost):
    """Serialize speaker I/O separately so network waits never block the remote."""
    while not cancel.is_set():
        try:code,stamp=pending.get(timeout=.25)
        except queue.Empty:continue
        if cancel.is_set() or time.monotonic()-stamp>.45:continue
        try:
            if not owned():
                lost.set()
                continue
            if cancel.is_set() or time.monotonic()-stamp>.65:continue
            value=renderer.key(code)
            if not cancel.is_set():report('volume',value)
        except Exception as e:
            # One failed volume request says nothing about stream ownership.
            if not cancel.is_set():report('volume_error',type(e).__name__)


def listen(cancel,owned,report,healthy=lambda:False):
    gate=Filter()
    pending=queue.Queue(maxsize=1)
    lost=threading.Event()
    worker=threading.Thread(target=volume_worker,args=(pending,cancel,owned,report,lost),daemon=True)
    worker.start()
    relay=indicator.Controller()
    fds=[]
    refresh=0.
    try:
        while not cancel.is_set():
            if time.monotonic()>=refresh:
                for fd in fds:os.close(fd)
                fds=open_remotes()
                report('remotes',len(fds))
                refresh=time.monotonic()+(60 if fds else 4)
            try:
                if lost.is_set():
                    lost.clear()
                    relay.close()
                    relay.next=time.monotonic()+2
                relay.step(bool(fds) and healthy() and worker.is_alive())
                report('indicator','active' if relay.ready else 'fallback' if relay.failed else 'inactive')
                inputs=fds+([relay.sock] if relay.sock else [])
                for fd in select.select(inputs,[],[],.12)[0]:
                    if fd is relay.sock:
                        presses=relay.read()
                    else:
                        raw=os.read(fd,EVENT.size*64)
                        if not raw: raise OSError('device gone')
                        presses=[(c,v) for _,_,kind,c,v in EVENT.iter_unpack(raw)
                                 if kind==1 and c in KEYS and v in (1,2)]
                    if not presses: continue
                    code,value=presses[-1]
                    if not gate.process(code,value,time.monotonic()): continue
                    try:pending.put_nowait((code,time.monotonic()))
                    except queue.Full:pass
            except (OSError,ValueError,subprocess.SubprocessError):
                relay.close()
                relay.failed=True
                refresh=0.
                cancel.wait(.4)
    finally:
        cancel.set()
        relay.close()
        report('indicator','inactive')
        for fd in fds:os.close(fd)
