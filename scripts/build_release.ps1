param(
    [string]$Version = "v1.0.0"
)

$ErrorActionPreference = "Stop"
$Root = Split-Path -Parent $PSScriptRoot
$env:PYTHONHOME = $null
$env:PYTHONPATH = $null

$FrontendDir = Join-Path $Root "frontend"
$BackendDir = Join-Path $Root "backend"
$BuildDir = Join-Path $Root "build"
$ReleaseDir = Join-Path $Root "release"
$AppName = "gz-admission-sim"
$StageDir = Join-Path $BuildDir "dist\$AppName"
$ZipPath = Join-Path $ReleaseDir "$AppName-win64-$Version.zip"

Write-Host "[1/4] 构建前端 (VITE_USE_MOCK=false)..."
Push-Location $FrontendDir
try {
    if (-not (Test-Path -LiteralPath "node_modules/vite/package.json")) {
        npm ci
        if ($LASTEXITCODE -ne 0) { throw "前端依赖安装失败" }
    }
    $env:VITE_USE_MOCK = "false"
    npm run build
    if ($LASTEXITCODE -ne 0) { throw "前端构建失败" }
} finally {
    $env:VITE_USE_MOCK = $null
    Pop-Location
}

Write-Host "[2/4] 使用 PyInstaller 打包独立可执行目录..."
if (Test-Path $BuildDir) { Remove-Item -Recurse -Force $BuildDir }
New-Item -ItemType Directory -Force -Path $BuildDir | Out-Null
New-Item -ItemType Directory -Force -Path $ReleaseDir | Out-Null

$FrontendDist = Join-Path $FrontendDir "dist"
$SmallDataset = Join-Path $BackendDir "tests\golden\small_dataset.json"
$EntryScript = Join-Path $BackendDir "desktop.py"

$PyArgs = @(
    "run", "--no-project", "--python", "3.12",
    "--with-requirements", (Join-Path $BackendDir "requirements.txt"),
    "--with", "pyinstaller",
    "pyinstaller",
    "--onedir",
    "--noconfirm",
    "--clean",
    "--name", $AppName,
    "--paths", $BackendDir,
    "--distpath", (Join-Path $BuildDir "dist"),
    "--workpath", (Join-Path $BuildDir "work"),
    "--specpath", $BuildDir,
    "--add-data", "$FrontendDist;frontend_dist",
    "--add-data", "$SmallDataset;.",
    "--collect-submodules", "uvicorn",
    "--collect-submodules", "app",
    "--hidden-import", "sqlalchemy.dialects.sqlite",
    "--hidden-import", "openpyxl",
    "--hidden-import", "multipart",
    "--exclude-module", "psycopg",
    "--exclude-module", "psycopg_binary",
    "--exclude-module", "pytest",
    $EntryScript
)

& uv @PyArgs
if ($LASTEXITCODE -ne 0) { throw "PyInstaller 打包失败" }

Write-Host "[3/4] 写入使用说明并压缩发布包..."
$GuideText = @"
广州中考公办高中录取模拟系统（Windows 独立版 $Version）

使用方式：
1. 将本压缩包完整解压到任意目录（不要在压缩包内直接双击）。
2. 双击运行 $AppName.exe，等待浏览器自动打开 http://127.0.0.1:8000/。
3. 首次启动会自动建库并导入 16 名考生示例数据。
4. 使用期间请保持命令行窗口开启；关闭窗口或按 Ctrl+C 停止服务。
5. 运行产生的数据与快照保存在同级 data\ 和 snapshots\ 目录中。
"@
[System.IO.File]::WriteAllText((Join-Path $StageDir "使用说明.txt"), $GuideText, [System.Text.UTF8Encoding]::new($false))

if (Test-Path $ZipPath) { Remove-Item -Force $ZipPath }
Compress-Archive -Path "$StageDir\*" -DestinationPath $ZipPath -CompressionLevel Optimal

Write-Host "[4/4] 完成: $ZipPath"
$sizeMb = [math]::Round((Get-Item $ZipPath).Length / 1MB, 1)
Write-Host "压缩包体积: $sizeMb MB"
