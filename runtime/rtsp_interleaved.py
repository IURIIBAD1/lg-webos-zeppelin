"""RTP and RTCP interleaving over the paired renderer's RTSP socket."""

import queue
import random
import re
import select
import socket
import socketserver
import struct
import threading
import time

from pcmstream import BW, TV


class InterleavedChannel:
    def __init__(self, connection, channel, writer_lock):
        self.connection = connection
        self.channel = channel
        self.writer_lock = writer_lock
        self.packets = queue.Queue(maxsize=32)

    def sendto(self, payload, _destination):
        header = struct.pack("!BBH", 36, self.channel, len(payload))
        with self.writer_lock:
            self.connection.sendall(header + payload)
        return len(payload)

    def recvfrom(self, _size):
        try:
            return self.packets.get_nowait(), (BW, 0)
        except queue.Empty:
            raise BlockingIOError from None

    def setblocking(self, _enabled):
        # RTCP is received by the handler and already queued without blocking.
        pass

    def setsockopt(self, *args):
        return self.connection.setsockopt(*args)

    def getsockopt(self, *args):
        return self.connection.getsockopt(*args)


def read_exact(reader, size):
    data = bytearray()
    while len(data) < size:
        chunk = reader.read(size - len(data))
        if not chunk:
            raise EOFError
        data.extend(chunk)
    return bytes(data)


class InterleavedHandler(socketserver.StreamRequestHandler):
    rbufsize = 0

    def read_request(self):
        first = self.rfile.read(1)
        if not first:
            raise EOFError
        if first == b"$":
            channel, size = struct.unpack("!BH", read_exact(self.rfile, 3))
            packet = read_exact(self.rfile, size)
            if self.rtcp is not None and channel == self.rtcp.channel:
                try:
                    self.rtcp.packets.put_nowait(packet)
                except queue.Full:
                    pass
            return None
        method, url, version = (first + self.rfile.readline(4096)).decode("ascii").split()
        if version != "RTSP/1.0":
            raise ValueError("unexpected RTSP version")
        headers = {}
        for _ in range(64):
            line = self.rfile.readline(4096)
            if line in (b"\r\n", b"\n"):
                break
            if not line:
                raise EOFError
            key, _, value = line.decode("latin-1").partition(":")
            headers[key.lower()] = value.strip()
        else:
            raise ValueError("too many RTSP headers")
        length = int(headers.get("content-length", "0"))
        if not 0 <= length <= 65536:
            raise ValueError("body length")
        read_exact(self.rfile, length)
        return method, url, headers

    def reply(self, number, status, extra="", body=""):
        clock = self.server.live.network_clock
        if clock is not None and "Content-Type: application/sdp" in extra:
            attribute = (f"a=x-gst-clock:GstNetTimeProvider GstSystemClock "
                         f"{TV}:{clock.port} {time.monotonic_ns()}\r\n")
            body = body.replace("m=audio ", attribute + "m=audio ", 1)
        wire = (f"RTSP/1.0 {status}\r\nCSeq: {number}\r\n{extra}"
                f"Content-Length: {len(body)}\r\n\r\n{body}").encode("ascii")
        with self.writer_lock:
            self.connection.sendall(wire)

    def handle(self):
        live = self.server.live
        if not live.lock.acquire(False):
            return
        self.writer_lock = threading.Lock()
        self.rtcp = None
        rtp = None
        session = str(random.randrange(10000000, 99999999))
        seq, stamp, ssrc = random.randrange(65536), random.randrange(2**32), random.randrange(2**32)
        try:
            live.conn = self.connection
            self.connection.settimeout(4)
            self.connection.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
            while not live.done.is_set():
                if not select.select([self.connection], [], [], .45)[0]:
                    continue
                entry = self.read_request()
                if entry is None:
                    continue
                method, url, headers = entry
                if url not in ("*", live.uri, live.uri + "/", live.uri + "/trackID=0"):
                    raise ValueError("unexpected media URL")
                number = int(headers.get("cseq", "1"))
                if method == "OPTIONS":
                    self.reply(number, "200 OK", "Public: OPTIONS, DESCRIBE, SETUP, PLAY, GET_PARAMETER, TEARDOWN\r\n")
                elif method == "DESCRIBE":
                    sdp = (f"v=0\r\no=- 1 1 IN IP4 {TV}\r\ns=LG Live PCM\r\nc=IN IP4 {TV}\r\n"
                           "t=0 0\r\na=control:*\r\nm=audio 0 RTP/AVP 96\r\n"
                           "a=rtpmap:96 L24/48000/2\r\na=ptime:4\r\na=control:trackID=0\r\n")
                    self.reply(number, "200 OK",
                               f"Content-Type: application/sdp\r\nContent-Base: {live.uri}/\r\n", sdp)
                elif method == "SETUP":
                    transport = headers.get("transport", "")
                    match = re.search(r"interleaved=(\d+)-(\d+)", transport, re.IGNORECASE)
                    channels = tuple(map(int, match.groups())) if match else ()
                    if ("RTP/AVP/TCP" not in transport.upper() or len(channels) != 2
                            or channels[0] == channels[1] or max(channels) > 255):
                        self.reply(number, "461 Unsupported Transport")
                        continue
                    rtp = InterleavedChannel(self.connection, channels[0], self.writer_lock)
                    self.rtcp = InterleavedChannel(self.connection, channels[1], self.writer_lock)
                    self.reply(
                        number, "200 OK",
                        f"Session: {session};timeout=120\r\nTransport: RTP/AVP/TCP;unicast;"
                        f"interleaved={channels[0]}-{channels[1]};ssrc={ssrc:08X}\r\n",
                    )
                elif method == "PLAY" and rtp is not None:
                    self.reply(number, "200 OK",
                               f"Session: {session}\r\nRTP-Info: url={live.uri}/trackID=0;"
                               f"seq={seq};rtptime={stamp}\r\n")
                    if live.worker is None:
                        live.worker = threading.Thread(target=live.transmit,
                            args=(rtp, self.rtcp, (0, 0), seq, stamp, ssrc), daemon=True)
                        live.worker.start()
                elif method in ("GET_PARAMETER", "TEARDOWN"):
                    self.reply(number, "200 OK", f"Session: {session}\r\n")
                    if method == "TEARDOWN":
                        break
                else:
                    self.reply(number, "501 Not Implemented")
        except (EOFError, OSError, ValueError) as error:
            live.reason = type(error).__name__
        finally:
            if live.worker:
                live.done.set()
                live.worker.join(2)
            live.conn = None
            live.lock.release()
