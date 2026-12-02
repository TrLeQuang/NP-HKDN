"""Server TCP đa luồng tra cứu bảng điểm."""

import argparse
import hashlib
import hmac
import json
import logging
import secrets
import socket
import threading
from pathlib import Path

from framing import (ConnectionClosed, FrameError, FrameTooLarge, recv_msg, send_msg)
from protocol import (BAD_REQUEST, FORBIDDEN, NOT_FOUND, OK, PAYLOAD_TOO_LARGE,
                      REQUEST_TIMEOUT, SERVER_ERROR, UNAUTHORIZED,
                      VERSION_NOT_SUPPORTED, build_response, encode_message,
                      validate_request)

MAX_SIZE_DEFAULT = 1024 * 1024
SALT = bytes.fromhex("19d301bda8ec680a0ff19cac64521f24")
PASSWORD_HASH = hashlib.pbkdf2_hmac("sha256", b"demo123", SALT, 200_000)


class GradeServer:
    """Dữ liệu chỉ đọc; token và socket state được phân lập theo kết nối."""
    def __init__(self, host, port, data_path, max_size, timeout, frame_timeout=10.0):
        self.host, self.port = host, port
        self.max_size, self.timeout, self.frame_timeout = max_size, timeout, frame_timeout
        with open(data_path, encoding="utf-8") as source:
            self.students = {s["mssv"]: s for s in json.load(source)["students"]}
        self.stop_event = threading.Event()
        self.listener = None

    def serve_forever(self):
        self.listener = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        self.listener.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        self.listener.bind((self.host, self.port))
        self.listener.listen()
        self.listener.settimeout(1.0)
        logging.info("Server đang nghe tại %s:%s", *self.listener.getsockname())
        try:
            while not self.stop_event.is_set():
                try:
                    conn, address = self.listener.accept()
                except socket.timeout:
                    continue
                except OSError:
                    if self.stop_event.is_set():
                        break
                    raise
                threading.Thread(target=self.handle_client, args=(conn, address), daemon=True).start()
        finally:
            self.listener.close()
            logging.info("Server đã dừng")

    def stop(self):
        self.stop_event.set()
        if self.listener:
            self.listener.close()

    def _reply(self, conn, req_id, status, message, data=None):
        send_msg(conn, encode_message(build_response(req_id, status, message, data)))

    def handle_client(self, conn, address):
        authenticated = False
        session_token = None
        try:
            while True:
                # Timeout ngắn hơn khi peer đã bắt đầu một khung; recv_exact vẫn áp dụng timeout socket.
                conn.settimeout(self.timeout)
                try:
                    raw = recv_msg(conn, self.max_size, self.frame_timeout)
                except FrameTooLarge as exc:
                    self._reply(conn, "", PAYLOAD_TOO_LARGE, str(exc))
                    break
                except socket.timeout:
                    # Khôi phục timeout gửi để phản hồi 408 sau khi deadline đọc đã hết.
                    conn.settimeout(self.timeout)
                    try:
                        self._reply(conn, "", REQUEST_TIMEOUT, "Hết thời gian chờ")
                    except OSError:
                        pass
                    break
                except ConnectionClosed:
                    break
                except FrameError as exc:
                    self._reply(conn, "", BAD_REQUEST, str(exc))
                    continue

                req_id = ""
                try:
                    request = json.loads(raw.decode("utf-8"))
                    if isinstance(request, dict) and isinstance(request.get("id"), str):
                        req_id = request["id"]
                    status, message = validate_request(request)
                    if status is not None:
                        self._reply(conn, req_id, status, message)
                        command = request.get("cmd", "?") if isinstance(request, dict) else "?"
                        logging.info("client=%s cmd=%s status=%s", address, command, status)
                        continue
                    cmd, params = request["cmd"], request["params"]
                    status, message, data = OK, "OK", {}
                    if cmd == "AUTH":
                        candidate = hashlib.pbkdf2_hmac("sha256", params["password"].encode(), SALT, 200_000)
                        if params["username"] != "canbo" or not hmac.compare_digest(candidate, PASSWORD_HASH):
                            status, message = UNAUTHORIZED, "Sai thông tin đăng nhập"
                        else:
                            authenticated = True
                            session_token = secrets.token_urlsafe(32)
                            data = {"token": session_token}
                    elif cmd in ("LOOKUP", "LIST_SEMESTER"):
                        if not authenticated or params.get("token") != session_token:
                            status, message = UNAUTHORIZED, "Cần AUTH hợp lệ trước khi tra cứu"
                        elif params["mssv"] not in self.students:
                            status, message = NOT_FOUND, "Không tìm thấy MSSV"
                        else:
                            student = self.students[params["mssv"]]
                            if cmd == "LIST_SEMESTER":
                                student = dict(student)
                                student["subjects"] = [s for s in student["subjects"] if s["semester"] == params["hocky"]]
                            data = student
                    elif cmd == "PING":
                        data = {"alive": True}
                    elif cmd == "QUIT":
                        self._reply(conn, req_id, status, message, data)
                        logging.info("client=%s cmd=%s status=%s", address, cmd, status)
                        break
                    self._reply(conn, req_id, status, message, data)
                    logging.info("client=%s cmd=%s status=%s", address, cmd, status)
                except (UnicodeDecodeError, json.JSONDecodeError):
                    self._reply(conn, req_id, BAD_REQUEST, "Payload không phải JSON UTF-8 hợp lệ")
                    logging.info("client=%s cmd=? status=%s", address, BAD_REQUEST)
                except socket.timeout:
                    try:
                        self._reply(conn, req_id, REQUEST_TIMEOUT, "Hết thời gian nhận khung")
                    except OSError:
                        pass
                    break
                except Exception:
                    logging.exception("Lỗi xử lý yêu cầu từ %s", address)
                    try:
                        self._reply(conn, req_id, SERVER_ERROR, "Lỗi server")
                    except OSError:
                        break
        except Exception:
            # Lỗi tại một client không làm dừng vòng accept của server.
            logging.exception("Lỗi handler client=%s", address)
        finally:
            conn.close()


def main():
    parser = argparse.ArgumentParser(description="Server tra cứu điểm TCP")
    parser.add_argument("--host", default="127.0.0.1", help="IP/interface bind")
    parser.add_argument("--port", type=int, default=5000, help="Cổng TCP")
    parser.add_argument("--data", default=str(Path(__file__).resolve().parents[1] / "data" / "grades.json"))
    parser.add_argument("--max-size", type=int, default=MAX_SIZE_DEFAULT)
    parser.add_argument("--timeout", type=float, default=30.0)
    args = parser.parse_args()
    if args.max_size < 1 or args.max_size > MAX_SIZE_DEFAULT:
        parser.error("--max-size phải trong khoảng 1..1048576")
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    server = GradeServer(args.host, args.port, args.data, args.max_size, args.timeout)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        logging.info("Nhận Ctrl+C, đang dừng")
        server.stop()


if __name__ == "__main__":
    main()
