using System.Diagnostics;
using System.Net.Sockets;
using Common;

namespace ClientGUI;

/// <summary>
/// Client giao diện cho Lab 2.2: kéo thả tệp để UPLOAD, hiển thị tiến trình,
/// so sánh SHA-256, nút ngắt kết nối giữa chừng, ECHO.
/// Toàn bộ giao thức dùng lại lớp Framing / FileUpload trong project Common.
/// </summary>
public class MainForm : Form
{
    static readonly Color Accent = Color.FromArgb(37, 99, 235);
    static readonly Color OkColor = Color.FromArgb(22, 163, 74);
    static readonly Color BadColor = Color.FromArgb(220, 38, 38);
    static readonly Color WarnColor = Color.FromArgb(217, 119, 6);

    readonly TextBox txtHost = new() { Text = "127.0.0.1", Width = 130 };
    readonly NumericUpDown numPort = new() { Minimum = 1, Maximum = 65535, Value = 5000, Width = 80 };
    readonly Button btnConnect = new() { Text = "Kết nối", AutoSize = true };
    readonly Label lblStatus = new() { AutoSize = true, Padding = new Padding(0, 6, 0, 0) };

    readonly Panel dropZone = new() { Dock = DockStyle.Fill, AllowDrop = true, Cursor = Cursors.Hand };
    readonly ProgressBar progress = new() { Dock = DockStyle.Fill, Maximum = 1000 };
    readonly Label lblProgress = new() { Dock = DockStyle.Fill, TextAlign = ContentAlignment.MiddleLeft, Text = "Chưa có tệp nào đang gửi." };
    readonly Button btnAbort = new() { Text = "⛔ Ngắt kết nối giữa chừng", AutoSize = true, Enabled = false };

    readonly ListView list = new() { Dock = DockStyle.Fill, View = View.Details, FullRowSelect = true, GridLines = true };

    readonly TextBox txtEcho = new() { Dock = DockStyle.Fill, PlaceholderText = "Nhập văn bản rồi bấm ECHO…" };
    readonly Button btnEcho = new() { Text = "ECHO", AutoSize = true };
    readonly TextBox txtLog = new() { Dock = DockStyle.Fill, Multiline = true, ReadOnly = true, ScrollBars = ScrollBars.Vertical, BackColor = Color.FromArgb(248, 250, 252) };

    TcpClient? client;
    NetworkStream? stream;
    bool busy;
    bool dragOver;
    volatile bool userAborted;
    readonly Queue<string> queue = new();
    readonly object netLock = new();

