"""Short renewable Magic Remote lease. Never send non-volume input to the player."""
import fcntl
import os
from pathlib import Path
import select
import signal
import stat
import socket
import struct
import subprocess
import sys
import time

EVENT = struct.Struct('@llHHi')
GRAB = 0x40044590
SYS_INPUT=Path('/sys/class/input')
NAMES=('LGE M-RCU - Builtin [0]', 'LGE M-RCU - Builtin [1]')
KEYS = {(114,1):b'-', (114,2):b'<', (115,1):b'+', (115,2):b'>'}
VOLUME = {val[0]:key for key,val in KEYS.items()}
LEASE = 1.6


def supported():
    import tvroute as tv
    info=tv.call('com.webos.service.tv.systemproperty/getSystemInfo',keys=['modelName','firmwareVersion'])
    return (info.get('modelName','').split('.')[0]=='OLED77C5RLA'
            and info.get('firmwareVersion')=='43.21.77')


def bits(fd, request):
    buf=bytearray(96)
    fcntl.ioctl(fd,request,buf,True)
    return bytes(buf)


def find_pair():
    """Input numbering depends on boot order. Require one exact match per role."""
    found={}
    for entry in SYS_INPUT.glob('event*'):
        if not entry.name[5:].isdigit():continue
        name=(entry/'device/name').read_text().strip()
        if name not in NAMES:continue
        if name in found:return None
        found[name]=entry.name
    if len(found)==2:return tuple(found[name] for name in NAMES)


def matches(node,fd,role):
    # Check the open descriptor as well as sysfs, in case the node was reused.
    entry=SYS_INPUT/node
    info=os.fstat(fd)
    if not stat.S_ISCHR(info.st_mode):return False
    if (entry/'dev').read_text().strip()!='%d:%d'%(os.major(info.st_rdev),os.minor(info.st_rdev)):
        return False
    if (entry/'device').resolve().parent!=Path('/sys/devices/virtual/input'):return False
    if (entry/'device/name').read_text().strip()!=NAMES[role]:return False
    return (bits(fd,0x80604506).split(b'\0',1)[0]==NAMES[role].encode()
            and struct.unpack('=4H',bits(fd,0x80084502)[:8])==(3,0,0,4))


def compatible(nodes,source,dest):
    if not matches(nodes[0],source,0) or not matches(nodes[1],dest,1):return False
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
        while time.monotonic()<until:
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
    if not supported():return
    try:return open_pair(sock)
    except FileNotFoundError:
        # sysfs and /dev/input can appear at different times during startup.
        return 3


def open_pair(sock):
    nodes=find_pair()
    if not nodes:return 3
    flags=os.O_NONBLOCK|os.O_CLOEXEC|os.O_NOFOLLOW
    source=os.open('/dev/input/'+nodes[0],os.O_RDONLY|flags)
    try:
        dest=os.open('/dev/input/'+nodes[1],os.O_RDWR|flags)
        try:
            if not compatible(nodes,source,dest):return
            sock.setblocking(False)
            if not select.select([sock],[],[],1)[0] or not sock.recv(64):return
            if any(bits(source,0x80604518)) or any(bits(dest,0x80604518)):
                return 2
            # Discard events already delivered by LG before the exclusive interval.
            if select.select([source],[],[],0)[0]:return 2
            forward(sock,source,dest)
        finally:os.close(dest)
    finally:os.close(source)


class Controller:
    """The worker renews only while the TV route and the speaker stream are healthy."""
    def __init__(self):
        self.proc=self.sock=None
        self.ready=self.failed=False
        self.next=0.
        self.discovery_retries=0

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
        if not healthy:
            self.close()
            return
        if self.proc and self.proc.poll() is None and self.sock is None:return
        if self.proc and self.proc.poll() is not None:
            result=self.proc.returncode
            self.close()
            if result==3 and self.discovery_retries<3:
                # A remote can be registered after the playback service during boot.
                self.next=now+2**self.discovery_retries
                self.discovery_retries+=1
                return
            self.failed=result!=2
            self.next=now+1
        if self.failed or now<self.next:return
        if not self.proc:
            self.sock,other=socket.socketpair()
            self.sock.setblocking(False)
            with other:
                self.proc=subprocess.Popen([sys.executable,'-B',str(Path(__file__).resolve()),str(other.fileno())],
                        pass_fds=(other.fileno(),),stdin=subprocess.DEVNULL,
                        stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
        try:self.sock.sendall(b'.')
        except (BrokenPipeError,ConnectionResetError):
            self.drop_channel()
        self.next=now+.25

    def drop_channel(self):
        # The child's exit status determines whether discovery should retry.
        self.sock.close()
        self.sock=None
        self.ready=False

    def read(self):
        try:msg=self.sock.recv(64)
        except ConnectionResetError:msg=b''
        if not msg:
            self.drop_channel()
            return []
        if b'R' in msg:
            self.ready=True
            self.discovery_retries=0
        return [VOLUME[b] for b in msg if b in VOLUME]


if __name__=='__main__':
    with socket.socket(fileno=int(sys.argv[1])) as channel:
        sys.exit(run(channel))
