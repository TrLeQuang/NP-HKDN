# BÁO CÁO KIỂM THỬ & NHẬT KÝ RÀ SOÁT AI — HỆ THỐNG TRA CỨU ĐIỂM (SGLP/1.0)

## 1. Kết quả chạy bộ kiểm thử tự động (`test_suite.py`)

- **Lệnh thực thi:** `python -m unittest -v 1_HeThong_TraCuu_Diem\test_suite.py`
- **Môi trường:** Python 3.14.5 trên Windows (`127.0.0.1`, cổng ephemeral `port=0`, `max_frame_size=65536`, `client_timeout=5.0s`)
- **Tổng kết:** **16/16 ca kiểm thử ĐẠT (`OK`)** trong **0.629 giây**.

| STT | Tên ca kiểm thử | Nhóm ca | Kết quả | Nội dung kiểm chứng thực tế |
| :-: | :--- | :--- | :---: | :--- |
| 1 | `test_01_ping_success` | Hợp lệ | OK | Lệnh `PING` trả mã `200 OK`, `pong: true` và `server_time`. |
| 2 | `test_02_get_grades_long_transcript_utf8_over_4kb` | Hợp lệ + Payload lớn | OK | `GET_GRADES` cho `sv2024001` trả đủ 10 môn dài (> 4096 bytes), `total_credits = 32`, giữ nguyên dấu tiếng Việt. |
| 3 | `test_03_get_grades_filter_by_semester` | Hợp lệ | OK | Lọc `HK2-2024-2025` của `SV2024001` trả chính xác 4 học phần. |
| 4 | `test_04_search_vietnamese_diacritics` | Hợp lệ + UTF-8 | OK | Tìm `"Ngọc Ánh"` ra `SV2024002`; từ khóa không khớp trả `count = 0`, mã `200`. |
| 5 | `test_05_get_grades_not_found_404` | Lỗi nghiệp vụ | OK | MSSV không tồn tại (`SV9999999`) và học kỳ không có môn trả `404 Not Found`. |
| 6 | `test_06_tcp_fragmentation_single_byte_and_utf8_split` | Biên mạng | OK | Gửi từng **1 byte** liên tiếp (cắt ngang header `!I` và ký tự UTF-8 3-byte), `recv_exact()` ghép đủ khung và trả `200`. |
| 7 | `test_07_tcp_coalescing_multiple_frames_in_one_send` | Biên mạng | OK | Gộp 3 khung (`PING`, `GET_GRADES`, `QUIT`) vào một lần `sendall()`, Server tách đúng 3 phản hồi theo thứ tự. |
| 8 | `test_08_invalid_json_and_non_object_payload` | Lỗi định dạng | OK | JSON hỏng cú pháp và JSON Array trả `400 Bad Request`. |
| 9 | `test_09_invalid_utf8_bytes` | Lỗi mã hóa | OK | Chuỗi byte `\xff\xfe\xfd` không hợp lệ UTF-8 trả `400` thay vì làm sập thread Server. |
| 10 | `test_10_missing_params_and_unknown_action` | Lỗi tham số | OK | Thiếu `student_id`, `action` lạ (`DROP_TABLE`), `params` sai kiểu trả `400`. |
| 11 | `test_11_oversized_frame_rejected_413` | Bảo mật / Giới hạn | OK | Header khai báo `10 MB` (> `65536` bytes) bị từ chối ngay với `413 Payload Too Large` và đóng kết nối. |
| 12 | `test_12_zero_length_frame_rejected_400` | Biên | OK | Khung rỗng `length = 0` bị từ chối với mã `400` và đóng socket. |
| 13 | `test_13_abrupt_disconnect_mid_frame` | Lỗi mạng | OK | Đứt kết nối giữa khung (báo 200 byte, gửi 10 byte rồi đóng) không làm sập Server; client sau vẫn `PING` được `200`. |
| 14 | `test_14_request_timeout_408` | Timeout | OK | Client gửi 2/4 byte header rồi im lặng vượt `client_timeout=0.35s` -> nhận `408 Request Timeout` và Server đóng kết nối. |
| 15 | `test_15_quit_closes_connection_cleanly` | Hợp lệ | OK | `QUIT` trả `200`, `closed: true`, và `sock.recv(1024)` kế tiếp nhận EOF (`b""`). |
| 16 | `test_16_concurrent_multithreaded_clients` | Đa luồng | OK | 12 luồng Client chạy đồng thời qua `threading.Barrier`, mỗi luồng 4 truy vấn -> không lỗi, không lẫn dữ liệu giữa các MSSV. |

