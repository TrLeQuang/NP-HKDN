"""Bộ ca kiểm thử tự động (Unit & Integration Tests) cho Hệ thống Tra cứu Điểm (SGLP/1.0)."""

from __future__ import annotations

import json
from pathlib import Path
import socket
import struct
import sys
import threading
import time
import unittest

CURRENT_DIR = Path(__file__).resolve().parent
if str(CURRENT_DIR) not in sys.path:
    sys.path.insert(0, str(CURRENT_DIR))

from client import GradeClient, recv_frame, send_frame  # noqa: E402
from server import GradeServer, HEADER_FORMAT  # noqa: E402


def build_raw_frame(payload_bytes: bytes) -> bytes:
    """Đóng gói thủ công khung truyền chuẩn 4-byte Big-Endian (!I) + payload."""
    return struct.pack(HEADER_FORMAT, len(payload_bytes)) + payload_bytes


class TestStudentGradeProtocol(unittest.TestCase):
    """Kiểm thử giao thức SGLP/1.0 bao gồm các ca hợp lệ, ca biên, timeout 408 và lỗi."""

    server: GradeServer
    host: str
    port: int

    @classmethod
    def setUpClass(cls) -> None:
        cls.server = GradeServer(
            host="127.0.0.1",
            port=0,
            data_path=CURRENT_DIR / "data_diem.json",
            max_frame_size=65536,
            client_timeout=5.0,
        )
        cls.server.start(background=True)
        cls.host, cls.port = cls.server.server_address

    @classmethod
    def tearDownClass(cls) -> None:
        cls.server.shutdown()

    def test_01_ping_success(self) -> None:
        """Ca hợp lệ: PING trả về mã 200 và dấu thời gian máy chủ."""
        with GradeClient(self.host, self.port) as client:
            resp = client.ping()
            self.assertEqual(resp["code"], 200)
            self.assertEqual(resp["status"], "OK")
            self.assertTrue(resp["data"]["pong"])
            self.assertIn("server_time", resp["data"])

    def test_02_get_grades_long_transcript_utf8_over_4kb(self) -> None:
        """Ca hợp lệ + payload lớn: GET_GRADES cho SV2024001 (10 môn dài > 4 KB, UTF-8)."""
        with GradeClient(self.host, self.port) as client:
            resp = client.get_grades("sv2024001")
            self.assertEqual(resp["code"], 200)
            data = resp["data"]
            self.assertEqual(data["student_id"], "SV2024001")
            self.assertEqual(data["full_name"], "Nguyễn Trần Minh Khôi")
            self.assertEqual(len(data["courses"]), 10)
            self.assertEqual(data["summary"]["total_credits"], 32)
            self.assertGreater(data["summary"]["gpa_10"], 8.5)

            encoded_len = len(json.dumps(resp, ensure_ascii=False).encode("utf-8"))
            self.assertGreater(encoded_len, 4096)

    def test_03_get_grades_filter_by_semester(self) -> None:
        """Ca hợp lệ: Lọc bảng điểm theo học kỳ HK2-2024-2025."""
        with GradeClient(self.host, self.port) as client:
            resp = client.get_grades("SV2024001", semester="HK2-2024-2025")
            self.assertEqual(resp["code"], 200)
            courses = resp["data"]["courses"]
            self.assertEqual(len(courses), 4)
            self.assertTrue(all(c["semester"] == "HK2-2024-2025" for c in courses))

    def test_04_search_vietnamese_diacritics(self) -> None:
        """Ca hợp lệ: Tìm kiếm sinh viên theo từ khóa tiếng Việt có dấu."""
        with GradeClient(self.host, self.port) as client:
            resp = client.search("Ngọc Ánh")
            self.assertEqual(resp["code"], 200)
            self.assertEqual(resp["data"]["count"], 1)
            self.assertEqual(resp["data"]["results"][0]["student_id"], "SV2024002")

            empty_resp = client.search("KhôngTồnTạiXYZ")
            self.assertEqual(empty_resp["code"], 200)
            self.assertEqual(empty_resp["data"]["count"], 0)

    def test_05_get_grades_not_found_404(self) -> None:
        """Ca lỗi nghiệp vụ: MSSV không tồn tại hoặc học kỳ không có môn trả về 404."""
        with GradeClient(self.host, self.port) as client:
            r1 = client.get_grades("SV9999999")
            self.assertEqual(r1["code"], 404)
            self.assertEqual(r1["status"], "Not Found")

            r2 = client.get_grades("SV2024005", semester="HK9-2099-2100")
            self.assertEqual(r2["code"], 404)
            self.assertIn("học kỳ", r2["message"])

    def test_06_tcp_fragmentation_single_byte_and_utf8_split(self) -> None:
        """Ca biên mạng: Gửi gói tin phân mảnh từng 1 byte (cắt ngang header và UTF-8 3-byte)."""
        req = {
            "version": "1.0",
            "request_id": "frag-utf8-01",
            "action": "GET_GRADES",
            "student_id": "SV2024003",
        }
        raw_frame = build_raw_frame(json.dumps(req, ensure_ascii=False).encode("utf-8"))

        with socket.create_connection((self.host, self.port), timeout=5.0) as sock:
            for idx in range(len(raw_frame)):
                sock.sendall(raw_frame[idx : idx + 1])
                if idx < 12:
                    time.sleep(0.002)

            resp = recv_frame(sock)
            self.assertEqual(resp["code"], 200)
            self.assertEqual(resp["request_id"], "frag-utf8-01")
            self.assertEqual(resp["data"]["full_name"], "Lê Hoàng Bảo Trân")

    def test_07_tcp_coalescing_multiple_frames_in_one_send(self) -> None:
        """Ca biên mạng: Dính gói TCP (gộp 3 khung liên tiếp vào đúng một lần sendall)."""
        f1 = build_raw_frame(
            json.dumps({"request_id": "c1", "action": "PING"}).encode("utf-8")
        )
        f2 = build_raw_frame(
            json.dumps(
                {"request_id": "c2", "action": "GET_GRADES", "student_id": "SV2024004"}
            ).encode("utf-8")
        )
        f3 = build_raw_frame(
            json.dumps({"request_id": "c3", "action": "QUIT"}).encode("utf-8")
        )

        with socket.create_connection((self.host, self.port), timeout=5.0) as sock:
            sock.sendall(f1 + f2 + f3)

            r1 = recv_frame(sock)
            r2 = recv_frame(sock)
            r3 = recv_frame(sock)

            self.assertEqual((r1["request_id"], r1["code"]), ("c1", 200))
            self.assertEqual((r2["request_id"], r2["code"]), ("c2", 200))
            self.assertEqual(r2["data"]["full_name"], "Đặng Vũ Quốc Khánh")
            self.assertEqual((r3["request_id"], r3["code"]), ("c3", 200))
            self.assertTrue(r3["data"]["closed"])

    def test_08_invalid_json_and_non_object_payload(self) -> None:
        """Ca lỗi định dạng: JSON lỗi cú pháp hoặc JSON Array thay vì Object trả về 400."""
        with socket.create_connection((self.host, self.port), timeout=5.0) as sock:
            sock.sendall(build_raw_frame(b"{not-valid-json"))
            r1 = recv_frame(sock)
            self.assertEqual(r1["code"], 400)

            sock.sendall(build_raw_frame(b'["array", "not", "object"]'))
            r2 = recv_frame(sock)
            self.assertEqual(r2["code"], 400)

    def test_09_invalid_utf8_bytes(self) -> None:
        """Ca lỗi mã hóa: Byte chuỗi không hợp lệ UTF-8 trả về 400 thay vì crash Server."""
        with socket.create_connection((self.host, self.port), timeout=5.0) as sock:
            sock.sendall(build_raw_frame(b'{"action":"PING","bad":"\xff\xfe\xfd"}'))
            resp = recv_frame(sock)
            self.assertEqual(resp["code"], 400)
            self.assertIn("UTF-8", resp["message"])

    def test_10_missing_params_and_unknown_action(self) -> None:
        """Ca lỗi tham số: Thiếu student_id, params không phải dict, action không hỗ trợ -> 400."""
        with GradeClient(self.host, self.port) as client:
            r1 = client.send_request("GET_GRADES", {})
            self.assertEqual(r1["code"], 400)

            r2 = client.send_request("DROP_TABLE", {})
            self.assertEqual(r2["code"], 400)

            send_frame(client._sock, {"action": "PING", "params": ["invalid"]})  # type: ignore[arg-type]
            r3 = recv_frame(client._sock)  # type: ignore[arg-type]
            self.assertEqual(r3["code"], 400)

    def test_11_oversized_frame_rejected_413(self) -> None:
        """Ca bảo mật / giới hạn tài nguyên: Vượt MAX_FRAME_SIZE (65536) trả 413 và ngắt kết nối."""
        with socket.create_connection((self.host, self.port), timeout=5.0) as sock:
            fake_header = struct.pack(HEADER_FORMAT, 10 * 1024 * 1024)
            sock.sendall(fake_header)

            resp = recv_frame(sock)
            self.assertEqual(resp["code"], 413)
            self.assertEqual(resp["status"], "Payload Too Large")
            self.assertEqual(sock.recv(1024), b"")

    def test_12_zero_length_frame_rejected_400(self) -> None:
        """Ca biên: Khung rỗng (length = 0) bị từ chối với mã 400 và đóng kết nối."""
        with socket.create_connection((self.host, self.port), timeout=5.0) as sock:
            sock.sendall(struct.pack(HEADER_FORMAT, 0))
            resp = recv_frame(sock)
            self.assertEqual(resp["code"], 400)
            self.assertEqual(sock.recv(1024), b"")

    def test_13_abrupt_disconnect_mid_frame(self) -> None:
        """Ca lỗi mạng: Client đứt kết nối giữa khung không làm sập Server."""
        with socket.create_connection((self.host, self.port), timeout=5.0) as sock:
            sock.sendall(struct.pack(HEADER_FORMAT, 200) + b'{"action":')

        with GradeClient(self.host, self.port) as client:
            self.assertEqual(client.ping()["code"], 200)

    def test_14_request_timeout_408(self) -> None:
        """Ca timeout: Client gửi thiếu header/payload và im lặng quá timeout -> nhận 408 Request Timeout."""
        short_server = GradeServer(
            host="127.0.0.1",
            port=0,
            data_path=CURRENT_DIR / "data_diem.json",
            client_timeout=0.35,
        )
        short_server.start(background=True)
        try:
            s_host, s_port = short_server.server_address
            with socket.create_connection((s_host, s_port), timeout=3.0) as sock:
                # Gửi 2 byte đầu của header rồi không gửi tiếp để kích hoạt timeout
                sock.sendall(b"\x00\x00")
                resp = recv_frame(sock)
                self.assertEqual(resp["code"], 408)
                self.assertEqual(resp["status"], "Request Timeout")
                self.assertEqual(sock.recv(1024), b"")
        finally:
            short_server.shutdown()

    def test_15_quit_closes_connection_cleanly(self) -> None:
        """Ca hợp lệ: QUIT trả 200 và Server đóng kết nối phía máy chủ."""
        with socket.create_connection((self.host, self.port), timeout=5.0) as sock:
            send_frame(sock, {"request_id": "bye-1", "action": "QUIT"})
            resp = recv_frame(sock)
            self.assertEqual(resp["code"], 200)
            self.assertTrue(resp["data"]["closed"])
            self.assertEqual(sock.recv(1024), b"")

    def test_16_concurrent_multithreaded_clients(self) -> None:
        """Ca tải đồng thời: 12 luồng Client truy vấn song song nhiều khoa không bị lẫn dữ liệu."""
        student_ids = ["SV2024001", "SV2024002", "SV2024003", "SV2024004", "SV2024005"]
        expected_names = {
            "SV2024001": "Nguyễn Trần Minh Khôi",
            "SV2024002": "Phạm Thị Ngọc Ánh",
            "SV2024003": "Lê Hoàng Bảo Trân",
            "SV2024004": "Đặng Vũ Quốc Khánh",
            "SV2024005": "Vũ Thị Phương Thảo",
        }
        errors: list[str] = []
        barrier = threading.Barrier(12)

        def worker(worker_idx: int) -> None:
            try:
                barrier.wait(timeout=3.0)
                with GradeClient(self.host, self.port, timeout=5.0) as client:
                    for step in range(4):
                        sid = student_ids[(worker_idx + step) % len(student_ids)]
                        resp = client.get_grades(sid)
                        if resp["code"] != 200:
                            errors.append(f"Worker {worker_idx}: code={resp['code']}")
                            return
                        actual_name = resp["data"]["full_name"]
                        if actual_name != expected_names[sid]:
                            errors.append(
                                f"Worker {worker_idx}: lệch dữ liệu {sid} -> {actual_name}"
                            )
                            return
                    client.quit()
            except Exception as exc:  # noqa: BLE001
                errors.append(f"Worker {worker_idx} exception: {exc}")

        threads = [threading.Thread(target=worker, args=(i,)) for i in range(12)]
        for t in threads:
            t.start()
        for t in threads:
            t.join(timeout=10.0)
            self.assertFalse(t.is_alive(), "Worker thread bị treo quá thời gian.")

        self.assertEqual(errors, [])


if __name__ == "__main__":
    unittest.main(verbosity=2)
