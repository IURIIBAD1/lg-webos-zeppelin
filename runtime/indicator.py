"""Short renewable Magic Remote lease. Never send non-volume input to the player."""
import fcntl
import os
from pathlib import Path
import select
import signal
import socket
import struct
import subprocess
import sys
import time

OFF = Path(__file__).with_name('lg-indicator.off')
EVENT = struct.Struct('@llHHi')
GRAB = 0x40044590
SOURCE = '/dev/input/event2'
DEST = '/dev/input/event3'
KEYS = {(114,1):b'-', (114,2):b'<', (115,1):b'+', (115,2):b'>'}
VOLUME = {val[0]:key for key,val in KEYS.items()}
LEASE = 1.6


def enabled():
    return not OFF.exists()


def supported():
    import tvroute as tv
    info=tv.call('com.webos.service.tv.systemproperty/getSystemInfo',keys=['modelName','firmwareVersion'])
    return (info.get('modelName','').split('.')[0]=='OLED77C5RLA'
            and info.get('firmwareVersion')=='43.21.77')


def bits(fd, request):
    buf=bytearray(96)
    fcntl.ioctl(fd,request,buf,True)
    return bytes(buf)


def compatible(source, dest):
    for num,fd in enumerate((source,dest)):
        device=Path('/sys/class/input/event'+str(2+num))
        if (device/'device/name').read_text().strip()!='LGE M-RCU - Builtin [%d]'%num:
            return False
        if (device/'dev').read_text().strip()!='%d:%d'%(os.major(os.fstat(fd).st_rdev),os.minor(os.fstat(fd).st_rdev)):
            return False
    for kind in (0,1,2,3):
        data=bits(source,0x80604520+kind)
        if data!=bits(dest,0x80604520+kind):return False
        if kind==1 and not all(data[k//8] & (1<<(k%8)) for k in (28,103,114,115,116,272)):
            return False
    for axis,limit in enumerate((1920,1080)):
        for fd in (source,dest):
            info=bytearray(24)
            fcntl.ioctl(fd,0x80184540+axis,info,True)
            if struct.unpack('=6i',info)[1:3]!=(0,limit):return False
    return True


def split(raw, held):
    """Pass through navigation, pointer, mute and power. Only VOL+/- leave this process."""
    data=bytearray()
    volume=bytearray()
    for i,(_,_,kind,code,value) in enumerate(EVENT.iter_unpack(raw)):
        if kind==0 and code==3:
            raise OSError('input overrun')
        if kind==1 and code in (114,115):
            volume.extend(KEYS.get((code,value),b''))
            continue
        if kind==1:
            if value==1:held.add(code)
            elif value==0:held.discard(code)
        data.extend(raw[i*EVENT.size:(i+1)*EVENT.size])
    return data,volume


def release_keys(fd,held):
    if held:
        releases=b''.join(EVENT.pack(0,0,1,k,0) for k in sorted(held))
        os.write(fd,releases+EVENT.pack(0,0,0,0,0))


def forward(sock,source,dest):
    held=set()
    signal.signal(signal.SIGALRM,signal.SIG_DFL)
    signal.setitimer(signal.ITIMER_REAL,LEASE)
    try:
        fcntl.ioctl(source,GRAB,1)
        sock.sendall(b'R')
        until=time.monotonic()+LEASE-.3
        while enabled() and time.monotonic()<until:
            ready=select.select([sock,source],[],[],.12)[0]
            if sock in ready:
                msg=sock.recv(64)
                if not msg or msg.strip(b'.'):return
                until=time.monotonic()+LEASE-.3
                signal.setitimer(signal.ITIMER_REAL,LEASE)
            if source in ready:
                raw=os.read(source,64*EVENT.size)
                if not raw:return
                data,vol=split(raw,held)
                if data and os.write(dest,data)!=len(data):raise OSError('short relay write')
                if vol:sock.sendall(vol)
    finally:
        try:fcntl.ioctl(source,GRAB,0)
        finally:
            release_keys(dest,held)
            signal.setitimer(signal.ITIMER_REAL,0)


def run(sock):
    if not enabled() or not supported():return
    flags=os.O_NONBLOCK|os.O_CLOEXEC
    source=os.open(SOURCE,os.O_RDONLY|flags)
    try:
        dest=os.open(DEST,os.O_RDWR|flags)
        try:
            if not compatible(source,dest):return
            sock.setblocking(False)
            if not select.select([sock],[],[],1)[0] or not sock.recv(64):return
            if any(bits(source,0x80604518)) or any(bits(dest,0x80604518)):
                return 2
            # Discard events already delivered by LG before the exclusive interval.
            if select.select([source],[],[],0)[0]:return 2
            if enabled():forward(sock,source,dest)
        finally:os.close(dest)
    finally:os.close(source)


class Controller:
    """The worker renews only while the TV route and the speaker stream are healthy."""
    def __init__(self):
        self.proc=self.sock=None
        self.ready=self.failed=False
        self.next=0.

    def close(self):
        if self.sock:
            self.sock.close()
            self.sock=None
        if self.proc:
            try:self.proc.wait(timeout=.42)
            except subprocess.TimeoutExpired:
                self.proc.kill()
                self.proc.wait(timeout=1)
            self.proc=None
        self.ready=False

    def step(self, healthy):
        now=time.monotonic()
        if not enabled():
            self.close()
            self.failed=False
            return
        if not healthy:
            self.close()
            return
        if self.proc and self.proc.poll() is None and self.sock is None:return
        if self.proc and self.proc.poll() is not None:
            self.failed=self.proc.returncode!=2
            self.close()
            self.next=now+1
        if self.failed or now<self.next:return
        if not self.proc:
            self.sock,other=socket.socketpair()
            self.sock.setblocking(False)
            with other:
                self.proc=subprocess.Popen([sys.executable,'-B',str(Path(__file__).resolve()),str(other.fileno())],
                        pass_fds=(other.fileno(),),stdin=subprocess.DEVNULL,
                        stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
        self.sock.sendall(b'.')
        self.next=now+.25

    def read(self):
        msg=self.sock.recv(64)
        if not msg:
            self.sock.close()
            self.sock=None
            self.ready=False
            return []
        if b'R' in msg:self.ready=True
        return [VOLUME[b] for b in msg if b in VOLUME]


if __name__=='__main__':
    with socket.socket(fileno=int(sys.argv[1])) as channel:
        sys.exit(run(channel))
