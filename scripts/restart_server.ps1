# Stop ALL DOOGEE chatbot servers, then start fresh on port 8000.
$projectRoot = Split-Path $PSScriptRoot -Parent
$ports = @(8000, 8765, 8777)

foreach ($port in $ports) {
    $connections = Get-NetTCPConnection -LocalPort $port -State Listen -ErrorAction SilentlyContinue
    foreach ($conn in $connections) {
        $procId = $conn.OwningProcess
        if ($procId) {
            Write-Host "Stopping listener on port $port (PID $procId)..."
            Stop-Process -Id $procId -Force -ErrorAction SilentlyContinue
        }
    }
}

Get-CimInstance Win32_Process -Filter "Name = 'python.exe'" -ErrorAction SilentlyContinue |
    Where-Object { $_.CommandLine -match 'app\.server' } |
    ForEach-Object {
        Write-Host "Stopping python app.server (PID $($_.ProcessId))..."
        Stop-Process -Id $_.ProcessId -Force -ErrorAction SilentlyContinue
    }

Start-Sleep -Seconds 1
Set-Location $projectRoot
Write-Host "Starting DOOGEE chatbot on http://127.0.0.1:8000 ..."
python -m app.server --port 8000
