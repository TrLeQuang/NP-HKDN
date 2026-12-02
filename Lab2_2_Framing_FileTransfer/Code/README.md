# Lab 2.2 – Giao thức có tiền tố độ dài và truyền tệp (C# / .NET 9)

## Cấu trúc
| Thư mục | Nội dung |
|---|---|
| `Common/Framing.cs` | Lớp Framing (mục 2.6): khung `[4 byte độ dài big-endian][nội dung]`, `ReadExactly`, giới hạn 1 MB |
| `Common/FileUpload.cs` | Phía client của lệnh UPLOAD + tính SHA-256 |
| `Server/Program.cs` | Server TCP đa client, lệnh `UPLOAD`, `ECHO`, `QUIT` |
| `Client/Program.cs` | Client dòng lệnh |
| `Tests/Program.cs` | 22 ca kiểm thử tự động, xuất `KetQuaKiemThu.md` |
| `run-tests.ps1` | Build → bật server → chạy kiểm thử → tắt server |

## Giao thức UPLOAD
```
C → S : khung "UPLOAD <tên tệp>"
C → S : 8 byte độ dài tệp (big-endian)
S → C : khung "READY"  |  "ERR <lý do>"
C → S : đúng <độ dài> byte nội dung (gửi theo khối 64 KB)
S → C : khung "OK <sha256>"  |  "ERR <lý do>"
```
Client tự tính SHA-256 của tệp và so với mã server trả về.

## Chống lưu tệp hỏng / server không dừng
- Server ghi vào tệp tạm `<tên>.<guid>.part`, băm SHA-256 trong lúc nhận; **chỉ khi nhận đủ** mới `File.Move` sang tên thật.
- Mất kết nối giữa chừng → khối `finally` xóa tệp tạm; khi khởi động server cũng dọn `.part` còn sót.
- Mỗi client chạy trong `Task` riêng có `try/catch`, lỗi một client không ảnh hưởng server.
- Kiểm tra độ dài khung trước khi cấp phát; tên tệp chứa `../` bị từ chối.

## Chạy thử
```powershell
dotnet run --project Server            # cổng 5000, lưu vào Server/uploads
dotnet run --project Client            # terminal khác
> UPLOAD C:\duong\dan\tep.pdf
> QUIT
```
Client giao diện (kéo thả tệp, thanh tiến trình, bảng so sánh SHA-256, nút ngắt giữa chừng):
```powershell
dotnet run --project ClientGUI
```

Chạy toàn bộ kiểm thử: `powershell -ExecutionPolicy Bypass -File .\run-tests.ps1`
