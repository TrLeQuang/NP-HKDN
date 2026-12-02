# Báo cáo kiểm thử

## Môi trường

- Hệ điều hành: Windows 11 Pro (x64)
- Python thực tế từ output: Python 3.14 (`Python314`); code dùng thư viện chuẩn, cú pháp tương thích Python 3.10+.
- Chạy từ thư mục `case_study_ch2/` bằng `python -m unittest -v`.
- Test tích hợp khởi chạy server thật trên cổng TCP ngẫu nhiên; timeout test cấu hình 1.2 giây để rút ngắn thời gian.

## Kết quả từng ca

Bảng dưới phản ánh bộ test hiện tại sau rà soát (23 test). Lần chạy lịch sử 20 test ban đầu được giữ riêng phía dưới.

| Mã ca | Mục tiêu | Bước thực hiện | Kết quả mong đợi | Kết quả thực tế | Pass/Fail |
|---|---|---|---|---|---|
| TC01 | LOOKUP hợp lệ | AUTH rồi tra SV001 | 200 và đúng MSSV | 200, SV001 | Pass |
| TC02 | MSSV không có | AUTH rồi tra NOPE | 404 | 404 | Pass |
| TC03 | Thiếu MSSV | LOOKUP chỉ có token | 400 | 400 | Pass |
| TC04 | JSON hỏng, kết nối dùng tiếp | Gửi `{not-json`, sau đó PING cùng socket | 400 rồi PING 200 | 400 rồi 200 | Pass |
| TC05 | JSON object sai kiểu/lệnh không biết | Gửi WHATEVER và JSON array `[]`, sau đó PING | 400 cho cả hai và kết nối tiếp tục | Cả hai 400; PING 200 | Pass |
| TC06 | Version sai | Gửi version 9 | 505 | 505 | Pass |
| TC07 | Payload điểm >64 KiB | Tra SV007 có 700 môn | Toàn bộ nội dung nhận đủ, >64 KiB | 700 môn; JSON data >64 KiB | Pass |
| TC08 | Unicode tiếng Việt NFC | Tra SV001 | Tên giữ đúng từng ký tự và NFC | `Nguyễn Thị Ánh`, NFC | Pass |
| TC09 | Phân mảnh khung | Gửi từng byte của khung PING | Nhận phản hồi đúng id | Nhận id `split` | Pass |
| TC10 | Hai khung liền nhau | Gửi hai PING trong một lần send | Nhận hai phản hồi đúng thứ tự/id | Nhận `one`, `two` | Pass |
| TC11 | Kích thước vượt giới hạn | Gửi header 1 MiB + 1 | 413 rồi đóng | 413, EOF | Pass |
| TC12 | N=0 | Gửi header độ dài 0 | 400, giữ kết nối (lựa chọn demo) | 400, PING tiếp theo 200 | Pass |
| TC13 | Ngắt giữa khung | Gửi header 100 byte và `half`, đóng; client khác PING | Server không chết; client sau 200 | PING 200 | Pass |
| TC14 | Idle timeout | Không gửi dữ liệu quá timeout test | 408 rồi đóng | 408, EOF | Pass |
| TC15 | 20 client đồng thời | 20 kết nối AUTH và tra MSSV riêng | id/MSSV không bị trộn | 20/20 đúng | Pass |
| TC16 | Chưa AUTH | LOOKUP với token rỗng | 401 | 401 | Pass |
| TC17 | Sai mật khẩu | AUTH sai password | 401 | 401 | Pass |
| TC18 | Payload không UTF-8 | Gửi `FF FE` | 400, giữ kết nối theo giao thức | Đã quan sát 400; test chưa kiểm tra kết nối còn dùng được | Pass phần status; thiếu assert giữ kết nối |
| TC19 | Thiếu token | LOOKUP thiếu token | 401 theo quy ước demo | 401 | Pass |
| TC20 | Header nhận dở và ngắt giữa header | Gửi 2/4 byte header, chờ timeout; kết nối khác ngắt sau 2 byte rồi client thứ ba PING | Timeout 408/đóng; server tiếp tục phục vụ | 408, EOF; PING client khác 200 | Pass |
| TC21 | Token sai | AUTH hợp lệ rồi gửi LOOKUP token không đúng | 401 | 401 | Pass |
| TC22 | MSSV sai kiểu | AUTH hợp lệ rồi gửi MSSV số nguyên | 400 | 400 | Pass |
| TC23 | QUIT | Gửi QUIT | 200 rồi đóng | 200, EOF | Pass |

