"""One explicitly confirmed, signed update. No caller-supplied URLs or commands."""
import base64
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tarfile
import tempfile
import time
from urllib.request import HTTPRedirectHandler, ProxyHandler, build_opener, Request
from urllib.parse import urlsplit

import insights
import osd
import tvroute as tv

ROOT = Path(__file__).resolve().parent
RUN = Path('/tmp/zeppelin-pcm24-run')
STATE = RUN / 'update.json'
REPO = 'https://github.com/IURIIBAD1/lg-webos-zeppelin/releases/download/'
HOSTS = ('github.com','release-assets.githubusercontent.com','objects.githubusercontent.com')
APP = 'local.zeppelin.bridge'


class AssetRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, url):
        target = urlsplit(url)
        if target.scheme != 'https' or target.netloc not in HOSTS:
            raise ValueError('unexpected asset host')
        return super().redirect_request(req, fp, code, msg, headers, url)


def fetch(url, limit):
    client = build_opener(ProxyHandler({}), AssetRedirect())
    with client.open(Request(url, headers={'User-Agent':'Zeppelin-PRO/'+insights.VERSION}),timeout=16) as r:
        data = r.read(limit+1)
        if not data or len(data)>limit:
            raise ValueError('asset size')
        return data


def verify(folder, archive, signature):
    sig = folder/'signature.der'
    sig.write_bytes(base64.b64decode(signature.strip(), validate=True))
    subprocess.run(['/usr/bin/openssl','dgst','-sha256','-verify',str(ROOT/'release.pem'),
                    '-signature',str(sig),str(archive)],check=True,timeout=12)


def unpack(archive, folder, version):
    total = 0
    with tarfile.open(archive, 'r:gz') as tar:
        for i, member in enumerate(tar):
            if (i>=96 or not member.isfile() or not re.fullmatch(
                    r'SHA256SUMS|install\.sh|install/setup\.py|(?:app|service|runtime)/[a-zA-Z0-9_][a-zA-Z0-9_.-]*', member.name)):
                raise ValueError('unexpected entry')
            total += member.size
            if total>24*1024*1024 or member.size<0:
                raise ValueError('size')
            target = folder/member.name
            target.parent.mkdir(exist_ok=True)
            with target.open('xb') as f:
                shutil.copyfileobj(tar.extractfile(member),f)
    meta = json.loads((folder/'app/appinfo.json').read_text())
    if meta['id']!=APP or meta['version']!=version:
        raise ValueError('app identity')


def state():
    try:
        data=json.loads(STATE.read_text())
        if data['state'] in ('download','install') and time.monotonic()-data['time']>240:
            os.kill(data['pid'],0)
        return data
    except ProcessLookupError:
        return {'state':'failed'}
    except (OSError,ValueError,KeyError):
        return {}


def progress(stage, version):
    p=STATE.with_suffix('.tmp')
    p.write_text(json.dumps(dict(state=stage,version=version,time=time.monotonic(),pid=os.getpid())))
    os.replace(p, STATE)


def launch(version):
    if not re.fullmatch(r'\d{1,5}\.\d{1,5}\.\d{1,5}',version) or insights.update_status({'tag_name':version})['state']!='new':
        raise ValueError('not newer')
    if tv.call('com.webos.applicationManager/getForegroundAppInfo').get('appId')!=APP:
        raise ValueError('app must be in foreground')
    subprocess.Popen(['/usr/bin/python3','-B',str(ROOT/'updater.py'),version],
                     cwd=ROOT,stdin=subprocess.DEVNULL,stdout=subprocess.DEVNULL,
                     stderr=subprocess.DEVNULL,start_new_session=True)


def apply(version):
    info=insights.check_release()
    if info.get('state')!='new' or info['version']!=version:
        raise ValueError('release changed')
    if shutil.disk_usage(ROOT).free<36*1024*1024 or shutil.disk_usage(RUN).free<24*1024*1024:
        raise OSError('free space')
    with tempfile.TemporaryDirectory(dir=RUN) as tmp:
        folder=Path(tmp)
        url=REPO+'v'+version+'/Zeppelin-PRO-'+version+'.tar.gz'
        archive=folder/'release.tar.gz'
        sig=fetch(url+'.sig',512)
        data=fetch(url,12*1024*1024)
        checksum=fetch(url+'.sha256',512).decode('ascii').split()
        if checksum!=[hashlib.sha256(data).hexdigest(),url.split('/')[-1]]:
            raise ValueError('checksum')
        archive.write_bytes(data)
        verify(folder,archive,sig)
        unpack(archive,folder,version)
        spec=importlib.util.spec_from_file_location('release_setup',folder/'install/setup.py')
        installer=importlib.util.module_from_spec(spec)
        spec.loader.exec_module(installer)
        if installer.VERSION!=version or installer.ROOT!=ROOT:
            raise ValueError('installer')
        installer.verify_files()
        if tv.power()!='Active':
            raise RuntimeError('TV inactive')
        progress('install',version)
        installer.upgrade()


if __name__=='__main__':
    import fcntl
    os.umask(0o077)
    with (RUN/'update.lock').open('a') as lock:
        fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        v=sys.argv[1]
        progress('download',v)
        try:
            apply(v)
        except Exception as e:
            progress('failed',v)
            (RUN/'update-error').write_text(type(e).__name__+' '+str(e)[:160])
            try:osd.toast('Zeppelin PRO  •  '+('Ошибка обновления' if insights.language().startswith('ru') else 'Update failed'))
            except Exception:pass
            raise
        progress('done',v)
        try:osd.toast('Zeppelin PRO  '+v+'  •  '+('Установлено' if insights.language().startswith('ru') else 'Installed'))
        except Exception:pass
