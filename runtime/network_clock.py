"""An RTP clock available only to the paired Zeppelin."""

import socket
import struct
import threading
import time

from renderer import BW, TV


class PairedClock:
    def __init__(self):
        self.socket = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        self.socket.bind((TV, 0))
        self.socket.settimeout(.4)
        self.port = self.socket.getsockname()[1]
        self.requests = 0
        self.active = threading.Event()
        self._stop = threading.Event()
        self.thread = threading.Thread(target=self.serve, daemon=True)
        self.thread.start()

    def serve(self):
        while not self._stop.is_set():
            try:
                data, peer = self.socket.recvfrom(32)
            except socket.timeout:
                continue
            except OSError:
                return
            if peer[0] != BW or len(data) != 16:
                continue
            sent, _ = struct.unpack("!QQ", data)
            try:
                self.socket.sendto(struct.pack("!QQ", sent, time.monotonic_ns()), peer)
            except OSError:
                continue
            self.requests += 1
            if self.requests == 1:
                self.active.set()

    def close(self):
        self._stop.set()
        self.socket.close()
        self.thread.join(1)
