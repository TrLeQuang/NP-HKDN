import json
import socket
import struct

HOST = "127.0.0.1"
PORT = 5001
MAX_MESSAGE_SIZE = 1024 * 1024

def recv_exact(sock, n):
    chunks = []
    remaining = n
    while remaining:
        chunk = sock.recv(remaining)
        if not chunk:
            raise ConnectionError("Server đã đóng kết nối")
        chunks.append(chunk)
        remaining -= len(chunk)
    return b"".join(chunks)

def send_json(sock, data):
    payload = json.dumps(data, ensure_ascii=False).encode("utf-8")
    if not payload or len(payload) > MAX_MESSAGE_SIZE:
        raise ValueError("Thông điệp vượt giới hạn")
    sock.sendall(struct.pack("!I", len(payload)) + payload)

def recv_json(sock):
    (length,) = struct.unpack("!I", recv_exact(sock, 4))
    if length == 0 or length > MAX_MESSAGE_SIZE:
        raise ValueError("Kích thước thông điệp không hợp lệ")
    payload = recv_exact(sock, length)
    return json.loads(payload.decode("utf-8"))

def main():
    with socket.create_connection((HOST, PORT), timeout=10) as sock:
        print("Dictionary client. Commands: LOOKUP, ADD, QUIT")
        while True:
            command = input("Lệnh: ").strip().upper()
            if command == "LOOKUP":
                word = input("Từ tiếng Anh: ").strip()
                request = {"command": "LOOKUP", "word": word}
            elif command == "ADD":
                word = input("Từ tiếng Anh: ").strip()
                meaning = input("Nghĩa tiếng Việt: ").strip()
                request = {"command": "ADD", "word": word, "meaning": meaning}
            elif command == "QUIT":
                request = {"command": "QUIT"}
            else:
                print("Lệnh không hợp lệ.")
                continue

            send_json(sock, request)
            try:
                response = recv_json(sock)
            except (ConnectionError, OSError, ValueError, json.JSONDecodeError) as exc:
                print("Lỗi giao tiếp:", exc)
                break
            print(json.dumps(response, ensure_ascii=False, indent=2))
            if command == "QUIT":
                break

if __name__ == "__main__":
    main()