    public MainForm()
    {
        Text = "Lab 2.2 – Client truyền tệp (UPLOAD + SHA-256)";
        Font = new Font("Segoe UI", 10f);
        MinimumSize = new Size(900, 650);
        Size = new Size(1150, 780);
        StartPosition = FormStartPosition.CenterScreen;

        // ----- Hàng kết nối -----
        var top = new FlowLayoutPanel { Dock = DockStyle.Fill, AutoSize = true, Padding = new Padding(4), WrapContents = false };
        top.Controls.AddRange([
            new Label { Text = "Server:", AutoSize = true, Padding = new Padding(0, 6, 0, 0) }, txtHost,
            new Label { Text = "Cổng:", AutoSize = true, Padding = new Padding(8, 6, 0, 0) }, numPort,
            btnConnect, lblStatus]);

        // ----- Vùng kéo thả -----
        dropZone.Paint += PaintDropZone;
        dropZone.Resize += (_, _) => dropZone.Invalidate();
        dropZone.DragEnter += (_, e) =>
        {
            if (e.Data?.GetDataPresent(DataFormats.FileDrop) == true) { e.Effect = DragDropEffects.Copy; dragOver = true; dropZone.Invalidate(); }
        };
        dropZone.DragLeave += (_, _) => { dragOver = false; dropZone.Invalidate(); };
        dropZone.DragDrop += (_, e) =>
        {
            dragOver = false; dropZone.Invalidate();
            if (e.Data?.GetData(DataFormats.FileDrop) is string[] paths) Enqueue(paths);
        };
        dropZone.Click += (_, _) =>
        {
            using var dlg = new OpenFileDialog { Multiselect = true, Title = "Chọn tệp để UPLOAD" };
            if (dlg.ShowDialog(this) == DialogResult.OK) Enqueue(dlg.FileNames);
        };

        // ----- Tiến trình -----
        var prog = new TableLayoutPanel { Dock = DockStyle.Fill, AutoSize = true, ColumnCount = 2, RowCount = 2 };
        prog.ColumnStyles.Add(new ColumnStyle(SizeType.Percent, 100));
        prog.ColumnStyles.Add(new ColumnStyle(SizeType.AutoSize));
        prog.RowStyles.Add(new RowStyle(SizeType.Absolute, 30));
        prog.RowStyles.Add(new RowStyle(SizeType.Absolute, 30));
        prog.Controls.Add(progress, 0, 0);
        prog.Controls.Add(btnAbort, 1, 0);
        prog.SetRowSpan(btnAbort, 2);
        prog.Controls.Add(lblProgress, 0, 1);

        // ----- Bảng kết quả -----
        list.Columns.Add("Tệp", 170);
        list.Columns.Add("Kích thước", 95, HorizontalAlignment.Right);
        list.Columns.Add("SHA-256 client", 230);
        list.Columns.Add("SHA-256 server", 230);
        list.Columns.Add("Kết quả", 200);
        list.Columns.Add("Thời gian", 90, HorizontalAlignment.Right);

        list.Resize += (_, _) => FitColumns();
        Shown += (_, _) => FitColumns();

        // ----- ECHO + log -----
        var echo = new TableLayoutPanel { Dock = DockStyle.Fill, AutoSize = true, ColumnCount = 2 };
        echo.ColumnStyles.Add(new ColumnStyle(SizeType.Percent, 100));
        echo.ColumnStyles.Add(new ColumnStyle(SizeType.AutoSize));
        echo.Controls.Add(txtEcho, 0, 0);
        echo.Controls.Add(btnEcho, 1, 0);

        var root = new TableLayoutPanel { Dock = DockStyle.Fill, Padding = new Padding(10), ColumnCount = 1 };
        root.RowStyles.Add(new RowStyle(SizeType.AutoSize));       // kết nối
        root.RowStyles.Add(new RowStyle(SizeType.Absolute, 130));  // kéo thả
        root.RowStyles.Add(new RowStyle(SizeType.AutoSize));       // tiến trình
        root.RowStyles.Add(new RowStyle(SizeType.Percent, 60));    // bảng
        root.RowStyles.Add(new RowStyle(SizeType.AutoSize));       // echo
        root.RowStyles.Add(new RowStyle(SizeType.Percent, 40));    // log
        root.Controls.Add(top, 0, 0);
        root.Controls.Add(dropZone, 0, 1);
        root.Controls.Add(prog, 0, 2);
        root.Controls.Add(list, 0, 3);
        root.Controls.Add(echo, 0, 4);
        root.Controls.Add(txtLog, 0, 5);
        Controls.Add(root);

        btnConnect.Click += (_, _) => { if (client == null) TryConnect(); else Disconnect("Đã ngắt kết nối."); };
        btnAbort.Click += (_, _) => AbortTransfer();
        btnEcho.Click += async (_, _) => await DoEcho();
        txtEcho.KeyDown += async (_, e) => { if (e.KeyCode == Keys.Enter) { e.SuppressKeyPress = true; await DoEcho(); } };
        FormClosing += (_, _) => Disconnect(null);

        UpdateStatus();
    }

    // ================= Kết nối =================
    bool TryConnect()
    {
        try
        {
            var c = new TcpClient();
            c.Connect(txtHost.Text.Trim(), (int)numPort.Value);
            client = c;
            stream = c.GetStream();
            Log($"Đã kết nối {txtHost.Text}:{numPort.Value}");
            UpdateStatus();
            return true;
        }
        catch (Exception ex)
        {
            Log("Không kết nối được: " + ex.Message);
            MessageBox.Show(this, "Không kết nối được server.\n" + ex.Message, "Lỗi kết nối", MessageBoxButtons.OK, MessageBoxIcon.Warning);
            return false;
        }
    }

    void Disconnect(string? msg)
    {
        try { if (stream != null && !busy) Framing.SendMessage(stream, "QUIT"); } catch { }
        client?.Close();
        client = null; stream = null;
        if (msg != null) Log(msg);
        if (!IsDisposed) UpdateStatus();
    }

    void UpdateStatus()
    {
        bool on = client != null;
        lblStatus.Text = on ? "● Đã kết nối" : "● Chưa kết nối";
        lblStatus.ForeColor = on ? OkColor : Color.Gray;
        btnConnect.Text = on ? "Ngắt" : "Kết nối";
        txtHost.Enabled = numPort.Enabled = !on;
        btnConnect.Enabled = !busy;
        btnAbort.Enabled = busy;
        btnEcho.Enabled = !busy;
    }

