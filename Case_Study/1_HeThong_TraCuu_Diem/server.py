"""TCP Multi-threaded Server cho Hệ thống Tra cứu Điểm Sinh viên (SGLP/1.0).

Giao thức sử dụng Length-Prefixed Framing:
    [4-byte Unsigned Int Big-Endian (!I)] + [UTF-8 JSON Payload]
Hỗ trợ các lệnh: GET_GRADES, PING, QUIT (đồng thời hỗ trợ alias LOOKUP/SEARCH).
"""

from __future__ import annotations

import argparse
from datetime import datetime, timezone
import json
import logging
from pathlib import Path
import socket
import struct
import sys
import threading
from typing import Any

PROTOCOL_VERSION = "1.0"
HEADER_FORMAT = "!I"
HEADER_SIZE = struct.calcsize(HEADER_FORMAT)
DEFAULT_MAX_FRAME_SIZE = 65536  # 64 KiB theo đặc tả SGLP/1.0
DEFAULT_CLIENT_TIMEOUT = 10.0  # 10 giây theo đặc tả SGLP/1.0

STATUS_TEXT = {
    200: "OK",
    400: "Bad Request",
    404: "Not Found",
    408: "Request Timeout",
    413: "Payload Too Large",
    500: "Internal Server Error",
}

GRADE_TO_GPA4 = {
    "A+": 4.0,
    "A": 3.7,
    "B+": 3.5,
    "B": 3.0,
    "C+": 2.5,
    "C": 2.0,
    "D+": 1.5,
    "D": 1.0,
    "F": 0.0,
}


class ProtocolError(Exception):
    """Lỗi nền tảng khi xử lý khung truyền giao thức SGLP/1.0."""

    def __init__(self, code: int, message: str, fatal: bool = False) -> None:
        super().__init__(message)
        self.code = code
        self.message = message
        self.fatal = fatal


class CleanDisconnectError(Exception):
    """Client đã đóng kết nối sạch sẽ trước khi bắt đầu một khung mới."""


class IncompleteFrameError(ProtocolError):
    """Kết nối bị ngắt đột ngột giữa chừng khi khung truyền chưa đủ byte."""

    def __init__(self, message: str = "Kết nối bị đóng trước khi nhận đủ dữ liệu khung.") -> None:
        super().__init__(400, message, fatal=True)


def recv_exact(sock: socket.socket, num_bytes: int, allow_clean_eof: bool = False) -> bytes:
    """Đọc chính xác `num_bytes` byte từ socket TCP, xử lý triệt để cắt gói (fragmentation)."""
    if num_bytes == 0:
        return b""

    chunks: list[bytes] = []
    received = 0
    while received < num_bytes:
        chunk = sock.recv(num_bytes - received)
        if not chunk:
            if allow_clean_eof and received == 0:
                raise CleanDisconnectError("Client đã ngắt kết nối.")
            raise IncompleteFrameError(
                f"Đứt kết nối giữa khung: cần {num_bytes} bytes nhưng chỉ nhận được {received} bytes."
            )
        chunks.append(chunk)
        received += len(chunk)
    return b"".join(chunks)


def send_frame(sock: socket.socket, payload_obj: dict[str, Any]) -> None:
    """Mã hóa đối tượng JSON sang UTF-8 và gửi kèm header 4-byte Big-Endian (!I)."""
    payload_bytes = json.dumps(payload_obj, ensure_ascii=False).encode("utf-8")
    header = struct.pack(HEADER_FORMAT, len(payload_bytes))
    sock.sendall(header + payload_bytes)


