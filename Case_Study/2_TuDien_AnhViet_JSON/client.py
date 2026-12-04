"""TCP Client giao diện dòng lệnh cho Dịch vụ Từ điển Anh - Việt (DICT/1.0)."""

from __future__ import annotations

import argparse
import json
import socket
import struct
import sys
from typing import Any

HEADER_FORMAT = "!I"
HEADER_SIZE = struct.calcsize(HEADER_FORMAT)
DEFAULT_MAX_FRAME_SIZE = 65536


class ClientProtocolError(Exception):
    """Lỗi đọc hoặc giải mã khung truyền phía Client."""


def recv_exact(sock: socket.socket, num_bytes: int) -> bytes:
    """Đọc chính xác `num_bytes` byte từ luồng TCP."""
    chunks: list[bytes] = []
    received = 0
    while received < num_bytes:
        chunk = sock.recv(num_bytes - received)
        if not chunk:
            raise ClientProtocolError(
                f"Mất kết nối từ server: cần {num_bytes} bytes nhưng chỉ nhận được {received} bytes."
            )
        chunks.append(chunk)
        received += len(chunk)
    return b"".join(chunks)


def send_frame(sock: socket.socket, payload: dict[str, Any]) -> None:
    """Đóng gói JSON UTF-8 cùng header 4-byte !I và gửi toàn bộ."""
    payload_bytes = json.dumps(payload, ensure_ascii=False).encode("utf-8")
    header = struct.pack(HEADER_FORMAT, len(payload_bytes))
    sock.sendall(header + payload_bytes)


