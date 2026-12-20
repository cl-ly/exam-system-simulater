# 简化广州中考公办高中录取模拟系统

用虚构的学校、招生计划和考生志愿模拟广州中考的四批录取。可以逐轮查看名额变化，追踪考生落选原因，再调整一名考生的志愿，比较两次投档结果。系统采用课程简化规则。

**课堂演示建议使用前端 Mock 仿真。** 该模式内置 16 人样例，可直接体验完整投档和两个滑档案例。需要保存数据、检查快照或调试接口时，使用 [FastAPI 后端](#后端联调)。

## 快速演示

安装 Node.js 20+ 和 npm 10+，在仓库根目录执行。

```sh
npm --prefix frontend ci
npm --prefix frontend run dev -- --host 127.0.0.1
```

打开 [数据与计划](http://127.0.0.1:5173/data)，确认顶栏显示 **Mock 仿真**。如果端口已占用，以终端打印的地址为准。演示数据保存在页面内存中，刷新会恢复初始样例。

| 页面 | 操作 | 核对结果 |
| --- | --- | --- |
| 数据与计划 `/data` | 查看学校、考生、计划和志愿 | 2 所初中、4 所高中、16 名考生、12 个名额 |
| 投档控制台 `/run` | 保留默认参数，点“运行前体检”和“完整一键运行” | 四批分别录取 1、3、5、2 人，五项约束通过 |
| 结果与统计 `/results` | 查看统计和考生轨迹 | 录取 11 人，未录取 5 人，计划完成率 11 ÷ 12 ≈ 91.7% |
| 滑档 A/B 对照 `/cases` | 选择案例，查看志愿调整前后的投档日志 | 林乙调整志愿顺序后获录取，周悦补填第四批后获录取 |

**为什么 690 分能先于 710 分录取？** 默认第一梯度线为 712 分，梯度间隔为 40 分，最低控制线为 492 分。陈甲和林乙同在第二梯度。陈甲把执信实验高中填在第一志愿，先获得了唯一的名额。林乙原来填在第二志愿，改到第一志愿后，两人同轮竞争，林乙以 710 分胜出。详见[逐轮推演](docs/manual_dry_run.md)和[演示脚本](docs/demo_script.md)。

演示模式支持导入 UTF-8 CSV 或 XLSX 首张工作表，导出 CSV。可在“生成虚构数据”中选择 16 人或 2000 人。生成会替换当前基础数据，保留本次会话的历史运行。

## 后端联调

后端使用 Python 3.11+、FastAPI 和 SQLAlchemy，默认数据库为 SQLite。首次启动或数据库迁移有更新时，先执行 `alembic upgrade head`。本地快捷脚本 `start.bat` 和 `scripts/start.sh` 只负责启动服务，使用前需在相应的 Python 环境中安装依赖并完成迁移。

在仓库根目录打开新终端，按平台选择一组命令。

**Windows PowerShell**

```powershell
cd backend
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements-dev.txt
.\.venv\Scripts\python.exe -m alembic upgrade head
.\.venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8000
```

**macOS / Linux**

```sh
cd backend
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements-dev.txt
.venv/bin/python -m alembic upgrade head
.venv/bin/python -m uvicorn app.main:app --host 127.0.0.1 --port 8000
```

打开 [API 文档](http://127.0.0.1:8000/docs)，调用 [学校列表](http://127.0.0.1:8000/api/schools) 确认业务表可读。新建数据库没有演示数据。保持后端运行，按“快速演示”启动前端，将顶栏切换到 **真实后端**。按学校、考生、招生计划、第二批名额分配、自主招生资格、志愿的顺序录入数据。

**Docker Compose** 可在仓库根目录执行 `docker compose up --build -d`。容器启动时执行数据库迁移，[前端](http://127.0.0.1:8080/) 默认连接真实后端。用 `docker compose down` 停止服务并保留数据卷。端口和环境变量见[部署说明](docs/deploy.md)。

## 真实后端的已知限制

- 模板下载、文件导入、虚构数据生成和结果导出接口尚未接通。文件演示请使用 Mock 仿真。
- 统计页部分字段为空，完成率可能将比例直接显示为百分数。以样例为例，接口的 `0.9167` 应显示为约 `91.7%`。计划名单、考生轨迹与对照页仍需核对接口字段。
- 志愿对照应使用已完成四批的基准。只跑一批就对照会把后续录取计入变化。通过 API 整体替换志愿时传入 `replace_all_batches: true`，否则空列表会保留原志愿。
- 自动计算第一梯度线后，续跑可能返回 `RULES_CHANGED`。复现默认样例时可手动指定 712 分。

## 测试与资料

前端使用 Vue 3、Vite、Element Plus 和 ECharts。在仓库根目录安装前端依赖后执行测试和构建。

```sh
npm --prefix frontend test
npm --prefix frontend run build
```

后端在 `backend` 目录使用已安装开发依赖的虚拟环境。用 UTF-8 读取中文样例，避免 Windows 默认编码导致解码失败。

| 环境 | 测试命令 |
| --- | --- |
| Windows PowerShell | `.\.venv\Scripts\python.exe -X utf8 -m pytest -q` |
| macOS / Linux | `.venv/bin/python -X utf8 -m pytest -q` |

- [规则引擎](backend/app/engine/) · [数据库设计](docs/database_er.md) · [接口定义](docs/openapi.json)
- [16 人样例](backend/tests/golden/small_dataset.json) · [预期结果](backend/tests/golden/T01.json) · [测试对照](docs/test_comparison.md)
- [设计报告](docs/design_report.md) · [提交清单](docs/submission_checklist.md)

功能开发使用 `feat/<模块>` 分支，通过 PR 合入 `dev`。集成验证通过后，再由 `dev` 向 `main` 提交 PR。