## Lỗi phát hiện và sửa trong quá trình kiểm thử

1. **Hai ca Fail ban đầu → fixture concurrency chỉ có SV001–SV007, nên các client SV008 trở lên nhận đúng 404; ca payload dài cũng gán 700 môn cho SV006 trong khi test tra SV007.** Nguyên nhân là lệch chỉ số và fixture chưa tạo đủ MSSV. **Cách sửa:** fixture riêng tạo SV001–SV020 và gán 700 môn cho SV007. Chạy lại: cả 20 ca Pass.
2. **Traceback khi teardown trên Windows (`WinError 10038`) →** đóng listener trong khi `accept()` đang chờ làm OSError thoát khỏi vòng server. **Cách sửa:** nếu OSError xuất hiện sau `stop_event`, kết thúc vòng accept bình thường. Lần chạy cuối không còn traceback.
3. `python -m unittest -v` chạy từ thư mục cha trả `Ran 0 tests` (lệnh discovery mặc định không tìm package con). Đã xác định cách chạy đúng là từ thư mục sản phẩm như hướng dẫn README; không coi lần chạy ở thư mục cha là kết quả kiểm thử.
4. Test thêm JSON array `[]` phát hiện handler đã gửi 400 nhưng sau đó gọi `.get()` trên list khi ghi log, tạo ngoại lệ thứ hai và phản hồi thừa 500. **Sửa `src/server.py:98`:** chỉ đọc `request.get("cmd")` khi request là dict; với JSON top-level không phải object, log cmd là `?`, chỉ trả một 400 và giữ kết nối.

## Output thật của bộ test ban đầu (trước rà soát)

Phần này lưu lại lần chạy 20 test trước khi thêm các ca rà soát; kết quả cập nhật 23 test ở mục “Rà soát trước khi nộp”. Lệnh chạy trong thư mục `case_study_ch2/`: `python -m unittest -v`

```text
test_01_lookup_valid (tests.test_protocol.ServerTests.test_01_lookup_valid) ... ok
test_02_missing_student (tests.test_protocol.ServerTests.test_02_missing_student) ... ok
test_03_missing_mssv (tests.test_protocol.ServerTests.test_03_missing_mssv) ... ok
test_04_malformed_json_keeps_connection (tests.test_protocol.ServerTests.test_04_malformed_json_keeps_connection) ... ok
test_05_unknown_command (tests.test_protocol.ServerTests.test_05_unknown_command) ... ok
test_06_wrong_version (tests.test_protocol.ServerTests.test_06_wrong_version) ... ok
test_07_long_grade_over_64kb (tests.test_protocol.ServerTests.test_07_long_grade_over_64kb) ... ok
test_08_vietnamese_nfc (tests.test_protocol.ServerTests.test_08_vietnamese_nfc) ... ok
test_09_frame_split_byte_by_byte (tests.test_protocol.ServerTests.test_09_frame_split_byte_by_byte) ... ok
test_10_two_frames_coalesced (tests.test_protocol.ServerTests.test_10_two_frames_coalesced) ... ok
test_11_too_large_closes (tests.test_protocol.ServerTests.test_11_too_large_closes) ... ok
test_12_zero_length_frame (tests.test_protocol.ServerTests.test_12_zero_length_frame) ... ok
test_13_midframe_disconnect_server_alive (tests.test_protocol.ServerTests.test_13_midframe_disconnect_server_alive) ... ok
test_14_idle_timeout_408_and_close (tests.test_protocol.ServerTests.test_14_idle_timeout_408_and_close) ... ok
test_15_twenty_concurrent_clients (tests.test_protocol.ServerTests.test_15_twenty_concurrent_clients) ... ok
test_16_lookup_without_auth (tests.test_protocol.ServerTests.test_16_lookup_without_auth) ... ok
test_17_wrong_password (tests.test_protocol.ServerTests.test_17_wrong_password) ... ok
test_18_invalid_utf8 (tests.test_protocol.ServerTests.test_18_invalid_utf8) ... ok
test_19_lookup_missing_token_validation (tests.test_protocol.ServerTests.test_19_lookup_missing_token_validation) ... ok
test_20_quit_closes_after_response (tests.test_protocol.ServerTests.test_20_quit_closes_after_response) ... ok

----------------------------------------------------------------------
Ran 20 tests in 6.486s

OK
```

