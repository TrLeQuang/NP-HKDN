# Biện pháp bảo vệ dữ liệu

| Đe dọa | Giải pháp thực tế | Mức độ triển khai |
|---|---|---|
| Truy cập trái phép / lộ mật khẩu | Tài khoản cán bộ riêng; mật khẩu lưu PBKDF2-HMAC-SHA256 với salt ngẫu nhiên riêng từng tài khoản; token phiên ngẫu nhiên, hết hạn/thu hồi; không dùng tài khoản demo trong vận hành | Demo có một tài khoản và băm PBKDF2; production cần salt/token expiration, kho bí mật và quản lý vòng đời |
| Cán bộ xem dữ liệu ngoài nhiệm vụ | Gắn người dùng với khoa; kiểm tra quyền ở server cho từng MSSV; từ chối 403 và log sự kiện | Chưa triển khai phân quyền theo khoa trong demo; mọi tài khoản mẫu được quyền tra cứu |
| Nghe lén/chỉnh sửa dữ liệu trên mạng | Bật TLS bằng `ssl.SSLContext`, chứng thư do CA nội bộ cấp, xác minh chứng thư ở client | Demo truyền bản rõ. Ví dụ: server tạo `ctx=ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER); ctx.load_cert_chain('server.crt','server.key')`, sau accept gọi `tls_conn=ctx.wrap_socket(conn, server_side=True)`. Client dùng `ctx=ssl.create_default_context(cafile='ca.crt'); tls_sock=ctx.wrap_socket(sock, server_hostname='ten-may-chu')`. Cần tích hợp TLS trước khi triển khai; không dùng `ssl.wrap_socket` cũ |
| Phủ nhận hoặc khó điều tra truy cập | Audit log gồm thời điểm, tài khoản, địa chỉ, lệnh, MSSV (theo chính sách tối thiểu hóa), status; bảo vệ quyền đọc log và thời hạn lưu | Demo chỉ log địa chỉ, lệnh, status; chưa có log đăng nhập/MSSV tập trung |
| Dò quét MSSV / brute force | Giới hạn tốc độ theo IP/tài khoản, khóa tạm có ngưỡng, cảnh báo đăng nhập sai, giám sát bất thường | Chưa triển khai rate-limit |
| DoS qua payload lớn hoặc kết nối treo | Giới hạn 1 MiB, timeout đọc, giới hạn số kết nối/thread hoặc dùng pool trong vận hành, giới hạn tốc độ | Demo có giới hạn khung và timeout; thread là không giới hạn |
| Input độc hại / dữ liệu không nhất quán | Parse JSON nghiêm ngặt, kiểm tra kiểu/trường/lệnh/version, không dùng `eval`, kiểm tra và chuẩn hóa dữ liệu | Demo có kiểm tra schema cơ bản; production cần kiểm tra độ dài MSSV và schema dữ liệu đầy đủ |
| Truy cập từ mạng không tin cậy | Firewall chỉ cho phép dải IP nội bộ của các khoa; phân đoạn mạng, VPN khi truy cập từ xa | Cấu hình ở hạ tầng, ngoài phạm vi code demo |
| Lộ dữ liệu khi mất thiết bị/ổ đĩa | Mã hóa ổ đĩa và backup; quản lý khóa tách biệt, kiểm tra phục hồi; chỉ lưu dữ liệu cần thiết | Chưa triển khai; phụ thuộc vận hành và hạ tầng |

**Lưu ý:** Dữ liệu điểm là dữ liệu cá nhân nhạy cảm theo chính sách của nhà trường. Không đưa dữ liệu thật vào repo/demo, không commit mật khẩu hoặc khóa TLS. Trước vận hành cần rà soát pháp lý, quyền truy cập và quy trình ứng phó sự cố.
