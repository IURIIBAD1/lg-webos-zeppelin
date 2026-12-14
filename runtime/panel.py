"""Loopback-only API. Commands are fixed, not arbitrary shell or Luna calls."""
import os,sys,time,json,hmac,threading,subprocess,fcntl
from pathlib import Path
from http.server import BaseHTTPRequestHandler,ThreadingHTTPServer
import renderer as bw, tvroute as tv, manager
from service import RUN
import discovery, insights, updater, osd, indicator
monitor=insights.Monitor()
choices=[]
scanned=0.
PAIRS=tuple('pair'+str(i) for i in range(6))
ROOT=Path(__file__).resolve().parent
NOAUTO=ROOT/'autostart.off'
def autostart():
    return not (NOAUTO.exists() or manager.DISABLED.exists())

gate=threading.Lock()
command=threading.Lock()
event={}
def playback():
    try:data=json.loads((RUN/'status.json').read_text())
    except (OSError,ValueError):data={'phase':'stopped'}
    if not (RUN/'supervisor.json').exists(): data={'phase':'stopped'}
    elif time.time()-data.get('updated',0)>42:data={'phase':'unknown'}
    return data

def status():
    data=playback()
    config=discovery.read()
    data.update(monitor.data.copy())
    data['installState']=updater.state().get('state','idle')
    if data.get('network',{}).get('address')!=config.get('speaker'):
        data['network']={}
    data['paired']=bool(config.get('speaker'))
    data['speakerName']=config.get('name') or config.get('speaker','')
    data['choices']=[dict(name=d['name'],ip=d['speaker']) for d in choices] if time.monotonic()-scanned<120 else []
    data['scanState']=event.get('scan','idle')
    data['canScan']=not (RUN/'supervisor.json').exists() and not gate.locked()
    if not data['paired']:data['phase']='unpaired'
    data['running']=(RUN/'supervisor.json').exists()
    if event.get('busy'):data['phase']=event['busy']
    data['hideLg']=indicator.enabled()
    if not data['hideLg'] or data['phase']!='streaming' or time.time()-data.get('updated',0)>6:
        data['indicatorState']='inactive'
    data.update(returnValue=True,auto=autostart(),autoCapable=True,appVersion=insights.VERSION)
    if data.get('reportAge') is not None:
        data['reportAge'] += max(0,time.time()-data['updated'])
    if event.get('error') and time.monotonic()<event.get('until',0):data['notice']=event['error']
    if data['phase'] in ('streaming','degraded') and time.monotonic()<event.get('valid',0):
        data.update(event.get('change',{}))
    return data
def scan():
    global choices,scanned
    try:
        choices=discovery.search()[:len(PAIRS)]
        scanned=time.monotonic()
        event['scan']='found' if choices else 'empty'
    except Exception:
        event['scan']='error'
    finally:
        gate.release()


def task(which):
    try:
        if which in ('stop','start'):
            if (RUN/'supervisor.json').exists():
                subprocess.run(['/usr/bin/python3','-B',str(ROOT/'manager.py'),'stop'],check=True,timeout=41)
            if which=='start':
                manager.DISABLED.unlink(missing_ok=True)
                subprocess.run([str(ROOT/'start.sh'),'manual'],check=True,timeout=5)
                for _ in range(24):
                    if (RUN/'supervisor.json').exists():break
                    time.sleep(.15)
    except Exception:
        event.update(error='Не удалось изменить состояние. Проверьте подключение.',until=time.monotonic()+8)
    finally:
        event.pop('busy',None)
        gate.release()