## Tự rà soát checklist

- [x] `recv_exact` lặp cho đến khi đủ byte; phát hiện peer đóng giữa chừng.
- [x] Kiểm tra N=0 và giới hạn kích thước trước khi đọc payload.
- [x] Handler luôn đóng socket trong `finally`; lỗi một client không làm chết server.
- [x] Dữ liệu chỉ đọc; trạng thái xác thực/token nằm riêng trong handler của từng kết nối.
- [x] UTF-8 được dùng khi encode/decode ở hai phía; độ dài tính trên bytes.
- [x] `sendall` bảo đảm gửi hết buffer phía ứng dụng.
- [x] Có log địa chỉ client, lệnh, status; không ghi mật khẩu/token.
- [x] Timeout sau khi nhận header khung: server áp dụng timeout riêng 10 giây; timeout idle theo `--timeout` mặc định 30 giây. Test timeout idle dùng 1.2 giây.
- [ ] Giới hạn số thread/rate-limit và audit log đầy đủ chưa triển khai.
- [ ] Phân quyền theo khoa (403) chưa triển khai; TLS chưa bật trong demo.

**Kết luận trước rà soát:** 20/20 ca kiểm thử tự động Pass trong lần chạy ban đầu được ghi phía trên. Các mục chưa triển khai được nêu rõ; không dùng demo cho dữ liệu thật hoặc mạng không tin cậy.

## Rà soát trước khi nộp

### Lỗi/điểm lệch tìm thấy và thay đổi

- `src/framing.py:20–57`: trước đó deadline 10 giây chỉ được đặt sau khi đọc đủ header, khiến client gửi dở header vẫn có thể chiếm socket theo timeout idle. Sửa để bắt đầu deadline ngay sau byte đầu tiên và dùng chung deadline cho phần header/payload.
- `src/server.py:98`: JSON top-level hợp lệ nhưng không phải object (ví dụ `[]`) đã được gửi 400 rồi phần logging gọi `.get()` trên list, có thể phát sinh phản hồi lỗi thứ hai. Sửa guard `isinstance(request, dict)`; `tests/test_protocol.py:99–104` kiểm tra hai phản hồi lỗi và PING sau đó.
- `tests/test_protocol.py:198–219`: thêm ca timeout/ngắt header, token không hợp lệ và MSSV sai kiểu; test 05 cũng mở rộng để kiểm tra JSON array.
- `docs/dac_ta_giao_thuc.md:6–9,37–69,85–98`: ghi rõ 403 chưa cài, schema token, GPA thang 4 nhập sẵn, timeout thực tế, mật khẩu demo có literal trong source và ví dụ hex UTF-8 đã xác minh.
- `README.md:33,59–72` và `.gitignore`, `docs/anh/.gitkeep`: sửa số lượng test, cập nhật cấu trúc, thêm mục hạn chế/minh chứng và ignore patterns.

