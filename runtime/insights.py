"""Read-only panel measurements. No network calls from the PCM loop."""
import json
import re
import threading
import time
from collections import deque
from urllib.request import Request
from discovery import DIRECT
import tvroute as tv

VERSION = '2.2.1'
LATEST = 'https://api.github.com/repos/IURIIBAD1/lg-webos-zeppelin/releases/latest'
ACTIVE = ('streaming', 'degraded')


def wifi(info):
    w = info.get('wireless', {})
    if w.get('state') != 'up':
        return {'type': 'wired'} if info.get('wired', {}).get('state') == 'up' else {}
    result = {'type':'wifi', 'ssid':str(w.get('ssid') or '')[:48]}
    for field in ('signalLevel', 'frequency', 'channel'):
        val = w.get(field)
        if isinstance(val, int) and not isinstance(val, bool):
            result[field] = val
    return result


def wireless(ip):
    with DIRECT.open(f'http://{ip}/api/getData?path=network%3Ainfo&roles=value', timeout=2) as r:
        return wifi(json.loads(r.read(65536))[0]['networkInfo'])


def source():
    if tv.power() != 'Active':
        return ''
    rows = tv.call('com.webos.service.videooutput/getStatus').get('video', [])
    active = [r for r in rows if r.get('connected') and not r.get('muted')]
    for row in active:
        app = row.get('appId')
        if app and app not in ('unknown','local.zeppelin.bridge','com.webos.app.home'):
            return app[:80]
    return next((r.get('connectedSource') for r in active
                 if r.get('connectedSource') not in (None,'unknown','VDEC')), '')


def language():
    data = tv.call('com.webos.settingsservice/getSystemSettings', keys=['localeInfo'])
    return data['settings']['localeInfo']['locales']['UI']


def update_status(data):
    tag = data.get('tag_name','')
    if not re.fullmatch(r'v?\d{1,5}\.\d{1,5}\.\d{1,5}', tag) or data.get('draft') or data.get('prerelease'):
        raise ValueError('not a stable release')
    version = tag.lstrip('v')
    def key(v):
        return tuple(map(int, v.split('.')))
    remote, installed = key(version), key(VERSION)
    state = 'new' if remote > installed else 'ahead' if remote < installed else 'current'
    return {'state':state, 'version':version}


def check_release():
    request = Request(LATEST, headers={'User-Agent':'Zeppelin-PRO/'+VERSION})
    with DIRECT.open(request,timeout=6) as r:
        return update_status(json.loads(r.read(131072)))


class History:
    """One hour in RAM. Differences are meaningful only within one stream."""
    def __init__(self):
        self.rows = deque(maxlen=2000)
        self.previous = None

    def add(self, now, data):
        previous = self.previous
        active = data.get('phase') in ACTIVE
        retry = data.get('phase') == 'retry'
        if not active and not retry:
            self.previous = None
            return
        report = data.get('receiver') or {}
        fresh = active and (data.get('reportAge') is not None and
                            data['reportAge'] + max(0, time.time()-data.get('updated',time.time())) <= 20)
        lost = report.get('lost') if fresh else None
        row = dict(t=now, active=active, reports=lost is not None,
                   loss=0, late=0, overruns=0, breaks=0, jitter=report.get('jitterMs') if fresh else None)
        if previous:
            prev, old_loss = previous
            if prev.get('phase') in ACTIVE and retry:
                row['breaks'] = 1
            if active and data.get('since') == prev.get('since') and prev.get('phase') in ACTIVE:
                for k in ('late','overruns'):
                    row[k] = max(0,data.get(k,0)-prev.get(k,0))
                if lost is not None and old_loss is not None:
                    row['loss'] = max(0,lost-old_loss)
        self.previous = data,lost
        self.rows.append(row)

    def summary(self, now):
        result = dict(loss=0,late=0,overruns=0,breaks=0,reports=False,
                      chart=[-1]*60, intervals=0, jitter=None)
        for row in list(self.rows):
            age = now-row['t']
            if age<0 or age>=3600:
                continue
            if row['active']:
                result['intervals'] += 1
            if row['reports']:
                result['reports'] = True
            if row['jitter'] is not None:
                result['jitter'] = max(result['jitter'] or 0,row['jitter'])
            for k in ('loss','late','overruns','breaks'):
                result[k] += row[k]
            pos = 59-int(age//60)
            severity = (3 if row['breaks'] or row['overruns'] or row['loss'] else
                        2 if row['late'] else 1 if row['reports'] else 0)
            result['chart'][pos] = max(result['chart'][pos], severity)
        return result


class Monitor:
    def __init__(self):
        self.data = {'update': {'state':'idle'}}
        self.lock = threading.Lock()
        self.history = History()
        self.last_check = None

    def check(self):
        with self.lock:
            now = time.monotonic()
            if self.last_check is not None and now-self.last_check < 60:
                return
            self.last_check = now
            self.data['update'] = {'state':'checking'}
        def run():
            try:
                result = check_release()
            except Exception:
                result = {'state':'error'}
            self.data['update'] = result
        threading.Thread(target=run, daemon=True).start()

    def automatic(self):
        import osd
        announced = None
        delay = 12
        while True:
            time.sleep(delay)
            delay = 60
            try:
                if tv.power()!='Active':
                    continue
                update = self.data['update']
                if update.get('state')=='new' and announced!=update['version']:
                    ru = self.data.get('locale','').startswith('ru')
                    label = 'Доступно обновление' if ru else 'Update available'
                    try:osd.toast('Zeppelin PRO  •  '+label+' '+update['version'])
                    except Exception:pass
                    announced=update['version']
                interval = 900 if update.get('state')=='error' else 21600
                if self.last_check is None or time.monotonic()-self.last_check>=interval:
                    self.check()
                    delay=8
            except Exception:
                delay=120

    def start(self, read, device):
        def sample():
            while True:
                try:
                    now = time.monotonic()
                    self.history.add(now, read())
                    self.data['history'] = self.history.summary(now)
                except Exception:
                    pass
                time.sleep(2)

        def poll():
            last_locale = 0
            while True:
                try:
                    if time.monotonic() >= last_locale:
                        self.data['locale'] = language()
                        last_locale = time.monotonic()+60
                except Exception:
                    self.data.pop('locale',None)
                try:
                    self.data['source'] = source()
                except Exception:
                    self.data['source'] = ''
                try:
                    ip = device().get('speaker') if read().get('phase')!='standby' else None
                    self.data['network'] = dict(wireless(ip), address=ip) if ip else {}
                except Exception:
                    self.data['network'] = {}
                time.sleep(8)
        for fn in (sample,poll,self.automatic):
            threading.Thread(target=fn,daemon=True).start()
