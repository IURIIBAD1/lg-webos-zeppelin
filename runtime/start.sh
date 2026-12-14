#!/bin/sh
# webOS Homebrew run-parts hook. Never delay other boot scripts.
umask 077
PATH=/usr/sbin:/usr/bin:/sbin:/bin
export PATH
root=/var/lib/webosbrew/zeppelin-pcm24
[ -f "$root/manager.py" ] && [ ! -e "$root/disabled" ] || exit 0
cd "$root" || exit 0
if [ -f "$root/autostart.off" ] && [ "${1:-}" != manual ]; then
    # After an interrupted session restore LG settings even if automatic playback is off.
    if [ -f "$root/restore.json" ] && [ ! -e /tmp/zeppelin-pcm24-run/supervisor.json ]; then
        nohup /usr/bin/python3 -B "$root/manager.py" stop </dev/null >/dev/null 2>&1 &
    fi
    exit 0
fi
[ -s "$root/devices.json" ] && grep -q '"speaker"' "$root/devices.json" || exit 0
nohup /usr/bin/python3 -B "$root/manager.py" watch </dev/null >/dev/null 2>&1 &
exit 0
