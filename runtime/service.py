"""LG -> Zeppelin. Keep a single L24 stream through webOS app changes."""
import json, os, signal, subprocess, sys, threading, time
from pathlib import Path
import discovery, osd, lagwatch, connection
import pcmstream, remote, renderer as bw, tvroute as tv

RUN=Path('/tmp/zeppelin-pcm24-run')
guard=connection.Guard()
VK_TCP_FLAG=Path(__file__).with_name('vk-rtp-tcp.enabled')
VK_VIDEO='vkvideo'
APP_MANAGER='com.webos.applicationManager/'
SYSTEM_APPS={'com.webos.app.home','local.zeppelin.bridge'}
tcp_failed=False
prefer_clock=False
pending_transport=None
shutdown=threading.Event()
halted=False
session=None
last_log={}
awaiting_normal=False
confirmed=0.
def contact(live):
    global confirmed
    confirmed=time.monotonic()
    live.indicator_until=confirmed+5
    if not getattr(live,'ack',0):live.ack=confirmed
    return confirmed

def current_volume():
    try:
        last_log.update(volume=bw.volume(),muted=bw.muted(),volumeTime=int(time.time()))
    except Exception:pass
def write(path,data):
    temp=path.with_suffix('.tmp')
    temp.write_text(json.dumps(data,separators=(',',':')))
    os.replace(temp,path)

def log(kind,value=''):
    # Do not keep microphone data, input events, program names or source URLs in logs.
    if kind=='indicator':
        last_log['indicatorState']=value
        return
    if kind=='remotes':
        last_log['remote_devices']=value
        return
    if kind=='volume':
        try:osd.show(value)
        except Exception:pass
        last_log['volume_action']='ok'
        last_log['volumeActions']=last_log.get('volumeActions',0)+1
        last_log['volumeTime']=int(time.time())
        if isinstance(value,int):last_log['volume']=value
        else:last_log['muted']=value=='mute'
        return
    msg=(time.strftime('%H:%M:%S')+' '+kind+' '+str(value)[:100]+'\n')
    path=RUN/'activity.log'
    if path.exists() and path.stat().st_size>24576:os.replace(path,RUN/'last.log')
    with path.open('a') as f:f.write(msg)

def status(phase,live=None):
    info=dict(phase=phase,updated=int(time.time()),pid=os.getpid(),**last_log)
    info['connectionEvents']=guard.events
    if phase=='speaker_busy':info['busyReason']=guard.reason
    if live:
        now=time.monotonic()
        info.update(transport=live.transport,clockRequests=live.network_clock.requests if live.network_clock else None,dscp=live.dscp,qosError=live.qosError,packets=live.n,nonSilentPackets=live.nonzero,lowByteNonzero=live.low,
                    displayOffset=tv.vo(),profile=tv.target()['avSyncSpdif'],format='L24/48000/2',
                    signal=bool(live.last_signal and now-live.last_signal<1.6),
                    since=round(live.started,2),elapsed=round(now-live.first,1) if live.first else 0,
                    connectMs=round((getattr(live,'ack',live.created)-live.created)*1000),
                    controlAge=round(max(0,now-confirmed),1),maxGapMs=live.maxgap,
                    lastGapMs=live.interval_max,late=live.late,overruns=live.overruns,
                    receiver=live.receiver,reportCount=live.reports,
                    reportAge=round(max(0,now-live.rr_time),1) if live.rr_time else None)
        state,lag,at=live.lag.result
        info['positionState']=state if now-at<25 else 'waiting'
        if lag is not None and now-at<25:info['positionOffsetMs']=round(lag*1000)
        info['lagBlocked']=live.lag_blocked
        live.interval_max=0
    write(RUN/'status.json',info)

def restoring():
    for _ in range(3):
        try:return tv.restore()
        except Exception as e:
            log('restore_error',type(e).__name__)
            time.sleep(.5)
    return False

def finish():
    global session,verified_until
    if session:
        verified_until=0.
        live,cancel,keys=session
        session=None
        cancel.set()
        try:
            if tv.JOURNAL.exists():restoring()
        finally:
            try:bw.stop(live.uri)
            except Exception as e:log('stop_error',type(e).__name__)
            live.close()
            if keys.is_alive():keys.join(timeout=1)
            log('stream_end',str(live.n)+' packets '+live.reason)
    if tv.JOURNAL.exists():restoring()

def preferred_transport(current='UDP'):
    global tcp_failed
    if not VK_TCP_FLAG.is_file():
        return 'UDP'
    try:
        app=tv.call(APP_MANAGER+'getForegroundAppInfo').get('appId')
    except (OSError,ValueError,RuntimeError,subprocess.SubprocessError):
        return current
    if prefer_clock or app in (VK_VIDEO,tv.KP):
        return 'UDP' if tcp_failed else 'TCP'
    if not app or app in SYSTEM_APPS:
        return current
    tcp_failed=False
    return 'UDP'


