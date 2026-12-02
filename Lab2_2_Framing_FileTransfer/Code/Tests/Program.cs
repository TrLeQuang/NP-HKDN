using System.Diagnostics;
using System.Net.Sockets;
using System.Security.Cryptography;
using System.Text;
using Common;

// Cách chạy: dotnet run --project Tests <cổng> <thư mục uploads của server> [tệp báo cáo]
// (server phải đang chạy; script run-tests.ps1 làm tất cả tự động)
Console.OutputEncoding = Encoding.UTF8;
const string Host = "127.0.0.1";
int port = int.Parse(args[0]);
string uploads = Path.GetFullPath(args[1]);
string reportPath = args.Length > 2 ? args[2] : "KetQuaKiemThu.md";
string work = Path.Combine(Path.GetTempPath(), "lab22-tests");
Directory.CreateDirectory(work);

var rows = new List<(string Name, string Expect, string Actual, bool Pass, long Ms)>();

void Run(string name, string expect, Func<(bool pass, string actual)> body)
{
    var sw = Stopwatch.StartNew();
    (bool pass, string actual) r;
    try { r = body(); }
    catch (Exception ex) { r = (false, $"Ngoại lệ {ex.GetType().Name}: {ex.Message}"); }
    sw.Stop();
    rows.Add((name, expect, r.actual, r.pass, sw.ElapsedMilliseconds));
    Console.WriteLine($"[{(r.pass ? "ĐẠT" : "LỖI")}] {name} — {r.actual}");
}

TcpClient Connect()
{
    for (int i = 0; ; i++)
    {
        try { return new TcpClient(Host, port); }
        catch (SocketException) when (i < 50) { Thread.Sleep(100); }
    }
}

bool ServerAlive()
{
    try
    {
        using var c = Connect();
        var s = c.GetStream();
        Framing.SendMessage(s, "ECHO");
        Framing.SendMessage(s, "ping");
        return Framing.ReceiveMessage(s) == "ping";
    }
    catch { return false; }
}

string MakeFile(string name, int size)
{
    string p = Path.Combine(work, name);
    File.WriteAllBytes(p, RandomNumberGenerator.GetBytes(size));
    return p;
}

int PartFiles() => Directory.GetFiles(uploads, "*.part").Length;

// Gửi UPLOAD khai báo `declared` byte nhưng chỉ gửi `sent` byte rồi ngắt
(bool pass, string actual) Interrupt(string name, long declared, int sent, bool reset)
{
    File.Delete(Path.Combine(uploads, name));
    using (var c = Connect())
    {
        var s = c.GetStream();
        Framing.SendMessage(s, "UPLOAD " + name);
        Framing.SendInt64(s, declared);
        if (Framing.ReceiveMessage(s) != "READY") return (false, "Server không trả READY");
        if (sent > 0) s.Write(RandomNumberGenerator.GetBytes(sent));
        if (reset) c.Client.LingerState = new LingerOption(true, 0); // đóng kiểu RST
        c.Client.Close();
    }
    Thread.Sleep(700);
    bool exists = File.Exists(Path.Combine(uploads, name));
    int parts = PartFiles();
    bool alive = ServerAlive();
    return (!exists && parts == 0 && alive,
        $"Tệp {name} {(exists ? "CÓ" : "không")} được lưu; tệp .part còn lại: {parts}; server {(alive ? "vẫn hoạt động" : "ĐÃ DỪNG")}");
}

// ===================== 1. Lớp Framing =====================
Run("Framing: thông điệp rỗng (MemoryStream)", "Nhận lại mảng 0 byte, khung dài 4 byte", () =>
{
    var ms = new MemoryStream();
    Framing.SendFrame(ms, []);
    long wire = ms.Length;
    ms.Position = 0;
    var got = Framing.ReceiveFrame(ms);
    return (got != null && got.Length == 0 && wire == 4, $"Nhận {got?.Length} byte, khung {wire} byte");
});

Run("Framing: thông điệp 1 MB (MemoryStream)", "Nhận đúng 1 048 576 byte, nội dung trùng khớp", () =>
{
    var data = RandomNumberGenerator.GetBytes(Framing.DefaultMaxLen);
    var ms = new MemoryStream();
    Framing.SendFrame(ms, data);
    ms.Position = 0;
    var got = Framing.ReceiveFrame(ms)!;
    return (got.AsSpan().SequenceEqual(data), $"Nhận {got.Length} byte, trùng khớp: {got.AsSpan().SequenceEqual(data)}");
});

