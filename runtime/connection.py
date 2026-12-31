"""Bounded local connection diagnostics and recovery of an orphaned TV stream."""
import hashlib
import json
import os
from pathlib import Path
import re
import time

import renderer as bw

ROOT = Path(__file__).resolve().parent
SOURCES = ('bluetooth', 'airplay', 'spotify', 'spdif', 'audiogum', 'avs', 'qplay', 'Multiroom', 'upnp')
CODES = set(SOURCES) | {'manual', 'deferred', 'resync', 'synced',
                        'starting', 'previous', 'paused', 'occupied', 'uncertain',
                        'timeout', 'retry', 'offline', 'closing', 'replacing', 'recovered', 'interrupted'}


def save(path, data):
    try:
        tmp = path.with_suffix('.next')
        tmp.write_text(json.dumps(data, separators=(',', ':')))
        os.replace(tmp, path)
        return True
    except OSError:
        return False


def inputs():
    """Only active counts. A paired Bluetooth device alone does not own playback."""
    active = []
    complete = True
    for name in SOURCES:
        try:
            url = 'http://'+bw.BW+'/api/getData?path=bw%3A'+name+'&roles=value'
            with bw.UPNP_HTTP.open(url, timeout=.5) as response:
                flag = json.loads(response.read(8192))[0]['bwAudioInput']['active']
            if flag is True:
                active.append(name)
                if name != 'upnp':
                    return active, False  # Already vetoed, no need to poll the rest.
            elif flag is not False:
                complete = False
        except Exception:
            complete = False
    return active, complete


class Guard:
    def __init__(self, root=ROOT):
        self.owner = root/'last-stream.json'
        self.history = root/'connection-events.json'
        try:
            records = json.loads(self.history.read_text())
            self.events = [r for r in records[-20:] if isinstance(r, list) and len(r)==2
                           and type(r[0]) is int and 0 < r[0] < 10**11 and r[1] in CODES]
        except (OSError, ValueError, TypeError):
            self.events = []
        self.reason = None
        self.pending = None
        self.attempted = None
        self.empty_candidate = False
        self.idle_candidate = None

    def note(self, reason):
        if reason == self.reason:
            return
        self.reason = reason
        if reason in CODES:
            self.events = (self.events + [[int(time.time()), reason]])[-20:]
            save(self.history, self.events)

    def reset(self):
        self.pending = None
        self.empty_candidate = False
        self.idle_candidate = None
        self.note(None)

    def connected(self):
        if self.attempted:
            self.note('recovered')
        self.attempted = None
        self.reset()

    def digest(self, uri):
        return hashlib.sha256((bw.BW+'\n'+uri).encode()).hexdigest()

    def remember(self, uri):
        # The random RTSP address is never placed in the history or UI.
        save(self.owner, self.digest(uri))

    def ours(self, uri):
        if not isinstance(uri, str) or not re.fullmatch(
                r'rtsp://'+re.escape(bw.TV)+r':[0-9]{1,5}/live-[0-9a-f]{12}', uri):
            return False
        try:
            return json.loads(self.owner.read_text()) == self.digest(uri)
        except (OSError, ValueError):
            return False

    def repeat(self, key):
        now = time.monotonic()
        old = self.pending
        self.pending = (key, now)
        return old is not None and old[0] == key and 4 <= now-old[1] <= 20

    def idle_pause(self, uri):
        # A disconnected TV can leave the renderer paused indefinitely even
        # after a successful Stop. Require an idle player and no foreign track.
        if uri != '' and not self.ours(uri):
            return False
        track = bw.position().get('TrackURI')
        return track == '' or track == uri

    def start_ready(self):
        """Check again immediately before SetAVTransportURI, even if UPnP changed."""
        if self.idle_candidate is not None:
            uri, checked = self.idle_candidate
            self.idle_candidate = None
            if (inputs() == ([], True) and bw.state() == 'PAUSED_PLAYBACK'
                    and bw.player().get('state') == 'stopped' and self.idle_pause(uri)
                    and bw.source() == uri and time.monotonic()-checked < 10):
                self.attempted = uri or 'empty'
                self.note('replacing')
                return True
            return False
        if not self.empty_candidate:
            return bw.available()
        # An empty player alone is insufficient to take over a STOPPED renderer.
        return (inputs() == ([], True) and bw.state() == 'STOPPED'
                and bw.player() == {} and bw.source() == '')

    def poll(self, can_act):
        """Called only by the single supervisor worker without a live local session."""
        self.idle_candidate = None
        self.empty_candidate = False
        ready = bw.available()
        active, complete = inputs()
        other = next((name for name in active if name != 'upnp'), None)
        if other:
            self.pending = None
            self.note(other)
            return False
        if ready:
            self.pending = None
            return True
        transport, player, uri = bw.state(), bw.player(), bw.source()
        if transport == 'TRANSITIONING' or player.get('state') in ('buffering','starting','transitioning'):
            reason = 'starting'
        elif transport == 'PAUSED_PLAYBACK' and player.get('state') == 'stopped':
            # Do not keep sending Stop. Replace only a confirmed orphan or an
            # empty transport after two stable reads plus a final preflight.
            if complete and not active and self.idle_pause(uri):
                self.note('previous' if uri else 'starting')
                if self.repeat(('idle_pause', uri)) and can_act():
                    self.idle_candidate = (uri, time.monotonic())
                    self.pending = None
                    return True
                return False
            reason = 'paused'
        elif self.ours(uri) and transport in ('PAUSED_PLAYBACK','PLAYING'):
            reason = 'previous'
            if (complete and active in ([], ['upnp']) and
                    self.repeat((uri, transport)) and self.attempted != uri):
                # Re-read both selectors. Never stop by IP, model or title alone.
                if (inputs() == (active, True) and bw.state() == transport
                        and self.ours(uri) and can_act() and bw.source() == uri):
                    self.pending = None
                    self.attempted = uri
                    self.note('closing')
                    bw.stop(uri)
                    return False
            if not complete:
                self.pending = None
            self.note(reason)
            return False
        elif complete and not active and not uri and transport == 'STOPPED' and player == {}:
            self.note('starting')
            self.empty_candidate = self.repeat(('empty', transport))
            return self.empty_candidate and can_act()
        elif transport == 'PAUSED_PLAYBACK' or player.get('state') == 'paused':
            reason = 'paused'
        elif 'upnp' in active and uri:
            reason = 'upnp'
        elif transport == 'PLAYING' or player.get('state') == 'playing':
            reason = 'occupied'
        else:
            reason = 'uncertain'
        self.pending = None
        self.note(reason)
        return False
