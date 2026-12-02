# Nhật ký sử dụng AI

> Nhật ký dưới đây phản ánh các yêu cầu và thao tác sinh sản phẩm trong phiên hiện tại. Nhóm cần đối chiếu, đánh giá độc lập và chỉnh theo yêu cầu giảng viên.

| STT | Mục đích | Prompt đã dùng | Kết quả AI | Nhóm đánh giá (đúng/sai/cần sửa) | Hành động |
|---:|---|---|---|---|---|
| 1 | Tạo đặc tả giao thức | Yêu cầu tạo dịch vụ tra cứu điểm TCP, đặc tả framing 4 byte big-endian, JSON UTF-8, mã trạng thái, timeout, trình tự, ví dụ hex và giả định | Tạo `docs/dac_ta_giao_thuc.md`, nêu giả định demo và giới hạn |  | Đối chiếu yêu cầu môn học, xác minh ví dụ byte và quyết định phạm vi |
| 2 | Tạo mã nguồn | Yêu cầu Python 3.10+, thư viện chuẩn, server đa luồng, client CLI, PBKDF2, framing đầy đủ | Tạo `src/framing.py`, `protocol.py`, `server.py`, `client.py` và `data/grades.json` |  | Đọc code, chạy thử, thay mật khẩu demo và kiểm tra hành vi trên máy nhóm |
| 3 | Sinh ca kiểm thử | Yêu cầu ít nhất 15 test unittest chạy server thật, gồm framing, UTF-8, timeout, concurrency, AUTH | Sinh 20 test tích hợp; test đầu tiên phát hiện fixture thiếu MSSV và đóng listener gây traceback trên Windows; sau sửa 20 test Pass |  | Rà soát kết quả lệnh thực tế; bổ sung ca theo tiêu chí giảng viên |
| 4 | Tài liệu bảo vệ, README và báo cáo | Yêu cầu ghi biện pháp bảo vệ, nhật ký AI, lệnh chạy, output thật, cây thư mục và checklist | Tạo tài liệu hướng dẫn/đánh giá mức độ triển khai, đánh dấu phần chưa có trong demo |  | Thay giả định bằng thiết kế nhóm và chụp minh chứng chạy |

## Các ca kiểm thử AI sinh ra: hợp lệ và hiểu sai đặc tả

- **Hợp lệ:** test idempotent PING, LOOKUP hợp lệ/không tìm thấy, JSON sai nhưng giữ kết nối, version sai, UTF-8 sai, phân mảnh từng byte, hai khung dính liền, payload dài, giới hạn quá cỡ, ngắt giữa khung, timeout idle, 20 client đồng thời, sai mật khẩu và QUIT.
- **Điểm cần xem xét / nguy cơ hiểu sai:**
  1. Mã 404 dành cho MSSV hợp lệ về cú pháp nhưng không có trong dữ liệu; thiếu `mssv` phải là 400. Không gộp hai tình huống.
  2. Đặc tả gọi thiếu AUTH là 401; schema không nên buộc token là trường bắt buộc, nếu không thiếu token bị nhầm thành 400. Test hiện tại kiểm tra token vắng mặt được 401.
  3. Đặc tả N=0 nói không hợp lệ nhưng không chỉ định mã/hành vi rõ ràng. Demo chọn 400 và giữ kết nối; nhóm nên xác nhận lựa chọn này với giảng viên.
  4. Khung vượt max-size phải trả 413 rồi đóng; JSON hỏng/UTF-8 sai sau khi đã nhận đủ khung trả 400 và giữ kết nối. Không đóng mọi lỗi một cách máy móc.
  5. Client retry truy vấn sau timeout có thể nhận phản hồi trễ hoặc gửi trùng. `id` giúp tương quan nhưng demo chưa có cache chống xử lý trùng; test hiện chưa xác minh retry và timeout giữa khung.
  6. Ca timeout idle kiểm tra chờ >timeout cấu hình (test rút xuống 1.2 giây), không phải đợi 30 giây; cần phân biệt timeout cấu hình và giá trị production.
  7. Test concurrency dùng 20 MSSV có sẵn trong fixture riêng; bộ dữ liệu JSON demo có 6 MSSV. Không suy luận rằng demo data đã có 20 người.
  8. Xử lý shutdown trên Windows cần coi OSError do listener chủ động đóng là kết thúc bình thường, không phải lỗi handler.
- **Nhận xét của nhóm:**


