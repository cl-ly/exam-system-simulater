# 关闭 Mock 全链路核对（成员 4 · 数据与仿真）

- 时间：2026-12-21
- 环境：Windows / Python 3.13（`backend/.venv`）/ Node v24.14.0 / npm 10.9.9 / 临时 SQLite 库（临时目录，`alembic upgrade head` 至 `0003`）
- 基线：`dev @ a0beaa4`（含 PR #37 三项修复）

## 一、真实后端进程（非 TestClient）

以真实 `uvicorn app.main:app` 进程启动（`DATABASE_URL`、`SNAPSHOT_DIR` 指向临时目录），用 `httpx` 依次请求：

| # | 请求 | 结果 |
|---|---|---|
| 1 | `GET /api/health` | 200 |
| 2 | `GET /api/data/template/schools?format=xlsx` | 200，`PK` 头（xlsx），4895 B |
| 3 | `GET /api/data/template/candidates?format=csv` | 200，带 UTF-8 BOM，首行 `exam_no,name,junior_code,total_score,ti…` |
| 4 | `POST /api/data/generate` `{"scale":"small","seed":2026}` | 200，返回 `data_hash` 与 `summary` |
| 5 | `POST /api/runs` `{"mode":"FULL","target_batch":4}` | 201，`status=SUCCESS`、`executed_batches=[1,2,3,4]`，run `id=1` |
| 6 | `GET /api/export/1?format=xlsx` | 200，`PK` 头（xlsx），9164 B |
| 7 | `GET /api/export/1?format=csv` | 200，带 BOM，含 4 个 sheet 标题（录取名单等） |
| 8 | `GET /api/data/inversion/1` | 200，`total_pairs=2`、`inverted_count=1` |
| 9 | `POST /api/data/import` `entity=candidates&year=2026&demo_dirty=true` | 422，5 条错误，首条 `{'row': 2, 'field': 'junior_code', 'code': 'INVALID_SCHOOL_CODE', 'message': '学校编号不存在: J999'}` |

## 二、前端关闭 Mock

- `npm ci` 安装依赖后执行 `npm test`：**29 passed / 0 failed**。
- `VITE_USE_MOCK=false npm run build`：构建成功（`dist/` 已在 `.gitignore` 中，未入库）。
- 构建产物检查：`isMockEnabled()` 编译为 `e!==null ? e==="true" : !1`，即未手工切换时默认**不启用** Mock、直接走真实 `/api`。
- `VITE_USE_MOCK=false VITE_API_PROXY=http://127.0.0.1:8124 npm run dev` + 真实后端：
  - 直连 `GET :8124/api/health` → 200 `{"status":"ok","database":"sqlite"}`
  - 经 Vite 开发代理 `GET :5174/api/health` → 200 同上
  - `GET :5174/` → 200 HTML
  - `GET :5174/api/data/template/schools?format=xlsx` → 200，`PK` 头

## 三、说明

- 上述为 HTTP 层 + 构建产物 + 前端单测的核对；本机未做浏览器人工逐页点击，界面层交互仍以各页截图与前端单测为准。
- 默认 16 人演示集与 `docs/screenshots/` 已覆盖页面展示；真实后端链路与前端契约（路径、错误四字段、导出格式）均已核对一致。
