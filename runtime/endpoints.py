"""Local IPv4 endpoints set by the owner at install time."""
import ipaddress
import json

LAN = tuple(ipaddress.ip_network(cidr) for cidr in
            ('10.0.0.0/8', '172.16.0.0/12', '192.168.0.0/16'))


def validate(tv, speaker):
    pair = [ipaddress.IPv4Address(x) for x in (tv, speaker)]
    if pair[0] == pair[1] or not all(any(ip in net for net in LAN) for ip in pair):
        raise ValueError('Use distinct private IPv4 addresses for the TV and speaker')
    return tuple(map(str, pair))


def read_pair(path):
    data = json.loads(path.read_text())
    if not data:
        return None, None
    return validate(data['tv'], data['speaker'])
