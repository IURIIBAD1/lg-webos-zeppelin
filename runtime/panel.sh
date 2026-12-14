#!/bin/sh
umask 077
PATH=/usr/sbin:/usr/bin:/sbin:/bin
export PATH
cd /var/lib/webosbrew/zeppelin-pcm24 || exit 0
nohup /usr/bin/python3 -B ./panel.py </dev/null >/dev/null 2>&1 &
exit 0
