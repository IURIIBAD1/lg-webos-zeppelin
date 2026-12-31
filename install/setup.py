"""Install in Homebrew user storage and create an IPK for this TV only."""
from pathlib import Path
import hashlib,io,json,os,secrets,shutil,subprocess,sys,tarfile,time,select
BASE=Path(__file__).resolve().parents[1]
HOME=Path('/var/lib/webosbrew')
ROOT=HOME/'zeppelin-pcm24'
INIT=HOME/'init.d'
PALM=Path('/media/developer/apps/usr/palm')
ID='local.zeppelin.bridge'
JS=ID+'.service'
APP=PALM/'applications'/ID
SVC=PALM/'services'/JS
PKG=PALM/'packages'/ID
BACK=HOME/'zeppelin-pro-backup-before-2.3.7'
VERSION='2.3.7'
os.umask(0o077)
def run(*a):
    subprocess.run(list(map(str,a)),check=True,timeout=50)
def ipk(app,svc,pkg,version,dest,app_id=ID):
    data=io.BytesIO()
    size=0
    def add(t,rel,raw=None):
        nonlocal size
        item=tarfile.TarInfo(rel)
        item.uid=item.gid=1000
        item.mtime=int(time.time())
        if raw is None:
            item.type=tarfile.DIRTYPE
            item.mode=0o755
            t.addfile(item)
        else:
            size+=len(raw)
            item.size=len(raw)
            item.mode=0o644
            t.addfile(item,io.BytesIO(raw))
    with tarfile.open(fileobj=data,mode='w:gz',format=tarfile.GNU_FORMAT) as t:
        for folder in ('usr','usr/palm','usr/palm/applications','usr/palm/packages','usr/palm/services'):add(t,folder)
        for folder,files in [('applications/'+app_id,app),('packages/'+app_id,pkg),('services/'+app_id+'.service',svc)]:
            if not files:continue
            root='usr/palm/'+folder
            add(t,root)
            for k,v in files.items():
                if '/' in k or not k or k.startswith('.'):raise ValueError(k)
                add(t,root+'/'+k,v)
    control=io.BytesIO()
    text=(f'Package: {app_id}\nVersion: {version}\nSection: misc\nPriority: optional\nArchitecture: all\n'
          f'Installed-Size: {size+40960}\nMaintainer: Local <local@example.com>\nDescription: Zeppelin PRO local TV audio\n'
          'webOS-Package-Format-Version: 2\nwebOS-Packager-Version: x.y.x\n')
    with tarfile.open(fileobj=control,mode='w:gz',format=tarfile.GNU_FORMAT) as t:add(t,'control',text.encode())
    with dest.open('wb') as f:
        f.write(b'!<arch>\n')
        for label,content in [('debian-binary',b'2.0\n'),('control.tar.gz',control.getvalue()),('data.tar.gz',data.getvalue())]:
            head=f'{label:<16}{int(time.time()):<12}{0:<6}{0:<6}{"100644":<8}{len(content):<10}'+chr(96)+'\n'
            assert len(head)==60
            f.write(head.encode()+content+(b'\n' if len(content)&1 else b''))
def files(folder):
    return {f.name:f.read_bytes() for f in folder.iterdir() if f.is_file() and not f.is_symlink() and not f.name.startswith('.')}
def pack():
    svc=files(BASE/'service')
    svc['panel-token.json']=(ROOT/'panel-token.json').read_bytes()
    pkg={'packageinfo.json':json.dumps(dict(id=ID,version=VERSION,app=ID,services=[JS])).encode()}
    dest=BASE/'zeppelin-pro.ipk'
    ipk(files(BASE/'app'),svc,pkg,VERSION,dest)
    print('IPK ready',dest.stat().st_size)
def prepare():
    if os.getuid()!=0 or not INIT.is_dir() or not (HOME/'startup.sh').is_file():raise RuntimeError('Homebrew required')
    if not all(shutil.which(x) for x in ('python3','luna-send','luna-send-pub','arecord','nohup')):raise RuntimeError('missing dependencies')
    if not Path('/proc/asound/card0/pcm13c').exists():raise RuntimeError('ALSA hw:0,13 unavailable')
    if ROOT.is_symlink():raise RuntimeError('Unexpected directory link')
    for name,file in [('65-zeppelin-pcm24','start.sh'),('66-zeppelin-panel','panel.sh')]:
        h=INIT/name
        if os.path.lexists(h) and (not h.is_symlink() or os.readlink(h)!=str(ROOT/file)):raise RuntimeError('Unexpected hook '+name)
    old=json.loads((APP/'appinfo.json').read_text()) if (APP/'appinfo.json').is_file() else {}
    if old and (old.get('id')!=ID or old.get('version') not in ('1.1.0','2.0.0','2.1.0','2.1.1','2.1.2','2.2.0','2.2.1','2.3.0','2.3.1','2.3.2','2.3.3','2.3.4','2.3.5','2.3.6',VERSION)):raise RuntimeError('Unexpected app version')
    if not BACK.exists():
        temp=BACK.with_name(BACK.name+'.staging')
        temp.mkdir(mode=0o700)
        if old:ipk(files(APP),files(SVC),files(PKG),old['version'],temp/'previous.ipk')
        if ROOT.exists():shutil.copytree(ROOT,temp/'runtime',ignore=shutil.ignore_patterns('restore.json','*.part','__pycache__'))
        temp.rename(BACK)
    print('Backup complete',old.get('version','fresh'))
