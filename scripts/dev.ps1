# Run backend (FastAPI) and frontend (Vite) in THIS window; Ctrl+C stops both.
$root = Split-Path $PSScriptRoot -Parent

# Resolve the API port from the shared .env (falls back to 8000) so the
# printed Swagger URL matches what the backend actually binds.
$apiPort = 8000
$envFile = Join-Path $root '.env'
if (Test-Path $envFile) {
    $match = Select-String -Path $envFile -Pattern '^\s*API_PORT=(\d+)' | Select-Object -First 1
    if ($match) { $apiPort = $match.Matches[0].Groups[1].Value }
}

# Backend shares this console (-NoNewWindow): its logs interleave below and it
# receives the same Ctrl+C; the finally block is the safety net.
$backend = Start-Process -FilePath "$root\backend\.venv\Scripts\python.exe" `
    -ArgumentList 'run.py' -WorkingDirectory "$root\backend" -NoNewWindow -PassThru

Write-Host ""
Write-Host "Backend  -> http://127.0.0.1:$apiPort/docs"
Write-Host "Frontend -> see the Vite banner below (5173, or the next free port)"
Write-Host "Ctrl+C stops both servers."
Write-Host ""

# Python needs a few seconds to import pandas/yfinance before uvicorn binds;
# wait for the port so the browser never sees a transient proxy ECONNREFUSED.
Write-Host "Waiting for the backend to come up..."
$deadline = (Get-Date).AddSeconds(30)
$ready = $false
while (-not $ready -and (Get-Date) -lt $deadline -and -not $backend.HasExited) {
    try {
        $probe = New-Object Net.Sockets.TcpClient('127.0.0.1', [int]$apiPort)
        $probe.Close()
        $ready = $true
    } catch { Start-Sleep -Milliseconds 500 }
}
if ($backend.HasExited) {
    Write-Host "Backend exited during startup - check the errors above (port taken?)."
} elseif (-not $ready) {
    Write-Host "Backend still not responding after 30s; starting Vite anyway."
}

Push-Location "$root\frontend"
try {
    npm run dev   # foreground: its exit (or Ctrl+C) ends the script
}
finally {
    Pop-Location
    if ($backend -and -not $backend.HasExited) {
        Stop-Process -Id $backend.Id -Force -ErrorAction SilentlyContinue
        Write-Host 'Backend stopped.'
    }
}
