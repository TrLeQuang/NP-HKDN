# Build, bật server trên cổng 5050, chạy toàn bộ kiểm thử, tắt server.
# Kết quả: ..\KetQuaKiemThu.md (thư mục nộp bài) và server-log.txt
$ErrorActionPreference = 'Stop'
Set-Location $PSScriptRoot
[Console]::OutputEncoding = [Text.Encoding]::UTF8

dotnet build Lab22.sln -c Release -v q --nologo
if ($LASTEXITCODE -ne 0) { exit 1 }

$port = 5050
$up = Join-Path $PSScriptRoot 'test-uploads'
if (Test-Path $up) { Remove-Item $up -Recurse -Force }

$srv = Start-Process dotnet -ArgumentList "Server/bin/Release/net9.0/Server.dll $port `"$up`"" `
    -PassThru -NoNewWindow -RedirectStandardOutput server-log.txt -RedirectStandardError server-err.txt
try {
    dotnet Tests/bin/Release/net9.0/Tests.dll $port $up ..\KetQuaKiemThu.md
    $code = $LASTEXITCODE
    if ($srv.HasExited) { Write-Host 'WARNING: server stopped during tests!'; $code = 1 }
    else { Write-Host 'Server still running after all tests.' }
}
finally {
    if (-not $srv.HasExited) { Stop-Process -Id $srv.Id }
}
exit $code