### Mã trạng thái, tài liệu và code

| Mã | Tài liệu nói | Code làm | Khớp/Lệch |
|---:|---|---|---|
| 200 | Thành công, giữ kết nối; QUIT đóng sau phản hồi | Handler gửi phản hồi rồi tiếp tục; QUIT gửi xong thì `break`, finally đóng socket | Khớp |
| 400 | JSON/cú pháp/thiếu trường/sai kiểu/lệnh lạ; giữ kết nối | Schema trả 400 rồi tiếp tục; JSON/UTF-8 hỏng trả 400 rồi vòng đọc tiếp; N=0 trả 400 rồi tiếp tục | Khớp |
| 401 | Chưa AUTH hoặc credentials/token sai; giữ | AUTH sai hoặc tra cứu thiếu/sai token trả 401; handler tiếp tục | Khớp |
| 403 | Danh tính hợp lệ nhưng không có quyền xem; giữ | Hằng số có trong `protocol.py` nhưng không có nhánh thực thi server | Lệch; chưa cài đặt trong bản demo (đã ghi rõ ở đặc tả) |
| 404 | MSSV không tồn tại; giữ | Sau xác thực/token hợp lệ, MSSV không có trong map trả 404, tiếp tục | Khớp |
| 408 | Hết timeout; đóng | Timeout nhận header/payload được đổi về timeout gửi, thử trả 408 rồi thoát handler; socket đóng ở finally. Nếu gửi phản hồi thất bại vẫn đóng | Khớp, trừ trường hợp socket đã hỏng không thể gửi 408 |
| 413 | Khung lớn hơn giới hạn; đóng | Header N > max_size trả 413 rồi break; handler finally đóng | Khớp |
| 500 | Lỗi không dự kiến; giữ nếu gửi được phản hồi, nếu lỗi socket thì đóng | Ngoại lệ khi xử lý yêu cầu thử gửi 500 rồi tiếp tục; nếu gửi thất bại thì break/đóng. Ngoại lệ ở lớp handler ngoài chỉ log rồi finally đóng | Khớp về nguyên tắc; lỗi xảy ra ngoài khối xử lý yêu cầu không đảm bảo gửi được 500 |
| 505 | Version không hỗ trợ; giữ | validate trả 505, phản hồi rồi tiếp tục | Khớp |

**Các điểm đối chiếu khác:**
- Ví dụ hex ở `docs/dac_ta_giao_thuc.md` mục 9 đã được đối chiếu bằng PowerShell: payload 80 ký tự, 83 byte UTF-8; header `00 00 00 53`; toàn bộ hex khớp byte thực tế, gồm `E1 BB 85` cho `ễ` và `C3 81` cho `Á`.
- Lệnh AUTH, LOOKUP, LIST_SEMESTER, PING, QUIT đều có schema/nhánh trong code. `LOOKUP` và `LIST_SEMESTER` nhận `token` thêm trong `params`; thiếu/sai token trả 401. Đặc tả đã được cập nhật để ghi rõ.
- Request top-level là `version`, `id`, `cmd`, `params`; response là `version`, `id`, `status`, `message`, `data`. Code cho phép trường phụ ở phần lớn lệnh, nhưng PING/QUIT từ chối params không rỗng.
- Max payload nhận ở server mặc định 1 MiB; CLI không cho `--max-size` vượt 1 MiB. N=0 được chọn trả 400 và giữ kết nối. **Lệch còn lại:** giới hạn được kiểm tra trên khung đến, nhưng `_reply` không kiểm tra độ dài phản hồi đi; dữ liệu mẫu hiện tại dưới 1 MiB (file JSON 158,058 byte), song file dữ liệu khác có thể tạo response quá giới hạn. Client từ chối response trên 1 MiB.
- Timeout server mặc định: idle 30 giây (`--timeout`), nhận đủ header + payload 10 giây từ byte đầu tiên của khung; client mặc định timeout 10 giây. Test dùng idle 1.2 giây và frame timeout 0.2 giây để rút ngắn.
- `data/grades.json` có 6 sinh viên, ID `SV001`–`SV006`, tổng cộng 711 môn; một sinh viên có 700 môn. `gpa` là số nhập sẵn, server chỉ trả lại chứ không tính. Giá trị khoảng 2.94–3.85 là **thang 4**; điểm từng môn là thang 10. File JSON được đọc/parse bằng Python; không thấy trường email/địa chỉ/số điện thoại. Tên và MSSV là dữ liệu mẫu theo dự án nhưng nhóm cần xác nhận không đại diện người thật trước khi push.

