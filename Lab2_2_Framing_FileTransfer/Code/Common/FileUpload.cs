using System.Security.Cryptography;

namespace Common;

/// <summary>
/// Phía client của lệnh UPLOAD.
/// Giao thức:
///   C → S : khung "UPLOAD &lt;tên tệp&gt;"
///   C → S : 8 byte độ dài tệp (big-endian)
///   S → C : khung "READY" hoặc "ERR &lt;lý do&gt;"
///   C → S : đúng &lt;độ dài&gt; byte nội dung tệp (gửi theo khối)
///   S → C : khung "OK &lt;sha256 hex&gt;" hoặc "ERR &lt;lý do&gt;"
/// </summary>
public static class FileUpload
{
    public const int ChunkSize = 64 * 1024;

    public record Result(bool Ok, string Reply, string LocalHash, string? ServerHash)
    {
        public bool HashMatch =>
            ServerHash != null && string.Equals(LocalHash, ServerHash, StringComparison.OrdinalIgnoreCase);
    }

    /// <param name="progress">Gọi lại (số byte đã gửi, tổng số byte) sau mỗi khối.</param>
    public static Result Upload(Stream s, string path, string? remoteName = null,
                                Action<long, long>? progress = null)
    {
        // Mở tệp TRƯỚC khi gửi gì lên mạng: lỗi đọc tệp không làm hỏng phiên giao thức.
        // FileShare.ReadWrite: vẫn đọc được tệp đang mở trong Word/Excel…
        using var fs = OpenShared(path);
        string localHash = Convert.ToHexString(SHA256.HashData(fs)).ToLowerInvariant();
        long len = fs.Length;
        fs.Position = 0;

        Framing.SendMessage(s, "UPLOAD " + (remoteName ?? Path.GetFileName(path)));
        Framing.SendInt64(s, len);

        string reply = Framing.ReceiveMessage(s) ?? throw new IOException("Server đã đóng kết nối");
        if (reply != "READY") return new Result(false, reply, localHash, null);

        {
            byte[] buf = new byte[ChunkSize];
            long sent = 0;
            int n;
            while (sent < len && (n = fs.Read(buf, 0, (int)Math.Min(buf.Length, len - sent))) > 0)
            {
                s.Write(buf, 0, n);
                sent += n;
                progress?.Invoke(sent, len);
            }
        }
        s.Flush();

        reply = Framing.ReceiveMessage(s) ?? throw new IOException("Server đã đóng kết nối");
        if (!reply.StartsWith("OK ")) return new Result(false, reply, localHash, null);
        return new Result(true, reply, localHash, reply[3..].Trim());
    }

    public static FileStream OpenShared(string path) =>
        new(path, FileMode.Open, FileAccess.Read, FileShare.ReadWrite | FileShare.Delete);

    public static string HashFile(string path)
    {
        using var fs = OpenShared(path);
        return Convert.ToHexString(SHA256.HashData(fs)).ToLowerInvariant();
    }
}
