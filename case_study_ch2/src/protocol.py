"""Định nghĩa schema thông điệp ứng dụng."""

import json
import uuid

VERSION = 1
OK = 200
BAD_REQUEST = 400
UNAUTHORIZED = 401
FORBIDDEN = 403
NOT_FOUND = 404
REQUEST_TIMEOUT = 408
PAYLOAD_TOO_LARGE = 413
SERVER_ERROR = 500
VERSION_NOT_SUPPORTED = 505


def build_request(cmd, params=None, request_id=None):
    """Tạo yêu cầu; id tự sinh nếu không được truyền."""
    return {"version": VERSION, "id": request_id or str(uuid.uuid4()),
            "cmd": cmd, "params": {} if params is None else params}


def build_response(request_id, status, message, data=None):
    """Tạo phản hồi có cùng id với yêu cầu."""
    return {"version": VERSION, "id": request_id,
            "status": status, "message": message, "data": {} if data is None else data}


def validate_request(request):
    """Trả về (status, message); None status nghĩa là yêu cầu hợp lệ."""
    if not isinstance(request, dict):
        return BAD_REQUEST, "Yêu cầu phải là JSON object"
    required = ("version", "id", "cmd", "params")
    if any(key not in request for key in required):
        return BAD_REQUEST, "Thiếu trường bắt buộc"
    if type(request["version"]) is not int:
        return BAD_REQUEST, "version phải là số nguyên"
    if request["version"] != VERSION:
        return VERSION_NOT_SUPPORTED, "Version không được hỗ trợ"
    if not isinstance(request["id"], str) or not request["id"] or len(request["id"]) > 128:
        return BAD_REQUEST, "id không hợp lệ"
    if not isinstance(request["cmd"], str) or not isinstance(request["params"], dict):
        return BAD_REQUEST, "cmd phải là chuỗi và params phải là object"
    schemas = {
        "AUTH": {"username": str, "password": str},
        "LOOKUP": {"mssv": str},
        "LIST_SEMESTER": {"mssv": str, "hocky": str},
        "PING": {}, "QUIT": {},
    }
    cmd = request["cmd"]
    if cmd not in schemas:
        return BAD_REQUEST, "Lệnh không được hỗ trợ"
    params = request["params"]
    schema = schemas[cmd]
    if any(key not in params for key in schema):
        return BAD_REQUEST, "Thiếu trường tham số"
    if any(not isinstance(params[key], kind) or not params[key] for key, kind in schema.items()):
        return BAD_REQUEST, "Kiểu hoặc giá trị tham số không hợp lệ"
    if cmd in ("PING", "QUIT") and params:
        return BAD_REQUEST, "Lệnh không nhận tham số"
    return None, "OK"


def encode_message(message):
    """Serialize JSON UTF-8; đảm bảo tiếng Việt được giữ trực tiếp."""
    return json.dumps(message, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
