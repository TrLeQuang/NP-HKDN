# Lab 2.3 – Dịch vụ tra cứu từ điển Anh–Việt dùng JSON và TCP

## Yêu cầu
- Python 3.9 trở lên.
- Không cần cài thư viện ngoài.

## Chạy chương trình
Mở Terminal thứ nhất tại thư mục chứa các file:
```bash
python server.py
```
Mở Terminal thứ hai:
```bash
python client.py
```
Thử lần lượt `LOOKUP` với `hello`, `ADD` từ `school` nghĩa `trường học`, sau đó `LOOKUP` `school`, cuối cùng `QUIT`.

## Chạy kiểm thử tự động
Dừng server tương tác nếu đang chạy không cần thiết, sau đó:
```bash
python -m unittest -v test_protocol.py
```
Bộ kiểm thử gọi trực tiếp hàm xử lý và kiểm tra framing bằng socket giả lập, không cần mở cổng mạng.

## Quy ước
- Frame: 4 byte độ dài Big-endian + JSON UTF-8.
- Giới hạn payload: 1 MiB.
- Mã trạng thái: 200, 400, 404.
- `ADD` cập nhật từ nếu từ đã tồn tại.
- Dữ liệu từ điển chỉ tồn tại trong RAM; khởi động lại server sẽ trở về dữ liệu mẫu.
