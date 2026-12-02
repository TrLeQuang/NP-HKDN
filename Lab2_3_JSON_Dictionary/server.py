import json
import socket
import struct
import threading

HOST = "127.0.0.1"
PORT = 5001
MAX_MESSAGE_SIZE = 1024 * 1024  # 1 MiB

# Dữ liệu mẫu trong bộ nhớ; có thể thay bằng cơ sở dữ liệu.
DICTIONARY = {
    "hello": "xin chào",
    "computer": "máy tính",
    "network": "mạng",
    "book": "quyển sách",
    "student": "sinh viên",
}

def recv_exact(sock, n):
    """Đọc đúng n byte; xử lý trường hợp TCP trả về từng phần."""
    chunks = []
    remaining = n
    while remaining:
        chunk = sock.recv(remaining)
        if not chunk:
            raise ConnectionError("Peer đã đóng kết nối giữa chừng")
        chunks.append(chunk)
        remaining -= len(chunk)
    return b"".join(chunks)

def recv_json(sock):
    """Nhận frame: 4 byte độ dài big-endian + JSON UTF-8."""
    header = recv_exact(sock, 4)
    (length,) = struct.unpack("!I", header)
    if length == 0 or length > MAX_MESSAGE_SIZE:
        raise ValueError("Kích thước thông điệp không hợp lệ")
    payload = recv_exact(sock, length)
    try:
        return json.loads(payload.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise ValueError("JSON/UTF-8 không hợp lệ") from exc

def send_json(sock, data):
    payload = json.dumps(data, ensure_ascii=False).encode("utf-8")
    if not payload or len(payload) > MAX_MESSAGE_SIZE:
        raise ValueError("Kích thước thông điệp gửi không hợp lệ")
    sock.sendall(struct.pack("!I", len(payload)) + payload)

def make_response(status, message, data=None):
    result = {"status": status, "message": message}
    if data is not None:
        result["data"] = data
    return result

def handle_request(request):
    """Xử lý một yêu cầu; luôn trả về cấu trúc phản hồi thống nhất."""
    if not isinstance(request, dict):
        return make_response(400, "Request phải là JSON object"), False

    command = request.get("command")
    if not isinstance(command, str):
        return make_response(400, "Thiếu hoặc sai trường command"), False

    command = command.upper()

    if command == "LOOKUP":
        word = request.get("word")
        if not isinstance(word, str) or not word.strip():
            return make_response(400, "LOOKUP cần trường word dạng chuỗi không rỗng"), False
        word = word.strip().lower()
        if word not in DICTIONARY:
            return make_response(404, "Không tìm thấy từ"), False
        return make_response(200, "Tra cứu thành công",
                             {"word": word, "meaning": DICTIONARY[word]}), False

    if command == "ADD":
        word = request.get("word")
        meaning = request.get("meaning")
        if (not isinstance(word, str) or not word.strip()
                or not isinstance(meaning, str) or not meaning.strip()):
            return make_response(400, "ADD cần word và meaning là chuỗi không rỗng"), False
        word = word.strip().lower()
        meaning = meaning.strip()
        DICTIONARY[word] = meaning
        return make_response(200, "Thêm từ thành công",
                             {"word": word, "meaning": meaning}), False

    if command == "QUIT":
        return make_response(200, "Đóng kết nối"), True

    return make_response(400, "Lệnh không được hỗ trợ"), False

def handle_client(conn, address):
    print(f"[+] Kết nối: {address}")
    conn.settimeout(30)
    try:
        while True:
            try:
                request = recv_json(conn)
            except (ConnectionError, OSError):
                break
            except ValueError as exc:
                # Không thể đồng bộ lại stream nếu frame sai; đóng kết nối an toàn.
                try:
                    send_json(conn, make_response(400, str(exc)))
                except OSError:
                    pass
                break

            response, should_quit = handle_request(request)
            send_json(conn, response)
            if should_quit:
                break
    except socket.timeout:
        print(f"[!] Timeout: {address}")
    except (ConnectionError, OSError) as exc:
        print(f"[!] Lỗi kết nối {address}: {exc}")
    finally:
        conn.close()
        print(f"[-] Đã đóng: {address}")

def serve_forever(host=HOST, port=PORT):
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as server:
        server.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        server.bind((host, port))
        server.listen()
        print(f"Dictionary TCP server listening on {host}:{port}")
        while True:
            conn, address = server.accept()
            thread = threading.Thread(target=handle_client,
                                      args=(conn, address), daemon=True)
            thread.start()

if __name__ == "__main__":
    serve_forever()
