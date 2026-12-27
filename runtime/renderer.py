"""Zeppelin Pro UPnP control. Only stop a stream whose exact URI we own."""
import json
import socket
import time
import urllib.request as http
from urllib.error import HTTPError
from urllib.parse import urljoin, urlsplit
from xml.etree import ElementTree as ET
from xml.sax.saxutils import escape

from pathlib import Path
from endpoints import read_pair

TV, BW = read_pair(Path(__file__).with_name('devices.json'))
DIRECT = http.build_opener(http.ProxyHandler({}))
SERVICE_NAMESPACE = 'urn:schemas-upnp-org:service:'
CONTROL_PATH = '/Control/LibRygelRenderer/Rygel'
RENDERER_SERVICES = ('AVTransport', 'RenderingControl')
_control_urls = {name: f'http://{BW}:42085{CONTROL_PATH}{name}' for name in RENDERER_SERVICES}


def rebind_panel(tv, speaker):
    # The panel is a separate process. The sender loads its own pair at startup.
    global TV, BW, _control_urls
    if (tv, speaker) != (TV, BW):
        TV, BW = tv, speaker
        _control_urls = {name: f'http://{BW}:42085{CONTROL_PATH}{name}' for name in RENDERER_SERVICES}


class NoRedirect(http.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


UPNP_HTTP = http.build_opener(http.ProxyHandler({}), NoRedirect())


def is_speaker_url(url):
    try:
        parts = urlsplit(url)
        return (parts.scheme == 'http' and parts.hostname == BW and
                parts.username is None and parts.password is None and not parts.fragment and
                (parts.port is None or parts.port > 0))
    except ValueError:
        return False


def advertised_controls(location):
    with UPNP_HTTP.open(location, timeout=1.2) as response:
        data = response.read(65537)
    if len(data) > 65536:
        return {}
    root = ET.fromstring(data)
    base = root.findtext('{*}URLBase') or location
    if not is_speaker_url(base):
        return {}
    for device in root.findall('.//{*}device'):
        kind = device.findtext('{*}deviceType', '')
        model = device.findtext('{*}modelName', '').strip().casefold()
        if not kind.startswith('urn:schemas-upnp-org:device:MediaRenderer:'):
            continue
        if model not in ('zeppelin', 'zeppelin pro edition'):
            continue
        controls = {}
        for item in device.findall('{*}serviceList/{*}service'):
            service = item.findtext('{*}serviceType', '')
            path = item.findtext('{*}controlURL', '')
            url = urljoin(base, path) if path else ''
            for name in RENDERER_SERVICES:
                if service == SERVICE_NAMESPACE + name + ':2' and is_speaker_url(url):
                    controls[name] = url
        if all(name in controls for name in RENDERER_SERVICES):
            return controls
    return {}


def discover_controls():
    multicast = '239.255.255.250'
    queries = ((multicast, SERVICE_NAMESPACE + 'AVTransport:2'), (multicast, 'ssdp:all'),
               (BW, 'upnp:rootdevice'))
    seen = set()
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sock:
        sock.bind((TV, 0))
        sock.setsockopt(socket.IPPROTO_IP, socket.IP_MULTICAST_IF, socket.inet_aton(TV))
        for host, query in queries:
            request = (f'M-SEARCH * HTTP/1.1\r\nHOST: {host}:1900\r\n'
                       f'MAN: "ssdp:discover"\r\nMX: 2\r\nST: {query}\r\n\r\n')
            sock.sendto(request.encode('ascii'), (host, 1900))
        deadline = time.monotonic() + 2.8
        while time.monotonic() < deadline:
            sock.settimeout(max(0.01, deadline - time.monotonic()))
            try:
                reply, address = sock.recvfrom(8192)
            except socket.timeout:
                break
            if address[0] != BW:
                continue
            for line in reply.decode('iso-8859-1').splitlines()[1:]:
                key, _, value = line.partition(':')
                location = value.strip()
                if key.lower() != 'location' or location in seen or not is_speaker_url(location):
                    continue
                seen.add(location)
                try:
                    controls = advertised_controls(location)
                except (OSError, ValueError, ET.ParseError):
                    continue
                if controls:
                    return controls
    return {}


def send_soap(url, service, action, fields, timeout=2.2):
    args = '<InstanceID>0</InstanceID>'
    if service == SERVICE_NAMESPACE + 'RenderingControl:2':
        args += '<Channel>Master</Channel>'
    args += ''.join(f'<{k}>{escape(str(v))}</{k}>' for k,v in fields.items())
    body = ('<s:Envelope xmlns:s="http://schemas.xmlsoap.org/soap/envelope/">'
            f'<s:Body><u:{action} xmlns:u="{service}">{args}</u:{action}></s:Body></s:Envelope>')
    req = http.Request(url, data=body.encode(), headers={
        'Content-Type':'text/xml; charset=utf-8','SOAPAction':f'"{service}#{action}"'})
    with UPNP_HTTP.open(req,timeout=timeout) as res:
        root=ET.fromstring(res.read(262144))
    return {p.tag.split('}')[-1]:p.text or '' for p in root.iter()}


def soap(action, **fields):
    global _control_urls
    kind = 'RenderingControl' if action in ('GetMute','SetMute','GetVolume','SetVolume') else 'AVTransport'
    service = SERVICE_NAMESPACE + kind + ':2'
    url = _control_urls[kind]
    try:
        return send_soap(url, service, action, fields)
    except HTTPError:
        raise
    except OSError:
        if not action.startswith('Get'):
            raise
        try:
            controls = discover_controls()
        except OSError:
            controls = {}
        if not controls or controls[kind] == url:
            raise
        _control_urls = controls
        return send_soap(controls[kind], service, action, fields)

def position():
    # A probe timeout is not a reason to run device discovery.
    return send_soap(_control_urls['AVTransport'],SERVICE_NAMESPACE+'AVTransport:2',
                     'GetPositionInfo',{},timeout=.4)

def source():
    return soap('GetMediaInfo')['CurrentURI']

def state():
    return soap('GetTransportInfo')['CurrentTransportState']

def player():
    url=f'http://{BW}/api/getData?path=player%3Aplayer%2Fdata&roles=value'
    with DIRECT.open(url,timeout=2) as res:
        return json.load(res)[0]

def available():
    transport = state()
    if transport not in ('STOPPED', 'NO_MEDIA_PRESENT'):
        return False
    data = player()
    if data.get('state') == 'stopped':
        return True
    # Immediately after boot the player may be empty until it has loaded media.
    return data == {} and transport == 'NO_MEDIA_PRESENT' and source() == ''

def start(uri, empty_ready=None, remember=None):
    meta = ('<DIDL-Lite xmlns="urn:schemas-upnp-org:metadata-1-0/DIDL-Lite/" '
            'xmlns:dc="http://purl.org/dc/elements/1.1/" '
            'xmlns:upnp="urn:schemas-upnp-org:metadata-1-0/upnp/">'
            '<item id="1" parentID="0" restricted="1">'
            '<dc:title>LG TV PCM 24/48</dc:title><upnp:class>object.item.audioItem</upnp:class>'
            '<res protocolInfo="rtsp-rtp-udp:*:audio/L24;rate=48000;channels=2:*">'
            f'{escape(uri)}</res></item></DIDL-Lite>')
    if not available() and not (empty_ready and empty_ready()):
        raise RuntimeError('renderer occupied')
    soap('SetAVTransportURI',CurrentURI=uri,CurrentURIMetaData=meta)
    if source()!=uri:
        raise RuntimeError('renderer selected another URI')
    if remember:
        remember(uri)
    soap('Play',Speed=1)

def stop(uri):
    if source()==uri and state() in ('PLAYING','TRANSITIONING','PAUSED_PLAYBACK'):
        if source()==uri:
            soap('Stop')

def volume():
    with DIRECT.open(f'http://{BW}/api/getData?path=player%3Avolume&roles=value',timeout=1.6) as res:
        v=json.load(res)[0]['i32_']
    if type(v) is not int or not 0<=v<=50:
        raise ValueError('volume range')
    return v

def muted():
    return soap('GetMute')['CurrentMute'].lower() in ('1','true')

def set_volume(level):
    """Use the same 0..50 scale as volume(). UPnP 58/100 reads back as 28/50."""
    if type(level) is not int or not 0<=level<=50:
        raise ValueError('volume range')
    body=json.dumps({'path':'player:volume','role':'value',
                     'value':{'type':'i32_','i32_':level}}).encode()
    request=http.Request(f'http://{BW}/api/setData',data=body,
                         headers={'Content-Type':'application/json'})
    with DIRECT.open(request,timeout=1.6) as result:
        if json.loads(result.read(128)) is not True:
            raise RuntimeError('volume rejected')

def key(code):
    if code==113:
        new=not muted()
        soap('SetMute',DesiredMute=int(new))
        if muted()!=new:
            raise RuntimeError('mute verification failed')
        return 'mute' if new else 'unmute'
    if code not in (114,115):
        raise ValueError('unsupported key')
    try:v=volume()
    except OSError:
        time.sleep(.10)
        v=volume()
    dest=min(50,max(0,v+(1 if code==115 else -1)))
    if dest==v:return v
    try:set_volume(dest)
    except OSError:
        # A lost response may follow a successful write. Never replay a relative step.
        if volume()==dest:return dest
        raise
    try:actual=volume()
    except OSError:
        time.sleep(.12)
        actual=volume()
    # A successful UPnP response can precede the HTTP volume update.
    if actual!=dest and actual==v:
        time.sleep(.10)
        actual=volume()
    if actual!=dest:
        raise RuntimeError(f'volume verification: {dest} vs {actual}')
    return actual
