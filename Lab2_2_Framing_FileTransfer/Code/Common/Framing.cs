using System.Buffers.Binary;
using System.Text;

namespace Common;

/// <summary>
/// Định khung thông điệp bằng tiền tố độ dài (mục 2.6 bài giảng).
/// Khung: [4 byte độ dài, big-endian][nội dung].
/// Mở rộng so với bài giảng: gửi/nhận được mảng byte (dữ liệu nhị phân),
/// không chỉ chuỗi UTF-8; dùng Stream để kiểm thử được cả với MemoryStream.
/// </summary>
public static class Framing
{
    public const int DefaultMaxLen = 1_048_576; // 1 MB

    // ---------- Khung nhị phân ----------
    public static void SendFrame(Stream s, ReadOnlySpan<byte> body)
    {
        Span<byte> header = stackalloc byte[4];
        BinaryPrimitives.WriteInt32BigEndian(header, body.Length);
        s.Write(header);
        s.Write(body);
        s.Flush();
    }

    /// <returns>Nội dung khung; null nếu bên kia đã đóng kết nối.</returns>
    public static byte[]? ReceiveFrame(Stream s, int maxLen = DefaultMaxLen)
    {
        byte[] header = new byte[4];
        if (!ReadExactly(s, header)) return null;
        int len = BinaryPrimitives.ReadInt32BigEndian(header);
        // Kiểm tra độ dài TRƯỚC khi cấp phát bộ nhớ
        if (len < 0 || len > maxLen)
            throw new InvalidDataException($"Độ dài thông điệp không hợp lệ: {len}");
        byte[] body = new byte[len];
        if (!ReadExactly(s, body)) return null;
        return body;
    }

    // ---------- Khung văn bản (như bài giảng) ----------
    public static void SendMessage(Stream s, string msg) => SendFrame(s, Encoding.UTF8.GetBytes(msg));

    public static string? ReceiveMessage(Stream s, int maxLen = DefaultMaxLen)
    {
        byte[]? body = ReceiveFrame(s, maxLen);
        return body == null ? null : Encoding.UTF8.GetString(body);
    }

    // ---------- Số nguyên 8 byte (độ dài tệp, cho phép tệp > 2 GB) ----------
    public static void SendInt64(Stream s, long value)
    {
        Span<byte> buf = stackalloc byte[8];
        BinaryPrimitives.WriteInt64BigEndian(buf, value);
        s.Write(buf);
        s.Flush();
    }

    public static long? ReceiveInt64(Stream s)
    {
        byte[] buf = new byte[8];
        if (!ReadExactly(s, buf)) return null;
        return BinaryPrimitives.ReadInt64BigEndian(buf);
    }

    /// <summary>Đọc lặp cho đến khi đủ buf.Length byte. False nếu kết nối đóng giữa chừng.</summary>
    public static bool ReadExactly(Stream s, Span<byte> buf)
    {
        int read = 0;
        while (read < buf.Length)
        {
            int n = s.Read(buf[read..]);
            if (n == 0) return false; // kết nối đóng
            read += n;
        }
        return true;
    }
}
