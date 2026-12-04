# Case Study Mạng Máy Tính (Chương 2: Thiết kế Giao thức Tầng Ứng dụng & Lập trình Socket TCP)

Dự án cài đặt hoàn chỉnh bằng **Python 3 thuần thư viện chuẩn** (`socket`, `json`, `struct`, `threading`, `argparse`, `unittest`), áp dụng **Length-Prefixed Framing** (4-byte Big-Endian Unsigned Int `!I` + payload JSON mã hóa **UTF-8**) để xử lý triệt để hiện tượng cắt gói (fragmentation) và dính gói (coalescing) trên luồng TCP.

---

## Cấu trúc thư mục

```text
Case_Study/
├── README.md                          # Hướng dẫn chạy Server, Client và bộ Test
├── 1_HeThong_TraCuu_Diem/             # CASE STUDY CHÍNH: Dịch vụ tra cứu điểm sinh viên (SGLP/1.0)
│   ├── DacTa_GiaoThuc_TraCuuDiem.md   # Phân tích lỗi hệ thống cũ + Đặc tả SGLP/1.0 + Đề xuất bảo mật (Chương 7)
│   ├── data_diem.json                 # Dữ liệu mẫu bảng điểm sinh viên (tiếng Việt có dấu, nhiều môn dài)
│   ├── server.py                      # TCP Multi-threaded Server (--host, --port)
│   ├── client.py                      # TCP Client tương tác & CLI (--host, --port)
│   ├── test_suite.py                  # Bộ 16 ca kiểm thử tự động
│   └── BaoCao_KiemThu_va_NhatKy_AI.md # Báo cáo kiểm thử + Đánh giá ca AI sinh đúng / sai đặc tả
│
└── 2_TuDien_AnhViet_JSON/             # BÀI THỰC HÀNH: Dịch vụ tra cứu từ điển Anh - Việt (DICT/1.0)
    ├── DacTa_GiaoThuc_TuDien.md       # Đặc tả giao thức ngắn gọn (chuẩn 1 trang)
    ├── dictionary.json                # Dữ liệu từ điển Anh - Việt ban đầu
    ├── server.py                      # TCP Server (LOOKUP, ADD, QUIT, mã 200/400/404, giới hạn khung)
    ├── client.py                      # TCP Client dòng lệnh (--host, --port)
    ├── test_dictionary.py             # Bộ 12 ca kiểm thử tự động
    └── NhatKy_AI_va_KiemThu.md        # Checklist rà soát mã (4 tiêu chí) + Kết quả kiểm thử
```

---

## Yêu cầu môi trường

- **Python 3.10+** (đã kiểm thử thực tế trên Python `3.14.5`).
- Không cần cài đặt bất kỳ thư viện bên ngoài nào (`pip install` không cần thiết).

---

## Phần 1: Hệ thống Tra cứu Điểm Sinh viên (`1_HeThong_TraCuu_Diem`)

### 1. Chạy bộ kiểm thử tự động (16 ca test)
```powershell
python -m unittest -v 1_HeThong_TraCuu_Diem\test_suite.py
```

### 2. Khởi động Server (Terminal 1)
```powershell
python 1_HeThong_TraCuu_Diem\server.py --host 127.0.0.1 --port 9000
```

### 3. Chạy Client (Terminal 2)
- **Chế độ tương tác:**
  ```powershell
  python 1_HeThong_TraCuu_Diem\client.py --host 127.0.0.1 --port 9000
  ```
  Trong giao diện `sglp>`, thử các lệnh:
  - `ping`
  - `get SV2024001`
  - `get SV2024001 HK2-2024-2025`
  - `search Ngọc Ánh`
  - `quit`

- **Chế độ lệnh đơn (CLI):**
  ```powershell
  python 1_HeThong_TraCuu_Diem\client.py --host 127.0.0.1 --port 9000 --action get_grades --student-id SV2024001
  python 1_HeThong_TraCuu_Diem\client.py --host 127.0.0.1 --port 9000 --action search --keyword "Khôi"
  ```

---

## Phần 2: Dịch vụ Từ điển Anh - Việt JSON (`2_TuDien_AnhViet_JSON`)

### 1. Chạy bộ kiểm thử tự động (12 ca test)
```powershell
python -m unittest -v 2_TuDien_AnhViet_JSON\test_dictionary.py
```

### 2. Khởi động Server (Terminal 1)
```powershell
python 2_TuDien_AnhViet_JSON\server.py --host 127.0.0.1 --port 9002
```

### 3. Chạy Client (Terminal 2)
- **Chế độ tương tác:**
  ```powershell
  python 2_TuDien_AnhViet_JSON\client.py --host 127.0.0.1 --port 9002
  ```
  Trong giao diện `dict>`, thử các lệnh:
  - `lookup socket`
  - `add throughput`
  - `quit`

- **Chế độ lệnh đơn (CLI):**
  ```powershell
  python 2_TuDien_AnhViet_JSON\client.py --host 127.0.0.1 --port 9002 --lookup socket
  python 2_TuDien_AnhViet_JSON\client.py --host 127.0.0.1 --port 9002 --add-word bandwidth --meaning "băng thông"
  ```
