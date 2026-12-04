"""TCP Client cho Hệ thống Tra cứu Điểm Sinh viên (SGLP/1.0).

Hỗ trợ cả chế độ dòng lệnh một lần (CLI flags) lẫn chế độ tương tác (Interactive Shell).
Sử dụng Length-Prefixed Framing (!I) và mã hóa UTF-8.
"""

from __future__ import annotations

import argparse
import json
import socket
import struct
import sys
from typing import Any
import uuid

PROTOCOL_VERSION = "1.0"
HEADER_FORMAT = "!I"
HEADER_SIZE = struct.calcsize(HEADER_FORMAT)
DEFAULT_MAX_FRAME_SIZE = 65536


class ClientProtocolError(Exception):
    """Lỗi đọc hoặc phân tích khung dữ liệu phía Client."""


def recv_exact(sock: socket.socket, num_bytes: int) -> bytes:
    """Đọc chính xác `num_bytes` byte từ luồng TCP, xử lý triệt để TCP fragmentation."""
    chunks: list[bytes] = []
    received = 0
    while received < num_bytes:
        chunk = sock.recv(num_bytes - received)
        if not chunk:
            raise ClientProtocolError(
                f"Máy chủ đóng kết nối sớm: cần {num_bytes} bytes nhưng chỉ nhận được {received} bytes."
            )
        chunks.append(chunk)
        received += len(chunk)
    return b"".join(chunks)


def send_frame(sock: socket.socket, payload: dict[str, Any]) -> None:
    """Đóng gói JSON UTF-8 cùng header 4-byte Big-Endian (!I) và gửi toàn bộ qua TCP."""
    payload_bytes = json.dumps(payload, ensure_ascii=False).encode("utf-8")
    header = struct.pack(HEADER_FORMAT, len(payload_bytes))
    sock.sendall(header + payload_bytes)


