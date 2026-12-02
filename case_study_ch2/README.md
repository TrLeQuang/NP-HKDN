# Dịch vụ tra cứu điểm qua mạng nội bộ — Case Study Chương 2

Demo client/server TCP đa luồng dùng Python 3.10+ và thư viện chuẩn, truyền khung độ dài + JSON UTF-8. Tài khoản mẫu: `canbo` / `demo123` (chỉ dùng trong demo).

## Chạy server

Tại thư mục `case_study_ch2/`:

```powershell
python src/server.py --host 127.0.0.1 --port 5000 --data data/grades.json --max-size 1048576 --timeout 30
```

Có thể bind IP LAN của máy server bằng `--host <IP-máy-server>`; firewall cần cho phép TCP port đó.

## Chạy client

Mở terminal thứ hai:

```powershell
python src/client.py --host 127.0.0.1 --port 5000
```

Nhập `login`, cung cấp `canbo` / `demo123`, sau đó dùng `lookup SV001`, `ping` hoặc `quit`. Client có timeout và retry tối đa 3 lần cho timeout; xác minh id phản hồi.

## Chạy kiểm thử

Tại thư mục `case_study_ch2/`:

```powershell
python -m unittest -v
```

Test khởi tạo server trên cổng ngẫu nhiên, gồm 23 ca tích hợp. Báo cáo kết quả thực tế nằm tại `docs/bao_cao_kiem_thu.md`.

## Cấu trúc

```text
case_study_ch2/
├── README.md
├── data/grades.json
├── docs/
│   ├── anh/
│   │   └── .gitkeep
│   ├── bao_cao_kiem_thu.md
│   ├── bao_ve_du_lieu.md
│   ├── dac_ta_giao_thuc.md
│   └── nhat_ky_ai.md
├── src/
│   ├── client.py
│   ├── framing.py
│   ├── protocol.py
│   └── server.py
└── tests/
    ├── __init__.py
    └── test_protocol.py
```

## Hạn chế của bản demo

- Đường truyền TCP chưa dùng TLS; dữ liệu/mật khẩu truyền bản rõ trên mạng.
- Chưa phân quyền theo khoa; mã 403 chỉ được định nghĩa trong giao thức, chưa có logic cấp quyền.
- Chưa có rate limit / chống brute-force.
- Số thread kết nối chưa giới hạn; client kết nối nhiều có thể làm cạn tài nguyên server.
- Token chỉ sống trong vòng đời kết nối, chưa có thời hạn/thu hồi; audit log chưa đầy đủ.
- Server dẫn xuất hash PBKDF2-HMAC-SHA256 + salt để so sánh mật khẩu, nhưng literal mật khẩu demo cũng được hard-code trong source và tài khoản cố định. Chỉ dùng cho demo, không dùng production.
- GPA trong dữ liệu mẫu là số nhập sẵn thang 4; server không tự tính GPA từ điểm môn. Điểm môn là thang 10.
- Dữ liệu mẫu là dữ liệu giả; không đưa bảng điểm thật vào repo.

## Minh chứng

Ảnh chụp chạy server/client được lưu tại [`docs/anh/`](docs/anh/). Thư mục có `.gitkeep` cho đến khi nhóm thêm ảnh minh chứng.

## Lưu ý bảo mật và giả định

Chỉ chạy trên localhost hoặc mạng lab tin cậy. Xem `docs/bao_ve_du_lieu.md` về phương án TLS và biện pháp triển khai trước khi dùng thật.

## Sinh viên tự hoàn thành

1. Khởi chạy server/client trên máy nhóm và chụp ảnh minh chứng cho login, lookup, ping, quit.
2. Điền cột đánh giá/hành động và nhận xét nhóm trong nhật ký AI.
3. Xác minh lại kết quả test, phiên bản Python, lệnh chạy và dữ liệu mẫu trên máy nộp; ghi sửa đổi nếu có.
4. Thay tài khoản demo bằng cấu hình an toàn nếu trình diễn trên mạng dùng chung; không đưa dữ liệu điểm thật vào repo.