### Checklist code (đã đối chiếu dòng nguồn)

- `framing.py`: **Có**, `recv_exact` lặp đến đủ byte và ném `ConnectionClosed` khi `recv` trả `b""` (dòng 20–31); `recv_msg` đọc header rồi kiểm tra size trước khi gọi đọc payload (dòng 45–57), không cấp phát buffer theo N trước kiểm tra. Dùng `sendall` (dòng 39).
- Đóng socket: server handler **Có** `finally: conn.close()` (server.py dòng 148–149); listener đóng trong finally sau khi bind/listen thành công (server.py dòng 52–54). Client **Có đóng qua context manager** `with socket.create_connection(...)` (client.py dòng 52), không có finally viết tường minh. Nếu lỗi bind/listen trước khi vào try của server, finally listener chưa được thiết lập.
- Bắt ngoại lệ handler: **Có** catch `Exception` ở handler (server.py dòng 139–145), và lỗi một client không thoát vòng accept; lỗi từ các lần `Thread.start()`/accept ngoài handler vẫn có thể dừng server.
- Timeout: **Có**, server gọi `settimeout` (server.py dòng 70) và framing giới hạn tổng thời gian của header + payload bằng deadline (framing.py dòng 22–29, 48–57). Timeout bị bắt, thử gửi 408 rồi handler kết thúc (server.py dòng 73–84). Ca partial-header mới được thêm kiểm chứng hành vi này.
- Thread-safety: không có Lock. Token không nằm trong danh sách dùng chung mà là biến cục bộ từng handler (server.py dòng 65–66); map điểm được nạp lúc khởi động và chỉ đọc (dòng 29–30, 117). Với mô hình hiện tại không có ghi đồng thời cần khóa; mọi thay đổi dữ liệu runtime cần đồng bộ.
- Encoding/độ dài: **Có**, `send_msg` dùng `len(payload)` với payload `bytes` (framing.py dòng 33–42); serialize UTF-8 ở protocol.py dòng 65–67; server decode UTF-8 (server.py dòng 88); client encode/decode UTF-8 và tính `len(payload)` (client.py dòng 17–25).
- Mật khẩu mẫu: chuỗi plaintext `b"demo123"` có trong mã để tính hash lúc khởi động (server.py dòng 21), ngoài ra có trong README, đặc tả, test và hướng dẫn demo. Đây là plaintext trong repository, dù server chỉ so sánh hash khi login. README ghi rõ chỉ dùng demo, không dùng production; cần bỏ hard-code trước khi triển khai thật. Đặc tả đã chỉnh để mô tả trung thực việc này.
- Số thread **không giới hạn**: mỗi accept tạo daemon thread mới (server.py dòng 51). Rủi ro cạn thread/memory/file descriptor khi nhiều kết nối hoặc kết nối chậm. Đề xuất trước khi áp dụng: giới hạn 64 kết nối đồng thời bằng semaphore/thread pool và xác định chính sách từ chối khi đầy; chưa sửa vì cần chốt hành vi overload.

### Chất lượng và độ ổn định test

