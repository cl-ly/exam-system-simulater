#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
unset PYTHONHOME PYTHONPATH
export PYTHONUTF8=1

port_open() {
  local port="$1"
  local py=""
  if command -v python3 >/dev/null 2>&1; then
    py="python3"
  elif command -v python >/dev/null 2>&1; then
    py="python"
  fi
  if [ -n "$py" ]; then
    "$py" - "$port" <<'PY'
import socket, sys
port = int(sys.argv[1])
with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
    s.settimeout(0.2)
    raise SystemExit(0 if s.connect_ex(("127.0.0.1", port)) == 0 else 1)
PY
    return $?
  fi
  return 1
}

wait_health() {
  local py="$1"
  local pid="$2"
  for _ in $(seq 1 100); do
    if ! kill -0 "$pid" 2>/dev/null; then
      echo "后端进程已提前退出，请检查上方日志。" >&2
      return 1
    fi
    if "$py" - <<'PY' >/dev/null 2>&1
import urllib.request
with urllib.request.urlopen("http://127.0.0.1:8000/api/health", timeout=1) as resp:
    raise SystemExit(0 if resp.status == 200 else 1)
PY
    then
      return 0
    fi
    sleep 0.25
  done
  echo "后端启动超时，请检查上方日志。" >&2
  return 1
}

deps_ok() {
  "$1" -c "import fastapi, uvicorn, sqlalchemy, alembic, pydantic, pydantic_settings, openpyxl, multipart" >/dev/null 2>&1
}

find_base_python() {
  for cand in python3.12 python3.11 python3.13 python3 python; do
    if command -v "$cand" >/dev/null 2>&1 &&
       "$cand" -c "import sys; raise SystemExit(0 if sys.version_info >= (3, 11) else 1)" >/dev/null 2>&1; then
      echo "$cand"
      return 0
    fi
  done
  return 1
}

if port_open 5173; then
  echo "端口 5173 已被占用，请先关闭旧实例后再启动当前目录。" >&2
  exit 1
fi

BACKEND_READY=0
echo "[1/2] 检查后端服务..."
if [ -f "$ROOT_DIR/backend/app/main.py" ]; then
  if port_open 8000; then
    echo "端口 8000 已被占用，请先关闭旧实例后再启动，避免连错数据库。" >&2
    exit 1
  fi

  BACKEND_DIR="$ROOT_DIR/backend"
  VENV_DIR="$BACKEND_DIR/.venv"
  if [ -x "$VENV_DIR/bin/python" ]; then
    PYTHON_BIN="$VENV_DIR/bin/python"
  else
    echo "首次运行，正在创建后端虚拟环境 backend/.venv..."
    if command -v uv >/dev/null 2>&1; then
      uv venv --seed "$VENV_DIR" || true
    fi
    if [ ! -x "$VENV_DIR/bin/python" ]; then
      BASE_PY="$(find_base_python || true)"
      if [ -z "$BASE_PY" ]; then
        echo "未找到 Python 3.11+，请先安装 Python 3.11/3.12 或 uv。" >&2
        exit 1
      fi
      "$BASE_PY" -m venv "$VENV_DIR"
    fi
    PYTHON_BIN="$VENV_DIR/bin/python"
  fi

  if ! deps_ok "$PYTHON_BIN"; then
    echo "正在安装后端依赖..."
    if command -v uv >/dev/null 2>&1; then
      uv pip install --python "$PYTHON_BIN" -r "$BACKEND_DIR/requirements.txt"
    else
      "$PYTHON_BIN" -m pip install -r "$BACKEND_DIR/requirements.txt"
    fi
    if ! deps_ok "$PYTHON_BIN"; then
      echo "后端依赖安装失败，请检查网络后重试。" >&2
      exit 1
    fi
  fi

  mkdir -p "$BACKEND_DIR/data" "$BACKEND_DIR/snapshots"
  (cd "$BACKEND_DIR" && "$PYTHON_BIN" -m alembic upgrade head)
  (cd "$BACKEND_DIR" && "$PYTHON_BIN" -m app.db.seed)
  (cd "$BACKEND_DIR" && "$PYTHON_BIN" -m uvicorn app.main:app --host 127.0.0.1 --port 8000 --reload) &
  BACKEND_PID=$!
  trap 'kill "$BACKEND_PID" 2>/dev/null || true' EXIT
  wait_health "$PYTHON_BIN" "$BACKEND_PID"
  BACKEND_READY=1
  echo "后端已就绪: http://127.0.0.1:8000"
else
  echo "未检测到 backend/app/main.py，跳过后端启动（前端将以 Mock 模式运行）"
fi

echo "[2/2] 启动前端服务..."
cd "$ROOT_DIR/frontend"
if [ ! -f node_modules/vite/package.json ] ||
   [ ! -f node_modules/papaparse/package.json ] ||
   [ ! -f node_modules/read-excel-file/package.json ]; then
  if [ -f package-lock.json ] && [ ! -d node_modules ]; then
    npm ci || npm install
  else
    npm install
  fi
fi

if [ "$BACKEND_READY" -eq 1 ]; then
  export VITE_USE_MOCK=false
  echo "当前数据来源: 后端服务 (VITE_USE_MOCK=false)"
else
  export VITE_USE_MOCK=true
  echo "当前数据来源: 本地演示 (Mock)"
fi
echo "前端地址: http://127.0.0.1:5173"
npm run dev -- --host 127.0.0.1 --port 5173
