$ErrorActionPreference = "Stop"
$Root = Split-Path -Parent $PSScriptRoot
try { $Host.UI.RawUI.WindowTitle = "广州中考公办高中录取模拟系统" } catch {}

# 清除旧环境 PYTHONHOME/PYTHONPATH 干扰
$env:PYTHONHOME = $null
$env:PYTHONPATH = $null

function Test-PortOpen {
    param([string]$HostName = "127.0.0.1", [int]$Port = 5173)
    try {
        $client = New-Object System.Net.Sockets.TcpClient
        $iar = $client.BeginConnect($HostName, $Port, $null, $null)
        $ok = $iar.AsyncWaitHandle.WaitOne(200, $false)
        if ($ok -and $client.Connected) {
            $client.EndConnect($iar)
            $client.Close()
            return $true
        }
        $client.Close()
    } catch {}
    return $false
}

Write-Host "========================================" -ForegroundColor Cyan
Write-Host "  广州中考公办高中录取模拟系统" -ForegroundColor Cyan
Write-Host "========================================" -ForegroundColor Cyan
Write-Host ""

if (Test-PortOpen -Port 5173) {
    Write-Host "检测到前端已在 http://127.0.0.1:5173/ 运行，正在打开浏览器..." -ForegroundColor Green
    if (-not $env:NO_OPEN_BROWSER) { Start-Process "http://127.0.0.1:5173/" }
    Start-Sleep -Seconds 1
    exit 0
}

Write-Host "[1/2] 检查后端服务..."
$BackendMain = Join-Path $Root "backend\app\main.py"
if (Test-PortOpen -Port 8000) {
    Write-Host "检测到后端已在 http://127.0.0.1:8000 运行，跳过启动" -ForegroundColor Green
} elseif (Test-Path $BackendMain) {
    $BackendDir = Join-Path $Root "backend"
    $VenvPython = Join-Path $BackendDir ".venv\Scripts\python.exe"
    $PythonExe = if (Test-Path $VenvPython) { $VenvPython } else { "python" }
    $prevPref = $ErrorActionPreference
    $ErrorActionPreference = "Continue"
    $depsOk = $false
    try {
        & $PythonExe -c "import fastapi, uvicorn, sqlalchemy, alembic, pydantic_settings" 1>$null 2>$null
        $depsOk = ($LASTEXITCODE -eq 0)
    } catch {
        $depsOk = $false
    } finally {
        $ErrorActionPreference = $prevPref
    }
    if (-not $depsOk) {
        Write-Host "缺少后端依赖，请先执行: pip install -r backend\requirements.txt" -ForegroundColor Red
        Read-Host "按回车键关闭窗口"
        exit 1
    }
    New-Item -ItemType Directory -Force -Path (Join-Path $BackendDir "data") | Out-Null
    New-Item -ItemType Directory -Force -Path (Join-Path $BackendDir "snapshots") | Out-Null
    $SeedScript = Join-Path $Root "scripts\seed_demo.py"
    Push-Location $BackendDir
    $prevPref = $ErrorActionPreference
    $ErrorActionPreference = "Continue"
    try {
        & $PythonExe -m alembic upgrade head
        if ($LASTEXITCODE -ne 0) {
            throw "alembic upgrade head 失败"
        }
        if (Test-Path $SeedScript) {
            & $PythonExe $SeedScript
            if ($LASTEXITCODE -ne 0) {
                throw "默认演示数据初始化失败"
            }
        }
    } finally {
        $ErrorActionPreference = $prevPref
        Pop-Location
    }
    Start-Process -FilePath $PythonExe -ArgumentList "-m", "uvicorn", "app.main:app", "--host", "127.0.0.1", "--port", "8000", "--reload" -WorkingDirectory $BackendDir
    Write-Host "后端已在新窗口启动: http://127.0.0.1:8000" -ForegroundColor Green
} else {
    Write-Host "未检测到 backend\app\main.py，将以 Mock 仿真模式启动前端" -ForegroundColor Yellow
}

Write-Host "[2/2] 启动前端服务 (http://127.0.0.1:5173/)..."
$FrontendDir = Join-Path $Root "frontend"
Push-Location $FrontendDir
try {
    if (-not (Test-Path -LiteralPath "node_modules/vite/package.json") -or
        -not (Test-Path -LiteralPath "node_modules/papaparse/package.json") -or
        -not (Test-Path -LiteralPath "node_modules/read-excel-file/package.json")) {
        Write-Host "首次运行，正在安装前端依赖..."
        npm install
        if ($LASTEXITCODE -ne 0) { throw "npm install 失败" }
    }

    Write-Host "服务就绪后将自动打开浏览器；按 Ctrl+C 或关闭窗口可停止服务。" -ForegroundColor Gray
    Write-Host ""
    if ($env:NO_OPEN_BROWSER) {
        npm run dev -- --host 127.0.0.1 --port 5173
    } else {
        npm run dev -- --host 127.0.0.1 --port 5173 --open
    }
    if ($LASTEXITCODE -ne 0) {
        throw "前端服务异常退出 (退出码: $LASTEXITCODE)"
    }
} catch {
    Write-Host ""
    Write-Host "启动失败: $_" -ForegroundColor Red
    Read-Host "按回车键关闭窗口"
    exit 1
} finally {
    Pop-Location
}
