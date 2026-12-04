"""TCP Multi-threaded Server cho Dịch vụ Tra cứu Từ điển Anh - Việt (DICT/1.0).

Hỗ trợ:
- Length-Prefixed Framing: 4-byte Unsigned Int Big-Endian (!I) + JSON UTF-8.
- Các thao tác: LOOKUP, ADD, QUIT.
- Mã phản hồi: 200 (OK), 400 (BAD_REQUEST), 404 (NOT_FOUND).
- Giới hạn kích thước khung (MAX_FRAME_SIZE) và lưu trữ an toàn đa luồng.
"""

from __future__ import annotations

import argparse
import json
import logging
import os
from pathlib import Path
import socket
import struct
import sys
import tempfile
import threading
from typing import Any

HEADER_FORMAT = "!I"
HEADER_SIZE = struct.calcsize(HEADER_FORMAT)
DEFAULT_MAX_FRAME_SIZE = 65536  # 64 KiB
DEFAULT_CLIENT_TIMEOUT = 60.0

STATUS_TEXT = {
    200: "OK",
    400: "BAD_REQUEST",
    404: "NOT_FOUND",
}


class ProtocolError(Exception):
    """Lỗi khung truyền hoặc định dạng dữ liệu đầu vào."""

    def __init__(self, code: int, message: str, fatal: bool = False) -> None:
        super().__init__(message)
        self.code = code
        self.message = message
        self.fatal = fatal


class CleanDisconnectError(Exception):
    """Client đóng kết nối sạch sẽ trước khung kế tiếp."""


class IncompleteFrameError(ProtocolError):
    """Mất kết nối giữa chừng khi đang đọc dở khung dữ liệu."""

    def __init__(self, message: str = "Kết nối bị ngắt trước khi nhận đủ dữ liệu khung.") -> None:
        super().__init__(400, message, fatal=True)


def recv_exact(sock: socket.socket, num_bytes: int, allow_clean_eof: bool = False) -> bytes:
    """Đọc đủ chính xác `num_bytes` byte từ socket TCP, tránh lỗi cắt gói."""
    if num_bytes == 0:
        return b""

    chunks: list[bytes] = []
    received = 0
    while received < num_bytes:
        chunk = sock.recv(num_bytes - received)
        if not chunk:
            if allow_clean_eof and received == 0:
                raise CleanDisconnectError("Client đóng kết nối.")
            raise IncompleteFrameError(
                f"Đứt kết nối giữa khung: cần {num_bytes} bytes nhưng chỉ nhận được {received} bytes."
            )
        chunks.append(chunk)
        received += len(chunk)
    return b"".join(chunks)


def send_frame(sock: socket.socket, payload: dict[str, Any]) -> None:
    """Mã hóa payload JSON sang UTF-8 và gửi kèm header 4-byte Big-Endian (!I)."""
    payload_bytes = json.dumps(payload, ensure_ascii=False).encode("utf-8")
    header = struct.pack(HEADER_FORMAT, len(payload_bytes))
    sock.sendall(header + payload_bytes)


def recv_frame(sock: socket.socket, max_frame_size: int = DEFAULT_MAX_FRAME_SIZE) -> dict[str, Any]:
    """Đọc và giải mã một khung JSON UTF-8 hợp lệ trong giới hạn `max_frame_size`."""
    header = recv_exact(sock, HEADER_SIZE, allow_clean_eof=True)
    (length,) = struct.unpack(HEADER_FORMAT, header)

    if length == 0:
        raise ProtocolError(400, "Khung rỗng (length = 0) không hợp lệ.", fatal=True)
    if length > max_frame_size:
        raise ProtocolError(
            400,
            f"Kích thước khung ({length} bytes) vượt quá giới hạn cho phép ({max_frame_size} bytes).",
            fatal=True,
        )

    payload_bytes = recv_exact(sock, length, allow_clean_eof=False)
    try:
        payload_text = payload_bytes.decode("utf-8")
    except UnicodeDecodeError as exc:
        raise ProtocolError(400, f"Lỗi giải mã UTF-8: {exc}") from exc

    try:
        obj = json.loads(payload_text)
    except json.JSONDecodeError as exc:
        raise ProtocolError(400, f"JSON không hợp lệ: {exc.msg}") from exc

    if not isinstance(obj, dict):
        raise ProtocolError(400, "Payload JSON phải là một đối tượng (JSON Object).")

    return obj