Các test có assert tương đối yếu/không kiểm tra toàn nội dung: TC02, TC06, TC17, TC18 chỉ kiểm status; TC05 kiểm status của cả hai yêu cầu và kết nối tiếp tục nhưng không kiểm chi tiết message; TC09 chỉ kiểm id; TC01 chỉ kiểm status + MSSV; TC07 kiểm số môn và tổng kích thước, không so toàn bộ từng môn; TC13 chỉ chứng minh client khác PING được sau khi peer ngắt, không quan sát trực tiếp trạng thái thread accept. TC18 chưa xác nhận giữ kết nối dù giao thức yêu cầu. Các assert này vẫn xác nhận điều kiện chính nhưng chưa bao phủ toàn bộ response/data.

Đã bổ sung 3 test: timeout khi header mới nhận 2 byte; client ngắt sau 2 byte header rồi xác minh client khác vẫn dùng được; token sai trả 401; MSSV sai kiểu trả 400 (test partial-header timeout/disconnect gộp hai tình huống trong cùng một ca). Còn có thể bổ sung sau (chưa thêm): kiểm tra đầy đủ từng môn/học kỳ trong bảng dài; xác minh cùng socket vẫn dùng được sau payload UTF-8 sai.

Ba lần chạy liên tiếp tại thư mục dự án bằng `python -m unittest -v`. Output test cuối cùng được dán bên dưới; chỉ có dòng banner `===== RUN n =====` do PowerShell thêm đã bỏ.