def recv_frame(sock: socket.socket, max_frame_size: int = DEFAULT_MAX_FRAME_SIZE) -> dict[str, Any]:
    """Nhận và giải mã một khung JSON UTF-8 từ máy chủ."""
    header = recv_exact(sock, HEADER_SIZE)
    (length,) = struct.unpack(HEADER_FORMAT, header)
    if length == 0 or length > max_frame_size:
        raise ClientProtocolError(f"Kích thước khung phản hồi không hợp lệ: {length} bytes.")

    raw = recv_exact(sock, length)
    try:
        data = json.loads(raw.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise ClientProtocolError(f"Phản hồi không phải JSON UTF-8 hợp lệ: {exc}") from exc

    if not isinstance(data, dict):
        raise ClientProtocolError("Phản hồi phải là một JSON Object.")
    return data


class GradeClient:
    """Client kết nối tới SGLP/1.0 Server."""

    def __init__(self, host: str = "127.0.0.1", port: int = 9000, timeout: float = 10.0) -> None:
        self.host = host
        self.port = port
        self.timeout = timeout
        self._sock: socket.socket | None = None

    def __enter__(self) -> GradeClient:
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

    def send_request(
        self, action: str, params: dict[str, Any] | None = None, request_id: str | None = None
    ) -> dict[str, Any]:
        if self._sock is None:
            raise RuntimeError("Client chưa kết nối tới máy chủ.")
        req = {
            "version": PROTOCOL_VERSION,
            "request_id": request_id or f"req-{uuid.uuid4().hex[:8]}",
            "action": action,
            "params": params or {},
        }
        send_frame(self._sock, req)
        return recv_frame(self._sock)

    def ping(self) -> dict[str, Any]:
        return self.send_request("PING")

    def get_grades(self, student_id: str, semester: str | None = None) -> dict[str, Any]:
        params: dict[str, Any] = {"student_id": student_id}
        if semester:
            params["semester"] = semester
        return self.send_request("GET_GRADES", params)

    def lookup(self, student_id: str, semester: str | None = None) -> dict[str, Any]:
        """Alias cho get_grades."""
        return self.get_grades(student_id, semester)

    def search(self, keyword: str) -> dict[str, Any]:
        return self.send_request("SEARCH", {"keyword": keyword})

    def quit(self) -> dict[str, Any]:
        resp = self.send_request("QUIT")
        self.close()
        return resp


def format_transcript(response: dict[str, Any]) -> str:
    """Định dạng phản hồi bảng điểm tiếng Việt dễ đọc trên terminal."""
    code = response.get("code")
    status = response.get("status")
    msg = response.get("message", "")
    if code != 200:
        return f"[LỖI {code} - {status}] {msg}"

    data = response.get("data") or {}
    if "courses" in data:
        summary = data.get("summary", {})
        lines = [
            "=" * 84,
            f"HỌ VÀ TÊN : {data.get('full_name')} ({data.get('student_id')})",
            f"LỚP / KHOA: {data.get('class_name')} - {data.get('faculty')}",
            f"NGÀNH HỌC : {data.get('major')}",
            f"TỔNG KẾT  : {summary.get('total_courses', 0)} môn | {summary.get('total_credits', 0)} tín chỉ | "
            f"GPA(10): {summary.get('gpa_10', 0.0)} | GPA(4): {summary.get('gpa_4', 0.0)}",
            "-" * 84,
            f"{'Mã HP':<8} {'Học kỳ':<14} {'TC':<4} {'CK':<6} {'TK':<6} {'Chữ':<4} {'Tên học phần'}",
            "-" * 84,
        ]
        for course in data.get("courses", []):
            scores = course.get("scores", {})
            lines.append(
                f"{course.get('course_code', ''):<8} "
                f"{course.get('semester', ''):<14} "
                f"{course.get('credits', ''):<4} "
                f"{scores.get('cuoi_ky', ''):<6} "
                f"{scores.get('tong_ket', ''):<6} "
                f"{course.get('letter_grade', ''):<4} "
                f"{course.get('course_name', '')}"
            )
            if course.get("note"):
                lines.append(f"         Ghi chú: {course['note']}")
        lines.append("=" * 84)
        return "\n".join(lines)

    if "results" in data:
        lines = [f"[KẾT QUẢ TÌM KIẾM] {msg}"]
        for item in data.get("results", []):
            lines.append(
                f" - {item['student_id']} | {item['full_name']} | Lớp: {item['class_name']} | "
                f"TC: {item['total_credits']} | GPA(10): {item['gpa_10']}"
            )
        return "\n".join(lines)

    return f"[{code} {status}] {msg}\n{json.dumps(data, ensure_ascii=False, indent=2)}"


def configure_utf8_console() -> None:
    """Đảm bảo stdin/stdout/stderr hỗ trợ UTF-8 tiếng Việt trên Windows."""
    for stream in (sys.stdin, sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            try:
                stream.reconfigure(encoding="utf-8")
            except OSError:
                pass


def interactive_loop(client: GradeClient) -> None:
    print("=== CLIENT TRA CỨU ĐIỂM SINH VIÊN (SGLP/1.0) ===")
    print("Lệnh hỗ trợ:")
    print("  ping                              - Kiểm tra kết nối máy chủ")
    print("  get <MSSV> [hoc_ky]               - Tra cứu bảng điểm (VD: get SV2024001)")
    print("  search <tu_khoa>                  - Tìm sinh viên theo tên/MSSV (VD: search Khôi)")
    print("  quit                              - Thoát phiên làm việc")

    while True:
        try:
            raw = input("\nsglp> ").strip()
        except (EOFError, KeyboardInterrupt):
            print("\nĐang thoát...")
            try:
                client.quit()
            except Exception:  # noqa: BLE001
                pass
            break

        if not raw:
            continue

        parts = raw.split()
        cmd = parts[0].lower()

        if cmd == "ping":
            print(format_transcript(client.ping()))
        elif cmd in {"get", "get_grades", "lookup"}:
            if len(parts) < 2:
                print("Cú pháp: get <MSSV> [hoc_ky]")
                continue
            sid = parts[1]
            sem = parts[2] if len(parts) >= 3 else None
            print(format_transcript(client.get_grades(sid, sem)))
        elif cmd == "search":
            keyword = raw[len(parts[0]):].strip()
            if not keyword:
                print("Cú pháp: search <tu_khoa>")
                continue
            print(format_transcript(client.search(keyword)))
        elif cmd in {"quit", "exit"}:
            print(format_transcript(client.quit()))
            break
        else:
            print(f"Không hiểu lệnh '{cmd}'. Thử: ping, get, search, quit.")


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="TCP Client - Hệ thống Tra cứu Điểm Sinh viên (SGLP/1.0)"
    )
    parser.add_argument("--host", default="127.0.0.1", help="Địa chỉ IP của Server (mặc định: 127.0.0.1)")
    parser.add_argument("--port", type=int, default=9000, help="Cổng TCP của Server (mặc định: 9000)")
    parser.add_argument(
        "--action",
        choices=["ping", "get_grades", "lookup", "search"],
        help="Chạy một lệnh rồi thoát thay vì vào chế độ tương tác",
    )
    parser.add_argument("--student-id", help="Mã số sinh viên dùng cho --action get_grades")
    parser.add_argument("--semester", help="Học kỳ tùy chọn dùng cho --action get_grades")
    parser.add_argument("--keyword", help="Từ khóa dùng cho --action search")
    parser.add_argument("--json", action="store_true", help="In nguyên văn JSON phản hồi")
    return parser.parse_args(argv)


def main() -> int:
    configure_utf8_console()
    args = parse_args()
    try:
        with GradeClient(host=args.host, port=args.port) as client:
            if args.action is None:
                interactive_loop(client)
                return 0

            if args.action == "ping":
                resp = client.ping()
            elif args.action in {"get_grades", "lookup"}:
                if not args.student_id:
                    print("Lỗi: --action get_grades yêu cầu --student-id", file=sys.stderr)
                    return 2
                resp = client.get_grades(args.student_id, args.semester)
            else:
                if not args.keyword:
                    print("Lỗi: --action search yêu cầu --keyword", file=sys.stderr)
                    return 2
                resp = client.search(args.keyword)

            if args.json:
                print(json.dumps(resp, ensure_ascii=False, indent=2))
            else:
                print(format_transcript(resp))

            client.quit()
            return 0 if resp.get("code") == 200 else 1
    except OSError as exc:
        print(f"Không thể kết nối tới {args.host}:{args.port}: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
