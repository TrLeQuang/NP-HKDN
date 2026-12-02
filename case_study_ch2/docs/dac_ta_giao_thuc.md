# Đặc tả giao thức tra cứu điểm qua mạng nội bộ

## 1. Giả định và phạm vi

- Demo chạy trên mạng nội bộ tin cậy bằng Python 3.10+ và thư viện chuẩn; giao thức ứng dụng là TCP, mặc định demo chưa mã hóa đường truyền.
- `data/grades.json` là nguồn dữ liệu mẫu chỉ đọc, tên/MSSV là dữ liệu giả. Tài khoản mẫu `canbo` được cấu hình trong server; mật khẩu mặc định demo là `demo123`. Mã nguồn chứa literal mật khẩu để dẫn xuất PBKDF2-HMAC-SHA256 + salt lúc khởi động, vì vậy plaintext vẫn hiện diện trong source (không an toàn để triển khai); server so sánh hash khi đăng nhập. Hệ thống thực tế phải cấp thông tin riêng, không hard-code bí mật, lưu cấu hình an toàn và phân quyền theo khoa.
- Một kết nối xử lý tuần tự các yêu cầu; nhiều kết nối được phục vụ bằng thread riêng. Trường `id` dùng tương quan phản hồi, không thay thế xác thực.
- Khung JSON tối đa 1 MiB (1,048,576 byte); mặc định server giới hạn 1 MiB, timeout idle 30 giây và timeout nhận đủ khung 10 giây tính từ byte đầu tiên. Client mặc định chờ phản hồi 10 giây. Mọi độ dài tính theo byte, không phải số ký tự. Chọn UTF-8 và tên mẫu được lưu NFC.
- Demo thực hiện AUTH, LOOKUP, PING, QUIT; LIST_SEMESTER cũng được triển khai. Token được gửi thêm trong `params.token` cho LOOKUP/LIST_SEMESTER (không phải trường bắt buộc trong schema chung; thiếu/sai token trả 401).

## 2. Vì sao hệ thống cũ lỗi

| Nguyên nhân | Hiện tượng | Cơ chế kỹ thuật | Cách giao thức mới khắc phục |
|---|---|---|---|
| Ranh giới TCP | Bảng điểm bị cắt hoặc hai kết quả dính nhau | TCP là luồng byte; một `send` không tương ứng một `recv`, dữ liệu có thể chia/gộp tùy ý | Tiền tố độ dài cố định 4 byte; phía nhận lặp đến khi đủ header và payload |
| Encoding | Tiếng Việt lỗi dấu, dữ liệu cuối chuỗi hỏng | Hai phía chọn UTF-8/cp1258/Latin-1 khác nhau; cắt giữa ký tự đa byte; nhầm `len(str)` với byte length | Quy định UTF-8, mã hóa trước khi đo độ dài; giải mã nghiêm ngặt sau khi nhận đủ byte |
| Đồng thời | Trả nhầm điểm của sinh viên khác | Trạng thái/buffer dùng chung không khóa, truy vấn và phản hồi xen kẽ; client chậm giữ luồng xử lý | Buffer và trạng thái nằm trong handler kết nối; thread riêng; ghép phản hồi với `id` yêu cầu |
| Thiếu giới hạn | Có thể cấp phát quá nhiều bộ nhớ | Tin độ dài do client gửi mà không kiểm tra | Từ chối N > 1 MiB với 413, đóng kết nối |
| Thiếu timeout | Kết nối treo chiếm tài nguyên | `recv` chờ vô hạn khi peer không gửi đủ dữ liệu | Timeout không hoạt động 30 giây; khi đã bắt đầu khung, timeout nhận phần còn lại 10 giây |
| Thiếu mã trạng thái | Client không biết lỗi hay kết quả rỗng | Phản hồi văn bản tùy ý, không có schema ổn định | Trường `status`, `message`, `data` với mã quy ước |
| Thiếu xác thực/phân quyền | Người không được phép tra cứu dữ liệu | Không kiểm tra danh tính hoặc quyền theo phạm vi | AUTH cấp token; demo yêu cầu token cho LOOKUP; hệ thống thực tế cần phân quyền khoa (403) |

## 3. Định khung thông điệp

Mỗi thông điệp gồm 4 byte độ dài không dấu, big-endian (N), theo sau là đúng N byte payload JSON UTF-8. `N ≤ 1 MiB`; `N = 0` không hợp lệ với JSON. Độ dài chỉ payload, không tính 4 byte header.

```text
Byte offset:  0       1       2       3       4                 4+N
              +-------+-------+-------+-------+-----------------+
Khung:        |       N: uint32 big-endian     | JSON UTF-8      |
              +-------+-------+-------+-------+-----------------+
              <------ 4 byte -----------------><---- N byte ---->
```

## 4. Định dạng JSON

Yêu cầu: `{"version":1,"id":"<uuid/chuỗi>","cmd":"...","params":{...}}`. Server kiểm tra `version`, `id` (chuỗi không rỗng, tối đa 128 ký tự), `cmd` và `params` theo schema từng lệnh; trường phụ không bị từ chối trừ lệnh PING/QUIT.