```text
RUN 1:
test_01_lookup_valid (tests.test_protocol.ServerTests.test_01_lookup_valid) ... ok
test_02_missing_student (tests.test_protocol.ServerTests.test_02_missing_student) ... ok
test_03_missing_mssv (tests.test_protocol.ServerTests.test_03_missing_mssv) ... ok
test_04_malformed_json_keeps_connection (tests.test_protocol.ServerTests.test_04_malformed_json_keeps_connection) ... ok
test_05_unknown_command (tests.test_protocol.ServerTests.test_05_unknown_command) ... ok
test_06_wrong_version (tests.test_protocol.ServerTests.test_06_wrong_version) ... ok
test_07_long_grade_over_64kb (tests.test_protocol.ServerTests.test_07_long_grade_over_64kb) ... ok
test_08_vietnamese_nfc (tests.test_protocol.ServerTests.test_08_vietnamese_nfc) ... ok
test_09_frame_split_byte_by_byte (tests.test_protocol.ServerTests.test_09_frame_split_byte_by_byte) ... ok
test_10_two_frames_coalesced (tests.test_protocol.ServerTests.test_10_two_frames_coalesced) ... ok
test_11_too_large_closes (tests.test_protocol.ServerTests.test_11_too_large_closes) ... ok
test_12_zero_length_frame (tests.test_protocol.ServerTests.test_12_zero_length_frame) ... ok
test_13_midframe_disconnect_server_alive (tests.test_protocol.ServerTests.test_13_midframe_disconnect_server_alive) ... ok
test_14_idle_timeout_408_and_close (tests.test_protocol.ServerTests.test_14_idle_timeout_408_and_close) ... ok
test_15_twenty_concurrent_clients (tests.test_protocol.ServerTests.test_15_twenty_concurrent_clients) ... ok
test_16_lookup_without_auth (tests.test_protocol.ServerTests.test_16_lookup_without_auth) ... ok
test_17_wrong_password (tests.test_protocol.ServerTests.test_17_wrong_password) ... ok
test_18_invalid_utf8 (tests.test_protocol.ServerTests.test_18_invalid_utf8) ... ok
test_19_lookup_missing_token_validation (tests.test_protocol.ServerTests.test_19_lookup_missing_token_validation) ... ok
test_20_partial_header_timeout_and_disconnect (tests.test_protocol.ServerTests.test_20_partial_header_timeout_and_disconnect) ... ok
test_21_invalid_token_returns_401 (tests.test_protocol.ServerTests.test_21_invalid_token_returns_401) ... ok
test_22_non_string_mssv_returns_400 (tests.test_protocol.ServerTests.test_22_non_string_mssv_returns_400) ... ok
test_23_quit_closes_after_response (tests.test_protocol.ServerTests.test_23_quit_closes_after_response) ... ok

----------------------------------------------------------------------
Ran 23 tests in 6.338s
OK

RUN 2:
test_01_lookup_valid (tests.test_protocol.ServerTests.test_01_lookup_valid) ... ok
test_02_missing_student (tests.test_protocol.ServerTests.test_02_missing_student) ... ok
test_03_missing_mssv (tests.test_protocol.ServerTests.test_03_missing_mssv) ... ok
test_04_malformed_json_keeps_connection (tests.test_protocol.ServerTests.test_04_malformed_json_keeps_connection) ... ok
test_05_unknown_command (tests.test_protocol.ServerTests.test_05_unknown_command) ... ok
test_06_wrong_version (tests.test_protocol.ServerTests.test_06_wrong_version) ... ok
test_07_long_grade_over_64kb (tests.test_protocol.ServerTests.test_07_long_grade_over_64kb) ... ok
test_08_vietnamese_nfc (tests.test_protocol.ServerTests.test_08_vietnamese_nfc) ... ok
test_09_frame_split_byte_by_byte (tests.test_protocol.ServerTests.test_09_frame_split_byte_by_byte) ... ok
test_10_two_frames_coalesced (tests.test_protocol.ServerTests.test_10_two_frames_coalesced) ... ok
test_11_too_large_closes (tests.test_protocol.ServerTests.test_11_too_large_closes) ... ok
test_12_zero_length_frame (tests.test_protocol.ServerTests.test_12_zero_length_frame) ... ok
test_13_midframe_disconnect_server_alive (tests.test_protocol.ServerTests.test_13_midframe_disconnect_server_alive) ... ok
test_14_idle_timeout_408_and_close (tests.test_protocol.ServerTests.test_14_idle_timeout_408_and_close) ... ok
test_15_twenty_concurrent_clients (tests.test_protocol.ServerTests.test_15_twenty_concurrent_clients) ... ok
test_16_lookup_without_auth (tests.test_protocol.ServerTests.test_16_lookup_without_auth) ... ok
test_17_wrong_password (tests.test_protocol.ServerTests.test_17_wrong_password) ... ok
test_18_invalid_utf8 (tests.test_protocol.ServerTests.test_18_invalid_utf8) ... ok
test_19_lookup_missing_token_validation (tests.test_protocol.ServerTests.test_19_lookup_missing_token_validation) ... ok
test_20_partial_header_timeout_and_disconnect (tests.test_protocol.ServerTests.test_20_partial_header_timeout_and_disconnect) ... ok
test_21_invalid_token_returns_401 (tests.test_protocol.ServerTests.test_21_invalid_token_returns_401) ... ok
test_22_non_string_mssv_returns_400 (tests.test_protocol.ServerTests.test_22_non_string_mssv_returns_400) ... ok
test_23_quit_closes_after_response (tests.test_protocol.ServerTests.test_23_quit_closes_after_response) ... ok

----------------------------------------------------------------------
Ran 23 tests in 7.231s
OK

RUN 3:
test_01_lookup_valid (tests.test_protocol.ServerTests.test_01_lookup_valid) ... ok
test_02_missing_student (tests.test_protocol.ServerTests.test_02_missing_student) ... ok
test_03_missing_mssv (tests.test_protocol.ServerTests.test_03_missing_mssv) ... ok
test_04_malformed_json_keeps_connection (tests.test_protocol.ServerTests.test_04_malformed_json_keeps_connection) ... ok
test_05_unknown_command (tests.test_protocol.ServerTests.test_05_unknown_command) ... ok
test_06_wrong_version (tests.test_protocol.ServerTests.test_06_wrong_version) ... ok
test_07_long_grade_over_64kb (tests.test_protocol.ServerTests.test_07_long_grade_over_64kb) ... ok
test_08_vietnamese_nfc (tests.test_protocol.ServerTests.test_08_vietnamese_nfc) ... ok
test_09_frame_split_byte_by_byte (tests.test_protocol.ServerTests.test_09_frame_split_byte_by_byte) ... ok
test_10_two_frames_coalesced (tests.test_protocol.ServerTests.test_10_two_frames_coalesced) ... ok
test_11_too_large_closes (tests.test_protocol.ServerTests.test_11_too_large_closes) ... ok
test_12_zero_length_frame (tests.test_protocol.ServerTests.test_12_zero_length_frame) ... ok
test_13_midframe_disconnect_server_alive (tests.test_protocol.ServerTests.test_13_midframe_disconnect_server_alive) ... ok
test_14_idle_timeout_408_and_close (tests.test_protocol.ServerTests.test_14_idle_timeout_408_and_close) ... ok
test_15_twenty_concurrent_clients (tests.test_protocol.ServerTests.test_15_twenty_concurrent_clients) ... ok
test_16_lookup_without_auth (tests.test_protocol.ServerTests.test_16_lookup_without_auth) ... ok
test_17_wrong_password (tests.test_protocol.ServerTests.test_17_wrong_password) ... ok
test_18_invalid_utf8 (tests.test_protocol.ServerTests.test_18_invalid_utf8) ... ok
test_19_lookup_missing_token_validation (tests.test_protocol.ServerTests.test_19_lookup_missing_token_validation) ... ok
test_20_partial_header_timeout_and_disconnect (tests.test_protocol.ServerTests.test_20_partial_header_timeout_and_disconnect) ... ok
test_21_invalid_token_returns_401 (tests.test_protocol.ServerTests.test_21_invalid_token_returns_401) ... ok
test_22_non_string_mssv_returns_400 (tests.test_protocol.ServerTests.test_22_non_string_mssv_returns_400) ... ok
test_23_quit_closes_after_response (tests.test_protocol.ServerTests.test_23_quit_closes_after_response) ... ok

----------------------------------------------------------------------
Ran 23 tests in 5.492s
OK
```

