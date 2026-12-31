"""Live interleaved S32_LE -> L24 RFC 3190. One TV, one paired renderer."""
import os, random, re, secrets, select, socket, socketserver, struct, subprocess, threading, time
from renderer import TV, BW
from pathlib import Path
ROOT=Path(__file__).resolve().parent
RUN=Path('/tmp/zeppelin-pcm24-run')
TRIAL=RUN/'rtp-qos-trial'
QOS=ROOT/'rtp-qos.enabled'
def wanted_priority():
    try:override=TRIAL.read_text().strip()
    except OSError:override=''
    return override=='ef' if override in ('ef','be') else QOS.is_file()
def socket_priority(s,on):
    # Socket-only. Preserve the format, packet interval, network routes and buffers.
    s.setsockopt(socket.IPPROTO_IP,socket.IP_TOS,184 if on else 0)
    s.setsockopt(socket.SOL_SOCKET,socket.SO_PRIORITY,6 if on else 0)
    return s.getsockopt(socket.IPPROTO_IP,socket.IP_TOS)>>2


def receiver_report(data,ssrc):
    """Parse only SR/RR blocks reporting on our random SSRC (RFC 3550)."""
    while len(data)>=4:
        flags,kind,size=struct.unpack_from('!BBH',data)
        length=(size+1)*4
        if flags>>6!=2 or length>len(data):return
        if kind in (200,201):
            pos=28 if kind==200 else 8
            for _ in range(flags&31):
                if pos+24>length:break
                if int.from_bytes(data[pos:pos+4],'big')==ssrc:
                    return dict(fraction=round(data[pos+4]*100/256,2),
                        lost=int.from_bytes(data[pos+5:pos+8],'big',signed=True),
                        extSeq=int.from_bytes(data[pos+8:pos+12],'big'),
                        jitterMs=round(int.from_bytes(data[pos+12:pos+16],'big')/48,3))
                pos+=24
        data=data[length:]