def switch_transport(live):
    global pending_transport
    requested=preferred_transport(live.transport)
    if requested==live.transport:
        pending_transport=None
        return False
    if pending_transport!=requested:
        pending_transport=requested
        return False
    pending_transport=None
    log('transport_switch',requested)
    finish()
    return True


def connect():
    global tcp_failed,pending_transport
    pending_transport=None
    transport=preferred_transport()
    try:
        begin(transport)
    except Exception:
        if transport=='TCP':
            tcp_failed=True
            log('tcp_fallback','connection failed')
        raise


def begin(transport):
    global session,confirmed
    confirmed=0.
    handler = None
    clock = None
    if transport == 'TCP':
        from rtsp_interleaved import InterleavedHandler
        from network_clock import PairedClock
        handler = InterleavedHandler
        clock = PairedClock()
    try:
        live = pcmstream.Live(handler)
    except Exception:
        if clock is not None:
            clock.close()
        raise
    live.network_clock = clock
    live.lag=lagwatch.Monitor()
    live.lag_checked=0.
    live.lag_logged=live.lag_blocked=False
    cancel=threading.Event()
    def owner():
        return (not live.done.is_set() and tv.actual()==tv.OPT and
                (time.monotonic()-confirmed<3.0 or bw.source()==live.uri))
    def healthy():
        now=time.monotonic()
        return (not shutdown.is_set() and not live.done.is_set() and
                now<live.indicator_until and now-live.last<2)
    keys=threading.Thread(target=remote.listen,args=(cancel,owner,log,healthy),daemon=True)
    session=(live,cancel,keys)
    status('connecting')
    def ready():
        return (not shutdown.is_set() and tv.power()=='Active' and tv.eligible(tv.read())
                and guard.start_ready() and not shutdown.is_set())
    bw.start(live.uri,ready,guard.remember)
    if not live.sent.wait(6) or live.done.is_set():
        raise RuntimeError('no L24 packets '+live.reason)
    for _ in range(15):
        if shutdown.is_set() or live.done.is_set():raise RuntimeError('cancelled')
        if bw.state()=='PLAYING' and bw.source()==live.uri and bw.player().get('state')=='playing':break
        time.sleep(.25)
    else: raise RuntimeError('renderer not ready')
    contact(live)
    if tv.power()!='Active' or shutdown.is_set():raise RuntimeError('TV sleeping')
    tv.acquire()
    keys.start()
    threading.Thread(target=live.lag.watch,args=(live,bw.position,cancel),daemon=True).start()
    current_volume()
    guard.connected()
    log('stream_start','L24/48000/2 '+live.transport)
    status('streaming',live)

verified_until = 0.
def paired():
    """Confirm an automatically paired UDN before reuse, including after DHCP changes."""
    global verified_until
    config = discovery.read()
    if not config.get('uid'):
        return bool(bw.TV and bw.BW)
    if time.monotonic() < verified_until:
        return True
    match = discovery.resolve(config)
    if not match:
        return False
    if (match['tv'],match['speaker']) != (bw.TV,bw.BW):
        discovery.save(match)
        shutdown.set()  # The supervisor starts a fresh process with the new pair.
        return False
    verified_until = time.monotonic()+25
    return True


def check_lag(live):
    global awaiting_normal, prefer_clock
    state,lag,at=live.lag.result
    now=time.monotonic()
    if not at or now-at>5 or at==live.lag_checked:return False
    live.lag_checked=at
    detail=live.transport+' '+str(round(lag*1000))+' ms' if lag is not None else live.transport
    if state=='normal' and lag is not None:
        live.lag_blocked=False
        live.lag_retry_after=0.
        if awaiting_normal:
            log('lag_recovered',detail)
            guard.note('synced')
            awaiting_normal=False
        elif not live.lag_logged:log('position_baseline',detail)
        live.lag_logged=True
    if state=='high' and not live.lag_blocked:log('lag_suspected',detail)
    # A deferred decision must never latch until the end of the session.
    # Only a NEW pair of measurements may retry, never a timer alone.
    if state!='confirmed':return False
    now=time.monotonic()
    if now < getattr(live,'lag_retry_after',0.):return False
    # Recheck the exact URI and route just before stopping our own stream.
    try:
        if (pending_transport or shutdown.is_set() or live.done.is_set() or not tv.owns()
                or tv.power()!='Active' or bw.state()!='PLAYING' or bw.source()!=live.uri
                or preferred_transport(live.transport)!=live.transport):
            return False
    except Exception:
        return False
    now=time.monotonic()
    if (shutdown.is_set() or now-at>5 or not lagwatch.valid(live,now)
            or session is None or session[0] is not live or session[1].is_set()):
        return False
    if not lagwatch.reserve(RUN/'lag-restarts.json',now,awaiting_normal):
        if not live.lag_blocked:
            log('lag_deferred',detail)
            guard.note('deferred')
        live.lag_blocked=True
        live.lag_retry_after=now+30
        return False
    if live.transport=='UDP' and not tcp_failed and VK_TCP_FLAG.is_file():
        prefer_clock=True
    rr=getattr(live,'receiver',None) or {}
    log('lag_context','%s lost=%s jitter=%s gap=%s xruns=%s' % (live.transport,
        rr.get('lost'),rr.get('jitterMs'),getattr(live,'maxgap',None),getattr(live,'overruns',None)))
    guard.note('resync')
    awaiting_normal=True
    log('lag_reconnect',detail)
    return True