def build_response(code: int, message: str, data: dict[str, Any] | None = None) -> dict[str, Any]:
    """Chuẩn hóa JSON phản hồi của giao thức DICT/1.0."""
    return {
        "code": code,
        "status": STATUS_TEXT.get(code, "BAD_REQUEST"),
        "message": message,
        "data": data,
    }


class DictionaryStore:
    """Kho lưu trữ từ điển Anh - Việt an toàn đa luồng với cơ chế ghi nguyên tử."""

    def __init__(self, data_path: Path) -> None:
        self._data_path = data_path
        self._lock = threading.RLock()
        self._entries: dict[str, dict[str, str]] = {}
        self._load()

    def _load(self) -> None:
        if not self._data_path.exists():
            self._entries = {}
            self._persist_locked()
            return

        with self._data_path.open("r", encoding="utf-8") as handle:
            raw = json.load(handle)

        if not isinstance(raw, dict):
            raise ValueError("Tệp dictionary.json phải chứa một JSON Object ở cấp gốc.")

        normalized: dict[str, dict[str, str]] = {}
        for key, val in raw.items():
            if not isinstance(val, dict):
                continue
            word_key = str(val.get("word", key)).strip().casefold()
            if word_key:
                normalized[word_key] = {
                    "word": word_key,
                    "phonetic": str(val.get("phonetic", "")),
                    "part_of_speech": str(val.get("part_of_speech", "")),
                    "meaning": str(val.get("meaning", "")),
                    "example": str(val.get("example", "")),
                }
        with self._lock:
            self._entries = normalized

    def _persist_locked(self) -> None:
        """Ghi dữ liệu ra file tạm cùng thư mục rồi thay thế nguyên tử (os.replace)."""
        self._data_path.parent.mkdir(parents=True, exist_ok=True)
        fd, tmp_name = tempfile.mkstemp(
            prefix=".dict_", suffix=".tmp", dir=str(self._data_path.parent)
        )
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as tmp_file:
                json.dump(self._entries, tmp_file, ensure_ascii=False, indent=2, sort_keys=True)
                tmp_file.write("\n")
                tmp_file.flush()
                os.fsync(tmp_file.fileno())
            os.replace(tmp_name, self._data_path)
        except Exception:
            if os.path.exists(tmp_name):
                os.remove(tmp_name)
            raise

    def lookup(self, word: str) -> dict[str, str] | None:
        key = word.strip().casefold()
        with self._lock:
            entry = self._entries.get(key)
            return dict(entry) if entry is not None else None

    def add_or_update(
        self,
        word: str,
        meaning: str,
        part_of_speech: str = "",
        phonetic: str = "",
        example: str = "",
    ) -> tuple[dict[str, str], bool]:
        key = word.strip().casefold()
        entry = {
            "word": key,
            "phonetic": phonetic.strip(),
            "part_of_speech": part_of_speech.strip(),
            "meaning": meaning.strip(),
            "example": example.strip(),
        }
        with self._lock:
            created = key not in self._entries
            self._entries[key] = entry
            self._persist_locked()
            return dict(entry), created