def recv_frame(sock: socket.socket, max_frame_size: int = DEFAULT_MAX_FRAME_SIZE) -> dict[str, Any]:
    """Đọc một khung JSON đầy đủ từ socket TCP theo chuẩn SGLP/1.0."""
    header_bytes = recv_exact(sock, HEADER_SIZE, allow_clean_eof=True)
    (payload_length,) = struct.unpack(HEADER_FORMAT, header_bytes)

    if payload_length == 0:
        raise ProtocolError(400, "Khung dữ liệu rỗng (length = 0) không hợp lệ.", fatal=True)
    if payload_length > max_frame_size:
        raise ProtocolError(
            413,
            f"Kích thước khung ({payload_length} bytes) vượt quá giới hạn cho phép ({max_frame_size} bytes).",
            fatal=True,
        )

    payload_bytes = recv_exact(sock, payload_length, allow_clean_eof=False)
    try:
        payload_text = payload_bytes.decode("utf-8")
    except UnicodeDecodeError as exc:
        raise ProtocolError(400, f"Dữ liệu không đúng chuẩn mã hóa UTF-8: {exc}") from exc

    try:
        data = json.loads(payload_text)
    except json.JSONDecodeError as exc:
        raise ProtocolError(400, f"Chuỗi JSON không hợp lệ: {exc.msg}") from exc

    if not isinstance(data, dict):
        raise ProtocolError(400, "Payload JSON phải là một đối tượng (JSON Object).")

    return data