def restart_panel():
    # Restart only this installation's own loopback UI helper. Never touch the player.
    live=Path('/tmp/zeppelin-pcm24-run')
    marker=live/'panel.pid'
    if marker.is_file():
        pid=int(marker.read_text())
        if pid<2:raise RuntimeError('invalid panel pid')
        proc=Path('/proc')/str(pid)
        if proc.is_dir():
            if (proc/'cwd').resolve()!=ROOT.resolve() or (proc/'cmdline').read_bytes().split(bytes([0]))[:3] not in ([b'/usr/bin/python3',b'-B',b'./panel.py'],[b'/usr/bin/python3',b'-B',bytes(ROOT/'panel.py')]):
                raise RuntimeError('panel identity check failed')
            os.kill(pid,15)
            for _ in range(50):
                if not proc.exists():break
                time.sleep(.1)
            else:raise RuntimeError('panel did not exit')
    run(ROOT/'panel.sh')
    for _ in range(50):
        time.sleep(.1)
        try:
            if marker.exists() and (Path('/proc')/marker.read_text()/'cwd').resolve()==ROOT.resolve():return
        except OSError:pass
    raise RuntimeError('panel not started')
def activate(pair):
    if (ROOT/'manager.py').is_file():run('/usr/bin/python3','-B',ROOT/'manager.py','stop')
    ROOT.mkdir(mode=0o700,exist_ok=True)
    if (ROOT/'restore.json').exists():raise RuntimeError('pending rollback')
    if not (ROOT/'panel-token.json').exists():(ROOT/'panel-token.json').write_text(json.dumps(secrets.token_hex(32)))
    sums=[]
    for src in sorted((BASE/'runtime').iterdir()):
        if src.suffix not in ('.sh','.py','.pem'):continue
        tmp=ROOT/(src.name+'.new')
        shutil.copyfile(src,tmp)
        tmp.chmod(0o700 if src.suffix=='.sh' else 0o600)
        os.replace(tmp,ROOT/src.name)
        sums.append(hashlib.sha256(src.read_bytes()).hexdigest()+'  '+src.name)
    (ROOT/'SHA256SUMS').write_text('\n'.join(sums)+'\n')
    tmp = ROOT/'devices.json.new'
    with tmp.open('x') as out:
        json.dump({'tv': pair[0], 'speaker': pair[1]} if pair else {}, out)
    os.replace(tmp, ROOT/'devices.json')
    for flag in ('rtp-qos.enabled', 'vk-rtp-tcp.enabled'):
        if not (ROOT/flag).exists():
            (ROOT/flag).touch(mode=0o600, exist_ok=False)
    for name,file in [('65-zeppelin-pcm24','start.sh'),('66-zeppelin-panel','panel.sh')]:
        if not (INIT/name).exists():(INIT/name).symlink_to(ROOT/file)
    restart_panel()
    if pair:run(ROOT/'start.sh')
    print('Runtime activated')
def install_meter():
    # Keep the meter out of the launcher. Its only inputs are numeric launch params.
    meta=json.loads((BASE/'app/meter.json').read_text())
    app_id='local.zeppelin.volume'
    if meta['id']!=app_id or meta['version']!=VERSION:raise ValueError('meter identity')
    assets={'appinfo.json':json.dumps(meta).encode(),'index.html':(BASE/'app/meter.html').read_bytes(),
            'icon.png':(BASE/'app/icon.png').read_bytes()}
    target=PALM/'applications'/app_id
    if all((target/k).is_file() and (target/k).read_bytes()==v for k,v in assets.items()):return
    package={'packageinfo.json':json.dumps(dict(id=app_id,version=VERSION,app=app_id)).encode()}
    dest=BASE/'zeppelin-volume.ipk'
    ipk(assets,{},package,VERSION,dest,app_id)
    try:install_package(app_id,dest,[(target,assets)])
    finally:dest.unlink(missing_ok=True)

def install():
    install_meter()
    install_package(ID,BASE/'zeppelin-pro.ipk',[(APP,files(BASE/'app')),(SVC,files(BASE/'service'))])


