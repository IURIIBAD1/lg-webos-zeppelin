"""Local UPnP pairing. Probe physical LAN interfaces only, never tunnel routes."""
import concurrent.futures
import fcntl
from http.client import HTTPException
import ipaddress
import json
import re
import select
import socket
import struct
import time
import urllib.request as http
from urllib.parse import urlsplit
from xml.etree import ElementTree as ET
from pathlib import Path
from endpoints import LAN, validate

CONFIG = Path(__file__).with_name('devices.json')
GROUP = '239.255.255.250'
NS = 'urn:schemas-upnp-org:service:'
TARGETS = (NS+'AVTransport:2', 'urn:schemas-upnp-org:device:MediaRenderer:2')
REQUIRED = {NS+'AVTransport:2', NS+'RenderingControl:2'}


class NoRedirect(http.HTTPRedirectHandler):
    def redirect_request(self, *args):
        return None


DIRECT = http.build_opener(http.ProxyHandler({}), NoRedirect())


def interfaces():
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sock:
        for _, name in socket.if_nameindex():
            if not re.fullmatch(r'(eth|wlan|en|wl)[\w.-]*|br[0-9]+', name):
                continue
            def query(code):
                buf = fcntl.ioctl(sock, code, struct.pack('256s', name.encode()[:15]))
                return socket.inet_ntoa(buf[20:24])
            try:
                ip = query(0x8915)
                network = ipaddress.IPv4Network((ip, query(0x891b)), strict=False)
                if any(ipaddress.IPv4Address(ip) in subnet for subnet in LAN):
                    yield ip, network
            except (OSError, ValueError):
                continue


def allowed(url, peer):
    try:
        parts = urlsplit(url)
        return (parts.scheme == 'http' and parts.hostname == peer and
                parts.username is None and parts.password is None and
                not parts.fragment and (parts.port is None or parts.port > 0) and
                parts.path.lower().endswith('.xml'))
    except ValueError:
        return False


def describe(raw, tv, peer):
    validate(tv, peer)
    if len(raw) > 65536 or b'<!DOCTYPE' in raw.upper():
        return None
    root = ET.fromstring(raw)
    for dev in root.findall('.//{*}device'):
        def field(name):
            return (dev.findtext('{*}'+name) or '').strip()
        if not field('deviceType').startswith('urn:schemas-upnp-org:device:MediaRenderer:'):
            continue
        model, uid = field('modelName'), field('UDN').lower()
        if model.casefold() not in ('zeppelin', 'zeppelin pro edition'):
            continue
        if not re.fullmatch(r'uuid:[\da-f]{8}-(?:[\da-f]{4}-){3}[\da-f]{12}', uid):
            continue
        services = {el.text for el in dev.findall('{*}serviceList/{*}service/{*}serviceType')}
        if REQUIRED <= services:
            return dict(tv=tv, speaker=peer, uid=uid, name=field('friendlyName')[:64] or model)


def probe(tv, peer, url):
    try:
        if allowed(url, peer):
            with DIRECT.open(url, timeout=1.5) as r:
                return describe(r.read(65537), tv, peer)
    except (OSError, ValueError, ET.ParseError, HTTPException):
        pass


def search(previous=None):
    """Deduplicate by UDN. Never infer ownership from a name or an old address."""
    sockets, locations = {}, {}
    try:
        for tv, net in interfaces():
            s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
            try:
                s.bind((tv, 0))
                s.setsockopt(socket.IPPROTO_IP, socket.IP_MULTICAST_IF, socket.inet_aton(tv))
                s.setsockopt(socket.IPPROTO_IP, socket.IP_MULTICAST_TTL, 1)
                sockets[s] = (tv, net)
                targets = [(GROUP, st) for st in TARGETS]
                if previous and ipaddress.IPv4Address(previous) in net:
                    targets.append((previous, 'upnp:rootdevice'))
                for host, st in targets:
                    msg = (f'M-SEARCH * HTTP/1.1\r\nHOST: {host}:1900\r\n'
                           f'MAN: "ssdp:discover"\r\nMX: 1\r\nST: {st}\r\n\r\n')
                    s.sendto(msg.encode('ascii'), (host, 1900))
            except OSError:
                sockets.pop(s, None)
                s.close()
        end = time.monotonic() + 2.4
        while sockets and time.monotonic() < end and len(locations) < 16:
            for s in select.select(list(sockets), [], [], max(0, end-time.monotonic()))[0]:
                data, (peer, _) = s.recvfrom(8192)
                tv, net = sockets[s]
                if peer == tv or ipaddress.IPv4Address(peer) not in net:
                    continue
                lines = data.decode('iso-8859-1').splitlines()
                if not lines or not lines[0].startswith('HTTP/1.1 200'):
                    continue
                for line in lines[1:]:
                    k, _, url = line.partition(':')
                    if k.lower() == 'location' and allowed(url.strip(), peer):
                        locations[(tv,peer)] = url.strip()
    finally:
        for s in sockets:
            s.close()
    with concurrent.futures.ThreadPoolExecutor(max_workers=4) as pool:
        jobs = [pool.submit(probe, *pair, url) for pair, url in locations.items()]
        found = {}
        for job in jobs:
            device = job.result()
            if device:
                found.setdefault(device['uid'], device)
    return sorted(found.values(), key=lambda d: (d['name'], d['speaker']))


def read():
    return json.loads(CONFIG.read_text()) if CONFIG.exists() else {}


def save(device):
    validate(device['tv'], device['speaker'])
    temp = CONFIG.with_suffix('.next')
    temp.write_text(json.dumps(device))
    temp.replace(CONFIG)


def resolve(config):
    if not config.get('uid'):
        return config
    return next((d for d in search(config['speaker']) if d['uid'] == config['uid']), None)
