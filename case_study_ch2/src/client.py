"""Client tương tác; giao tiếp theo khung JSON UTF-8."""

import argparse
import json
import socket
import struct
import time
import uuid

from framing import recv_exact
from protocol import build_request, encode_message


def exchange(sock, command, params, retries=3):
    """Gửi yêu cầu và kiểm tra id; timeout thử lại tối đa ba lần."""
    request = build_request(command, params)
    payload = encode_message(request)
    frame = struct.pack("!I", len(payload)) + payload
    for attempt in range(retries + 1):
        try:
            sock.sendall(frame)
            size = struct.unpack("!I", recv_exact(sock, 4))[0]
            if size == 0 or size > 1024 * 1024:
                raise ValueError("Kích thước phản hồi không hợp lệ")
            response = json.loads(recv_exact(sock, size).decode("utf-8"))
            if response.get("id") != request["id"]:
                raise ValueError("id phản hồi không khớp yêu cầu")
            return response
        except socket.timeout:
            if attempt == retries:
                raise
            time.sleep(0.2 * (2 ** attempt))
    raise RuntimeError("Không nhận được phản hồi")


def print_grades(student):
    """In bảng điểm căn cột, giữ nguyên ký tự Unicode."""
    print(f"\nMSSV: {student['mssv']} | Họ tên: {student['name']} | Khoa: {student['faculty']} | GPA: {student['gpa']}")
    print(f"{'Môn học':<34} {'TC':>4} {'Điểm':>8} {'Học kỳ':>10}")
    print("-" * 62)
    for subject in student.get("subjects", []):
        print(f"{subject['course']:<34.34} {subject['credits']:>4} {subject['grade']:>8} {subject['semester']:>10}")


def main():
    parser = argparse.ArgumentParser(description="Client tra cứu điểm")
    parser.add_argument("--host", required=True, help="IP server")
    parser.add_argument("--port", required=True, type=int, help="Cổng server")
    parser.add_argument("--timeout", type=float, default=10.0)
    args = parser.parse_args()
    token = None
    with socket.create_connection((args.host, args.port), timeout=args.timeout) as sock:
        sock.settimeout(args.timeout)
        print("Lệnh: login, lookup <mssv>, ping, quit")
        while True:
            try:
                parts = input("> ").strip().split()
            except EOFError:
                break
            if not parts:
                continue
            command = parts[0].lower()
            if command == "login":
                username = input("Tài khoản: ")
                import getpass
                password = getpass.getpass("Mật khẩu: ")
                response = exchange(sock, "AUTH", {"username": username, "password": password})
                if response["status"] == 200:
                    token = response["data"]["token"]
            elif command == "lookup" and len(parts) == 2:
                if not token:
                    print("Hãy login trước.")
                    continue
                response = exchange(sock, "LOOKUP", {"mssv": parts[1], "token": token})
                if response["status"] == 200:
                    print_grades(response["data"])
            elif command == "ping":
                response = exchange(sock, "PING", {})
            elif command == "quit":
                response = exchange(sock, "QUIT", {})
                print(response["status"], response["message"])
                break
            else:
                print("Cú pháp: login | lookup <mssv> | ping | quit")
                continue
            if command != "quit":
                print(response["status"], response["message"])
                if response.get("data", {}).get("alive"):
                    print("Server đang hoạt động.")


if __name__ == "__main__":
    main()
