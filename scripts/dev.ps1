# Start backend (FastAPI) and frontend (Vite) for development, each in its own window.
$root = Split-Path $PSScriptRoot -Parent

Start-Process powershell -ArgumentList "-NoExit", "-Command", "cd '$root\backend'; .\.venv\Scripts\python.exe run.py"
Start-Process powershell -ArgumentList "-NoExit", "-Command", "cd '$root\frontend'; npm run dev"

Write-Host "Backend  -> http://127.0.0.1:8000/docs"
Write-Host "Frontend -> http://localhost:5173"
