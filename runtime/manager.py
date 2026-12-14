"""Homebrew supervisor, single-instance lock, persistent recovery for interrupted routes."""
import fcntl, json, os, signal, stat, subprocess, sys, time
from pathlib import Path
import tvroute as tv
from service import RUN,write

ROOT=Path(__file__).resolve().parent
DISABLED=ROOT/'disabled'
REQUEST=RUN/'stop'
def prepare():
    os.umask(0o077)
    RUN.mkdir(mode=0o700,exist_ok=True)
    s=RUN.lstat()
    if not stat.S_ISDIR(s.st_mode) or s.st_uid!=os.geteuid() or s.st_mode&0o077:
        raise RuntimeError('unsafe runtime directory')

def recover():
    for _ in range(3):
        try:return tv.restore()
        except Exception:time.sleep(.6)
    return False

def supervise(limit):
    with (RUN/'lock').open('a') as lock:
        try:fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        except BlockingIOError:return
        if DISABLED.exists():return
        REQUEST.unlink(missing_ok=True)
        for sig in (signal.SIGTERM,signal.SIGINT,signal.SIGHUP):
            signal.signal(sig,lambda *_:REQUEST.touch())
        end=time.monotonic()+limit if limit else float('inf')
        def keep():
            return not (REQUEST.exists() or DISABLED.exists()) and time.monotonic()<end
        while keep():
            proc=subprocess.Popen([sys.executable or '/usr/bin/python3','-B',str(ROOT/'service.py')],
                cwd=ROOT,stdin=subprocess.DEVNULL,start_new_session=True)
            write(RUN/'supervisor.json',dict(manager=os.getpid(),worker=proc.pid))
            last=time.monotonic()
            prev=None
            try:
                while keep() and proc.poll() is None:
                    try:
                        m=(RUN/'status.json').stat().st_mtime_ns
                        if prev!=m:prev,last=m,time.monotonic()
                    except FileNotFoundError:pass
                    if time.monotonic()-last>65:break
                    time.sleep(.45)
            finally:
                if proc.poll() is None:
                    proc.terminate()
                    try:proc.wait(timeout=20)
                    except subprocess.TimeoutExpired:
                        proc.kill()
                        proc.wait()
                recover()
                (RUN/'supervisor.json').unlink(missing_ok=True)
            for _ in range(15):
                if not keep():break
                time.sleep(.5)

def stop(disable):
    if disable:DISABLED.touch(mode=0o600)
    REQUEST.touch()
    with (RUN/'lock').open('a') as lock:
        for _ in range(70):
            try:fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
            except BlockingIOError:
                time.sleep(.5)
                continue
            if not recover():raise RuntimeError('restore pending')
            print('STOPPED RESTORED')
            return
    raise RuntimeError('supervisor is still stopping')

if __name__=='__main__':
    prepare()
    action=sys.argv[1]
    if action=='watch':supervise(int(sys.argv[2]) if len(sys.argv)>2 else 0)
    elif action in ('stop','disable'):stop(action=='disable')
    elif action=='enable':DISABLED.unlink(missing_ok=True)
    elif action=='status':
        print('disabled',DISABLED.exists(),'pending_restore',tv.JOURNAL.exists())
        for n in ('supervisor.json','status.json'):
            if (RUN/n).exists():print((RUN/n).read_text())
    else:raise SystemExit('watch [seconds] | enable | disable | stop | status')
