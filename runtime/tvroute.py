"""Reversible webOS media route. Never write firmware, ALSA mixer arrays or custom settings."""
import json, os, subprocess, time
from pathlib import Path

SET='com.webos.settingsservice/'
AUDIO='com.webos.service.audio/'
POWER='com.webos.service.tvpower/power/getPowerState'
BASE=Path(__file__).resolve().parent
JOURNAL=BASE/'restore.json'
MEDIA={'audioInput':'media'}
OUTPUT={'audioOutput':'default'}
OPT='external_optical'
SYNC={'avSyncBypassInput':'off','avSyncSpdif':'-100'}
KP='com.685631.3411'
KINOPROFILE='-45'
manual_sync=None

def valid_sync(sync):
    if not isinstance(sync,dict) or set(sync)!=set(SYNC):return False
    offset=sync['avSyncSpdif']
    return (sync['avSyncBypassInput'] in ('on','off') and
            type(offset) in (str,int) and str(offset) in {str(n) for n in range(-100,61)})

def target():
    if not JOURNAL.exists():return SYNC.copy()
    saved=json.loads(JOURNAL.read_text())
    if 'manual' in saved:
        if not valid_sync(saved['manual']):raise RuntimeError('invalid manual sync')
        return saved['manual']
    value=saved.get('chosen','-100')
    if value not in ('-100',KINOPROFILE):raise RuntimeError('invalid profile')
    return dict(SYNC,avSyncSpdif=value)

def save(s):
    tmp=JOURNAL.with_suffix('.part')
    with tmp.open('w') as f:
        json.dump(s,f)
        f.flush()
        os.fsync(f.fileno())
    os.replace(tmp,JOURNAL)

def wanted(current):
    # Apply the measured profile only on the decoder that produced the 400 ms base.
    try:
        vids=call('com.webos.service.videooutput/getStatus').get('video',[])
        ids={v.get('appId') for v in vids if v.get('connected') and v.get('connectedSource')=='VDEC' and not v.get('muted') and v.get('appId')}
        offset=vo()
        if offset is None or not ids:return current
        if ids=={KP}:
            if offset==900 and current=='-100':return KINOPROFILE
            if offset==625 and current==KINOPROFILE:return current
            if offset==325 and current==KINOPROFILE:return '-100'
            return current
        if KP not in ids:return '-100'
    except Exception:pass
    return current

def adjust():
    if manual_sync is not None:return
    prior=target()['avSyncSpdif']
    nxt=wanted(prior)
    if prior==nxt or not JOURNAL.exists() or not owns():return
    s=json.loads(JOURNAL.read_text())
    s.update(chosen=nxt,previous=prior)
    save(s)
    setone('avSyncSpdif',nxt,MEDIA)
    s.pop('previous',None)
    save(s)

def call(api,**data):
    raw=subprocess.run(['luna-send','-n','1','luna://'+api,json.dumps(data,separators=(',',':'))],
                       capture_output=True,timeout=3.0,check=True)
    obj=json.loads(raw.stdout)
    if not obj.get('returnValue'):raise RuntimeError('LS2 '+api+' '+str(obj.get('errorCode')))
    return obj

def power():
    return call(POWER)['state']

def values(keys,dimension=None):
    opts=dict(category='sound',keys=list(keys))
    if dimension:opts['dimension']=dimension
    val=call(SET+'getSystemSettings',**opts)
    return val['settings'],val.get('dimension',{})

def actual():
    return call(AUDIO+'getSoundOutput')['soundOutput']

def read():
    sync,sd=values(SYNC)
    out,rd=values(['soundOutput'])
    return dict(sync=sync,sd=sd,out=out,rd=rd,actual=actual())

def vo():
    try:
        path=Path('/proc/lxvo/last_created/status')
        return next(int(x.split('=')[1]) for x in path.read_text().splitlines() if x.startswith('display_offset='))
    except (OSError,ValueError,StopIteration):return None

def setone(key,value,dimension):
    if key not in (*SYNC,'soundOutput'):raise ValueError(key)
    if values([key],dimension)[0][key]==value:return
    call(SET+'setSystemSettings',category='sound',settings={key:value},dimension=dimension)
    for _ in range(14):
        time.sleep(.16)
        if values([key],dimension)[0][key]==value:return
    raise RuntimeError('readback '+key)

def wait_output(name):
    for _ in range(18):
        if actual()==name:return
        time.sleep(.16)
    raise RuntimeError('route timeout')

def eligible(s):
    return (s['out']=={'soundOutput':'tv_speaker'} and s['actual']=='tv_speaker' and
            s['rd']==OUTPUT and s['sd']==MEDIA and set(s['sync'])==set(SYNC) and
            s['sync']['avSyncBypassInput'] in ('on','off') and
            -100<=int(s['sync']['avSyncSpdif'])<=60)

def acquire():
    if JOURNAL.exists():raise RuntimeError('pending rollback')
    s=read()
    if not eligible(s):raise RuntimeError('different sound route')
    if manual_sync is not None:
        s['manual']=manual_sync.copy()
    save(s)
    setone('soundOutput',OPT,OUTPUT)
    wait_output(OPT)
    time.sleep(.5)
    for k,v in s.get('manual',SYNC).items():setone(k,v,MEDIA)
    if not owns():raise RuntimeError('route verification')
    adjust()
    return s

def owns():
    return actual()==OPT and values(SYNC,MEDIA)[0]==target()

def accept_sync_change():
    """Keep the live route if only the LG sync controls were changed."""
    global manual_sync
    if not JOURNAL.is_file() or actual()!=OPT:return False
    if values(['soundOutput'],OUTPUT)[0].get('soundOutput')!=OPT:return False
    sync,dimension=values(SYNC,MEDIA)
    if dimension!=MEDIA or not valid_sync(sync) or actual()!=OPT:return False
    previous=target()
    if sync==previous:return True
    s=json.loads(JOURNAL.read_text())
    # Keep the new choices on release, restoring untouched controls as before.
    for key in SYNC:
        if sync[key]!=previous[key]:
            s['sync'][key]=sync[key]
    s['manual']=sync.copy()
    save(s)
    manual_sync=sync.copy()
    return True

def restore():
    if not JOURNAL.exists():return True
    s=json.loads(JOURNAL.read_text())
    if not eligible(s):raise RuntimeError('unsafe journal')
    # Preserve user choices that were made during this session.
    for k in ('avSyncSpdif','avSyncBypassInput'):
        ours={target()[k]}
        if k=='avSyncSpdif' and s.get('previous') in ('-100',KINOPROFILE):ours.add(s['previous'])
        if values([k],MEDIA)[0][k] in ours:
            setone(k,s['sync'][k],MEDIA)
    if values(['soundOutput'],OUTPUT)[0]['soundOutput']==OPT and actual() in (OPT,'tv_speaker'):
        setone('soundOutput',s['out']['soundOutput'],OUTPUT)
        wait_output('tv_speaker')
    if actual()==OPT:raise RuntimeError('pending route restore')
    JOURNAL.unlink()
    return True