def recv_frame(sock: socket.socket, max_frame_size: int = DEFAULT_MAX_FRAME_SIZE) -> dict[str, Any]:
    """Đọc một khung JSON UTF-8 hoàn chỉnh từ server."""
    header = recv_exact(sock, HEADER_SIZE)
    (length,) = struct.unpack(HEADER_FORMAT, header)
    if length == 0 or length > max_frame_size:
        raise ClientProtocolError(f"Kích thước khung không hợp lệ: {length} bytes.")

    raw = recv_exact(sock, length)
    try:
        obj = json.loads(raw.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise ClientProtocolError(f"Phản hồi JSON UTF-8 không hợp lệ: {exc}") from exc

    if not isinstance(obj, dict):
        raise ClientProtocolError("Phản hồi phải là một JSON Object.")
    return obj


class DictionaryClient:
    """Client kết nối tới DICT/1.0 Server."""

    def __init__(self, host: str = "127.0.0.1", port: int = 9002, timeout: float = 15.0) -> None:
        self.host = host
        self.port = port
        self.timeout = timeout
        self._sock: socket.socket | None = None

    def __enter__(self) -> DictionaryClient:
        self.connect()
        return self

    def __exit__(self, exc_type: Any, exc_val: Any, exc_tb: Any) -> None:
        self.close()

    def connect(self) -> None:
        if self._sock is not None:
            return
        sock = socket.create_connection((self.host, self.port), timeout=self.timeout)
        sock.settimeout(self.timeout)
        self._sock = sock

    def close(self) -> None:
        if self._sock is not None:
            try:
                self._sock.close()
            except OSError:
                pass
            self._sock = None

    def request(self, payload: dict[str, Any]) -> dict[str, Any]:
        if self._sock is None:
            raise RuntimeError("Client chưa kết nối tới server.")
        send_frame(self._sock, payload)
        return recv_frame(self._sock)

    def lookup(self, word: str) -> dict[str, Any]:
        return self.request({"action": "LOOKUP", "word": word})

    def add(
        self,
        word: str,
        meaning: str,
        part_of_speech: str = "",
        phonetic: str = "",
        example: str = "",
    ) -> dict[str, Any]:
        return self.request(
            {
                "action": "ADD",
                "word": word,
                "meaning": meaning,
                "part_of_speech": part_of_speech,
                "phonetic": phonetic,
                "example": example,
            }
        )

    def quit(self) -> dict[str, Any]:
        resp = self.request({"action": "QUIT"})
        self.close()
        return resp


def format_response(resp: dict[str, Any]) -> str:
    code = resp.get("code")
    status = resp.get("status")
    msg = resp.get("message", "")
    data = resp.get("data")

    if code != 200:
        return f"[{code} {status}] {msg}"

    if isinstance(data, dict) and "word" in data:
        lines = [
            f"[{code} {status}] {msg}",
            f"  Từ tiếng Anh : {data.get('word')} {data.get('phonetic', '')}".rstrip(),
            f"  Từ loại      : {data.get('part_of_speech') or '(chưa rõ)'}",
            f"  Nghĩa tiếng Việt: {data.get('meaning')}",
        ]
        if data.get("example"):
            lines.append(f"  Ví dụ        : {data['example']}")
        return "\n".join(lines)

    return f"[{code} {status}] {msg}"


def configure_utf8_console() -> None:
    for stream in (sys.stdin, sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            try:
                stream.reconfigure(encoding="utf-8")
            except OSError:
                pass


def interactive_loop(client: DictionaryClient) -> None:
    print("=== TỪ ĐIỂN ANH - VIỆT TCP CLIENT (DICT/1.0) ===")
    print("Lệnh hỗ trợ:")
    print("  lookup <tu_tieng_anh>   - Tra nghĩa của từ (VD: lookup socket)")
    print("  add <tu_tieng_anh>      - Thêm/cập nhật từ mới (nhập nghĩa tiếng Việt theo gợi ý)")
    print("  quit                    - Thoát")

    while True:
        try:
            raw = input("\ndict> ").strip()
        except (EOFError, KeyboardInterrupt):
            print("\nĐang thoát...")
            try:
                client.quit()
            except Exception:  # noqa: BLE001
                pass
            break

        if not raw:
            continue

        parts = raw.split(maxsplit=1)
        cmd = parts[0].lower()

        if cmd == "lookup":
            if len(parts) < 2 or not parts[1].strip():
                print("Cú pháp: lookup <tu_tieng_anh>")
                continue
            print(format_response(client.lookup(parts[1].strip())))
        elif cmd == "add":
            word = parts[1].strip() if len(parts) >= 2 else input("Từ tiếng Anh: ").strip()
            meaning = input("Nghĩa tiếng Việt: ").strip()
            pos = input("Từ loại (tùy chọn): ").strip()
            phonetic = input("Phiên âm (tùy chọn): ").strip()
            example = input("Ví dụ (tùy chọn): ").strip()
            print(format_response(client.add(word, meaning, pos, phonetic, example)))
        elif cmd in {"quit", "exit"}:
            print(format_response(client.quit()))
            break
        else:
            print(f"Lệnh '{cmd}' không hợp lệ. Thử: lookup, add, quit.")


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="TCP Client - Dịch vụ Từ điển Anh - Việt JSON (DICT/1.0)"
    )
    parser.add_argument("--host", default="127.0.0.1", help="IP Server (mặc định: 127.0.0.1)")
    parser.add_argument("--port", type=int, default=9002, help="Cổng TCP Server (mặc định: 9002)")
    parser.add_argument("--lookup", help="Tra cứu nhanh một từ rồi thoát")
    parser.add_argument("--add-word", help="Thêm từ tiếng Anh rồi thoát (đi kèm --meaning)")
    parser.add_argument("--meaning", help="Nghĩa tiếng Việt cho --add-word")
    parser.add_argument("--pos", default="", help="Từ loại tùy chọn cho --add-word")
    parser.add_argument("--phonetic", default="", help="Phiên âm tùy chọn cho --add-word")
    parser.add_argument("--example", default="", help="Ví dụ tùy chọn cho --add-word")
    return parser.parse_args(argv)


def main() -> int:
    configure_utf8_console()
    args = parse_args()
    try:
        with DictionaryClient(host=args.host, port=args.port) as client:
            if args.lookup:
                resp = client.lookup(args.lookup)
                print(format_response(resp))
                client.quit()
                return 0 if resp.get("code") == 200 else 1

            if args.add_word:
                resp = client.add(
                    word=args.add_word,
                    meaning=args.meaning or "",
                    part_of_speech=args.pos,
                    phonetic=args.phonetic,
                    example=args.example,
                )
                print(format_response(resp))
                client.quit()
                return 0 if resp.get("code") == 200 else 1

            interactive_loop(client)
            return 0
    except OSError as exc:
        print(f"Không thể kết nối tới {args.host}:{args.port}: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