    // ================= Upload =================
    void Enqueue(IEnumerable<string> paths)
    {
        foreach (var p in paths)
        {
            if (File.Exists(p)) queue.Enqueue(p);
            else Log($"Bỏ qua (không phải tệp): {p}");
        }
        if (!busy) _ = ProcessQueue();
    }

    async Task ProcessQueue()
    {
        while (queue.Count > 0)
        {
            if (client == null && !TryConnect()) { queue.Clear(); return; }
            string path = queue.Dequeue();
            await UploadOne(path);
        }
    }

    async Task UploadOne(string path)
    {
        var fi = new FileInfo(path);
        var row = new ListViewItem([fi.Name, FormatSize(fi.Length), "đang tính…", "", "⏳ Đang gửi…", ""]);
        list.Items.Insert(0, row);
        busy = true; UpdateStatus();
        progress.Value = 0;
        Log($"UPLOAD {fi.Name} ({FormatSize(fi.Length)})");

        // Kiểm tra đọc được tệp trước; lỗi tệp cục bộ ≠ lỗi mạng
        try { using var _ = FileUpload.OpenShared(path); }
        catch (Exception ex)
        {
            SetResult(row, "⚠ Không đọc được tệp", WarnColor);
            row.SubItems[2].Text = "";
            Log($"  Không đọc được tệp: {ex.Message}");
            busy = false; UpdateStatus();
            return;
        }

        var sw = Stopwatch.StartNew();
        long lastUi = 0;
        var s = stream!;
        try
        {
            var r = await Task.Run(() =>
            {
                lock (netLock)
                    return FileUpload.Upload(s, path, progress: (sent, total) =>
                    {
                        if (sw.ElapsedMilliseconds - lastUi < 80 && sent != total) return;
                        lastUi = sw.ElapsedMilliseconds;
                        BeginInvoke(() => ShowProgress(fi.Name, sent, total, sw.Elapsed.TotalSeconds));
                    });
            });
            sw.Stop();
            row.SubItems[2].Text = r.LocalHash;
            row.SubItems[5].Text = $"{sw.Elapsed.TotalSeconds:0.00} s";
            if (!r.Ok)
            {
                SetResult(row, "⚠ Server từ chối: " + r.Reply, WarnColor);
                Log($"  → {r.Reply}");
            }
            else
            {
                row.SubItems[3].Text = r.ServerHash;
                SetResult(row, r.HashMatch ? "✅ KHỚP – nhận đúng" : "❌ KHÔNG KHỚP", r.HashMatch ? OkColor : BadColor);
                Log($"  SHA-256 client: {r.LocalHash}");
                Log($"  SHA-256 server: {r.ServerHash}  → {(r.HashMatch ? "KHỚP" : "KHÔNG KHỚP")}");
                ShowProgress(fi.Name, fi.Length, fi.Length, sw.Elapsed.TotalSeconds);
            }
        }
        catch (Exception ex)
        {
            SetResult(row, "⛔ Ngắt giữa chừng – server hủy tệp", BadColor);
            if (row.SubItems[2].Text == "đang tính…") row.SubItems[2].Text = "";
            lblProgress.Text = $"Đã ngắt khi đang gửi {fi.Name} ({progress.Value / 10.0:0.0}%).";
            if (userAborted)
                Log($"  Đã đóng socket khi đang gửi {fi.Name} ({progress.Value / 10.0:0.0}%). Server sẽ phát hiện thiếu dữ liệu và xóa tệp tạm.");
            else
                Log($"  Mất kết nối khi đang gửi {fi.Name}: {ex.Message}");
            userAborted = false;
            queue.Clear();
            client?.Close(); client = null; stream = null;
        }
        finally
        {
            busy = false; UpdateStatus();
        }
    }

    void AbortTransfer()
    {
        if (!busy || client == null) return;
        userAborted = true;
        Log("Người dùng bấm NGẮT KẾT NỐI giữa chừng.");
        client.Client.LingerState = new LingerOption(true, 0); // đóng ngay kiểu RST
        client.Close();
    }

    void ShowProgress(string name, long sent, long total, double secs)
    {
        progress.Value = total == 0 ? 1000 : (int)(sent * 1000 / total);
        double mbps = secs > 0 ? sent / 1048576.0 / secs : 0;
        lblProgress.Text = $"{name}: {FormatSize(sent)} / {FormatSize(total)}  ({progress.Value / 10.0:0.0}%)  –  {mbps:0.0} MB/s";
    }

