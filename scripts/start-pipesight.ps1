param(
    [string]$Python = "",
    [string]$Device = "0",
    [string]$Checkpoint = ""
)

$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $PSScriptRoot
if (!$Python) { $Python = Join-Path $root ".venv-gpu\Scripts\python.exe" }
if (!$Checkpoint) { $Checkpoint = Join-Path $root "..\runs\sewer-demo\weights\best.pt" }
$Python = (Resolve-Path -LiteralPath $Python).Path
$Checkpoint = (Resolve-Path -LiteralPath $Checkpoint).Path
$node = (Get-Command node.exe).Source
$null = Get-Command ffmpeg, ffprobe
$frontend = Join-Path $root "frontend"
if (!(Test-Path (Join-Path $frontend "node_modules\next\dist\bin\next"))) {
    throw "Install frontend dependencies with npm ci from the frontend directory."
}
if (Get-NetTCPConnection -State Listen -LocalPort 18137,13137 -ErrorAction SilentlyContinue) {
    throw "PipeSight needs free localhost ports 18137 and 13137."
}
$data = (New-Item -ItemType Directory -Path (Join-Path $root "data\local") -Force).FullName
$env:PYTHONPATH = Join-Path $root "backend"
$env:APP_DATA_DIR = $data
$env:APP_QUEUE_MODE = "sync"
$env:APP_PUBLIC_BASE_URL = "http://127.0.0.1:18137"
$env:APP_ANALYSIS_SAMPLE_FPS = "2"
$env:APP_ANALYSIS_MAX_FRAMES = "240"
$env:PIPESIGHT_MODEL_PATH = $Checkpoint
$env:PIPESIGHT_DEVICE = $Device
$env:YOLO_CONFIG_DIR = (New-Item -ItemType Directory -Path (Join-Path $data "yolo-settings") -Force).FullName
$env:YOLO_OFFLINE = "true"
$env:YOLO_AUTOINSTALL = "false"
$env:NEXT_PUBLIC_API_BASE_URL = $env:APP_PUBLIC_BASE_URL
$env:NEXT_PUBLIC_WS_BASE_URL = "ws://127.0.0.1:18137"
$env:NEXT_PUBLIC_MODEL_ID = "pipesight-yolo11n"
$env:NEXT_TELEMETRY_DISABLED = "1"

$backend = Start-Process -FilePath $Python -ArgumentList "-m","uvicorn","app.main:app","--host","127.0.0.1","--port","18137" `
    -WorkingDirectory $root -WindowStyle Hidden -PassThru `
    -RedirectStandardOutput (Join-Path $data "backend.stdout.log") -RedirectStandardError (Join-Path $data "backend.stderr.log")
$web = Start-Process -FilePath $node -ArgumentList "node_modules/next/dist/bin/next","dev","--hostname","127.0.0.1","--port","13137" `
    -WorkingDirectory $frontend -WindowStyle Hidden -PassThru `
    -RedirectStandardOutput (Join-Path $data "frontend.stdout.log") -RedirectStandardError (Join-Path $data "frontend.stderr.log")
Write-Output "PipeSight http://127.0.0.1:13137 (frontend PID $($web.Id), backend PID $($backend.Id))."
