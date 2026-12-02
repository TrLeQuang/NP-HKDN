# Bảng kết quả kiểm thử – Lab 2.2

Thời điểm chạy: 02/12/2026 09:15:50 · .NET 9.0.0 · Microsoft Windows NT 10.0.19045.0

**Tổng: 22/22 ca đạt.**

| STT | Ca kiểm thử | Kết quả mong đợi | Kết quả thực tế | Thời gian (ms) | Đánh giá |
|---:|---|---|---|---:|:---:|
| 1 | Framing: thông điệp rỗng (MemoryStream) | Nhận lại mảng 0 byte, khung dài 4 byte | Nhận 0 byte, khung 4 byte | 146 | ✅ Đạt |
| 2 | Framing: thông điệp 1 MB (MemoryStream) | Nhận đúng 1 048 576 byte, nội dung trùng khớp | Nhận 1048576 byte, trùng khớp: True | 4 | ✅ Đạt |
| 3 | Framing: thông điệp 1 MB + 1 byte | Bị từ chối (InvalidDataException) trước khi cấp phát | Từ chối: Độ dài thông điệp không hợp lệ: 1048577 | 3 | ✅ Đạt |
| 4 | Framing: stream trả về từng 1 byte mỗi lần Read | ReadExactly vẫn ghép đủ thông điệp | Nhận: "Xin chào Lập trình mạng" | 1 | ✅ Đạt |
| 5 | Framing: kết nối đóng giữa phần nội dung | ReceiveFrame trả về null (không treo, không lỗi) | Trả về null | 0 | ✅ Đạt |
| 6 | Mạng: ECHO thông điệp rỗng qua TCP | Server gửi lại khung 0 byte | Nhận 0 byte | 167 | ✅ Đạt |
| 7 | Mạng: ECHO thông điệp 1 MB qua TCP | Server gửi lại đúng 1 MB, nội dung trùng khớp | Nhận 1048576 byte, trùng khớp: True | 9 | ✅ Đạt |
| 8 | UPLOAD rong.bin (0 byte) | Hash client = hash server; tệp trên server giống hệt | SHA-256 e3b0c44298fc1c14… khớp: True; tệp trên đĩa khớp: True | 58 | ✅ Đạt |
| 9 | UPLOAD nho.txt (1.000 byte) | Hash client = hash server; tệp trên server giống hệt | SHA-256 0a076472d8fd478a… khớp: True; tệp trên đĩa khớp: True | 22 | ✅ Đạt |
| 10 | UPLOAD 1MB.bin (1.048.576 byte) | Hash client = hash server; tệp trên server giống hệt | SHA-256 ad567d9b2d38d40f… khớp: True; tệp trên đĩa khớp: True | 31 | ✅ Đạt |
| 11 | UPLOAD 20MB.bin (20.000.000 byte) | Hash client = hash server; tệp trên server giống hệt | SHA-256 fbe3dfe520df0cce… khớp: True; tệp trên đĩa khớp: True | 500 | ✅ Đạt |
| 12 | UPLOAD tên tiếng Việt "Báo cáo lab.txt" | Lưu đúng tên UTF-8, hash khớp | Khớp: True; tồn tại trên server: True | 23 | ✅ Đạt |
| 13 | UPLOAD nhiều tệp trên cùng 1 kết nối | Cả 3 tệp đều khớp hash | 3/3 tệp khớp | 34 | ✅ Đạt |
| 14 | UPLOAD tên tệp chứa "../" | Server trả ERR, không ghi ra ngoài thư mục uploads | Phản hồi: "ERR Tên tệp không hợp lệ"; ghi ra ngoài: False | 4 | ✅ Đạt |
| 15 | UPLOAD đồng thời 5 client | Cả 5 tệp khớp hash (server xử lý song song) | 5/5 tệp khớp | 50 | ✅ Đạt |
| 16 | Ngắt (đóng bình thường) sau 3 MB / 10 MB | Không lưu tệp, không còn .part, server vẫn chạy | Tệp ngat-fin.bin không được lưu; tệp .part còn lại: 0; server vẫn hoạt động | 722 | ✅ Đạt |
| 17 | Ngắt đột ngột (RST) sau 3 MB / 10 MB | Không lưu tệp, không còn .part, server vẫn chạy | Tệp ngat-rst.bin không được lưu; tệp .part còn lại: 0; server vẫn hoạt động | 731 | ✅ Đạt |
| 18 | Ngắt ngay sau READY (0 byte nội dung) | Không lưu tệp, không còn .part, server vẫn chạy | Tệp ngat-0.bin không được lưu; tệp .part còn lại: 0; server vẫn hoạt động | 722 | ✅ Đạt |
| 19 | Ngắt khi còn thiếu đúng 1 byte | Không lưu tệp, không còn .part, server vẫn chạy | Tệp thieu-1.bin không được lưu; tệp .part còn lại: 0; server vẫn hoạt động | 716 | ✅ Đạt |
| 20 | Ngắt giữa phần header khung lệnh (gửi 2/4 byte) | Server vẫn chạy | Server vẫn hoạt động | 326 | ✅ Đạt |
| 21 | Gửi khung có độ dài giả mạo 2 GB | Server từ chối, đóng kết nối đó, vẫn phục vụ client khác | Server vẫn hoạt động | 318 | ✅ Đạt |
| 22 | UPLOAD lại tệp sau khi bị ngắt | Lần gửi lại thành công, hash khớp | Khớp: True | 72 | ✅ Đạt |
