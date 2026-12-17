"""On-demand local integration check using a loopback UPnP speaker, no TV required."""
import contextlib
import json
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import sys
import threading
import time
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'runtime'))
import endpoints
with patch.object(endpoints,'read_pair',return_value=('192.0.2.10','192.0.2.20')):
    import renderer
import lagwatch


class Live:
    def __init__(self, number):
        self.uri='rtsp://192.0.2.10:12345/lab-'+str(number)
        self.first=time.monotonic()-22
        self.done=threading.Event()

    @property
    def last(self):return time.monotonic()
    @property
    def last_signal(self):return self.last
    @property
    def n(self):return int((self.last-self.first)*250)


class Speaker(BaseHTTPRequestHandler):
    def log_message(self,*_):pass

    def do_POST(self):
        message=self.rfile.read(int(self.headers['Content-Length']))
        if (self.path!='/AVTransport' or '#GetPositionInfo' not in self.headers['SOAPAction']
                or b'<InstanceID>0</InstanceID>' not in message):
            self.send_error(400)
            return
        live,mode=self.server.current
        self.server.requests+=1
        if mode=='timeout':time.sleep(.65)
        if mode=='error':
            self.send_error(500)
            return
        uri='rtsp://192.0.2.10:12345/unrelated' if mode=='other' else live.uri
        t=int(time.monotonic()-live.first-(1.705 if mode=='lag' else .169))
        position='%d:%02d:%02d'%(t//3600,t//60%60,t%60)
        if mode=='frozen':position='0:00:20'
        body=('<s:Envelope xmlns:s="http://schemas.xmlsoap.org/soap/envelope/"><s:Body>'
              '<u:GetPositionInfoResponse xmlns:u="urn:schemas-upnp-org:service:AVTransport:2">'
              '<RelTime>'+position+'</RelTime><TrackURI>'+uri+'</TrackURI>'
              '</u:GetPositionInfoResponse></s:Body></s:Envelope>').encode()
        with contextlib.suppress(ConnectionError):
            self.send_response(200)
            self.send_header('Content-Length',str(len(body)))
            self.end_headers()
            self.wfile.write(body)


def run(server):
    for i,mode in enumerate(('ok','lag','ok','other','timeout','error','frozen')):
        live=Live(i)
        server.current=(live,mode)
        server.requests=0
        monitor=lagwatch.Monitor()
        results=[]
        for j in range(2 if mode=='lag' else 1):
            if j:time.sleep(lagwatch.CONFIRM)
            try:
                state,estimate=lagwatch.measure(live,renderer.position,live.done,True)
            except (ValueError,OSError):
                state,estimate='unknown',None
            monitor.observe(state,estimate,time.monotonic())
            results.append((monitor.result[0],round(estimate,3) if estimate is not None else None))
        print(json.dumps(dict(session=i+1,mode=mode,results=results,requests=server.requests)),flush=True)
        expected={'ok':['normal'],'lag':['high','confirmed']}.get(mode,['unknown'])
        assert [x[0] for x in results]==expected
        assert server.requests>0
        live.done.set()


if __name__=='__main__':
    with ThreadingHTTPServer(('127.0.0.1',0),Speaker) as server:
        worker=threading.Thread(target=server.serve_forever,daemon=True)
        worker.start()
        try:
            url='http://127.0.0.1:%d/AVTransport'%server.server_port
            with patch.dict(renderer._control_urls,AVTransport=url):run(server)
        finally:
            server.shutdown()
            worker.join(2)