def install_package(app_id,dest,targets):
    payload=json.dumps(dict(id=app_id,ipkUrl=str(dest),subscribe=True))
    p=subprocess.Popen(['luna-send-pub','-i','luna://com.webos.appInstallService/dev/install',payload],stdout=subprocess.PIPE,text=True)
    try:
        until=time.monotonic()+70
        while time.monotonic()<until:
            if not select.select([p.stdout],[],[],1)[0]:
                if p.poll() is not None:break
                continue
            line=p.stdout.readline()
            if not line:break
            print(line.strip()[:500],flush=True)
            data=json.loads(line)
            if data.get('returnValue') is False:raise RuntimeError('install failed')
            if data.get('status') in ('installed','success','SUCCESS','FAILED','failed') or data.get('details',{}).get('state') in ('installed','FAILED','failed','SUCCESS'):break
            if all((d/k).is_file() and (d/k).read_bytes()==v for d,items in targets for k,v in items.items()):break
    finally:
        if p.poll() is None:p.terminate()
        p.wait(timeout=4)
    for _ in range(25):
        if all((d/k).exists() and (d/k).read_bytes()==v for d,items in targets for k,v in items.items()):
            print('APP VERIFIED',VERSION)
            dest.unlink(missing_ok=True)
            return
        time.sleep(.4)
    raise RuntimeError('app readback failed')
def upgrade():
    """Signed TV update. Preserve pairing, auth, volume and startup policy."""
    global BACK
    verify_files()
    if BACK.exists():
        BACK=BACK.with_name(BACK.name+'-'+str(time.time_ns()))
    prepare()
    previous=BACK/'runtime'
    if not (BACK/'previous.ipk').is_file() or not (previous/'panel-token.json').is_file():
        raise RuntimeError('missing backup')
    pack()
    live=Path('/tmp/zeppelin-pcm24-run/supervisor.json')
    running=live.is_file()
    sources=sorted((BASE/'runtime').iterdir())
    sums=''.join(hashlib.sha256(p.read_bytes()).hexdigest()+'  '+p.name+'\n' for p in sources)
    def replace(name,data):
        temp=ROOT/(name+'.upgrade')
        with temp.open('xb') as f:f.write(data)
        temp.chmod(0o700 if name.endswith('.sh') else 0o600)
        os.replace(temp,ROOT/name)

    if running:
        run('/usr/bin/python3','-B',ROOT/'manager.py','stop')
    if live.exists() or (ROOT/'restore.json').exists():
        raise RuntimeError('output not restored')
    try:
        for p in sources:replace(p.name,p.read_bytes())
        replace('SHA256SUMS',sums.encode())
        install()
        restart_panel()
    except Exception:
        for name in [p.name for p in sources]+['SHA256SUMS']:
            if (previous/name).is_file():replace(name,(previous/name).read_bytes())
            else:(ROOT/name).unlink(missing_ok=True)
        try:
            if not (APP/'appinfo.json').exists() or (APP/'appinfo.json').read_bytes()==(BASE/'app/appinfo.json').read_bytes():
                restore_ipk(BACK/'previous.ipk')
        finally:
            restart_panel()
        raise
    finally:
        if running and not (ROOT/'restore.json').exists():run(ROOT/'start.sh','manual')


def restore_ipk(path):
    payload=json.dumps(dict(id=ID,ipkUrl=str(path),subscribe=True))
    subprocess.run(['luna-send-pub','-n','1','luna://com.webos.appInstallService/dev/install',payload],
                   stdout=subprocess.DEVNULL,timeout=12,check=True)
    for _ in range(50):
        try:
            if json.loads((APP/'appinfo.json').read_text())['version']!=VERSION:return
        except (OSError,ValueError,KeyError):pass
        time.sleep(.4)
    raise RuntimeError('manual rollback needed')


def configure():
    import socket
    if len(sys.argv) not in (1,3):
        raise SystemExit("Usage: sh install.sh [TV_IP SPEAKER_IP]")
    verify_files()
    sys.path.insert(0, str(BASE/'runtime'))
    from endpoints import validate
    pair = None
    if len(sys.argv) == 3:
        pair = validate(*sys.argv[1:])
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as probe:
            probe.bind((pair[0], 0))
    prepare()
    activate(pair)
    pack()
    install()


def verify_files():
    expected = {}
    for line in (BASE/'SHA256SUMS').read_text().splitlines():
        digest, name = line.split('  ', 1)
        expected[name] = digest
    paths = [BASE/'install.sh', BASE/'install/setup.py']
    for folder in ('app','runtime','service'):
        paths.extend(p for p in (BASE/folder).iterdir() if p.is_file())
    for p in paths:
        name = p.relative_to(BASE).as_posix()
        if p.is_symlink() or expected.pop(name, None) != hashlib.sha256(p.read_bytes()).hexdigest():
            raise ValueError('Unverified file: '+name)
    if expected:
        raise ValueError('Missing installation files')


if __name__ == '__main__':
    configure()
