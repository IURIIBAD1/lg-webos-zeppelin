"""Show only the newest verified level in a passive floating webOS window."""
import queue
import threading
import time
import tvroute as tv

API = 'com.webos.notification/'
METER = 'local.zeppelin.volume'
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


def render(value, muted, stamp):
    level(value)
    if type(value) is not int:
        raise ValueError('level')
    return tv.call('com.webos.applicationManager/launch',id=METER,
                   params=dict(value=value,muted=bool(muted),stamp=stamp))


def display():
    while True:
        stamp, value = events.get()
        if time.monotonic_ns()//1000000-stamp > 1000:
            continue
        try:
            if type(value) is int:
                render(value, False, stamp)
            else:
                import renderer
                render(renderer.volume(),value=='mute',stamp)
        except Exception:
            # Unsupported firmware: one final reading, never a backlog of toasts.
            while True:
                try:stamp,value=events.get(timeout=.35)
                except queue.Empty:break
            try:toast(level(value))
            except Exception:pass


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
        events.put_nowait((time.monotonic_ns()//1000000, value))