Phản hồi: `{"version":1,"id":"<trùng id yêu cầu>","status":200,"message":"OK","data":{...}}`. `id` giúp đối chiếu đúng yêu cầu/phản hồi; client kiểm tra id khi nhận phản hồi. `LOOKUP`/`LIST_SEMESTER` nhận `token` bên trong `params` ngoài các tham số truy vấn.

## 5. Lệnh

- `AUTH` `{username, password}` → cấp token phiên ngẫu nhiên, gắn với kết nối hiện tại (token lưu trong biến cục bộ handler, mất khi kết nối đóng).
- `LOOKUP` `{mssv, token}` → bảng điểm đầy đủ: MSSV, tên, khoa, danh sách môn/tín chỉ/điểm, GPA. Cần AUTH; token phiên được truyền kèm.
- `LIST_SEMESTER` `{mssv, hocky, token}` (tùy chọn) → bảng điểm một học kỳ; cần AUTH; token phiên được truyền kèm.
- `PING` `{}` → kiểm tra server còn sống.
- `QUIT` `{}` → trả lời xong thì đóng kết nối nhẹ nhàng.

Trường `mssv`, `hocky`, `username`, `password` phải là chuỗi không rỗng. Thiếu/sai kiểu tham số trả 400; token thiếu hoặc sai trả 401.

GPA mẫu được nhập sẵn trong `data/grades.json`; server không tính lại từ điểm môn. Giá trị GPA hiện có dạng thang 4 (ví dụ 3.62), còn điểm từng môn lưu thang 10. Đây là dữ liệu giả để minh họa.

## 6. Mã trạng thái và hành vi kết nối

| Mã | Điều kiện | Kết nối sau phản hồi |
|---:|---|---|
| 200 | Thành công | Giữ, ngoại trừ QUIT thì đóng sau khi gửi |
| 400 | JSON/cú pháp/thiếu trường/sai kiểu/lệnh không biết | Giữ kết nối |
| 401 | Chưa AUTH hoặc thông tin đăng nhập/token không hợp lệ | Giữ kết nối |
| 403 | Danh tính hợp lệ nhưng không có quyền xem khoa/sinh viên | Giữ kết nối; **chưa cài đặt trong bản demo** |
| 404 | MSSV không tồn tại | Giữ kết nối |
| 408 | Hết thời gian chờ | Đóng kết nối |
| 413 | Khung vượt giới hạn | Đóng kết nối |
| 500 | Ngoại lệ xử lý yêu cầu không dự kiến | Giữ kết nối nếu gửi được phản hồi an toàn; lỗi khi gửi thì handler đóng; **đường timeout khi gửi 408 không chuyển thành 500** |
| 505 | Version không hỗ trợ | Giữ kết nối |

## 7. Lỗi và timeout

Server dùng timeout mặc định 30 giây khi chờ kết nối không hoạt động, và timeout nhận khung 10 giây tính từ byte đầu tiên của header đến khi nhận đủ header/payload. JSON sai trả 400 và giữ kết nối. Khung quá giới hạn trả 413 rồi đóng. Client ngắt giữa chừng được dọn dẹp, không làm chết server. Client demo có thử lại socket timeout tối đa 3 lần với backoff; thao tác gửi lại giữ nguyên `id`, nhưng server chưa có cache chống xử lý trùng. Trong ứng dụng thực tế cần cân nhắc timeout sau khi gửi yêu cầu: phản hồi có thể đã được xử lý nên chỉ retry khi chấp nhận tính idempotent và có cơ chế tương quan/deduplication.

## 8. Trình tự phiên

```text
Máy trạm                         Server
   | -------- TCP connect --------> |
   | -------- AUTH (id=A) --------> |
   | <------ 200 + token ---------- |
   | -- LOOKUP (id=B, mssv) ------> |
   | <------ 200 + bảng điểm ------ |
   | -------- QUIT (id=C) --------> |
   | <--------- 200 --------------- |
   | <-------- TCP close ---------- |
```

## 9. Ví dụ khung đầy đủ (có tiếng Việt)

Ví dụ payload phản hồi JSON UTF-8 không khoảng trắng: `{"version":1,"id":"x1","status":200,"message":"OK","data":{"name":"Nguyễn Ánh"}}`. Payload có 80 ký tự Unicode nhưng chiếm 83 byte UTF-8 vì `ễ` chiếm 3 byte (`E1 BB 85`) và `Á` chiếm 2 byte (`C3 81`). Vì vậy header ghi N=83 = `00 00 00 53`, không phải số ký tự 80.

Khung đầy đủ (4 byte header + 83 byte payload):

```text
00 00 00 53 7B 22 76 65 72 73 69 6F 6E 22 3A 31 2C 22 69 64 22 3A 22 78 31 22 2C 22 73 74 61 74 75 73 22 3A 32 30 30 2C 22 6D 65 73 73 61 67 65 22 3A 22 4F 4B 22 2C 22 64 61 74 61 22 3A 7B 22 6E 61 6D 65 22 3A 22 4E 67 75 79 E1 BB 85 6E 20 C3 81 6E 68 22 7D 7D
```

Độ dài payload được tính sau khi encode UTF-8 (`len(payload_bytes)`); không dùng độ dài chuỗi Unicode.
