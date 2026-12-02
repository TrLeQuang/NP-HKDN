"""Đóng gói và đọc thông điệp theo khung độ dài 4 byte."""

import struct
import socket
import time


class FrameError(Exception):
    """Lỗi khung giao thức."""


class FrameTooLarge(FrameError):
    """Độ dài payload vượt giới hạn cấu hình."""


class ConnectionClosed(FrameError):
    """Peer đóng kết nối trước khi nhận đủ khung."""


def recv_exact(sock: socket.socket, n: int, deadline=None) -> bytes:
    """Đọc đủ n byte; deadline giới hạn tổng thời gian đọc khung."""
    chunks = bytearray()
    while len(chunks) < n:
        if deadline is not None:
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                raise socket.timeout("Hết thời gian nhận khung")
            sock.settimeout(remaining)
        part = sock.recv(n - len(chunks))
        if not part:
            raise ConnectionClosed(f"Kết nối đóng khi mới nhận {len(chunks)}/{n} byte")
        chunks.extend(part)
    return bytes(chunks)


def send_msg(sock: socket.socket, payload: bytes) -> None:
    """Gửi một payload bytes với header độ dài big-endian."""
    if not isinstance(payload, bytes):
        raise TypeError("payload phải là bytes")
    if not payload:
        raise ValueError("Payload rỗng không phải JSON hợp lệ")
    sock.sendall(struct.pack("!I", len(payload)) + payload)


def recv_msg(sock: socket.socket, max_size: int, frame_timeout=None) -> bytes:
    """Đọc một khung; có thể dùng timeout riêng sau khi nhận header."""
    first = sock.recv(1)
    if not first:
        raise ConnectionClosed("Kết nối đóng trước khi nhận header")
    deadline = time.monotonic() + frame_timeout if frame_timeout is not None else None
    header = first + recv_exact(sock, 3, deadline)
    size = struct.unpack("!I", header)[0]
    if size == 0:
        raise FrameError("Độ dài khung bằng 0")
    if size > max_size:
        raise FrameTooLarge(f"Kích thước {size} vượt giới hạn {max_size}")
    return recv_exact(sock, size, deadline)
