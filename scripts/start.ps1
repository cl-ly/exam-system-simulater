$ErrorActionPreference = "Stop"
$Root = Split-Path -Parent $PSScriptRoot
try { $Host.UI.RawUI.WindowTitle = "广州中考公办高中录取模拟系统" } catch {}

# 清除旧环境干扰并统一 UTF-8 编码
$env:PYTHONHOME = $null
$env:PYTHONPATH = $null
$env:PYTHONUTF8 = "1"

function Stop-WithError {
    param([string]$Message)
    Write-Host ""
    Write-Host $Message -ForegroundColor Red
    if (-not $env:NO_PAUSE -and -not [Console]::IsInputRedirected) {
        Read-Host "按回车键关闭窗口" | Out-Null
    }
    exit 1
}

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

function Get-PortOwnerInfo {
    param([int]$Port, [string]$RootPath)
    $rootNorm = $RootPath.TrimEnd('\').ToLowerInvariant()
    $matchesRoot = $false
    $summary = ""
    try {
        $conns = Get-NetTCPConnection -State Listen -LocalPort $Port -ErrorAction Stop
        $first = $conns | Select-Object -First 1
        if ($first) {
            $curPid = [int]$first.OwningProcess
            $summary = "PID=$curPid"
            for ($depth = 0; $depth -lt 4 -and $curPid -gt 0; $depth++) {
                $proc = Get-CimInstance Win32_Process -Filter "ProcessId=$curPid" -ErrorAction SilentlyContinue
                if (-not $proc) { break }
                if ($depth -eq 0 -and $proc.Name) {
                    $summary = "PID=$curPid ($($proc.Name))"
                }
                if ($proc.CommandLine -and $proc.CommandLine.ToLowerInvariant().Contains($rootNorm)) {
                    $matchesRoot = $true
                    break
                }
                $curPid = [int]$proc.ParentProcessId
            }
        }
    } catch {}
    return @{ MatchesRoot = $matchesRoot; Summary = $summary }
}

function Test-HealthOk {
    param([int]$Port = 8000)
    try {
        $resp = Invoke-WebRequest -UseBasicParsing "http://127.0.0.1:$Port/api/health" -TimeoutSec 2
        return ($resp.StatusCode -eq 200)
    } catch {
        return $false
    }
}

function Test-BackendDeps {
    param([string]$PythonExe)
    if (-not (Test-Path $PythonExe) -and -not (Get-Command $PythonExe -ErrorAction SilentlyContinue)) {
        return $false
    }
    $prevPref = $ErrorActionPreference
    $ErrorActionPreference = "Continue"
    try {
        & $PythonExe -c "import fastapi, uvicorn, sqlalchemy, alembic, pydantic, pydantic_settings, openpyxl, multipart" 1>$null 2>$null
        return ($LASTEXITCODE -eq 0)
    } catch {
        return $false
    } finally {
        $ErrorActionPreference = $prevPref
    }
}

function Find-BasePython {
    $candidates = @(
        @{ Exe = "py"; Args = @("-3.12") },
        @{ Exe = "py"; Args = @("-3.11") },
        @{ Exe = "py"; Args = @("-3.13") },
        @{ Exe = "py"; Args = @("-3") },
        @{ Exe = "python3"; Args = @() },
        @{ Exe = "python"; Args = @() }
    )
    $prevPref = $ErrorActionPreference
    $ErrorActionPreference = "Continue"
    try {
        foreach ($cand in $candidates) {
            if (-not (Get-Command $cand.Exe -ErrorAction SilentlyContinue)) { continue }
            & $cand.Exe @($cand.Args) -c "import sys; raise SystemExit(0 if sys.version_info >= (3, 11) else 1)" 1>$null 2>$null
            if ($LASTEXITCODE -eq 0) {
                return $cand
            }
        }
    } finally {
        $ErrorActionPreference = $prevPref
    }
    return $null
}

Write-Host "========================================" -ForegroundColor Cyan
Write-Host "  广州中考公办高中录取模拟系统" -ForegroundColor Cyan
Write-Host "========================================" -ForegroundColor Cyan
Write-Host ""

if (Test-PortOpen -Port 5173) {
    $owner = Get-PortOwnerInfo -Port 5173 -RootPath $Root
    if ($owner.MatchesRoot) {
        Write-Host "检测到当前项目前端已在 http://127.0.0.1:5173/ 运行，正在打开浏览器..." -ForegroundColor Green
        if (-not $env:NO_OPEN_BROWSER) { Start-Process "http://127.0.0.1:5173/" }
        Start-Sleep -Seconds 1
        exit 0
    }
    Stop-WithError "端口 5173 已被其他进程占用 ($($owner.Summary))，请先关闭旧实例后再启动当前目录。"
}

Write-Host "[1/2] 检查后端服务..."
$BackendMain = Join-Path $Root "backend\app\main.py"
$BackendReady = $false

if (Test-PortOpen -Port 8000) {
    $owner = Get-PortOwnerInfo -Port 8000 -RootPath $Root
    if (-not $owner.MatchesRoot) {
        Stop-WithError "端口 8000 已被其他进程占用 ($($owner.Summary))，请先关闭旧实例后再启动，避免连错数据库。"
    }
    if (-not (Test-HealthOk -Port 8000)) {
        Stop-WithError "检测到端口 8000 进程但健康检查未通过，请查看后端日志。"
    }
    Write-Host "检测到当前项目后端已在 http://127.0.0.1:8000 运行，跳过启动" -ForegroundColor Green
    $BackendReady = $true
} elseif (Test-Path $BackendMain) {
    $BackendDir = Join-Path $Root "backend"
    $VenvDir = Join-Path $BackendDir ".venv"
    $VenvPython = Join-Path $VenvDir "Scripts\python.exe"
    $ReqFile = Join-Path $BackendDir "requirements.txt"
    $UvCmd = Get-Command uv -ErrorAction SilentlyContinue

    $prevPref = $ErrorActionPreference
    $ErrorActionPreference = "Continue"
    try {
        if (-not (Test-Path $VenvPython)) {
            Write-Host "首次运行，正在创建后端虚拟环境 backend\.venv..."
            if ($UvCmd) {
                & $UvCmd.Source venv --seed $VenvDir
                if ($LASTEXITCODE -ne 0) { Write-Host "uv 创建虚拟环境失败，尝试系统 Python..." -ForegroundColor Yellow }
            }
            if (-not (Test-Path $VenvPython)) {
                $basePy = Find-BasePython
                if (-not $basePy) {
                    throw "未找到 Python 3.11+，请先安装 Python 3.11/3.12 或 uv。"
                }
                & $basePy.Exe @($basePy.Args) -m venv $VenvDir
                if ($LASTEXITCODE -ne 0 -or -not (Test-Path $VenvPython)) {
                    throw "创建虚拟环境 backend\.venv 失败。"
                }
            }
        }

        if (-not (Test-BackendDeps -PythonExe $VenvPython)) {
            Write-Host "正在安装后端依赖..."
            if ($UvCmd) {
                & $UvCmd.Source pip install --python $VenvPython -r $ReqFile
            } else {
                & $VenvPython -m pip install -r $ReqFile
            }
            if ($LASTEXITCODE -ne 0 -or -not (Test-BackendDeps -PythonExe $VenvPython)) {
                throw "后端依赖安装失败，请检查网络后重试: pip install -r backend\requirements.txt"
            }
        }

        New-Item -ItemType Directory -Force -Path (Join-Path $BackendDir "data") | Out-Null
        New-Item -ItemType Directory -Force -Path (Join-Path $BackendDir "snapshots") | Out-Null
        $SeedScript = Join-Path $Root "scripts\seed_demo.py"

        Push-Location $BackendDir
        try {
            & $VenvPython -m alembic upgrade head
            if ($LASTEXITCODE -ne 0) {
                throw "alembic upgrade head 失败"
            }
            if (Test-Path $SeedScript) {
                & $VenvPython $SeedScript
                if ($LASTEXITCODE -ne 0) {
                    throw "默认演示数据初始化失败"
                }
            } else {
                & $VenvPython -m app.db.seed
                if ($LASTEXITCODE -ne 0) {
                    throw "默认演示数据初始化失败"
                }
            }
        } finally {
            Pop-Location
        }
    } catch {
        Stop-WithError "后端准备失败: $_"
    } finally {
        $ErrorActionPreference = $prevPref
    }

    $backendProc = Start-Process -FilePath $VenvPython -ArgumentList "-m", "uvicorn", "app.main:app", "--host", "127.0.0.1", "--port", "8000", "--reload" -WorkingDirectory $BackendDir -PassThru
    Write-Host "正在等待后端就绪 (http://127.0.0.1:8000)..."
    for ($i = 0; $i -lt 100; $i++) {
        Start-Sleep -Milliseconds 250
        if ($backendProc.HasExited) {
            Stop-WithError "后端进程已提前退出 (退出码: $($backendProc.ExitCode))，请检查后端日志。"
        }
        if (Test-HealthOk -Port 8000) {
            $BackendReady = $true
            break
        }
    }
    if (-not $BackendReady) {
        Stop-WithError "后端启动超时，请检查新打开的后端窗口日志。"
    }
    Write-Host "后端已就绪: http://127.0.0.1:8000" -ForegroundColor Green
} else {
    Write-Host "未检测到 backend\app\main.py，将以 Mock 仿真模式启动前端" -ForegroundColor Yellow
}

Write-Host "[2/2] 启动前端服务 (http://127.0.0.1:5173/)..."
$FrontendDir = Join-Path $Root "frontend"
$prevMock = $env:VITE_USE_MOCK
Push-Location $FrontendDir
try {
    $prevPref = $ErrorActionPreference
    $ErrorActionPreference = "Continue"
    try {
        if (-not (Test-Path -LiteralPath "node_modules/vite/package.json") -or
            -not (Test-Path -LiteralPath "node_modules/papaparse/package.json") -or
            -not (Test-Path -LiteralPath "node_modules/read-excel-file/package.json")) {
            Write-Host "首次运行，正在安装前端依赖..."
            if ((Test-Path -LiteralPath "package-lock.json") -and -not (Test-Path -LiteralPath "node_modules")) {
                npm ci
                if ($LASTEXITCODE -ne 0) { npm install }
            } else {
                npm install
            }
            if ($LASTEXITCODE -ne 0) { throw "前端依赖安装失败" }
        }

        $env:VITE_USE_MOCK = if ($BackendReady) { "false" } else { "true" }
        $modeLabel = if ($BackendReady) { "后端服务 (VITE_USE_MOCK=false)" } else { "本地演示 (Mock)" }
        Write-Host "当前数据来源: $modeLabel" -ForegroundColor Cyan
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
    } finally {
        $ErrorActionPreference = $prevPref
    }
} catch {
    Stop-WithError "启动失败: $_"
} finally {
    $env:VITE_USE_MOCK = $prevMock
    Pop-Location
}
