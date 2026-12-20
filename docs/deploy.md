# 部署与运行说明

## 环境要求

- Node.js 20+（实测 v24.17.0） / npm 10+
- Python 3.11+（实测 Python 3.14.6）
- Docker & Docker Compose（容器化复现）

## 方式一：一键本地启动

Windows PowerShell：

```powershell
.\scripts\start.ps1
```

Linux / macOS：

```bash
bash scripts/start.sh
```

脚本会清除 `PYTHONHOME` 与 `PYTHONPATH` 干扰变量，检测到 `backend/app/main.py` 时优先选用 `backend/.venv`，自动检查依赖、执行 `alembic upgrade head`，空库时自动通过 `scripts/seed_demo.py` 载入 16 人默认演示集并启动后端（`http://localhost:8000`），随后启动前端（`http://localhost:5173`）。打开首页，点击右上角设置图标可切换“本地演示”或“后端服务”。本地演示刷新后恢复初始样例。操作步骤见[演示脚本](demo_script.md)。

如需手动向空库写入 16 人基准演示数据（已有数据时自动跳过，不覆盖）：

```powershell
cd backend
python ..\scripts\seed_demo.py
```

## 方式二：Docker Compose 一键部署

```bash
docker compose up --build -d
```

- 前端入口：`http://localhost:8080`（Nginx 启用 gzip、`client_max_body_size 50m` 与 180s 代理超时，将 `/api` 代理至 `backend:8000`）
- 后端接口：`http://localhost:8000/docs`（容器内置 `/api/health` 健康检查，前端等待后端就绪后启动）
- 停止并清理卷：

```bash
docker compose down -v
```

## 端口与环境变量

| 变量 | 默认值 | 说明 |
|---|---|---|
| `DATABASE_URL` | `sqlite:///./data/admission.db` | 数据库连接串（15 万压测可切 PostgreSQL） |
| `SNAPSHOT_DIR` | `/app/snapshots` | 运行快照目录 |
| `VITE_API_PROXY` | `http://localhost:8000` | 前端开发代理目标 |
| `VITE_USE_MOCK` | `false`（容器）/ `true`（本地独立预览） | 是否默认启用前端 Mock |

## 常见问题

1. **Windows 报 `No module named 'encodings'`**：清空全局环境变量 `PYTHONHOME`、`PYTHONPATH` 后重试，或直接使用 `scripts/start.ps1`。
2. **端口占用**：修改 `docker-compose.yml` 中的端口映射或释放 8000 / 5173 / 8080 端口。
