using System.Net;
using System.Net.Sockets;
using System.Security.Cryptography;
using Common;

// Cách chạy: dotnet run --project Server [cổng=5000] [thư mục lưu=uploads]
Console.OutputEncoding = System.Text.Encoding.UTF8;
int port = args.Length > 0 ? int.Parse(args[0]) : 5000;
string uploadDir = Path.GetFullPath(args.Length > 1 ? args[1] : "uploads");
const long MaxFileSize = 1L << 30; // giới hạn 1 GB / tệp

Directory.CreateDirectory(uploadDir);
// Dọn tệp tạm còn sót nếu lần chạy trước bị dừng đột ngột
foreach (var f in Directory.GetFiles(uploadDir, "*.part")) File.Delete(f);

var listener = new TcpListener(IPAddress.Any, port);
listener.Start();
Log($"Server lắng nghe cổng {port}, lưu tệp vào: {uploadDir}");

while (true)
{
    TcpClient client = await listener.AcceptTcpClientAsync();
    // Mỗi client một Task riêng; lỗi của client này không làm dừng server
    _ = Task.Run(() => HandleClient(client));
}

void HandleClient(TcpClient client)
{
    string ep = client.Client.RemoteEndPoint?.ToString() ?? "?";
    Log($"[{ep}] kết nối");
    try
    {
        using (client)
        {
            NetworkStream s = client.GetStream();
            while (true)
            {
                string? cmd = Framing.ReceiveMessage(s);
                if (cmd == null) break; // client đóng kết nối

                if (cmd == "ECHO")
                {
                    byte[]? data = Framing.ReceiveFrame(s);
                    if (data == null) break;
                    Framing.SendFrame(s, data);
                }
                else if (cmd.StartsWith("UPLOAD "))
                {
                    if (!HandleUpload(s, ep, cmd["UPLOAD ".Length..])) break;
                }
                else if (cmd == "QUIT") break;
                else Framing.SendMessage(s, "ERR Lệnh không hợp lệ");
            }
        }
    }
    catch (Exception ex)
    {
        Log($"[{ep}] lỗi: {ex.GetType().Name}: {ex.Message}");
    }
    Log($"[{ep}] ngắt kết nối");
}

// Trả về false nếu phải đóng kết nối (mất kết nối hoặc không thể tiếp tục giao thức)
bool HandleUpload(NetworkStream s, string ep, string rawName)
{
    long? lenOpt = Framing.ReceiveInt64(s);
    if (lenOpt == null) return false;
    long len = lenOpt.Value;

    // Chỉ nhận tên tệp thuần, chặn "../", "C:\..." v.v.
    string name = rawName.Trim();
    if (name.Length == 0 || name != Path.GetFileName(name) || name is "." or ".."
        || name.IndexOfAny(Path.GetInvalidFileNameChars()) >= 0)
    {
        Framing.SendMessage(s, "ERR Tên tệp không hợp lệ");
        return true; // client chưa gửi nội dung nên vẫn tiếp tục được
    }
    if (len < 0 || len > MaxFileSize)
    {
        Framing.SendMessage(s, "ERR Kích thước tệp không hợp lệ");
        return true;
    }

    Framing.SendMessage(s, "READY");
    Log($"[{ep}] UPLOAD {name} ({len} byte)");

    string finalPath = Path.Combine(uploadDir, name);
    string tempPath = Path.Combine(uploadDir, $"{name}.{Guid.NewGuid():N}.part");
    bool committed = false;
    try
    {
        using var hasher = IncrementalHash.CreateHash(HashAlgorithmName.SHA256);
        using (var fs = new FileStream(tempPath, FileMode.CreateNew, FileAccess.Write))
        {
            byte[] buf = new byte[FileUpload.ChunkSize];
            long remaining = len;
            while (remaining > 0)
            {
                int n = s.Read(buf, 0, (int)Math.Min(buf.Length, remaining));
                if (n == 0)
                {
                    Log($"[{ep}] mất kết nối khi đã nhận {len - remaining}/{len} byte → hủy tệp {name}");
                    return false; // finally sẽ xóa tệp tạm
                }
                fs.Write(buf, 0, n);
                hasher.AppendData(buf, 0, n);
                remaining -= n;
            }
        }
        // Nhận đủ mới đổi tên → không bao giờ để lại tệp hỏng dưới tên thật
        File.Move(tempPath, finalPath, overwrite: true);
        committed = true;
        string hash = Convert.ToHexString(hasher.GetHashAndReset()).ToLowerInvariant();
        Log($"[{ep}] đã lưu {name}, SHA-256 = {hash}");
        Framing.SendMessage(s, "OK " + hash);
        return true;
    }
    finally
    {
        if (!committed && File.Exists(tempPath)) File.Delete(tempPath);
    }
}

static void Log(string msg) => Console.WriteLine($"{DateTime.Now:HH:mm:ss.fff} {msg}");
