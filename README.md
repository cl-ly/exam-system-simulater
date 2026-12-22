# 简化广州中考公办高中录取模拟系统

用虚构的学校、招生计划和考生志愿模拟广州中考四批录取。支持逐批查看名额变化、追踪考生落选原因、调整志愿做 A/B 对照，并提供模板下载、逐行校验导入、固定种子生成与结果导出。系统采用课程简化规则。

## 快速启动

### 1. Windows 绿色版（免装环境）

前往 [GitHub Releases](https://github.com/cl-ly/exam-system-simulater/releases/latest) 下载最新的 `gz-admission-sim-win64-*.zip`，完整解压后双击 `gz-admission-sim.exe` 即可使用（内置前后端与 SQLite，首次启动自动建库并载入 16 人示例，无需安装 Python / Node.js / Docker）。

### 2. 前端演示（Mock 模式）

安装 Node.js 20+ 与 npm 10+，在仓库根目录执行：

```sh
npm --prefix frontend ci
npm --prefix frontend run dev -- --host 127.0.0.1
```

打开 [数据与计划](http://127.0.0.1:5173/data)，确认顶栏处于 **Mock 仿真**。数据保存在页面内存中，刷新恢复初始样例。

| 页面 | 路径 | 说明 |
| --- | --- | --- |
| 首页 | `/` | 模拟入口、滑档案例与最近记录 |
| 数据与计划 | `/data` | 6 类实体 CRUD、模板下载、批量导入校验、固定 seed 生成 |
| 投档控制台 | `/run` | 规则参数、运行前体检、完整/按批续跑、5 条不变量与结转流水 |
| 结果与统计 | `/results` | 总体指标、分数分布、学校/计划/初中/轨迹查询、倒挂清单、导出 |
| 滑档 A/B 对照 | `/cases` | 两个内置案例与改志愿重跑对比 |

默认 16 人样例（`L=492`、`G1=712`、`Δ=40`）：总计划 **12**、录取 **11**（四批 1 / 3 / 5 / 2）、未录取 **5**、完成率 **91.7%**。陈甲（690）与林乙（710）同属第二梯度，陈甲第一志愿先录执信，林乙第二志愿滑档；林乙改为第一志愿后反超。

### 3. 真实后端（FastAPI + SQLite）

需要 Python 3.11+。直接运行 `uvicorn` 时若为空库会自动执行迁移；也可按以下步骤显式初始化并写入默认 16 人演示集（幂等）：

**Windows PowerShell**

```powershell
cd backend
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements-dev.txt
.\.venv\Scripts\python.exe -m alembic upgrade head
.\.venv\Scripts\python.exe -m app.db.seed
.\.venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8000
```

另开一个终端启动前端并默认连接后端（`VITE_USE_MOCK=false`）：

```powershell
$env:VITE_USE_MOCK = "false"
npm --prefix frontend ci
npm --prefix frontend run dev -- --host 127.0.0.1 --port 5173
```

**macOS / Linux**

```sh
cd backend
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements-dev.txt
.venv/bin/python -m alembic upgrade head
.venv/bin/python -m app.db.seed
.venv/bin/python -m uvicorn app.main:app --host 127.0.0.1 --port 8000
```

另开一个终端启动前端并默认连接后端：

```sh
npm --prefix frontend ci
VITE_USE_MOCK=false npm --prefix frontend run dev -- --host 127.0.0.1 --port 5173
```

若在仓库根目录手动执行示例写入，也可运行 `python scripts/seed_demo.py`（默认写入 `backend/data/admission.db`）。

接口文档见 [Swagger UI](http://127.0.0.1:8000/docs)。已实现：
- 基础数据 6 类实体 CRUD 与运行前体检（`POST /api/runs/validate`）
- 模板下载（`GET /api/data/template/{entity}?format=csv|xlsx`）、批量导入与整批回滚（`POST /api/data/import`，含 `demo_dirty=true`）、固定 seed 生成（`POST /api/data/generate`，已有运行记录时返回 409 保护历史快照）
- 完整与分批续跑（支持 `AUTO_TOP_10` 检查点 `.state.json` 续跑、五条不变量校验）、历史考生 `candidate_result` 数据库分页索引
- 四维结果查询、统计看板（含 `rule_params`、`inversions`，无人录取返回 `null`）、滑档对照（限定 `FULL` 基准、`replace_all_batches: true`）
- 流式导出（`GET /api/export/{run_id}?format=xlsx|csv`）与学校级倒挂分析（`GET /api/data/inversion/{run_id}`）

### 4. Docker Compose / 一键脚本

```sh
docker compose up --build -d
```

前端 `http://127.0.0.1:8080/` 默认连接真实后端 `8000`，后端容器启动时会自动执行迁移并在空库载入 16 人演示集。本地一键启动可双击 `start.bat`，或运行 `scripts/start.ps1`、`scripts/start.sh`（自动创建 `backend/.venv`、安装依赖、建库导入示例并以 `VITE_USE_MOCK=false` 启动前端）。详见[部署说明](docs/deploy.md)。

## 测试与压测

前端（`29` 项通过，Vite 生产构建通过）：

```sh
npm --prefix frontend test
npm --prefix frontend run build
```

后端（Windows 默认编码可直接运行，`168 passed, 5 deselected`）：

```sh
cd backend
python -m pytest -q
# 大规模与并发分页压测（5 项单独执行）
python -X utf8 -m pytest tests/test_scale_perf.py tests/test_concurrent_pages.py -m perf -q -s
```

SQLite WAL 实测基线（详见 [压测报告](docs/data_perf_report.md) 与 [原始数据](data/perf_results.json)）：
- `3000` 考生（计划 `2850`）：生成 `0.0115s` / 哈希 `0.0218s` / 入库 `0.3571s` / 引擎投档 `0.0926s`（录取 `2664`）
- `150000` 考生（计划 `142500`）：生成 `0.5666s` / 哈希 `1.0506s`
- `150000` 合成结果分页（8 客户端 100 请求）：`p50=48.1ms` / `p95=62.8ms` / `max=68.1ms`

## 已知边界

- `150000` 规模的批量入库与完整投档、PostgreSQL 对比及 Docker 干净环境复现尚未实测。
- 后端 `GET /api/data/inversion/{run_id}` 按高中聚合第 2 批最低分；前端看板当前按 `(高中, 初中)` 维度展示倒挂。

## 文档与基准

- [规则说明](docs/rules.md) · [数据库 ER（12 表）](docs/database_er.md) · [OpenAPI 契约](docs/openapi.json)
- [16 人黄金集](backend/tests/golden/small_dataset.json) · [可导入演示集](data/demo/README.md) · [逐轮推演](docs/manual_dry_run.md) · [预期对照](docs/test_comparison.md)
- [设计报告](docs/design_report.md)（[Word 脱敏版](docs/design_report.docx)） · [演示脚本](docs/demo_script.md) · [压测报告](docs/data_perf_report.md) · [提交清单](docs/submission_checklist.md)
- 黄金基准标签：`golden-frozen`（`7a925fd`）。

功能开发走 `feat/<模块>` 分支提 PR 合入 `dev`，验证后由 `dev` 向 `main` 提 PR。