Run("Framing: thông điệp 1 MB + 1 byte", "Bị từ chối (InvalidDataException) trước khi cấp phát", () =>
{
    var ms = new MemoryStream();
    Framing.SendFrame(ms, new byte[Framing.DefaultMaxLen + 1]);
    ms.Position = 0;
    try { Framing.ReceiveFrame(ms); return (false, "Không bị từ chối"); }
    catch (InvalidDataException ex) { return (true, "Từ chối: " + ex.Message); }
});

Run("Framing: stream trả về từng 1 byte mỗi lần Read", "ReadExactly vẫn ghép đủ thông điệp", () =>
{
    var ms = new MemoryStream();
    Framing.SendMessage(ms, "Xin chào Lập trình mạng");
    var slow = new OneByteStream(ms.ToArray());
    var got = Framing.ReceiveMessage(slow);
    return (got == "Xin chào Lập trình mạng", $"Nhận: \"{got}\"");
});

Run("Framing: kết nối đóng giữa phần nội dung", "ReceiveFrame trả về null (không treo, không lỗi)", () =>
{
    var ms = new MemoryStream();
    Framing.SendFrame(ms, new byte[100]);
    var cut = new MemoryStream(ms.ToArray()[..50]);
    var got = Framing.ReceiveFrame(cut);
    return (got == null, got == null ? "Trả về null" : $"Trả về {got.Length} byte");
});

Run("Mạng: ECHO thông điệp rỗng qua TCP", "Server gửi lại khung 0 byte", () =>
{
    using var c = Connect();
    var s = c.GetStream();
    Framing.SendMessage(s, "ECHO");
    Framing.SendFrame(s, []);
    var got = Framing.ReceiveFrame(s);
    return (got != null && got.Length == 0, $"Nhận {got?.Length} byte");
});

Run("Mạng: ECHO thông điệp 1 MB qua TCP", "Server gửi lại đúng 1 MB, nội dung trùng khớp", () =>
{
    var data = RandomNumberGenerator.GetBytes(Framing.DefaultMaxLen);
    using var c = Connect();
    var s = c.GetStream();
    Framing.SendMessage(s, "ECHO");
    Framing.SendFrame(s, data);
    var got = Framing.ReceiveFrame(s)!;
    bool eq = got.AsSpan().SequenceEqual(data);
    return (eq, $"Nhận {got.Length} byte, trùng khớp: {eq}");
});

// ===================== 2. UPLOAD + so sánh SHA-256 =====================
foreach (var (file, size) in new[] { ("rong.bin", 0), ("nho.txt", 1_000), ("1MB.bin", 1_048_576), ("20MB.bin", 20_000_000) })
{
    Run($"UPLOAD {file} ({size:N0} byte)", "Hash client = hash server; tệp trên server giống hệt", () =>
    {
        string p = MakeFile(file, size);
        using var c = Connect();
        var r = FileUpload.Upload(c.GetStream(), p);
        string saved = Path.Combine(uploads, file);
        bool sameOnDisk = File.Exists(saved) && FileUpload.HashFile(saved) == r.LocalHash;
        return (r.Ok && r.HashMatch && sameOnDisk,
            $"SHA-256 {r.ServerHash?[..16]}… khớp: {r.HashMatch}; tệp trên đĩa khớp: {sameOnDisk}");
    });
}

Run("UPLOAD tên tiếng Việt \"Báo cáo lab.txt\"", "Lưu đúng tên UTF-8, hash khớp", () =>
{
    string p = MakeFile("Báo cáo lab.txt", 5_000);
    using var c = Connect();
    var r = FileUpload.Upload(c.GetStream(), p);
    bool exists = File.Exists(Path.Combine(uploads, "Báo cáo lab.txt"));
    return (r.HashMatch && exists, $"Khớp: {r.HashMatch}; tồn tại trên server: {exists}");
});

Run("UPLOAD nhiều tệp trên cùng 1 kết nối", "Cả 3 tệp đều khớp hash", () =>
{
    using var c = Connect();
    var s = c.GetStream();
    int ok = 0;
    for (int i = 1; i <= 3; i++)
        if (FileUpload.Upload(s, MakeFile($"lien-tiep-{i}.bin", 100_000 * i)).HashMatch) ok++;
    return (ok == 3, $"{ok}/3 tệp khớp");
});

Run("UPLOAD tên tệp chứa \"../\"", "Server trả ERR, không ghi ra ngoài thư mục uploads", () =>
{
    string p = MakeFile("evil.txt", 10);
    using var c = Connect();
    var r = FileUpload.Upload(c.GetStream(), p, "../evil.txt");
    bool escaped = File.Exists(Path.Combine(Path.GetDirectoryName(uploads)!, "evil.txt"));
    return (!r.Ok && r.Reply.StartsWith("ERR") && !escaped, $"Phản hồi: \"{r.Reply}\"; ghi ra ngoài: {escaped}");
});

