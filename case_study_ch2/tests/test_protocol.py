"""Kiểm thử tích hợp server TCP trên cổng ngẫu nhiên."""

import json
import socket
import struct
import sys
import tempfile
import threading
import time
import unicodedata
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "src"
sys.path.insert(0, str(SRC))
from framing import recv_exact
from protocol import build_request, encode_message
from server import GradeServer


class ServerTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.temp = tempfile.TemporaryDirectory()
        cls.data_path = Path(cls.temp.name) / "grades.json"
        long_subjects = [{"course": f"Môn học chuyên đề dài {i:03d} - Nội dung tiếng Việt kiểm thử bảng điểm", "credits": 3, "grade": 8.5, "semester": "2025-1"} for i in range(700)]
        names = ["Nguyễn Thị Ánh", "Trần Văn Bình", "Lê Thị Hương", "Phạm Quốc Dũng", "Đỗ Minh Châu", "Vũ Hoàng Long", "Đặng Thị Ngọc"]
        students = [
            {"mssv": f"SV{i:03d}", "name": names[(i - 1) % len(names)], "faculty": "Công nghệ thông tin", "gpa": 3.5,
             "subjects": long_subjects if i == 7 else [{"course": "Mạng máy tính", "credits": 3, "grade": 8.7, "semester": "2025-1"}]}
            for i in range(1, 21)
        ]
        cls.data_path.write_text(json.dumps({"students": students}, ensure_ascii=False), encoding="utf-8")

    @classmethod
    def tearDownClass(cls):
        cls.temp.cleanup()

    def setUp(self):
        self.server = GradeServer("127.0.0.1", 0, str(self.data_path), 1024 * 1024, 1.2, frame_timeout=0.2)
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()
        for _ in range(100):
            if self.server.listener and self.server.listener.getsockname()[1]:
                break
            time.sleep(.01)
        self.port = self.server.listener.getsockname()[1]

    def tearDown(self):
        self.server.stop()
        self.thread.join(2)

    def connect(self):
        sock = socket.create_connection(("127.0.0.1", self.port), timeout=2)
        sock.settimeout(2)
        return sock

    def send_raw(self, sock, payload):
        sock.sendall(struct.pack("!I", len(payload)) + payload)

    def recv(self, sock):
        n = struct.unpack("!I", recv_exact(sock, 4))[0]
        return json.loads(recv_exact(sock, n).decode("utf-8"))

    def request(self, sock, cmd, params=None, version=1, request_id="test-id"):
        req = build_request(cmd, params or {}, request_id)
        req["version"] = version
        self.send_raw(sock, encode_message(req))
        return self.recv(sock)

    def login(self, sock):
        response = self.request(sock, "AUTH", {"username": "canbo", "password": "demo123"}, request_id="login")
        self.assertEqual(response["status"], 200)
        return response["data"]["token"]

    def test_01_lookup_valid(self):
        with self.connect() as s:
            token = self.login(s)
            r = self.request(s, "LOOKUP", {"mssv": "SV001", "token": token})
            self.assertEqual((r["status"], r["data"]["mssv"]), (200, "SV001"))

    def test_02_missing_student(self):
        with self.connect() as s:
            t = self.login(s); r = self.request(s, "LOOKUP", {"mssv": "NOPE", "token": t})
            self.assertEqual(r["status"], 404)

    def test_03_missing_mssv(self):
        with self.connect() as s:
            t = self.login(s); r = self.request(s, "LOOKUP", {"token": t})
            self.assertEqual(r["status"], 400)

    def test_04_malformed_json_keeps_connection(self):
        with self.connect() as s:
            self.send_raw(s, b"{not-json")
            self.assertEqual(self.recv(s)["status"], 400)
            self.assertEqual(self.request(s, "PING")["status"], 200)

    def test_05_unknown_command(self):
        with self.connect() as s:
            self.assertEqual(self.request(s, "WHATEVER")["status"], 400)
            self.send_raw(s, b"[]")
            self.assertEqual(self.recv(s)["status"], 400)
            self.assertEqual(self.request(s, "PING")["status"], 200)

    def test_06_wrong_version(self):
        with self.connect() as s:
            self.assertEqual(self.request(s, "PING", version=9)["status"], 505)

    def test_07_long_grade_over_64kb(self):
        with self.connect() as s:
            t = self.login(s); r = self.request(s, "LOOKUP", {"mssv": "SV007", "token": t})
            self.assertEqual(r["status"], 200)
            self.assertGreater(len(encode_message(r["data"])), 64 * 1024)
            self.assertEqual(len(r["data"]["subjects"]), 700)

    def test_08_vietnamese_nfc(self):
        with self.connect() as s:
            t = self.login(s); r = self.request(s, "LOOKUP", {"mssv": "SV001", "token": t})
            self.assertEqual(r["data"]["name"], "Nguyễn Thị Ánh")
            self.assertEqual(unicodedata.normalize("NFC", r["data"]["name"]), r["data"]["name"])

    def test_09_frame_split_byte_by_byte(self):
        with self.connect() as s:
            payload = encode_message(build_request("PING", {}, "split"))
            frame = struct.pack("!I", len(payload)) + payload
            for b in frame:
                s.sendall(bytes([b]))
            self.assertEqual(self.recv(s)["id"], "split")

    def test_10_two_frames_coalesced(self):
        with self.connect() as s:
            frames = []
            for rid in ("one", "two"):
                p = encode_message(build_request("PING", {}, rid))
                frames.append(struct.pack("!I", len(p)) + p)
            s.sendall(b"".join(frames))
            self.assertEqual([self.recv(s)["id"], self.recv(s)["id"]], ["one", "two"])

    def test_11_too_large_closes(self):
        with self.connect() as s:
            s.sendall(struct.pack("!I", 1024 * 1024 + 1))
            self.assertEqual(self.recv(s)["status"], 413)
            self.assertEqual(s.recv(1), b"")

    def test_12_zero_length_frame(self):
        with self.connect() as s:
            s.sendall(struct.pack("!I", 0))
            self.assertEqual(self.recv(s)["status"], 400)
            self.assertEqual(self.request(s, "PING")["status"], 200)

    def test_13_midframe_disconnect_server_alive(self):
        s = self.connect(); s.sendall(struct.pack("!I", 100) + b"half"); s.close()
        with self.connect() as other:
            self.assertEqual(self.request(other, "PING")["status"], 200)

    def test_14_idle_timeout_408_and_close(self):
        s = self.connect()
        self.assertEqual(self.recv(s)["status"], 408)
        self.assertEqual(s.recv(1), b"")
        s.close()

    def test_15_twenty_concurrent_clients(self):
        results = []
        def worker(i):
            with self.connect() as s:
                token = self.login(s)
                rid = f"lookup-{i}"
                r = self.request(s, "LOOKUP", {"mssv": f"SV{i:03d}", "token": token}, request_id=rid)
                results.append((r["id"], r["data"].get("mssv"), r["status"]))
        threads = [threading.Thread(target=worker, args=(i,)) for i in range(1, 21)]
        for t in threads: t.start()
        for t in threads: t.join(5)
        self.assertEqual(len(results), 20)
        for rid, mssv, status in results:
            i = int(rid.split("-")[1])
            self.assertEqual((mssv, status), (f"SV{i:03d}", 200))

    def test_16_lookup_without_auth(self):
        with self.connect() as s:
            self.assertEqual(self.request(s, "LOOKUP", {"mssv": "SV001", "token": ""})["status"], 401)

    def test_17_wrong_password(self):
        with self.connect() as s:
            r = self.request(s, "AUTH", {"username": "canbo", "password": "wrong"})
            self.assertEqual(r["status"], 401)

    def test_18_invalid_utf8(self):
        with self.connect() as s:
            self.send_raw(s, b"\xff\xfe")
            self.assertEqual(self.recv(s)["status"], 400)

    def test_19_lookup_missing_token_validation(self):
        with self.connect() as s:
            r = self.request(s, "LOOKUP", {"mssv": "SV001"})
            self.assertEqual(r["status"], 401)

    def test_20_partial_header_timeout_and_disconnect(self):
        with self.connect() as s:
            s.sendall(b"\x00\x00")
            self.assertEqual(self.recv(s)["status"], 408)
            self.assertEqual(s.recv(1), b"")
        s = self.connect()
        s.sendall(b"\x00\x00")
        s.close()
        with self.connect() as other:
            self.assertEqual(self.request(other, "PING")["status"], 200)

    def test_21_invalid_token_returns_401(self):
        with self.connect() as s:
            self.login(s)
            r = self.request(s, "LOOKUP", {"mssv": "SV001", "token": "not-the-token"})
            self.assertEqual(r["status"], 401)

    def test_22_non_string_mssv_returns_400(self):
        with self.connect() as s:
            token = self.login(s)
            r = self.request(s, "LOOKUP", {"mssv": 123, "token": token})
            self.assertEqual(r["status"], 400)

    def test_23_quit_closes_after_response(self):
        with self.connect() as s:
            self.assertEqual(self.request(s, "QUIT")["status"], 200)
            self.assertEqual(s.recv(1), b"")


if __name__ == "__main__":
    unittest.main()
