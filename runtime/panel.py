"""Loopback-only API. Commands are fixed, not arbitrary shell or Luna calls."""
import os,sys,time,json,hmac,threading,subprocess,fcntl
from pathlib import Path
from http.server import BaseHTTPRequestHandler,ThreadingHTTPServer
import renderer as bw, tvroute as tv, manager
from service import RUN
ROOT=Path(__file__).resolve().parent
NOAUTO=ROOT/'autostart.off'
def autostart():
    return not (NOAUTO.exists() or manager.DISABLED.exists())

gate=threading.Lock()
command=threading.Lock()
event={}
def status():
    try:data=json.loads((RUN/'status.json').read_text())
    except (OSError,ValueError):data={'phase':'stopped'}
    if not (RUN/'supervisor.json').exists(): data={'phase':'stopped'}
    elif time.time()-data.get('updated',0)>42:data={'phase':'unknown'}
    if event.get('busy'):data['phase']=event['busy']
    data.update(returnValue=True,auto=autostart(),autoCapable=True,appVersion='2.0.0')
    if event.get('error') and time.monotonic()<event.get('until',0):data['notice']=event['error']
    if data['phase'] in ('streaming','degraded') and time.monotonic()<event.get('valid',0):
        data.update(event.get('change',{}))
    return data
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
def action(which):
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
            if not bw.source().startswith('rtsp://'+bw.TV+':') or bw.state()!='PLAYING':
                return dict(returnValue=False,errorText='На колонке другой источник')
            z=bw.key({'down':114,'up':115,'mute':113}[which])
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
        if self.path not in ('/status','/start','/stop','/down','/up','/mute','/autoOn','/autoOff'):
            self.send_error(404);return
        try: result=action(self.path[1:])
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
            srv.serve_forever()
