# ĐẶC TẢ GIAO THỨC TẦNG ỨNG DỤNG: HỆ THỐNG TRA CỨU ĐIỂM SINH VIÊN (SGLP/1.0)

**Môn học:** Mạng máy tính — Chương 2: Thiết kế Giao thức Tầng Ứng dụng & Lập trình Socket TCP  
**Tên giao thức:** `SGLP/1.0` (Student Grade Lookup Protocol)  
**Tầng giao vận:** TCP (`SOCK_STREAM`) | **Mã hóa:** UTF-8

---

## 1. Phân tích nguyên nhân kỹ thuật lỗi hệ thống cũ

Hệ thống tra cứu điểm cũ dùng chuỗi văn bản thô và gọi đơn lẻ `conn.recv(1024)` gặp lỗi nghiêm trọng trong mạng nội bộ (giữa các khoa và phòng đào tạo) do **3 nguyên nhân kỹ thuật cốt lõi**:

1. **TCP là giao thức hướng luồng byte (Byte-Stream), không có ranh giới thông điệp (Message Boundary):**
   - Tầng TCP chỉ đảm bảo truyền đúng thứ tự dòng byte, không bảo toàn ranh giới từng lần `send()`.
   - **Đứt gói / Cắt gói (Fragmentation):** Khi bảng điểm sinh viên có nhiều học phần dài (kích thước > 3–5 KB), hệ điều hành hoặc MTU mạng có thể tách thành nhiều TCP segment; một lần `recv(1024)` chỉ đọc được phần đầu JSON và gây lỗi `json.JSONDecodeError`.
   - **Dính gói (Coalescing):** Khi Client gửi nhanh nhiều truy vấn liên tiếp, bộ đệm TCP gộp các thông điệp liền nhau khiến Server đọc dính 2 JSON trong một lần `recv()`.

2. **Lỗi mã hóa ký tự (ASCII/CP1252 vs. UTF-8) và sai lệch độ dài byte vs. số ký tự:**
   - Khi một đầu dùng bảng mã mặc định của hệ điều hành (`cp1252`/`cp1258` trên Windows) trong khi đầu kia dùng `utf-8`, tên sinh viên và tên môn học tiếng Việt có dấu bị vỡ font (`Nguyá»…n...`) hoặc ném `UnicodeDecodeError`.
   - Ngoài ra, nhiều cài đặt tính độ dài khung bằng `len(json_str)` (số ký tự Unicode) thay vì `len(json_str.encode("utf-8"))` (số byte thực tế). Vì mỗi ký tự tiếng Việt có dấu chiếm **2–3 byte** trong UTF-8, header độ dài bị thiếu dẫn tới cắt cụt dữ liệu ở cuối gói tin.

3. **Thiếu xử lý đồng thời (Concurrency) và dùng biến toàn cục dùng chung:**
   - Server đơn luồng bị nghẽn khi một máy trạm ở khoa giữ kết nối lâu, hoặc nếu dùng biến toàn cục không có khóa đồng bộ (`threading.Lock`) để lưu tạm kết quả/trạng thái truy vấn, dữ liệu của các khoa truy vấn song song sẽ bị ghi đè, dẫn đến **trả nhầm bảng điểm của sinh viên này cho khoa khác**.

---

## 2. Thiết kế giao thức mới: SGLP/1.0

### 2.1. Định dạng khung truyền (Length-Prefixed Framing)

```text
+-----------------------------------+-----------------------------------------------+
|      Length Header (4 bytes)      |         UTF-8 JSON Payload (N bytes)          |
|  uint32 Big-Endian (struct '!I')  |  {"action":"GET_GRADES","student_id":...}     |
+-----------------------------------+-----------------------------------------------+
```

- **Header:** 4 byte số nguyên không dấu Big-Endian (`!I`), biểu thị chính xác **số byte** (`N`) của phần Payload JSON đã mã hóa UTF-8.
- **Giới hạn kích thước khung (`MAX_FRAME_SIZE`):** **`65,536` bytes (64 KiB)**. Nếu `N == 0` -> `400 Bad Request`; nếu `N > 65536` -> từ chối ngay với mã `413 Payload Too Large` và đóng kết nối (chống tràn bộ nhớ).
- **Cơ chế `recv_exact(sock, n)` & Timeout:** Dùng vòng lặp đọc đủ đúng `n` byte (4 byte Header, rồi `N` byte Payload). Mỗi kết nối đặt `socket.settimeout(10.0)` (10 giây mặc định); nếu hết thời gian chờ, Server gửi phản hồi `408 Request Timeout` rồi đóng kết nối.

