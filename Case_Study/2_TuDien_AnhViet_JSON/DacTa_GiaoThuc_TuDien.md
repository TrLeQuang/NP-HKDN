# ĐẶC TẢ GIAO THỨC TỪ ĐIỂN ANH - VIỆT (DICT/1.0)

**Mục tiêu:** Cung cấp dịch vụ tra cứu và bổ sung từ vựng Anh - Việt qua TCP Socket, giải quyết triệt để lỗi dính gói/cắt gói TCP và hỗ trợ đầy đủ tiếng Việt có dấu UTF-8.

---

## 1. Mô hình kết nối, Tầng giao vận & Khung truyền
- **Mô hình kết nối:** Client - Server đa luồng trên **TCP** (`AF_INET`, `SOCK_STREAM`). Mỗi kết nối duy trì phiên làm việc liên tục (persistent connection) cho đến khi Client gửi `QUIT`, đóng socket, hoặc hết thời gian chờ (**Timeout mặc định: `60.0s`**, cấu hình qua `--timeout`).
- **Mã hóa:** UTF-8 cho toàn bộ payload JSON.
- **Định dạng khung:** `[4-byte Unsigned Int Big-Endian (!I)] + [UTF-8 JSON Payload]`.
- **Giới hạn kích thước khung (`MAX_FRAME_SIZE`):** Mặc định **65,536 bytes (64 KiB)**.
  - Header có `length == 0` hoặc `length > MAX_FRAME_SIZE` bị từ chối ngay với mã `400` và đóng kết nối để tránh cấp phát bộ nhớ quá mức (DoS).
- **Đọc đủ byte (`recv_exact`):** Đọc lặp cho tới khi nhận đủ 4 byte Header, sau đó đọc lặp cho tới khi đủ đúng `length` byte Payload rồi mới giải mã UTF-8 và phân tích JSON.

---

## 2. Cấu trúc thông điệp JSON

| Hướng | Cấu trúc chuẩn |
| :--- | :--- |
| **Request** | `{"action": "LOOKUP \| ADD \| QUIT", ...các trường tham số...}` |
| **Response** | `{"code": 200 \| 400 \| 404, "status": "OK \| BAD_REQUEST \| NOT_FOUND", "message": "...", "data": {... \| null}}` |

---

## 3. Đặc tả các thao tác (Actions)

1. **`LOOKUP`** — Tra cứu nghĩa tiếng Việt của một từ tiếng Anh (không phân biệt hoa/thường):
   - *Request:* `{"action": "LOOKUP", "word": "socket"}`
   - *Response (200):* `{"code": 200, "status": "OK", "message": "Tra cứu thành công.", "data": {"word": "socket", "phonetic": "/ˈsɒk.ɪt/", "part_of_speech": "danh từ", "meaning": "...", "example": "..."}}`
   - *Response (404):* Khi từ không có trong từ điển (`data: null`).

2. **`ADD`** — Thêm mới hoặc cập nhật một mục từ vào từ điển (lưu bền vững xuống `dictionary.json` có khóa đồng bộ `threading.Lock`):
   - *Request:* `{"action": "ADD", "word": "throughput", "meaning": "thông lượng truyền dữ liệu", "part_of_speech": "danh từ", "phonetic": "/ˈθruː.pʊt/", "example": "..."}`
   - *Ràng buộc:* `word` và `meaning` là chuỗi khác rỗng (sau `strip()`). Nếu thiếu hoặc rỗng -> trả `400`.
   - *Response (200):* Trả về mục từ đã lưu kèm cờ `"created": true` (thêm mới) hoặc `"created": false` (cập nhật nghĩa).

3. **`QUIT`** — Kết thúc phiên làm việc:
   - *Request:* `{"action": "QUIT"}`
   - *Response (200):* `{"code": 200, "status": "OK", "message": "Tạm biệt!", "data": {"closed": true}}`, sau đó Server đóng socket kết nối.

---

## 4. Bảng mã phản hồi & Xử lý ngoại lệ

| Mã | Trạng thái | Điều kiện phát sinh |
| :---: | :--- | :--- |
| `200` | `OK` | `LOOKUP`, `ADD`, `QUIT` thực hiện thành công. |
| `400` | `BAD_REQUEST` | Khung rỗng (`length = 0`), vượt `MAX_FRAME_SIZE`, sai UTF-8, JSON lỗi cú pháp, payload không phải JSON Object, thiếu trường bắt buộc, hoặc `action` lạ. |
| `404` | `NOT_FOUND` | Từ cần tra trong `LOOKUP` không tồn tại trong từ điển. |

- **Đứt kết nối đột ngột (EOF giữa khung / `ConnectionResetError`) & Timeout:** Server ghi nhận ngoại lệ, không làm sập tiến trình hay ảnh hưởng tới các Client khác, và đóng socket sạch sẽ.
