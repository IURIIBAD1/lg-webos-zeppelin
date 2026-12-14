"""Short system volume notifications. Never change the LG audio level."""
import queue
import threading
import time
import tvroute as tv

API = 'com.webos.notification/'
events = queue.Queue(maxsize=1)
lock = threading.Lock()
started = False


def level(value):
    if type(value) is int and 0 <= value <= 50:
        return 'Zeppelin   •   %d / 50' % value
    if value in ('mute', 'unmute'):
        return 'Zeppelin   •   ' + ('Mute' if value == 'mute' else 'Sound on')
    raise ValueError('volume')


def toast(message):
    return tv.call(API + 'createToast', message=message)['toastId']


def display():
    while True:
        stamp, value = events.get()
        # Merge a held key into a short series of readings. Always keep the last.
        end = stamp + .28
        while time.monotonic() < end:
            try:
                stamp, value = events.get(timeout=min(.09, max(0, end-time.monotonic())))
            except queue.Empty:
                break
        if time.monotonic()-stamp > 1:
            continue
        try:
            token = toast(level(value))
            stop = time.monotonic()+1.65
            while events.empty() and time.monotonic() < stop:
                time.sleep(.06)
            tv.call(API + 'closeToast', toastId=token)
        except Exception:
            pass


def show(value):
    global started
    with lock:
        if not started:
            threading.Thread(target=display, daemon=True).start()
            started = True
        try:
            events.get_nowait()
        except queue.Empty:
            pass
        events.put_nowait((time.monotonic(), value))