def can_recover():
    return (session is None and not halted and not shutdown.is_set()
            and tv.power()=='Active' and tv.eligible(tv.read()) and not shutdown.is_set())

def tick():
    global halted, tcp_failed, prefer_clock, awaiting_normal
    state=tv.power()
    if state!='Active':
        guard.reset()
        halted=False
        prefer_clock=tcp_failed=awaiting_normal=False
        tv.manual_sync=None
        if session or tv.JOURNAL.exists():finish()
        status('standby')
        return 2.5
    if not session:
        if tv.JOURNAL.exists() and not restoring():raise RuntimeError('pending rollback')
        if halted:
            guard.reset()
            status('released')
            return 4
        if not tv.eligible(tv.read()):
            guard.reset()
            status('other_output')
            return 4
        if not paired():
            guard.pending=None
            guard.note('offline')
            status('searching')
            return 10
        if not guard.poll(can_recover):
            status('speaker_busy')
            return 1 if guard.reason=='closing' else 5
        connect()
        return 1
    live,_,_=session
    if not tv.owns():
        if tv.accept_sync_change():
            if not getattr(live,'manual_logged',False):
                log('sync_manual','LG sync controls changed')
                guard.note('manual')
                live.manual_logged=True
        else:
            halted=True
            log('release','LG output changed')
            finish()
            return .4
    if live.done.is_set() or time.monotonic()-live.last>2.5:
        raise RuntimeError('capture or RTSP disconnected')
    if (live.network_clock and live.first and time.monotonic() - live.first > 16
            and not live.network_clock.active.is_set()):
        raise RuntimeError("Zeppelin did not use the offered network clock")
    if switch_transport(live):
        return .5
    tv.adjust()
    try:
        same=bw.source()==live.uri
        state=bw.state()
    except Exception as err:
        # A late HTTP query alone need not interrupt active UDP playback.
        now=time.monotonic()
        if not live.done.is_set() and now-live.last<1 and now-max(confirmed,live.rr_time)<30:
            log('control_wait',type(err).__name__)
            live.indicator_until=0.
            status('degraded',live)
            return 2
        raise
    if not same or state=='PAUSED_PLAYBACK':
        halted=True
        log('release','renderer switched')
        finish()
        return .4
    if state!='PLAYING':
        raise RuntimeError('renderer or capture disconnected')
    contact(live)
    if check_lag(live):
        finish()
        status('retry')
        return .5
    change=RUN/'volume.refresh'
    if change.exists() or time.time()-last_log.get('volumeTime',0)>12:
        change.unlink(missing_ok=True)
        current_volume()
    status('streaming',live)
    return 2

def run():
    global halted,tcp_failed
    for sig in (signal.SIGINT,signal.SIGTERM,signal.SIGHUP):
        signal.signal(sig,lambda *_:shutdown.set())
    failures=0
    retry=3
    try:
        log('start')
        while not shutdown.is_set():
            try:
                delay=tick()
                failures=0
                if session and session[0].n>5000:retry=3
            except Exception as e:
                failures+=1
                guard.pending=None
                guard.note('timeout' if isinstance(e,TimeoutError) else 'interrupted' if session else 'retry')
                log('wait',type(e).__name__+' '+(str(e) if isinstance(e,RuntimeError) else ''))
                delay=1
                if not session or not session[2].is_alive() or session[0].done.is_set() or failures>=2:
                    if session and session[0].transport=='TCP':
                        tcp_failed=True
                        log('tcp_fallback','stream interrupted')
                    finish()
                    status('retry')
                    delay=retry
                    retry=min(30,retry*2)
            shutdown.wait(delay)
    finally:
        finish()
        status('stopped')
        log('exit')
if __name__=='__main__':run()