Run("UPLOAD đồng thời 5 client", "Cả 5 tệp khớp hash (server xử lý song song)", () =>
{
    var tasks = Enumerable.Range(1, 5).Select(i => Task.Run(() =>
    {
        using var c = Connect();
        return FileUpload.Upload(c.GetStream(), MakeFile($"song-song-{i}.bin", 2_000_000)).HashMatch;
    })).ToArray();
    Task.WaitAll(tasks);
    int ok = tasks.Count(t => t.Result);
    return (ok == 5, $"{ok}/5 tệp khớp");
});

// ===================== 3. Ngắt kết nối giữa chừng =====================
Run("Ngắt (đóng bình thường) sau 3 MB / 10 MB", "Không lưu tệp, không còn .part, server vẫn chạy",
    () => Interrupt("ngat-fin.bin", 10_000_000, 3_000_000, reset: false));

Run("Ngắt đột ngột (RST) sau 3 MB / 10 MB", "Không lưu tệp, không còn .part, server vẫn chạy",
    () => Interrupt("ngat-rst.bin", 10_000_000, 3_000_000, reset: true));

Run("Ngắt ngay sau READY (0 byte nội dung)", "Không lưu tệp, không còn .part, server vẫn chạy",
    () => Interrupt("ngat-0.bin", 1_000_000, 0, reset: false));

Run("Ngắt khi còn thiếu đúng 1 byte", "Không lưu tệp, không còn .part, server vẫn chạy",
    () => Interrupt("thieu-1.bin", 500_000, 499_999, reset: false));

Run("Ngắt giữa phần header khung lệnh (gửi 2/4 byte)", "Server vẫn chạy", () =>
{
    using (var c = Connect()) { c.GetStream().Write([0, 0]); }
    Thread.Sleep(300);
    bool alive = ServerAlive();
    return (alive, alive ? "Server vẫn hoạt động" : "Server ĐÃ DỪNG");
});

Run("Gửi khung có độ dài giả mạo 2 GB", "Server từ chối, đóng kết nối đó, vẫn phục vụ client khác", () =>
{
    using (var c = Connect()) { c.GetStream().Write([0x7F, 0xFF, 0xFF, 0xFF]); Thread.Sleep(300); }
    bool alive = ServerAlive();
    return (alive, alive ? "Server vẫn hoạt động" : "Server ĐÃ DỪNG");
});

Run("UPLOAD lại tệp sau khi bị ngắt", "Lần gửi lại thành công, hash khớp", () =>
{
    string p = MakeFile("ngat-fin.bin", 10_000_000);
    using var c = Connect();
    var r = FileUpload.Upload(c.GetStream(), p);
    return (r.HashMatch, $"Khớp: {r.HashMatch}");
});

// ===================== Xuất báo cáo =====================
int passed = rows.Count(r => r.Pass);
var sb = new StringBuilder();
sb.AppendLine("# Bảng kết quả kiểm thử – Lab 2.2");
sb.AppendLine();
sb.AppendLine($"Thời điểm chạy: {DateTime.Now:dd/MM/yyyy HH:mm:ss} · .NET {Environment.Version} · {Environment.OSVersion}");
sb.AppendLine();
sb.AppendLine($"**Tổng: {passed}/{rows.Count} ca đạt.**");
sb.AppendLine();
sb.AppendLine("| STT | Ca kiểm thử | Kết quả mong đợi | Kết quả thực tế | Thời gian (ms) | Đánh giá |");
sb.AppendLine("|---:|---|---|---|---:|:---:|");
for (int i = 0; i < rows.Count; i++)
{
    var r = rows[i];
    string esc(string x) => x.Replace("|", "\\|");
    sb.AppendLine($"| {i + 1} | {esc(r.Name)} | {esc(r.Expect)} | {esc(r.Actual)} | {r.Ms} | {(r.Pass ? "✅ Đạt" : "❌ Không đạt")} |");
}
File.WriteAllText(reportPath, sb.ToString(), new UTF8Encoding(true));
Console.WriteLine($"\nTổng: {passed}/{rows.Count} ca đạt. Báo cáo: {Path.GetFullPath(reportPath)}");
return passed == rows.Count ? 0 : 1;

/// <summary>Stream giả lập mạng chậm: mỗi lần Read chỉ trả 1 byte.</summary>
class OneByteStream(byte[] data) : MemoryStream(data)
{
    public override int Read(Span<byte> buffer) => base.Read(buffer.Length > 0 ? buffer[..1] : buffer);
    public override int Read(byte[] buffer, int offset, int count) => base.Read(buffer, offset, Math.Min(count, 1));
}