def build_response(
    code: int,
    message: str,
    request_id: str | None = None,
    data: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Tạo đối tượng phản hồi chuẩn hóa của giao thức SGLP/1.0."""
    return {
        "version": PROTOCOL_VERSION,
        "request_id": request_id,
        "code": code,
        "status": STATUS_TEXT.get(code, "Unknown"),
        "message": message,
        "data": data,
    }


def calculate_gpa_summary(courses: list[dict[str, Any]]) -> dict[str, Any]:
    """Tính tổng tín chỉ và điểm trung bình tích lũy hệ 10 & hệ 4 từ danh sách môn học."""
    total_credits = 0
    weighted_sum_10 = 0.0
    weighted_sum_4 = 0.0

    for course in courses:
        credits = int(course.get("credits", 0))
        score_10 = float(course.get("scores", {}).get("tong_ket", 0.0))
        letter = str(course.get("letter_grade", "")).strip().upper()
        score_4 = GRADE_TO_GPA4.get(letter, round((score_10 / 10.0) * 4.0, 2))
        if credits > 0:
            total_credits += credits
            weighted_sum_10 += score_10 * credits
            weighted_sum_4 += score_4 * credits

    if total_credits == 0:
        return {"total_courses": len(courses), "total_credits": 0, "gpa_10": 0.0, "gpa_4": 0.0}

    return {
        "total_courses": len(courses),
        "total_credits": total_credits,
        "gpa_10": round(weighted_sum_10 / total_credits, 2),
        "gpa_4": round(weighted_sum_4 / total_credits, 2),
    }


class GradeRepository:
    """Quản lý truy xuất dữ liệu bảng điểm sinh viên theo cơ chế thread-safe."""

    def __init__(self, data_path: Path) -> None:
        self._data_path = data_path
        self._lock = threading.Lock()
        self._metadata: dict[str, Any] = {}
        self._students: dict[str, dict[str, Any]] = {}
        self.reload()

    def reload(self) -> None:
        """Nạp lại dữ liệu bảng điểm từ tệp JSON UTF-8."""
        with self._data_path.open("r", encoding="utf-8") as handle:
            raw = json.load(handle)

        students = raw.get("students", {})
        if not isinstance(students, dict):
            raise ValueError("Trường 'students' trong tệp dữ liệu phải là JSON Object.")

        normalized: dict[str, dict[str, Any]] = {}
        for key, record in students.items():
            sid = str(record.get("student_id", key)).strip().upper()
            normalized[sid] = record

        with self._lock:
            self._metadata = raw.get("metadata", {})
            self._students = normalized

    def get_grades(self, student_id: str, semester: str | None = None) -> tuple[dict[str, Any] | None, bool]:
        """Tra cứu sinh viên theo MSSV và tùy chọn lọc theo học kỳ."""
        sid = student_id.strip().upper()
        with self._lock:
            student = self._students.get(sid)
            if student is None:
                return None, False

            courses = list(student.get("courses", []))
            if semester:
                target_sem = semester.strip().casefold()
                courses = [
                    c for c in courses if str(c.get("semester", "")).strip().casefold() == target_sem
                ]
                if not courses:
                    return None, True

            result = {
                "metadata": dict(self._metadata),
                "student_id": student.get("student_id", sid),
                "full_name": student.get("full_name", ""),
                "date_of_birth": student.get("date_of_birth", ""),
                "faculty": student.get("faculty", ""),
                "major": student.get("major", ""),
                "class_name": student.get("class_name", ""),
                "semester_filter": semester,
                "summary": calculate_gpa_summary(courses),
                "courses": courses,
            }
            return result, True

    def search(self, keyword: str) -> list[dict[str, Any]]:
        """Tìm kiếm sinh viên theo từ khóa trong họ tên, MSSV hoặc lớp (UTF-8)."""
        needle = keyword.strip().casefold()
        matches: list[dict[str, Any]] = []
        with self._lock:
            for student in self._students.values():
                sid = str(student.get("student_id", ""))
                name = str(student.get("full_name", ""))
                cls = str(student.get("class_name", ""))
                if needle in sid.casefold() or needle in name.casefold() or needle in cls.casefold():
                    summary = calculate_gpa_summary(student.get("courses", []))
                    matches.append(
                        {
                            "student_id": sid,
                            "full_name": name,
                            "class_name": cls,
                            "faculty": student.get("faculty", ""),
                            "total_credits": summary["total_credits"],
                            "gpa_10": summary["gpa_10"],
                            "gpa_4": summary["gpa_4"],
                        }
                    )
        matches.sort(key=lambda item: item["student_id"])
        return matches


class GradeServer:
    """TCP Multi-threaded Server triển khai giao thức SGLP/1.0."""

    def __init__(
        self,
        host: str = "127.0.0.1",
        port: int = 9000,
        data_path: str | Path | None = None,
        max_frame_size: int = DEFAULT_MAX_FRAME_SIZE,
        client_timeout: float = DEFAULT_CLIENT_TIMEOUT,
        max_concurrent_clients: int = 128,
        logger: logging.Logger | None = None,
    ) -> None:
        self.host = host
        self.port = port
        default_data = Path(__file__).resolve().parent / "data_diem.json"
        self.data_path = Path(data_path) if data_path else default_data
        self.max_frame_size = max_frame_size
        self.client_timeout = client_timeout
        self._semaphore = threading.BoundedSemaphore(max_concurrent_clients)
        self._logger = logger or logging.getLogger("SGLPServer")

        self._repo = GradeRepository(self.data_path)
        self._server_socket: socket.socket | None = None
        self._stop_event = threading.Event()
        self._accept_thread: threading.Thread | None = None
        self._client_threads: set[threading.Thread] = set()
        self._active_sockets: set[socket.socket] = set()
        self._state_lock = threading.Lock()

    @property
    def server_address(self) -> tuple[str, int]:
        """Trả về (host, port) thực tế sau khi bind."""
        if self._server_socket is None:
            return (self.host, self.port)
        addr = self._server_socket.getsockname()
        return (str(addr[0]), int(addr[1]))

    def start(self, background: bool = False) -> None:
        """Khởi động socket lắng nghe và bắt đầu tiếp nhận kết nối."""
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
                target=self._accept_loop, name="SGLP-AcceptLoop", daemon=True
            )
            self._accept_thread.start()
        else:
            self._accept_loop()

    def _accept_loop(self) -> None:
        assert self._server_socket is not None
        bound_host, bound_port = self.server_address
        self._logger.info("SGLP/1.0 Server đang lắng nghe tại %s:%s", bound_host, bound_port)

        while not self._stop_event.is_set():
            try:
                client_sock, client_addr = self._server_socket.accept()
            except socket.timeout:
                continue
            except OSError:
                break

            if not self._semaphore.acquire(blocking=False):
                self._logger.warning("Quá tải kết nối, từ chối %s", client_addr)
                try:
                    send_frame(
                        client_sock,
                        build_response(500, "Máy chủ đang bận, vui lòng thử lại sau."),
                    )
                except OSError:
                    pass
                finally:
                    client_sock.close()
                continue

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
            self._semaphore.release()

    def _handle_client(self, client_sock: socket.socket, client_addr: tuple[str, int]) -> None:
        client_sock.settimeout(self.client_timeout)
        self._logger.info("Kết nối mới từ %s:%s", client_addr[0], client_addr[1])

        while not self._stop_event.is_set():
            request_id: str | None = None
            try:
                request = recv_frame(client_sock, max_frame_size=self.max_frame_size)
                raw_req_id = request.get("request_id")
                if raw_req_id is not None:
                    request_id = str(raw_req_id)

                response, should_close = self._dispatch_request(request, request_id)
                send_frame(client_sock, response)
                if should_close:
                    break
            except CleanDisconnectError:
                self._logger.info("Client %s:%s đã ngắt kết nối gọn.", client_addr[0], client_addr[1])
                break
            except IncompleteFrameError as exc:
                self._logger.warning("Client %s:%s lỗi khung chưa hoàn chỉnh: %s", client_addr[0], client_addr[1], exc)
                break
            except ProtocolError as exc:
                self._logger.warning(
                    "Client %s:%s lỗi giao thức (%s): %s", client_addr[0], client_addr[1], exc.code, exc.message
                )
                try:
                    send_frame(client_sock, build_response(exc.code, exc.message, request_id=request_id))
                except OSError:
                    pass
                if exc.fatal:
                    break
            except socket.timeout:
                self._logger.warning("Client %s:%s hết thời gian chờ (408 Request Timeout).", client_addr[0], client_addr[1])
                try:
                    send_frame(
                        client_sock,
                        build_response(
                            408,
                            f"Hết thời gian chờ ({self.client_timeout}s) không nhận đủ dữ liệu yêu cầu.",
                            request_id=request_id,
                        ),
                    )
                except OSError:
                    pass
                break
            except OSError as exc:
                self._logger.info("Lỗi socket từ %s:%s: %s", client_addr[0], client_addr[1], exc)
                break
            except Exception as exc:  # noqa: BLE001
                self._logger.exception("Lỗi nội bộ khi xử lý client %s:%s: %s", client_addr[0], client_addr[1], exc)
                try:
                    send_frame(
                        client_sock,
                        build_response(500, "Lỗi hệ thống nội bộ.", request_id=request_id),
                    )
                except OSError:
                    pass
                break

    def _dispatch_request(
        self, request: dict[str, Any], request_id: str | None
    ) -> tuple[dict[str, Any], bool]:
        raw_action = request.get("action")
        if not isinstance(raw_action, str) or not raw_action.strip():
            return build_response(400, "Thiếu trường bắt buộc 'action'.", request_id=request_id), False

        action = raw_action.strip().upper()
        params = request.get("params")
        if params is None:
            params = {}
        elif not isinstance(params, dict):
            return build_response(400, "Trường 'params' phải là một JSON Object.", request_id=request_id), False

        if action == "PING":
            return (
                build_response(
                    200,
                    "PONG",
                    request_id=request_id,
                    data={
                        "pong": True,
                        "server_time": datetime.now(timezone.utc).isoformat(),
                    },
                ),
                False,
            )

        if action == "QUIT":
            return (
                build_response(
                    200,
                    "Phiên làm việc đã kết thúc. Tạm biệt!",
                    request_id=request_id,
                    data={"closed": True},
                ),
                True,
            )

        if action in {"GET_GRADES", "LOOKUP"}:
            student_id = params.get("student_id") if "student_id" in params else request.get("student_id")
            if not isinstance(student_id, str) or not student_id.strip():
                return (
                    build_response(
                        400,
                        "Thiếu tham số bắt buộc 'student_id' (chuỗi khác rỗng).",
                        request_id=request_id,
                    ),
                    False,
                )

            semester = params.get("semester") if "semester" in params else request.get("semester")
            if semester is not None and not isinstance(semester, str):
                return (
                    build_response(400, "Tham số 'semester' phải là chuỗi.", request_id=request_id),
                    False,
                )
            semester_clean = semester.strip() if isinstance(semester, str) and semester.strip() else None

            record, student_exists = self._repo.get_grades(student_id, semester_clean)
            if not student_exists:
                return (
                    build_response(
                        404,
                        f"Không tìm thấy sinh viên có mã '{student_id.strip()}'.",
                        request_id=request_id,
                    ),
                    False,
                )
            if record is None:
                return (
                    build_response(
                        404,
                        f"Sinh viên '{student_id.strip()}' không có dữ liệu điểm trong học kỳ '{semester_clean}'.",
                        request_id=request_id,
                    ),
                    False,
                )

            return (
                build_response(
                    200,
                    "Tra cứu bảng điểm thành công.",
                    request_id=request_id,
                    data=record,
                ),
                False,
            )

        if action == "SEARCH":
            keyword = params.get("keyword") if "keyword" in params else request.get("keyword")
            if not isinstance(keyword, str) or not keyword.strip():
                return (
                    build_response(
                        400,
                        "Thiếu tham số bắt buộc 'keyword' (chuỗi khác rỗng).",
                        request_id=request_id,
                    ),
                    False,
                )

            results = self._repo.search(keyword)
            return (
                build_response(
                    200,
                    f"Tìm thấy {len(results)} sinh viên phù hợp.",
                    request_id=request_id,
                    data={"count": len(results), "results": results},
                ),
                False,
            )

        return (
            build_response(
                400,
                f"Thao tác '{action}' không được hỗ trợ. Các lệnh hợp lệ: GET_GRADES, PING, SEARCH, QUIT.",
                request_id=request_id,
            ),
            False,
        )

    def shutdown(self) -> None:
        """Dừng server an toàn và đóng toàn bộ kết nối đang mở."""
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
    """Đảm bảo stdout/stderr hỗ trợ hiển thị tiếng Việt UTF-8 trên Windows."""
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            try:
                stream.reconfigure(encoding="utf-8")
            except OSError:
                pass


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="TCP Multi-threaded Server - Hệ thống Tra cứu Điểm Sinh viên (SGLP/1.0)"
    )
    parser.add_argument("--host", default="127.0.0.1", help="Địa chỉ IP lắng nghe (mặc định: 127.0.0.1)")
    parser.add_argument("--port", type=int, default=9000, help="Cổng TCP lắng nghe (mặc định: 9000)")
    parser.add_argument(
        "--data",
        default=str(Path(__file__).resolve().parent / "data_diem.json"),
        help="Đường dẫn tới tệp dữ liệu JSON bảng điểm",
    )
    parser.add_argument(
        "--max-frame-size",
        type=int,
        default=DEFAULT_MAX_FRAME_SIZE,
        help="Kích thước payload tối đa tính bằng byte (mặc định: 65536)",
    )
    parser.add_argument(
        "--timeout",
        type=float,
        default=DEFAULT_CLIENT_TIMEOUT,
        help="Thời gian chờ đọc tối đa cho mỗi kết nối (giây, mặc định: 10.0)",
    )
    return parser.parse_args(argv)


def main() -> None:
    configure_utf8_console()
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s [%(levelname)s] [%(threadName)s] %(message)s",
    )
    args = parse_args()
    server = GradeServer(
        host=args.host,
        port=args.port,
        data_path=args.data,
        max_frame_size=args.max_frame_size,
        client_timeout=args.timeout,
    )
    try:
        server.start(background=False)
    except KeyboardInterrupt:
        logging.getLogger("SGLPServer").info("Đang tắt máy chủ theo yêu cầu người dùng...")
    finally:
        server.shutdown()


if __name__ == "__main__":
    main()
