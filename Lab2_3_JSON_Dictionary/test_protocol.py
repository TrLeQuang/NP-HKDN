import json
import socket
import struct
import threading
import unittest

import server

class ChunkSocket:
    """Socket giả lập trả dữ liệu thành các mảnh nhỏ."""
    def __init__(self, data, chunk_size=2):
        self.data = data
        self.chunk_size = chunk_size
    def recv(self, n):
        take = min(n, self.chunk_size, len(self.data))
        part, self.data = self.data[:take], self.data[take:]
        return part

class ProtocolTests(unittest.TestCase):
    def setUp(self):
        server.DICTIONARY.clear()
        server.DICTIONARY.update({
            "hello": "xin chào", "computer": "máy tính",
            "network": "mạng", "book": "quyển sách",
            "student": "sinh viên"
        })

    def test_01_lookup_existing_returns_200(self):
        response, quit_flag = server.handle_request(
            {"command": "LOOKUP", "word": "hello"})
        self.assertEqual(response["status"], 200)
        self.assertEqual(response["data"]["meaning"], "xin chào")
        self.assertFalse(quit_flag)

    def test_02_lookup_missing_returns_404(self):
        response, _ = server.handle_request(
            {"command": "LOOKUP", "word": "unknown"})
        self.assertEqual(response["status"], 404)

    def test_03_add_then_lookup(self):
        add, _ = server.handle_request(
            {"command": "ADD", "word": "school", "meaning": "trường học"})
        lookup, _ = server.handle_request(
            {"command": "LOOKUP", "word": "school"})
        self.assertEqual(add["status"], 200)
        self.assertEqual(lookup["data"]["meaning"], "trường học")

    def test_04_missing_word_returns_400(self):
        response, _ = server.handle_request({"command": "LOOKUP"})
        self.assertEqual(response["status"], 400)

    def test_05_empty_add_fields_returns_400(self):
        response, _ = server.handle_request(
            {"command": "ADD", "word": " ", "meaning": "nghĩa"})
        self.assertEqual(response["status"], 400)

    def test_06_unknown_command_returns_400(self):
        response, _ = server.handle_request({"command": "DELETE"})
        self.assertEqual(response["status"], 400)

    def test_07_quit_returns_200_and_quit_flag(self):
        response, quit_flag = server.handle_request({"command": "QUIT"})
        self.assertEqual(response["status"], 200)
        self.assertTrue(quit_flag)

    def test_08_recv_exact_handles_fragmented_tcp_data(self):
        expected = b"abcdefghij"
        received = server.recv_exact(ChunkSocket(expected, 2), len(expected))
        self.assertEqual(received, expected)

    def test_09_recv_json_rejects_oversized_frame(self):
        frame = struct.pack("!I", server.MAX_MESSAGE_SIZE + 1)
        with self.assertRaises(ValueError):
            server.recv_json(ChunkSocket(frame, 4))

    def test_10_recv_json_rejects_invalid_json(self):
        payload = b"{bad json"
        frame = struct.pack("!I", len(payload)) + payload
        with self.assertRaises(ValueError):
            server.recv_json(ChunkSocket(frame, 3))

    def test_11_recv_exact_detects_peer_closed_mid_frame(self):
        with self.assertRaises(ConnectionError):
            server.recv_exact(ChunkSocket(b"ab", 2), 4)

if __name__ == "__main__":
    unittest.main(verbosity=2)