def pack24(raw):
    if len(raw)%8: raise ValueError('incomplete stereo frame')
    pcm=bytearray(len(raw)*3//4)
    pcm[0::3],pcm[1::3],pcm[2::3]=raw[3::4],raw[2::4],raw[1::4]
    return pcm

def ports():
    for _ in range(60):
        port=random.randrange(30000,55000,2)
        rtp=socket.socket(socket.AF_INET,socket.SOCK_DGRAM)
        rtcp=socket.socket(socket.AF_INET,socket.SOCK_DGRAM)
        try:
            rtp.bind((TV,port))
            rtcp.bind((TV,port+1))
            return rtp,rtcp,port
        except OSError:
            rtp.close()
            rtcp.close()
    raise OSError('no port pair')

def report(ssrc,stamp,n):
    now=time.time()+2208988800
    seconds=int(now)
    sr=struct.pack('!BBHIIIIII',128,200,6,ssrc,seconds&0xffffffff,
                   int((now-seconds)*2**32),stamp,n&0xffffffff,(n*1152)&0xffffffff)
    name=b'lg-zeppelin'
    chunk=struct.pack('!I',ssrc)+bytes([1,len(name)])+name+b'\0'
    chunk+=bytes((-len(chunk))%4)
    return sr+struct.pack('!BBH',129,202,len(chunk)//4)+chunk

class Server(socketserver.ThreadingTCPServer):
    daemon_threads=True
    allow_reuse_address=True
    def verify_request(self,request,address):
        return address[0]==BW
    def handle_error(self,request,address):
        self.live.reason='rtsp_error'
        self.live.done.set()

class Live:
    def __init__(self, handler=None):
        self.transport = 'TCP' if handler is not None else 'UDP'
        self.network_clock = None
        self.done=threading.Event()
        self.sent=threading.Event()
        self.reason=''
        self.lock=threading.Lock()
        self.worker=None
        self.n=self.nonzero=self.low=0
        self.last=0
        self.rate_window=()
        self.last_stall=None
        self.started=self.first=self.last_signal=0
        self.created=time.monotonic()
        self.receiver=None
        self.reports=self.late=self.overruns=self.maxgap=self.rr_time=0
        self.interval_max=0
        self.conn=None
        self.dscp=0
        self.qosError=None
        self.server=Server((TV,0),handler or Handler)
        self.server.live=self
        self.uri='rtsp://%s:%d/live-%s'%(TV,self.server.server_address[1],secrets.token_hex(6))
        self.thread=threading.Thread(target=self.server.serve_forever,args=(.15,),daemon=True)
        self.thread.start()
    def close(self):
        self.done.set()
        if self.conn is not None:
            try: self.conn.shutdown(socket.SHUT_RDWR)
            except OSError: pass
        try:
            self.server.shutdown()
            self.server.server_close()
            if self.worker:
                self.worker.join(3)
        finally:
            if self.network_clock is not None:
                self.network_clock.close()
    def transmit(self,rtp,rtcp,dest,seq,stamp,ssrc):
        proc=None
        try:
            # Standard output is a pipe, with no intermediate disk buffers or audio files.
            proc=subprocess.Popen(['arecord','-D','hw:0,13','-f','S32_LE','-r','48000',
                '-c','2','--buffer-time=20000','--period-time=4000','-t','raw'],
                stdout=subprocess.PIPE,bufsize=0,stdin=subprocess.DEVNULL,stderr=subprocess.PIPE,
                env={**os.environ,'LC_ALL':'C'})
            def diagnostics():
                for line in proc.stderr:
                    if b'overrun' in line.lower():self.overruns+=1
            threading.Thread(target=diagnostics,daemon=True).start()
            rtcp.setblocking(False)
            raw=bytearray()
            desired=None
            while not self.done.is_set():
                if not select.select([proc.stdout],[],[],1.6)[0]:
                    self.reason='pcm_timeout'
                    break
                data=os.read(proc.stdout.fileno(),1536-len(raw))
                if not data:
                    self.reason='pcm_closed'
                    break
                raw+=data
                if len(raw)<1536:continue
                pcm=pack24(raw)
                raw.clear()
                header=struct.pack('!BBHII',128,96,seq,stamp,ssrc)
                if self.n%100==0:
                    on=wanted_priority()
                    if on!=desired:
                        try:
                            self.dscp=socket_priority(rtp,on)
                            self.qosError=None
                        except OSError as exc:
                            self.dscp=rtp.getsockopt(socket.IPPROTO_IP,socket.IP_TOS)>>2
                            self.qosError=type(exc).__name__
                        desired=on
                rtp.sendto(header+pcm,(BW,dest[0]))
                self.n+=1
                now=time.monotonic()
                if self.last:
                    gap=round((now-self.last)*1000,2)
                    if gap>=150:self.last_stall=now
                    self.late+=int(gap>12)
                    self.maxgap=max(self.maxgap,gap)
                    self.interval_max=max(self.interval_max,gap)
                else:
                    self.first=now
                    self.started=time.time()
                self.last=now
                if self.n%250==0:
                    self.rate_window=self.rate_window[-5:]+((now,self.n),)
                if pcm.count(0)!=1152:
                    self.nonzero+=1
                    self.last_signal=now
                if self.n%20==0:
                    for _ in range(6):
                        try: packet,src=rtcp.recvfrom(2048)
                        except BlockingIOError:break
                        if src[0]!=BW:continue
                        rr=receiver_report(packet,ssrc)
                        if rr is not None:
                            self.receiver=rr
                            self.reports+=1
                            self.rr_time=now
                self.low+=384-pcm[2::3].count(0)
                if self.n==1 or self.n%1000==0:
                    try:rtcp.sendto(report(ssrc,stamp,self.n),(BW,dest[1]))
                    except BlockingIOError:pass
                if self.n==63:self.sent.set()
                seq=(seq+1)&65535
                stamp=(stamp+192)&0xffffffff
        except Exception as e:
            self.reason=type(e).__name__
        finally:
            self.done.set()
            if proc:
                if proc.poll() is None: proc.terminate()
                try: proc.wait(timeout=1)
                except subprocess.TimeoutExpired:
                    proc.kill()
                    proc.wait()
                proc.stdout.close()

class Handler(socketserver.StreamRequestHandler):
    def handle(self):
        live=self.server.live
        if not live.lock.acquire(False):return
        rtp=rtcp=None
        try:
            live.conn=self.connection
            self.connection.settimeout(12)
            rtp,rtcp,port=ports()
            session=str(random.randrange(10000000,99999999))
            seq,stamp,ssrc=random.randrange(65536),random.randrange(2**32),random.randrange(2**32)
            target=None
            while not live.done.is_set():
                if live.worker and not select.select([self.connection],[],[],.5)[0]:continue
                line=self.rfile.readline(4096)
                if not line:break
                method,url,_=line.decode('ascii').strip().split()
                if url!='*' and not (url.rstrip('/')==live.uri or url==live.uri+'/trackID=0'):break
                headers={}
                for _ in range(64):
                    line=self.rfile.readline(4096)
                    if line in (b'\r\n',b'\n'):break
                    if not line:return
                    k,_,v=line.decode('latin1').partition(':')
                    headers[k.lower()]=v.strip()
                else:return
                length=int(headers.get('content-length','0'))
                if not 0<=length<=65536:break
                if length:self.rfile.read(length)
                cseq=int(headers.get('cseq','1'))
                launch=False
                body=extra=''
                status='200 OK'
                if method=='OPTIONS':
                    extra='Public: OPTIONS, DESCRIBE, SETUP, PLAY, GET_PARAMETER, TEARDOWN\r\n'
                elif method=='DESCRIBE':
                    body=(f'v=0\r\no=- 1 1 IN IP4 {TV}\r\ns=LG Live PCM\r\nc=IN IP4 {TV}\r\n'
                          't=0 0\r\na=control:*\r\nm=audio 0 RTP/AVP 96\r\n'
                          'a=rtpmap:96 L24/48000/2\r\na=ptime:4\r\na=control:trackID=0\r\n')
                    extra=f'Content-Type: application/sdp\r\nContent-Base: {live.uri}/\r\n'
                elif method=='SETUP':
                    tr=headers.get('transport','')
                    match=re.search(r'client_port=(\d+)-(\d+)',tr)
                    if not match or 'unicast' not in tr or not all(1024<=int(i)<=65535 for i in match.groups()):
                        status='461 Unsupported Transport'
                    else:
                        target=tuple(map(int,match.groups()))
                        extra=(f'Session: {session};timeout=120\r\nTransport: RTP/AVP;unicast;'
                               f'source={TV};client_port={target[0]}-{target[1]};'
                               f'server_port={port}-{port+1};ssrc={ssrc:08X}\r\n')
                elif method=='PLAY' and target:
                    extra=(f'Session: {session}\r\nRTP-Info: url={live.uri}/trackID=0;'
                           f'seq={seq};rtptime={stamp}\r\n')
                    launch=live.worker is None
                elif method in ('GET_PARAMETER','TEARDOWN'):
                    extra=f'Session: {session}\r\n'
                else: status='501 Not Implemented'
                self.wfile.write((f'RTSP/1.0 {status}\r\nCSeq: {cseq}\r\n{extra}'
                                  f'Content-Length: {len(body)}\r\n\r\n'+body).encode())
                self.wfile.flush()
                if launch:
                    live.worker=threading.Thread(target=live.transmit,
                        args=(rtp,rtcp,target,seq,stamp,ssrc),daemon=True)
                    live.worker.start()
                if method=='TEARDOWN':
                    live.reason='teardown'
                    break
        except (ValueError,OSError) as exc:
            live.reason=type(exc).__name__
        finally:
            if live.worker:
                live.done.set()
                live.worker.join(2)
            if rtp:rtp.close()
            if rtcp:rtcp.close()
            live.conn=None
            live.lock.release()