def action(which,version=None):
    global choices
    if which=='status':return status()
    if updater.state().get('state') in ('download','install'):
        return status()
    if which=='install':
        with command:
            update=monitor.data['update']
            if (update.get('state')!='new' or update.get('version')!=version
                    or not gate.acquire(False)):
                return dict(returnValue=False)
            try:
                updater.launch(version)
                for _ in range(30):
                    if updater.state().get('state') in ('download','install'):break
                    time.sleep(.05)
            finally:gate.release()
        return status()
    if which=='updates':
        monitor.check()
        return status()
    if which=='scan' or which in PAIRS:
        if not gate.acquire(False):
            return status()
        if (RUN/'supervisor.json').exists():
            gate.release()
            return dict(returnValue=False)
        if which=='scan':
            choices=[]
            event['scan']='running'
            threading.Thread(target=scan,daemon=True).start()
            return status()
        try:
            index=PAIRS.index(which)
            if index>=len(choices) or time.monotonic()-scanned>=120:
                return dict(returnValue=False)
            discovery.save(choices[index])
            choices=[]
            event['scan']='idle'
        finally:
            gate.release()
        which='start'
    if which=='start' and not discovery.read().get('speaker'):
        return dict(returnValue=False)
    if which in ('indicatorOn','indicatorOff'):
        with command:
            try:
                if which=='indicatorOn':
                    indicator.OFF.unlink(missing_ok=True)
                elif not indicator.OFF.exists():
                    indicator.OFF.touch(mode=0o600,exist_ok=False)
                if indicator.enabled()!=(which=='indicatorOn'):raise OSError('preference')
            except OSError:
                return dict(returnValue=False)
        return status()
    if which in ('autoOn','autoOff'):
        with command:
            try:
                if which=='autoOn':
                    manager.DISABLED.unlink(missing_ok=True)
                    NOAUTO.unlink(missing_ok=True)
                elif not NOAUTO.exists():
                    NOAUTO.touch(mode=0o600,exist_ok=False)
                if autostart()!=(which=='autoOn'):raise OSError('preference')
            except OSError:
                return dict(returnValue=False,errorText='Не удалось сохранить автозапуск')
        return status()
    if which in ('start','stop'):
        if which=='start' and status()['phase'] in ('streaming','degraded','connecting'):return status()
        if not gate.acquire(False):return status()
        event['busy']='connecting' if which=='start' else 'stopping'
        threading.Thread(target=task,args=(which,),daemon=True).start()
    if which in ('down','up','mute'):
        with command:
            if status()['phase'] not in ('streaming','degraded') or tv.actual()!=tv.OPT:
                return dict(returnValue=False,errorText='Сначала подключите колонку')
            device=discovery.read()
            bw.rebind_panel(device['tv'],device['speaker'])
            if not bw.source().startswith('rtsp://'+bw.TV+':') or bw.state()!='PLAYING':
                return dict(returnValue=False,errorText='На колонке другой источник')
            z=bw.key({'down':114,'up':115,'mute':113}[which])
            try:osd.show(z)
            except Exception:pass
            change={'volume':z} if type(z) is int else {'muted':z=='mute'}
            event.update(change=change,valid=time.monotonic()+3)
            (RUN/'volume.refresh').touch()
    return status()
class PanelServer(ThreadingHTTPServer):
    # The audio daemon restores the route before announcing standby.
    # Quick Start may suspend the TV without re-running the boot hooks.
    def service_actions(self):
        if NOAUTO.exists() and not gate.locked() and status()['phase']=='standby':
            action('stop')

class Control(BaseHTTPRequestHandler):
    def setup(self):
        self.request.settimeout(4)
        super().setup()
    def log_message(self,*a):pass
    def do_POST(self):
        if not hmac.compare_digest(self.headers.get('Authorization','').encode(),self.server.token):
            self.send_error(403);return
        if self.path not in tuple('/'+key for key in PAIRS)+('/scan','/updates','/install','/status','/start','/stop','/down','/up','/mute','/autoOn','/autoOff','/indicatorOn','/indicatorOff'):
            self.send_error(404);return
        try:
            version=None
            if self.path=='/install':
                n=int(self.headers.get('Content-Length',0))
                if not 0<n<=32:raise ValueError('version')
                version=self.rfile.read(n).decode('ascii')
            result=action(self.path[1:],version)
        except Exception:result={'returnValue':False,'errorText':'Колонка не ответила'}
        data=json.dumps(result).encode()
        self.send_response(200)
        self.send_header('Content-Type','application/json')
        self.send_header('Content-Length',str(len(data)))
        self.end_headers()
        self.wfile.write(data)
if __name__=='__main__':
    manager.prepare()
    with (RUN/'panel.lock').open('a') as lock:
        try:fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        except BlockingIOError:sys.exit(0)
        with PanelServer(('127.0.0.1',18764),Control) as srv:
            srv.token=('Bearer '+json.loads((ROOT/'panel-token.json').read_text())).encode()
            (RUN/'panel.pid').write_text(str(os.getpid()))
            monitor.start(playback,discovery.read)
            srv.serve_forever()