Mỗi lần: 23 test chạy, 23 pass, 0 fail. TC14 idle timeout, TC20 partial-header timeout/disconnect và TC15 20 client đồng thời đều pass cả ba lần. Lần chạy ba lần cuối diễn ra sau khi sửa nhánh log cho JSON array sai kiểu; TC05 cũng đã được mở rộng để kiểm tra trường hợp đó.

### Chuẩn bị Git và dữ liệu

- Đã tạo `.gitignore` cho `__pycache__/`, `*.pyc`, `.venv/`, `.vscode/`, `*.log`, `.DS_Store`; tạo `docs/anh/.gitkeep` và thêm liên kết `docs/anh/` trong README.
- `git rev-parse --is-inside-work-tree` chạy tại `D:\casestudy_2-12\case_study_ch2` và thư mục cha đều báo không phải Git repository; vì vậy không thể xác minh `git status`, lịch sử hoặc staged files, và không thực hiện push.
- Đã kiểm tra file dữ liệu: ID mẫu `SV001`–`SV006`, tên Việt và điểm được tạo cho demo; không thấy dữ liệu định danh như email/địa chỉ/số điện thoại. Tên người có hình thức tên thật nên không thể chứng minh không trùng người ngoài đời chỉ bằng rà soát tĩnh; nhóm cần xác nhận đây là dữ liệu giả trước khi push. Các tên/MSSV trong test là fixture.
- Sau các lần test, thư mục `__pycache__` được loại khỏi Git theo `.gitignore`; dọn các cache sinh ra trước khi push để cây làm việc sạch.

**Commit message đề xuất:** `chore: audit case study before submission`
