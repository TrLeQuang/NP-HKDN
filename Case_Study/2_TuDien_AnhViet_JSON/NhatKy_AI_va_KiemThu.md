# NHẬT KÝ RÀ SOÁT MÃ & BÁO CÁO KIỂM THỬ — TỪ ĐIỂN ANH - VIỆT (DICT/1.0)

## 1. Checklist rà soát mã nguồn theo 4 tiêu chí bắt buộc

| STT | Tiêu chí rà soát | Trạng thái | Chi tiết xác minh trong `server.py` & `client.py` |
| :-: | :--- | :---: | :--- |
| 1 | **Vòng lặp đọc đủ byte `recv_exact`** | Đạt | Hàm `recv_exact(sock, num_bytes, allow_clean_eof)` dùng vòng lặp `while received < num_bytes` đọc đủ `4` byte Header `!I` rồi đọc đủ `length` byte Payload trước khi `.decode("utf-8")` và `json.loads()`. |
| 2 | **Giới hạn kích thước payload (`MAX_FRAME_SIZE`)** | Đạt | Kiểm tra `length == 0` và `length > max_frame_size` (mặc định `65536` bytes) **ngay sau khi giải mã 4-byte Header**, trả `400` và đóng kết nối trước khi cấp phát bộ nhớ đọc payload. |
| 3 | **Đóng kết nối sạch sẽ ở `finally` và lệnh `QUIT`** | Đạt | Lệnh `QUIT` trả `200 OK` (`{"closed": true}`) và thoát vòng lặp phục vụ; khối `finally` trong `_handle_client_wrapper` luôn gỡ socket khỏi tập đang hoạt động và gọi `client_sock.close()`. Client cũng hỗ trợ context manager (`__enter__`/`__exit__`). |
| 4 | **Xử lý ngoại lệ `JSONDecodeError` / `ConnectionResetError` / `TimeoutError`** | Đạt | Bắt `json.JSONDecodeError` & `UnicodeDecodeError` -> trả `400`; bắt `socket.timeout` (`TimeoutError`), `IncompleteFrameError`, `ConnectionResetError` (`OSError`) -> ghi log và đóng kết nối sạch sẽ không làm sập Server. |

*(Bổ sung an toàn đa luồng: `DictionaryStore` sử dụng `threading.RLock()` khi `lookup` và `add_or_update`, đồng thời ghi xuống `dictionary.json` qua tệp tạm + `os.fsync()` + `os.replace()` để tránh hỏng file JSON khi nhiều Client ghi đồng thời.)*

---

## 2. Kết quả chạy bộ kiểm thử (`test_dictionary.py`)

- **Lệnh thực thi:** `python -m unittest -v 2_TuDien_AnhViet_JSON\test_dictionary.py`
- **Tổng kết:** **12/12 ca kiểm thử ĐẠT (`OK`)** trong **0.924 giây** (vượt yêu cầu tối thiểu 8 ca).

| Ca kiểm thử | Nội dung kiểm tra | Kết quả |
| :--- | :--- | :---: |
| `test_01_lookup_existing_word_utf8` | Tra từ `"  SoCkEt "` (chuẩn hóa khoảng trắng & hoa/thường), nhận mã `200`, nghĩa có dấu tiếng Việt. | OK |
| `test_02_lookup_not_found_404` | Tra từ không có trong từ điển trả mã `404 NOT_FOUND`, `data: null`. | OK |
| `test_03_add_and_persistence_utf8` | `ADD` từ mới `"throughput"` (`created: true`), cập nhật lại (`created: false`), kiểm tra ghi xuống tệp JSON tạm. | OK |
| `test_04_recv_exact_fragmented_bytes` | Gửi khung `ADD` tiếng Việt theo từng **1 byte** qua socket để ép TCP phân mảnh cả Header và Payload UTF-8. | OK |
| `test_05_coalesced_frames_pipeline` | Gửi dính 2 khung `LOOKUP` + `QUIT` trong cùng một `sendall()`, Server tách bạch và trả đủ 2 phản hồi. | OK |
| `test_06_frame_size_limit_exceeded` | Gửi header khai báo `100,000` bytes (> giới hạn `4096` bytes của test server) -> trả `400` và đóng socket, server vẫn phục vụ client khác. | OK |
| `test_07_zero_length_invalid_json_and_utf8` | Khung `length = 0`, JSON sai cú pháp `{broken json`, và byte `\xff\xfe` hỏng UTF-8 -> đều trả `400` an toàn. | OK |
| `test_08_missing_fields_and_unknown_action` | `LOOKUP` rỗng `word`, `ADD` rỗng `meaning`, hoặc `action` lạ `DELETE` -> trả `400 BAD_REQUEST`. | OK |
| `test_09_abrupt_disconnect_mid_frame` | Client gửi 2/4 byte header hoặc 14/150 byte payload rồi đóng kết nối đột ngột -> Server bắt lỗi gọn, không sập. | OK |
| `test_10_quit_closes_connection` | Gửi `QUIT` -> nhận `200`, đọc tiếp từ socket nhận `b""` chứng minh Server đã đóng kết nối. | OK |
| `test_11_concurrent_add_and_lookup_thread_safety` | 10 luồng Client đồng thời chạy `ADD` và `LOOKUP` qua `Barrier` -> không hỏng JSON, dữ liệu khớp 10/10 từ mới. | OK |
| `test_12_timeout_and_connection_reset_handling` | Client im lặng quá `0.3s` (`TimeoutError`) và Client đóng cưỡng bức bằng `SO_LINGER (1, 0)` gửi TCP RST (`ConnectionResetError`) -> Server vẫn ổn định và phục vụ client kế tiếp. | OK |

---

## 3. Lỗi biên phát hiện được qua kiểm thử & Cách khắc phục

1. **Nguy cơ hỏng file `dictionary.json` khi nhiều Client cùng gọi `ADD`:**
   - *Phát hiện:* Nếu gọi `json.dump()` trực tiếp vào `dictionary.json` khi nhiều luồng ghi đồng thời, tệp có thể bị cắt cụt giữa chừng dẫn đến `JSONDecodeError` ở lần khởi động sau.
   - *Khắc phục:* Bọc toàn bộ truy xuất trong `threading.RLock()` và ghi qua tệp tạm cùng thư mục rồi thay thế nguyên tử bằng `os.replace()`.
2. **Mất đồng bộ luồng byte khi gặp khung rỗng (`length = 0`) hoặc vượt `MAX_FRAME_SIZE`:**
   - *Phát hiện:* Nếu Server chỉ trả `400` mà giữ kết nối mở khi Client gửi sai Header độ dài, luồng byte phía sau sẽ bị lệch khung vĩnh viễn.
   - *Khắc phục:* Gắn cờ `fatal=True` cho các lỗi Header khung (`length == 0`, `length > max_frame_size`, `IncompleteFrameError`) để Server gửi mã `400` rồi chủ động đóng socket ngay.
3. **Cách ly dữ liệu mẫu khi chạy test tự động:**
   - *Phát hiện:* Ca `ADD` trong bộ test sẽ làm thay đổi `dictionary.json` gốc nếu không tách tệp riêng.
   - *Khắc phục:* `test_dictionary.py` sao chép `dictionary.json` sang `tempfile.TemporaryDirectory` trong `setUpClass` và xóa sạch sau khi kiểm thử xong.