### Kiểm thử đầu cuối qua CLI (`server.py` & `client.py`)
- Chạy `python 1_HeThong_TraCuu_Diem\server.py --host 127.0.0.1 --port 9000` và `python 1_HeThong_TraCuu_Diem\client.py --host 127.0.0.1 --port 9000 --action get_grades --student-id SV2024001`.
- Kết quả thực tế: Client hiển thị đầy đủ 10 môn học tiếng Việt có dấu của `Nguyễn Trần Minh Khôi (SV2024001)`, `32 tín chỉ`, `GPA(10): 8.91 | GPA(4): 3.85`.

---

## 2. Đánh giá năng lực sinh mã của AI: Ca kiểm thử AI sinh đúng vs. Ca AI dễ hiểu sai đặc tả

### A. Các ca kiểm thử AI sinh đúng và bám sát đặc tả
1. **Ca tra cứu hợp lệ & không tìm thấy (`200 OK` / `404 Not Found`):** AI tạo chuẩn cấu trúc JSON `GET_GRADES`, kiểm tra đúng các trường `full_name`, `courses`, `summary`, và mã `404` khi MSSV không tồn tại.
2. **Ca lỗi định dạng JSON & tham số (`400 Bad Request`):** AI sinh đầy đủ các payload hỏng cú pháp, thiếu `student_id`, hoặc sai tên `action`.
3. **Ca kiểm thử đa luồng (`threading.Barrier`):** AI viết tốt kịch bản nhiều Client chạy song song, đối chiếu kết quả từng luồng với dữ liệu kỳ vọng để phát hiện lỗi race condition/dữ liệu chéo.

### B. 3 ca kiểm thử điển hình AI thường hiểu sai đặc tả (cần kỹ sư phản biện & sửa lại)
1. **AI kiểm thử đóng khung bằng ký tự xuống dòng `\n` thay vì 4-byte Length-Prefix (`!I`):**
   - *Biểu hiện sai:* Ở các lần nhắc đầu, AI thường viết test gửi `sock.sendall(b'{"action":"GET_GRADES"}\n')` hoặc tách phản hồi bằng `.split("\n")`, đi ngược hoàn toàn với đặc tả `SGLP/1.0` dùng `[4-byte !I] + [UTF-8 JSON]`.
   - *Cách khắc phục:* Phải đóng gói thủ công bằng `struct.pack("!I", len(payload_bytes))` và viết ca `test_06_tcp_fragmentation_single_byte_and_utf8_split` gửi từng **1 byte** để kiểm chứng thực sự `recv_exact()`.
2. **AI gửi thiếu header độ dài (hoặc cắt ngang payload) nhưng Server/Test thiếu `timeout` -> treo vĩnh viễn:**
   - *Biểu hiện sai:* Khi viết test gửi khung thiếu byte mà không bật `socket.settimeout()` ở phía Server, luồng xử lý của Server bị block mãi tại `sock.recv()`, khiến `tearDownClass` không dừng được hoặc trả sai kỳ vọng thay vì `408 Request Timeout`.
   - *Cách khắc phục:* Đặt `client_sock.settimeout(self.client_timeout)` phía Server, bắt `socket.timeout` để gửi đúng mã `408 Request Timeout` rồi đóng socket, và kiểm chứng bằng `test_14_request_timeout_408`.
3. **AI tính độ dài khung bằng `len(json_str)` thay vì `len(json_str.encode("utf-8"))`:**
   - *Biểu hiện sai:* Với chuỗi tiếng Việt có dấu (như `"Nguyễn Trần Minh Khôi"`), `len(str)` nhỏ hơn số byte UTF-8 thực tế. Nếu dùng `len(str)` để tạo header `!I`, Server sẽ chỉ đọc thiếu phần đuôi JSON và ném `JSONDecodeError`.
   - *Cách khắc phục:* Luôn `.encode("utf-8")` trước rồi mới lấy `len(payload_bytes)` để đóng gói header `!I`.
