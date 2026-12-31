"""Detect sustained receiver position lag. RelTime is not a lip-sync measurement."""
import json
import os
import re
import statistics
import time

WARMUP = 12
POLL = 12
CONFIRM = 4
HIGH = 1.20
MAX_LAG = 5.0
COOLDOWN = 180
BACKOFF = 600
WINDOW = 1800


def seconds(value):
    match = re.fullmatch(r'(\d{1,4}):([0-5]\d):([0-5]\d)(?:\.0+)?', value or '')
    if not match:
        raise ValueError('unsupported position')
    h, m, s = map(int, match.groups())
    return h * 3600 + m * 60 + s


def steady(live, now):
    # Check recent packet cadence without moving the receiver's time origin.
    # Six one-second checkpoints cover 5-6 seconds of 192-frame L24 packets.
    points = getattr(live, 'rate_window', None)
    if points is None:
        return abs(live.n * .004 - (now-live.first)) < .25
    stall = live.last_stall
    if len(points) < 6 or (stall is not None and now-stall < 6):
        return False
    last, count = live.last, live.n
    return all(abs((count-n)*.004 - (last-t)) < .15 for t,n in points)


def valid(live, now):
    return (live.first > 0 and now-live.first >= WARMUP and not live.done.is_set()
            and now-live.last < .15 and live.last_signal > 0 and now-live.last_signal < 1.5
            and steady(live,now))


def read_position(live, fetch):
    before = time.monotonic()
    if not valid(live, before):
        raise ValueError('inactive')
    reply = fetch()
    after = time.monotonic()
    if reply.get('TrackURI') != live.uri or after-before > .18:
        raise ValueError('uncertain response')
    position = seconds(reply.get('RelTime'))
    if position <= 0 or not valid(live, after):
        raise ValueError('no progress')
    return before-live.first, after-live.first, position


def measure(live, fetch, cancel, detailed=False):
    """Bracket three second changes. A single whole-second reading cannot trigger."""
    prev = read_position(live, fetch)
    if not detailed and prev[1]-prev[2] < HIGH:
        return 'normal', None
    samples = []
    lower = []
    initial = prev[0]
    while len(samples) < 3:
        if cancel.wait(.14):
            return 'unknown', None
        row = read_position(live, fetch)
        if row[1]-initial > 4.2 or row[1]-prev[0] > .40:
            return 'unknown', None
        if row[2] == prev[2]+1:
            lower.append(prev[0]-row[2])
            samples.append((prev[0]+row[1])/2-row[2])
        elif row[2] != prev[2]:
            return 'unknown', None
        prev = row
    if max(samples)-min(samples) > .32:
        return 'unknown', None
    median = statistics.median(samples)
    if min(lower) >= HIGH and max(samples) <= MAX_LAG:
        return 'high', median
    if -.55 <= median < .85:
        return 'normal', median
    return 'unknown', None


class Monitor:
    """One reader per live URI. Only the service loop can act on its results."""
    def __init__(self):
        self.result = ('waiting', None, 0.)
        self.previous = None

    def observe(self, state, lag, now):
        prior = self.previous
        self.previous = None
        if state == 'high':
            if (prior and CONFIRM <= now-prior[1] <= 12 and abs(prior[0]-lag) <= .35):
                state = 'confirmed'
            else:
                self.previous = (lag, now)
        self.result = state, lag, now
        return CONFIRM if state == 'high' else POLL

    def watch(self, live, fetch, cancel):
        delay = WARMUP
        detailed = True
        while not cancel.wait(delay):
            try:
                state, lag = measure(live, fetch, cancel, detailed or self.previous is not None)
            except Exception:
                # A failed optional query must never stop playback.
                state, lag = 'unknown', None
            if cancel.is_set() or live.done.is_set():
                return
            # After a suspect reading require a clean series before rearming.
            if state == 'high':
                detailed = True
            elif state == 'normal' and lag is not None:
                detailed = False
            delay = self.observe(state, lag, time.monotonic())


def reserve(path, now, awaiting_normal=False):
    """Space retries without permanently disabling a stalled stream.

    Only fresh confirmations may call this function. Two recent attempts or
    the absence of a good baseline after a restart require a longer wait.
    """
    try:
        try:
            events = json.loads(path.read_text())
        except FileNotFoundError:
            events = []
        if not isinstance(events, list) or not all(type(v) in (float, int) and 0 <= v <= now for v in events):
            return False
        recent = [t for t in events if now-t < WINDOW]
        delay = BACKOFF if awaiting_normal or len(recent) >= 2 else COOLDOWN
        if any(now-t < delay for t in recent):
            return False
        if awaiting_normal and not events:
            return False
        tmp = path.with_suffix('.tmp')
        tmp.write_text(json.dumps(recent+[now]))
        os.replace(tmp, path)
        return True
    except (OSError, ValueError):
        return False
