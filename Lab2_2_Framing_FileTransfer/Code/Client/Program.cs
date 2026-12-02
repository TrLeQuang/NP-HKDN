using System.Net.Sockets;
using System.Text;
using Common;

// Cách chạy: dotnet run --project Client [host=127.0.0.1] [cổng=5000]
string host = args.Length > 0 ? args[0] : "127.0.0.1";
int port = args.Length > 1 ? int.Parse(args[1]) : 5000;
Console.OutputEncoding = Encoding.UTF8;
Console.InputEncoding = Encoding.UTF8;

using var client = new TcpClient(host, port);
NetworkStream s = client.GetStream();
Console.WriteLine($"Đã kết nối {host}:{port}");
Console.WriteLine("Lệnh: UPLOAD <đường dẫn tệp> | ECHO <văn bản> | QUIT");

while (true)
{
    Console.Write("> ");
    string? line = Console.ReadLine()?.Trim();
    if (line == null || line.Equals("QUIT", StringComparison.OrdinalIgnoreCase))
    {
        Framing.SendMessage(s, "QUIT");
        break;
    }
    try
    {
        if (line.StartsWith("UPLOAD ", StringComparison.OrdinalIgnoreCase))
        {
            string path = line[7..].Trim().Trim('"');
            if (!File.Exists(path)) { Console.WriteLine("Không tìm thấy tệp."); continue; }

            var r = FileUpload.Upload(s, path);
            if (!r.Ok) { Console.WriteLine("Server từ chối: " + r.Reply); continue; }
            Console.WriteLine($"SHA-256 cục bộ : {r.LocalHash}");
            Console.WriteLine($"SHA-256 server : {r.ServerHash}");
            Console.WriteLine(r.HashMatch ? "=> KHỚP: tệp được nhận đúng." : "=> KHÔNG KHỚP: tệp bị lỗi!");
        }
        else if (line.StartsWith("ECHO ", StringComparison.OrdinalIgnoreCase))
        {
            Framing.SendMessage(s, "ECHO");
            Framing.SendMessage(s, line[5..]);
            Console.WriteLine("Server: " + Framing.ReceiveMessage(s));
        }
        else Console.WriteLine("Lệnh không hợp lệ.");
    }
    catch (Exception ex)
    {
        Console.WriteLine("Lỗi kết nối: " + ex.Message);
        break;
    }
}