class DictionaryServer:
    """TCP Multi-threaded Server triển khai giao thức DICT/1.0."""

    def __init__(
        self,
        host: str = "127.0.0.1",
        port: int = 9002,
        data_path: str | Path | None = None,
        max_frame_size: int = DEFAULT_MAX_FRAME_SIZE,
        client_timeout: float = DEFAULT_CLIENT_TIMEOUT,
        logger: logging.Logger | None = None,
    ) -> None:
        self.host = host
        self.port = port
        default_data = Path(__file__).resolve().parent / "dictionary.json"
        self.data_path = Path(data_path) if data_path else default_data
        self.max_frame_size = max_frame_size
        self.client_timeout = client_timeout
        self._logger = logger or logging.getLogger("DICTServer")

        self._store = DictionaryStore(self.data_path)
        self._server_socket: socket.socket | None = None
        self._stop_event = threading.Event()
        self._accept_thread: threading.Thread | None = None
        self._active_sockets: set[socket.socket] = set()
        self._client_threads: set[threading.Thread] = set()
        self._state_lock = threading.Lock()

    @property
    def server_address(self) -> tuple[str, int]:
        if self._server_socket is None:
            return (self.host, self.port)
        addr = self._server_socket.getsockname()
        return (str(addr[0]), int(addr[1]))

    def start(self, background: bool = False) -> None:
        if self._server_socket is not None:
            return
        sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        sock.bind((self.host, self.port))
        sock.listen(64)
        sock.settimeout(0.5)

        self._server_socket = sock
        self._stop_event.clear()

        if background:
            self._accept_thread = threading.Thread(
                target=self._accept_loop, name="DICT-AcceptLoop", daemon=True
            )
            self._accept_thread.start()
        else:
            self._accept_loop()

    def _accept_loop(self) -> None:
        assert self._server_socket is not None
        host, port = self.server_address
        self._logger.info("DICT/1.0 Server lắng nghe tại %s:%s", host, port)

        while not self._stop_event.is_set():
            try:
                client_sock, client_addr = self._server_socket.accept()
            except socket.timeout:
                continue
            except OSError:
                break

            worker = threading.Thread(
                target=self._handle_client_wrapper,
                args=(client_sock, client_addr),
                daemon=True,
            )
            with self._state_lock:
                self._active_sockets.add(client_sock)
                self._client_threads.add(worker)
            worker.start()

    def _handle_client_wrapper(self, client_sock: socket.socket, client_addr: tuple[str, int]) -> None:
        try:
            self._handle_client(client_sock, client_addr)
        finally:
            with self._state_lock:
                self._active_sockets.discard(client_sock)
                self._client_threads.discard(threading.current_thread())
            try:
                client_sock.close()
            except OSError:
                pass

    def _handle_client(self, client_sock: socket.socket, client_addr: tuple[str, int]) -> None:
        client_sock.settimeout(self.client_timeout)
        self._logger.info("Kết nối mới từ %s:%s", client_addr[0], client_addr[1])

        while not self._stop_event.is_set():
            try:
                request = recv_frame(client_sock, max_frame_size=self.max_frame_size)
                response, should_close = self._dispatch(request)
                send_frame(client_sock, response)
                if should_close:
                    break
            except CleanDisconnectError:
                self._logger.info("Client %s:%s ngắt kết nối gọn.", client_addr[0], client_addr[1])
                break
            except IncompleteFrameError as exc:
                self._logger.warning("Client %s:%s lỗi đọc thiếu byte: %s", client_addr[0], client_addr[1], exc)
                break
            except ProtocolError as exc:
                self._logger.warning("Client %s:%s lỗi giao thức: %s", client_addr[0], client_addr[1], exc.message)
                try:
                    send_frame(client_sock, build_response(exc.code, exc.message))
                except OSError:
                    pass
                if exc.fatal:
                    break
            except socket.timeout:
                self._logger.warning("Client %s:%s timeout.", client_addr[0], client_addr[1])
                break
            except OSError as exc:
                self._logger.info("Lỗi socket từ %s:%s: %s", client_addr[0], client_addr[1], exc)
                break

    def _dispatch(self, request: dict[str, Any]) -> tuple[dict[str, Any], bool]:
        raw_action = request.get("action")
        if not isinstance(raw_action, str) or not raw_action.strip():
            return build_response(400, "Thiếu trường bắt buộc 'action'."), False

        action = raw_action.strip().upper()

        if action == "QUIT":
            return build_response(200, "Tạm biệt!", {"closed": True}), True

        if action == "LOOKUP":
            word = request.get("word")
            if not isinstance(word, str) or not word.strip():
                return build_response(400, "Thiếu trường bắt buộc 'word' (chuỗi khác rỗng)."), False

            entry = self._store.lookup(word)
            if entry is None:
                return build_response(404, f"Không tìm thấy từ '{word.strip()}' trong từ điển."), False

            return build_response(200, "Tra cứu thành công.", entry), False

        if action == "ADD":
            word = request.get("word")
            meaning = request.get("meaning")
            if not isinstance(word, str) or not word.strip():
                return build_response(400, "Thiếu trường bắt buộc 'word' (chuỗi khác rỗng)."), False
            if not isinstance(meaning, str) or not meaning.strip():
                return build_response(400, "Thiếu trường bắt buộc 'meaning' (chuỗi khác rỗng)."), False

            part_of_speech = request.get("part_of_speech", "")
            phonetic = request.get("phonetic", "")
            example = request.get("example", "")
            for field_name, field_val in (
                ("part_of_speech", part_of_speech),
                ("phonetic", phonetic),
                ("example", example),
            ):
                if not isinstance(field_val, str):
                    return build_response(400, f"Trường '{field_name}' phải là kiểu chuỗi."), False

            entry, created = self._store.add_or_update(
                word=word,
                meaning=meaning,
                part_of_speech=part_of_speech,
                phonetic=phonetic,
                example=example,
            )
            msg = (
                f"Đã thêm từ mới '{entry['word']}' vào từ điển."
                if created
                else f"Đã cập nhật nghĩa cho từ '{entry['word']}'."
            )
            return build_response(200, msg, {**entry, "created": created}), False

        return build_response(400, f"Thao tác '{action}' không hợp lệ. Chỉ hỗ trợ: LOOKUP, ADD, QUIT."), False

    def shutdown(self) -> None:
        self._stop_event.set()
        if self._server_socket is not None:
            try:
                self._server_socket.close()
            except OSError:
                pass
            self._server_socket = None

        with self._state_lock:
            sockets = list(self._active_sockets)
            threads = list(self._client_threads)

        for sock in sockets:
            try:
                sock.shutdown(socket.SHUT_RDWR)
            except OSError:
                pass
            try:
                sock.close()
            except OSError:
                pass

        if self._accept_thread is not None and self._accept_thread.is_alive():
            self._accept_thread.join(timeout=2.0)

        for thread in threads:
            if thread.is_alive():
                thread.join(timeout=1.0)


