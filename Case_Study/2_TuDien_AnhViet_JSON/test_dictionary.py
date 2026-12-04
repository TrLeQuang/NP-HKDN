"""Bộ kiểm thử tự động (>= 8 ca) cho Dịch vụ Từ điển Anh - Việt JSON (DICT/1.0)."""

from __future__ import annotations

import json
from pathlib import Path
import shutil
import socket
import struct
import sys
import tempfile
import threading
import time
import unittest

CURRENT_DIR = Path(__file__).resolve().parent
if str(CURRENT_DIR) not in sys.path:
    sys.path.insert(0, str(CURRENT_DIR))

from client import DictionaryClient, recv_frame, send_frame  # noqa: E402
from server import DictionaryServer, HEADER_FORMAT  # noqa: E402


def pack_frame(payload_bytes: bytes) -> bytes:
    return struct.pack(HEADER_FORMAT, len(payload_bytes)) + payload_bytes


class TestDictionaryProtocol(unittest.TestCase):
    """Kiểm thử toàn diện giao thức DICT/1.0 (11 ca kiểm thử)."""

    temp_dir: tempfile.TemporaryDirectory[str]
    data_copy: Path
    server: DictionaryServer
    host: str
    port: int

    @classmethod
    def setUpClass(cls) -> None:
        cls.temp_dir = tempfile.TemporaryDirectory()
        cls.data_copy = Path(cls.temp_dir.name) / "dictionary_test.json"
        shutil.copy2(CURRENT_DIR / "dictionary.json", cls.data_copy)

        cls.server = DictionaryServer(
            host="127.0.0.1",
            port=0,
            data_path=cls.data_copy,
            max_frame_size=4096,  # Giới hạn 4 KiB để dễ kiểm thử ca vượt khung
            client_timeout=5.0,
        )
        cls.server.start(background=True)
        cls.host, cls.port = cls.server.server_address

    @classmethod
    def tearDownClass(cls) -> None:
        cls.server.shutdown()
        cls.temp_dir.cleanup()

    def test_01_lookup_existing_word_utf8(self) -> None:
        """Ca 1: Tra cứu từ có sẵn (không phân biệt hoa/thường), nhận mã 200 và tiếng Việt có dấu."""
        with DictionaryClient(self.host, self.port) as client:
            resp = client.lookup("  SoCkEt ")
            self.assertEqual(resp["code"], 200)
            self.assertEqual(resp["status"], "OK")
            self.assertEqual(resp["data"]["word"], "socket")
            self.assertIn("ổ cắm", resp["data"]["meaning"])

    def test_02_lookup_not_found_404(self) -> None:
        """Ca 2: Tra cứu từ không tồn tại trả về mã 404 NOT_FOUND."""
        with DictionaryClient(self.host, self.port) as client:
            resp = client.lookup("nonexistent_network_term_xyz")
            self.assertEqual(resp["code"], 404)
            self.assertEqual(resp["status"], "NOT_FOUND")
            self.assertIsNone(resp["data"])

    def test_03_add_and_persistence_utf8(self) -> None:
        """Ca 3: ADD từ mới tiếng Việt có dấu, cập nhật lại, và xác minh lưu bền vững ra file JSON."""
        with DictionaryClient(self.host, self.port) as client:
            r_add = client.add(
                word="throughput",
                meaning="thông lượng truyền dữ liệu thực tế trên kênh mạng",
                part_of_speech="danh từ",
                phonetic="/ˈθruː.pʊt/",
                example="Throughput drops when packet loss increases.",
            )
            self.assertEqual(r_add["code"], 200)
            self.assertTrue(r_add["data"]["created"])

            r_update = client.add(
                word="Throughput",
                meaning="thông lượng truyền tải dữ liệu hữu ích trong một đơn vị thời gian",
                part_of_speech="danh từ",
            )
            self.assertEqual(r_update["code"], 200)
            self.assertFalse(r_update["data"]["created"])

            r_lookup = client.lookup("throughput")
            self.assertEqual(r_lookup["code"], 200)
            self.assertIn("hữu ích", r_lookup["data"]["meaning"])

        with self.data_copy.open("r", encoding="utf-8") as handle:
            saved = json.load(handle)
        self.assertIn("throughput", saved)
        self.assertIn("hữu ích", saved["throughput"]["meaning"])

    def test_04_recv_exact_fragmented_bytes(self) -> None:
        """Ca 4: Đọc đủ byte khi header 4-byte và payload UTF-8 tiếng Việt bị cắt từng 1 byte."""
        payload = json.dumps(
            {
                "action": "ADD",
                "word": "multiplexing",
                "meaning": "kỹ thuật dồn kênh truyền nhiều luồng tín hiệu đồng thời",
            },
            ensure_ascii=False,
        ).encode("utf-8")
        frame = pack_frame(payload)

        with socket.create_connection((self.host, self.port), timeout=5.0) as sock:
            for i in range(len(frame)):
                sock.sendall(frame[i : i + 1])
                if i < 10:
                    time.sleep(0.002)

            resp = recv_frame(sock)
            self.assertEqual(resp["code"], 200)
            self.assertEqual(resp["data"]["word"], "multiplexing")
            self.assertIn("dồn kênh", resp["data"]["meaning"])

    def test_05_coalesced_frames_pipeline(self) -> None:
        """Ca 5: Dính gói TCP - gửi gộp 2 khung LOOKUP + QUIT trong cùng một lần sendall."""
        f1 = pack_frame(json.dumps({"action": "LOOKUP", "word": "latency"}).encode("utf-8"))
        f2 = pack_frame(json.dumps({"action": "QUIT"}).encode("utf-8"))

        with socket.create_connection((self.host, self.port), timeout=5.0) as sock:
            sock.sendall(f1 + f2)
            r1 = recv_frame(sock)
            r2 = recv_frame(sock)
            self.assertEqual(r1["code"], 200)
            self.assertIn("độ trễ", r1["data"]["meaning"])
            self.assertEqual(r2["code"], 200)
            self.assertTrue(r2["data"]["closed"])

    def test_06_frame_size_limit_exceeded(self) -> None:
        """Ca 6: Giới hạn kích thước khung - vượt MAX_FRAME_SIZE (4096) trả 400 và ngắt kết nối."""
        with socket.create_connection((self.host, self.port), timeout=5.0) as sock:
            oversized_header = struct.pack(HEADER_FORMAT, 100_000)
            sock.sendall(oversized_header)
            resp = recv_frame(sock)
            self.assertEqual(resp["code"], 400)
            self.assertIn("vượt quá giới hạn", resp["message"])
            self.assertEqual(sock.recv(1024), b"")

        # Kiểm tra server vẫn hoạt động bình thường cho client tiếp theo
        with DictionaryClient(self.host, self.port) as client:
            self.assertEqual(client.lookup("protocol")["code"], 200)

    def test_07_zero_length_invalid_json_and_utf8(self) -> None:
        """Ca 7: Ngoại lệ khung rỗng, JSON sai cú pháp, và byte UTF-8 hỏng đều trả 400."""
        with socket.create_connection((self.host, self.port), timeout=5.0) as sock:
            sock.sendall(struct.pack(HEADER_FORMAT, 0))
            r_zero = recv_frame(sock)
            self.assertEqual(r_zero["code"], 400)
            self.assertEqual(sock.recv(1024), b"")

        with socket.create_connection((self.host, self.port), timeout=5.0) as sock:
            sock.sendall(pack_frame(b"{broken json"))
            self.assertEqual(recv_frame(sock)["code"], 400)

            sock.sendall(pack_frame(b'{"action":"LOOKUP","word":"\xff\xfe"}'))
            r_utf8 = recv_frame(sock)
            self.assertEqual(r_utf8["code"], 400)
            self.assertIn("UTF-8", r_utf8["message"])

    def test_08_missing_fields_and_unknown_action(self) -> None:
        """Ca 8: Thiếu trường bắt buộc hoặc action không hợp lệ trả về 400 BAD_REQUEST."""
        with DictionaryClient(self.host, self.port) as client:
            r1 = client.request({"action": "LOOKUP", "word": "   "})
            self.assertEqual(r1["code"], 400)

            r2 = client.request({"action": "ADD", "word": "buffer", "meaning": ""})
            self.assertEqual(r2["code"], 400)

            r3 = client.request({"action": "DELETE", "word": "socket"})
            self.assertEqual(r3["code"], 400)

    def test_09_abrupt_disconnect_mid_frame(self) -> None:
        """Ca 9: Ngoại lệ client đứt kết nối giữa khung (partial header / partial payload)."""
        with socket.create_connection((self.host, self.port), timeout=5.0) as s1:
            s1.sendall(b"\x00\x00")  # Chỉ gửi 2/4 byte header rồi đóng

        with socket.create_connection((self.host, self.port), timeout=5.0) as s2:
            s2.sendall(struct.pack(HEADER_FORMAT, 150) + b'{"action":"LOO')  # Thiếu payload

        with DictionaryClient(self.host, self.port) as client:
            self.assertEqual(client.lookup("server")["code"], 200)

    def test_10_quit_closes_connection(self) -> None:
        """Ca 10: Lệnh QUIT trả mã 200 và đóng kết nối TCP sạch sẽ từ phía server."""
        with socket.create_connection((self.host, self.port), timeout=5.0) as sock:
            send_frame(sock, {"action": "QUIT"})
            resp = recv_frame(sock)
            self.assertEqual(resp["code"], 200)
            self.assertTrue(resp["data"]["closed"])
            self.assertEqual(sock.recv(1024), b"")

    def test_11_concurrent_add_and_lookup_thread_safety(self) -> None:
        """Ca 11: 10 luồng đồng thời vừa ADD vừa LOOKUP không làm hỏng tệp JSON hay mất dữ liệu."""
        errors: list[str] = []
        barrier = threading.Barrier(10)

        def worker(idx: int) -> None:
            word = f"concurrent_term_{idx}"
            meaning = f"thuật ngữ kiểm thử đồng thời số {idx} với dấu tiếng Việt"
            try:
                barrier.wait(timeout=3.0)
                with DictionaryClient(self.host, self.port, timeout=5.0) as client:
                    r_add = client.add(word=word, meaning=meaning, part_of_speech="danh từ")
                    if r_add["code"] != 200:
                        errors.append(f"Thread {idx} ADD failed: {r_add}")
                        return
                    r_get = client.lookup(word)
                    if r_get["code"] != 200 or r_get["data"]["meaning"] != meaning:
                        errors.append(f"Thread {idx} LOOKUP mismatch: {r_get}")
                        return
                    client.quit()
            except Exception as exc:  # noqa: BLE001
                errors.append(f"Thread {idx} exception: {exc}")

        threads = [threading.Thread(target=worker, args=(i,)) for i in range(10)]
        for t in threads:
            t.start()
        for t in threads:
            t.join(timeout=10.0)
            self.assertFalse(t.is_alive())

        self.assertEqual(errors, [])
        with self.data_copy.open("r", encoding="utf-8") as handle:
            saved = json.load(handle)
        for i in range(10):
            self.assertIn(f"concurrent_term_{i}", saved)

    def test_12_timeout_and_connection_reset_handling(self) -> None:
        """Ca 12: Ngoại lệ TimeoutError và ConnectionResetError (SO_LINGER abort) không làm sập Server."""
        short_server = DictionaryServer(
            host="127.0.0.1",
            port=0,
            data_path=self.data_copy,
            client_timeout=0.3,
        )
        short_server.start(background=True)
        try:
            s_host, s_port = short_server.server_address
            # 1) Kiểm thử Timeout: client kết nối nhưng im lặng -> server tự đóng sau 0.3s
            with socket.create_connection((s_host, s_port), timeout=2.0) as idle_sock:
                time.sleep(0.5)
                self.assertEqual(idle_sock.recv(1024), b"")

            # 2) Kiểm thử ConnectionReset (RST bằng SO_LINGER = (1, 0))
            rst_sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
            rst_sock.setsockopt(socket.SOL_SOCKET, socket.SO_LINGER, struct.pack("ii", 1, 0))
            rst_sock.connect((s_host, s_port))
            rst_sock.sendall(b"\x00\x00\x00")  # Header dở dang
            rst_sock.close()  # Gửi TCP RST ngay lập tức

            # Server vẫn phục vụ bình thường sau các ngoại lệ trên
            with DictionaryClient(s_host, s_port) as client:
                self.assertEqual(client.lookup("socket")["code"], 200)
        finally:
            short_server.shutdown()


if __name__ == "__main__":
    unittest.main(verbosity=2)