    static void SetResult(ListViewItem row, string text, Color color)
    {
        row.UseItemStyleForSubItems = false;
        row.SubItems[4].Text = text;
        row.SubItems[4].ForeColor = color;
        row.SubItems[4].Font = new Font(row.ListView!.Font, FontStyle.Bold);
    }

    // ================= ECHO =================
    async Task DoEcho()
    {
        if (busy) return;
        string text = txtEcho.Text;
        if (client == null && !TryConnect()) return;
        var s = stream!;
        try
        {
            string? reply = await Task.Run(() =>
            {
                lock (netLock)
                {
                    Framing.SendMessage(s, "ECHO");
                    Framing.SendMessage(s, text);
                    return Framing.ReceiveMessage(s);
                }
            });
            Log($"ECHO \"{text}\" → server trả: \"{reply}\"");
            txtEcho.SelectAll();
        }
        catch (Exception ex)
        {
            Log("ECHO lỗi: " + ex.Message);
            client?.Close(); client = null; stream = null; UpdateStatus();
        }
    }

    // ================= Tiện ích =================
    // Chia độ rộng cột theo tỉ lệ để không bị cắt chữ ở mọi DPI / kích thước cửa sổ.
    // Cột Kích thước và Thời gian có độ rộng tối thiểu đo theo font thực tế.
    void FitColumns()
    {
        if (list.Columns.Count < 6) return;
        int w = list.ClientSize.Width - 4;
        int sizeW = TextRenderer.MeasureText("Kích thước", list.Font).Width + 24;
        sizeW = Math.Max(sizeW, TextRenderer.MeasureText("999,99 MB", list.Font).Width + 24);
        int timeW = TextRenderer.MeasureText("Thời gian", list.Font).Width + 24;
        int rest = Math.Max(w - sizeW - timeW, 300);
        list.BeginUpdate();
        list.Columns[1].Width = sizeW;
        list.Columns[5].Width = timeW;
        list.Columns[0].Width = rest * 18 / 100;  // Tệp
        list.Columns[2].Width = rest * 30 / 100;  // SHA client
        list.Columns[3].Width = rest * 30 / 100;  // SHA server
        list.Columns[4].Width = rest - list.Columns[0].Width - list.Columns[2].Width - list.Columns[3].Width; // Kết quả
        list.EndUpdate();
    }

    void PaintDropZone(object? sender, PaintEventArgs e)
    {
        var g = e.Graphics;
        g.SmoothingMode = System.Drawing.Drawing2D.SmoothingMode.AntiAlias;
        var rc = new Rectangle(1, 1, dropZone.Width - 3, dropZone.Height - 3);
        g.Clear(dragOver ? Color.FromArgb(219, 234, 254) : Color.FromArgb(241, 245, 249));
        using var pen = new Pen(dragOver ? Accent : Color.FromArgb(148, 163, 184), 2) { DashStyle = System.Drawing.Drawing2D.DashStyle.Dash };
        g.DrawRectangle(pen, rc);
        using var big = new Font("Segoe UI", 14f, FontStyle.Bold);
        using var small = new Font("Segoe UI", 10f);
        var fmt = new StringFormat { Alignment = StringAlignment.Center, LineAlignment = StringAlignment.Center };
        var top = new Rectangle(rc.X, rc.Y, rc.Width, rc.Height / 2 + 10);
        var bottom = new Rectangle(rc.X, rc.Y + rc.Height / 2 + 5, rc.Width, rc.Height / 2 - 10);
        TextRenderer.DrawText(g, dragOver ? "Thả tệp vào đây để gửi" : "📂  Kéo thả tệp vào đây", big, top, dragOver ? Accent : Color.FromArgb(51, 65, 85),
            TextFormatFlags.HorizontalCenter | TextFormatFlags.Bottom);
        TextRenderer.DrawText(g, "hoặc bấm để chọn tệp · có thể thả nhiều tệp cùng lúc", small, bottom, Color.Gray,
            TextFormatFlags.HorizontalCenter | TextFormatFlags.Top);
    }

    void Log(string msg)
    {
        if (IsDisposed) return;
        txtLog.AppendText($"{DateTime.Now:HH:mm:ss}  {msg}{Environment.NewLine}");
    }

    static string FormatSize(long b) => b switch
    {
        >= 1L << 30 => $"{b / (double)(1L << 30):0.00} GB",
        >= 1L << 20 => $"{b / (double)(1L << 20):0.00} MB",
        >= 1L << 10 => $"{b / 1024.0:0.0} KB",
        _ => $"{b} B"
    };
}