def configure_utf8_console() -> None:
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            try:
                stream.reconfigure(encoding="utf-8")
            except OSError:
                pass


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="TCP Server - Dịch vụ Từ điển Anh - Việt JSON (DICT/1.0)"
    )
    parser.add_argument("--host", default="127.0.0.1", help="Địa chỉ IP lắng nghe (mặc định: 127.0.0.1)")
    parser.add_argument("--port", type=int, default=9002, help="Cổng TCP lắng nghe (mặc định: 9002)")
    parser.add_argument(
        "--data",
        default=str(Path(__file__).resolve().parent / "dictionary.json"),
        help="Đường dẫn tới tệp dữ liệu từ điển JSON",
    )
    parser.add_argument(
        "--max-frame-size",
        type=int,
        default=DEFAULT_MAX_FRAME_SIZE,
        help="Giới hạn kích thước payload tối đa tính bằng byte (mặc định: 65536)",
    )
    parser.add_argument(
        "--timeout",
        type=float,
        default=DEFAULT_CLIENT_TIMEOUT,
        help="Thời gian chờ đọc mỗi kết nối tính bằng giây (mặc định: 60.0)",
    )
    return parser.parse_args(argv)


def main() -> None:
    configure_utf8_console()
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s [%(levelname)s] [%(threadName)s] %(message)s",
    )
    args = parse_args()
    server = DictionaryServer(
        host=args.host,
        port=args.port,
        data_path=args.data,
        max_frame_size=args.max_frame_size,
        client_timeout=args.timeout,
    )
    try:
        server.start(background=False)
    except KeyboardInterrupt:
        logging.getLogger("DICTServer").info("Đang tắt server từ điển...")
    finally:
        server.shutdown()


if __name__ == "__main__":
    main()
