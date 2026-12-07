"""Plain WebSocket text messages over the app-server's Unix or loopback listener."""

from __future__ import annotations

import base64
import hashlib
import os
import socket
import struct
import threading
from pathlib import Path

_GUID = b"258EAFA5-E914-47DA-95CA-C5AB0DC85B11"
_LIMIT = 16 * 1024 * 1024


def _accept(key: bytes) -> bytes:
    return base64.b64encode(hashlib.sha1(key + _GUID, usedforsecurity=False).digest())


class WebSocket:
    def __init__(self, connection: socket.socket, *, client: bool) -> None:
        self.connection = connection
        self.source = connection.makefile("rb")
        self.client = client
        self.lock = threading.Lock()

    @classmethod
    def connect(cls, address: Path | int, token: str | None = None) -> WebSocket:
        if isinstance(address, Path):
            sock = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
            sock.settimeout(4)
        else:
            sock = socket.create_connection(("127.0.0.1", address), timeout=4)
        wire = cls(sock, client=True)
        try:
            if isinstance(address, Path):
                sock.connect(str(address))
            key = base64.b64encode(os.urandom(16))
            host = "localhost" if isinstance(address, Path) else f"127.0.0.1:{address}"
            auth = f"Authorization: Bearer {token}\r\n" if token else ""
            request = (f"GET / HTTP/1.1\r\nHost: {host}\r\nConnection: Upgrade\r\nUpgrade: websocket\r\n"
                       f"Sec-WebSocket-Version: 13\r\nSec-WebSocket-Key: {key.decode()}\r\n{auth}\r\n")
            sock.sendall(request.encode("ascii"))
            status, headers = wire.headers()
            if (not status.startswith(b"HTTP/1.1 101 ")
                    or headers.get(b"sec-websocket-accept") != _accept(key)):
                raise ValueError(f"WebSocket handshake rejected ({status[:80]!r})")
            sock.settimeout(None)
            return wire
        except BaseException:
            wire.close()
            raise

    @classmethod
    def accept(cls, connection: socket.socket, token: str | None = None) -> WebSocket:
        wire = cls(connection, client=False)
        request, headers = wire.headers()
        key = headers.get(b"sec-websocket-key")
        if not request.startswith(b"GET / ") or not key or (token is not None and
                headers.get(b"authorization") != f"Bearer {token}".encode("ascii")):
            wire.close()
            raise ValueError("invalid WebSocket upgrade")
        connection.sendall(b"HTTP/1.1 101 Switching Protocols\r\nUpgrade: websocket\r\nConnection: Upgrade\r\n"
                           b"Sec-WebSocket-Accept: " + _accept(key) + b"\r\n\r\n")
        return wire

    def headers(self) -> tuple[bytes, dict[bytes, bytes]]:
        first = self.source.readline(8192).strip()
        headers = {}
        for _ in range(64):
            line = self.source.readline(8192)
            if line == b"\r\n":
                return first, headers
            key, sep, value = line.partition(b":")
            if not sep:
                break
            headers[key.lower()] = value.strip()
        raise ValueError("invalid WebSocket HTTP headers")

    def read_exact(self, count: int) -> bytes:
        data = self.source.read(count)
        if len(data) != count:
            raise EOFError("WebSocket closed")
        return data

    def read_text(self) -> str:
        fragments = bytearray()
        fragmented = False
        while True:
            first, second = self.read_exact(2)
            opcode, count = first & 15, second & 127
            masked = bool(second & 128)
            if first & 112 or masked == self.client:
                raise ValueError("unexpected WebSocket framing")
            if count == 126:
                count = struct.unpack("!H", self.read_exact(2))[0]
            elif count == 127:
                count = struct.unpack("!Q", self.read_exact(8))[0]
            if len(fragments) + count > _LIMIT:
                raise ValueError("WebSocket message exceeds the probe limit")
            mask = self.read_exact(4) if masked else None
            data = self.read_exact(count)
            if mask:
                data = bytes(byte ^ mask[index % 4] for index, byte in enumerate(data))
            if opcode == 8:
                raise EOFError("WebSocket close frame")
            if opcode == 9:
                self.send_frame(10, data)
            elif opcode in {0, 1}:
                if (opcode == 0) != fragmented:
                    raise ValueError("unexpected WebSocket continuation")
                fragments.extend(data)
                fragmented = True
                if first & 128:
                    return fragments.decode()
            elif opcode != 10:
                raise ValueError("unexpected WebSocket opcode")

    def send_frame(self, opcode: int, data: bytes) -> None:
        count = len(data)
        masked = 128 if self.client else 0
        if count < 126:
            header = bytes((128 | opcode, masked | count))
        elif count <= 65535:
            header = bytes((128 | opcode, masked | 126)) + struct.pack("!H", count)
        else:
            header = bytes((128 | opcode, masked | 127)) + struct.pack("!Q", count)
        if self.client:
            mask = os.urandom(4)
            header += mask
            data = bytes(byte ^ mask[index % 4] for index, byte in enumerate(data))
        with self.lock:
            self.connection.sendall(header + data)

    def send_text(self, text: str) -> None:
        self.send_frame(1, text.encode())

    def close(self) -> None:
        try:
            self.connection.shutdown(socket.SHUT_RDWR)
        except OSError:
            pass
        self.source.close()
        self.connection.close()