### 2.2. Định dạng JSON Request / Response & Danh sách lệnh

#### Cấu trúc Request (Client -> Server)
```json
{
  "version": "1.0",
  "request_id": "req-001",
  "action": "GET_GRADES",
  "student_id": "SV2024001",
  "semester": "HK1-2025-2026"
}
```
*(Giao thức hỗ trợ truyền `student_id` / `semester` trực tiếp ở cấp gốc hoặc nằm trong `params` để tương thích linh hoạt.)*

#### Cấu trúc Response (Server -> Client)
```json
{
  "version": "1.0",
  "request_id": "req-001",
  "code": 200,
  "status": "OK",
  "message": "Tra cứu bảng điểm thành công.",
  "data": {
    "student_id": "SV2024001",
    "full_name": "Nguyễn Trần Minh Khôi",
    "summary": {"total_courses": 10, "total_credits": 32, "gpa_10": 8.91, "gpa_4": 3.85},
    "courses": [ ... ]
  }
}
```

#### Danh sách lệnh (`action`)

| Lệnh (`action`) | Tham số bắt buộc / tùy chọn | Mô tả |
| :--- | :--- | :--- |
| `GET_GRADES` | `student_id` *(bắt buộc)*, `semester` *(tùy chọn)* | Tra cứu hồ sơ, điểm thành phần, điểm tổng kết và GPA của sinh viên. |
| `PING` | *(không)* | Kiểm tra kết nối và thời gian phản hồi máy chủ (`pong: true`). |
| `QUIT` | *(không)* | Kết thúc phiên làm việc lịch sự; Server trả `200` và đóng socket. |

#### Bảng mã trạng thái (Status Codes)

| Mã | Trạng thái | Ý nghĩa |
| :---: | :--- | :--- |
| `200` | `OK` | Xử lý thành công `GET_GRADES`, `PING`, hoặc `QUIT`. |
| `400` | `Bad Request` | Khung rỗng (`N=0`), lỗi JSON, sai mã hóa UTF-8, thiếu `student_id`, hoặc `action` không hợp lệ. |
| `404` | `Not Found` | Không tìm thấy `student_id` hoặc không có môn học trong `semester` chỉ định. |
| `408` | `Request Timeout` | Hết thời gian chờ (`socket.settimeout()`) mà Client không gửi đủ yêu cầu/khung. |
| `413` | `Payload Too Large` | Độ dài khung `N > MAX_FRAME_SIZE` (`65536` bytes). Server từ chối và đóng kết nối. |
| `500` | `Internal Server Error` | Lỗi nội bộ không mong muốn hoặc máy chủ quá tải kết nối. |

---

## 3. Đề xuất bảo vệ dữ liệu điểm (Tham khảo Chương 7 — Bảo mật mạng)

Vì `SGLP/1.0` bản cơ sở chạy TCP plaintext để phục vụ học tập tầng ứng dụng, khi triển khai cho các khoa trong mạng nội bộ cần bổ sung các lớp bảo vệ Chương 7:

1. **Bảo mật kênh truyền bằng TLS/SSL (`ssl.SSLContext`):**
   - Bọc socket TCP bằng TLS 1.3 (`PROTOCOL_TLS_SERVER` / `PROTOCOL_TLS_CLIENT`) với chứng chỉ X.509 nội bộ. Điều này mã hóa toàn bộ bảng điểm trên mạng LAN, ngăn chặn **nghe lén (Sniffing/Eavesdropping)** và **sửa đổi điểm trên đường truyền (MITM Tampering)**.
2. **Xác thực máy trạm bằng API Token / HMAC-SHA256 hoặc Mutual TLS (mTLS) + Phân quyền theo khoa:**
   - **mTLS:** Máy chủ và máy trạm của từng khoa đều có chứng chỉ X.509 riêng; Server xác minh danh tính khoa thông qua CN/SAN trên chứng chỉ Client.
   - **API Token / HMAC-SHA256:** Mỗi khoa được cấp cặp `(faculty_id, secret_key)`. Mọi request kèm chữ ký `HMAC-SHA256(secret_key, action + student_id + timestamp + nonce)` để xác thực nguồn gốc và kiểm tra quyền (khoa nào chỉ được tra sinh viên thuộc khoa đó).
3. **Chống tấn công phát lại (Replay Attack) bằng `timestamp` + `nonce`:**
   - Server kiểm tra `|now - timestamp| <= 30s` và lưu bộ nhớ đệm các `nonce` đã dùng trong cửa sổ 30 giây; mọi gói tin bị kẻ tấn công bắt lại và gửi lại (replay) sẽ bị từ chối ngay.
