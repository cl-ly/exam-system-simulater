# 广 州 大 学 课 程 设 计 报 告

**课程名称**：软件系统开发实践

**项目名称**：简化广州中考公办高中录取模拟系统

**学　　院**：计算机科学与网络工程学院

**专业年级**：见线下提交包

**成　　员**：组长、成员 1、成员 2、成员 3、成员 4（公开仓库已脱敏；姓名、学号见线下提交包）

**完成情况**

| 学号 | 姓名 | 身份 | 任务 | 任务占比 |
|---|---|---|---|---|
| 见线下提交包 | 组长 | 组长 | 前端和交互（前端 5 页、Docker/启动脚本、演示脚本与仓库审核） | 21% |
| 见线下提交包 | 成员 1 | 组员 | 规则引擎 | 21% |
| 见线下提交包 | 成员 2 | 组员 | 后端与数据库 | 20% |
| 见线下提交包 | 成员 3 | 组员 | 测试与报告 | 20% |
| 见线下提交包 | 成员 4 | 组员 | 数据与仿真 | 18% |

> **成员 3 的负责范围是「测试与报告」**：`backend/tests/`、`docs/`（小数据集、人工推演与 T01–T14 黄金用例、自动化回归、滑档 A/B、异常测试与对照表、设计报告）；其余章节为汇总各成员模块内容（统稿）。

**已实现基本功能**：四批（自主招生、名额分配、第三批统招、第四批统招）投档模拟；梯度带、控制线、同分序号、名额隔离、余额结转；录取名单、计划完成、结转流水、考生轨迹与统计查询；高分滑档 A/B 对照；6 类基础数据模板下载、逐行校验导入、固定 seed 三档生成、流式结果导出与学校级倒挂分析接口（真实后端 `data_io/` 已接入）。

**额外实现功能（扩展功能）**：五条系统不变量自动校验（唯一录取、不超名额、资格合规、名额守恒、账实一致）；T01–T14 黄金用例回归（已打 `golden-frozen` 标签）与 168 项后端 pytest（Windows 默认编码全绿）；统计口径（最低录取分、末位考生总分/志愿号/同分序号，无人录取返回 `null`/展示「无」）；计划切分生产实现（10%/50%/40%，向下取整）；续跑检查点（`.state.json`）、规则变更/跳批/独立快照摘要拦截；`candidate_result` 数据库分页索引；结转防重校验；前端 Mock 演示引擎可离线演示。

**学生自评主要亮点**：规则引擎为纯函数、可重复运行（同参数两次 FULL 与逐批 1→4 结果完全一致）；黄金期望来自人工推演并冻结（`golden-frozen`），不以程序输出反填期望；不变量在 6 组规则变体下恒成立；引擎按梯度/志愿/计划池分桶索引；`data_io` 生成的 `small` 演示集与黄金集完全一致，覆盖外键保护（409）与整批回滚；前后端已完成 `AUTO_TOP_10` 续跑、滑档 `FULL` 基准拦截与数据库分页联调。

**学生自评主要缺陷**：15 万考生的批量入库与完整投档、PostgreSQL 环境对比及干净 Docker 环境复现尚未实测（已完成 3000 规模入库与投档实测、15 万纯内存生成与哈希实测）；前端 Mock 与真实后端跨语言口径仅验证到测试覆盖场景；后端倒挂接口（高中维度）与前端看板（高中＋初中维度）口径待统一。

---

## 一、课程设计目的

本课程设计从解决实际工程问题出发进行综合实践，强化软件工程需求分析、系统分析、系统实现与软件测试的能力，完成一个软件系统的开发工作。

本项目以「简化广州中考公办高中录取模拟系统」为对象，按「先人工推演 → 冻结黄金期望 → 实现对齐 → 自动化回归」的方式，训练团队协作（分支 `main ← dev ← feat/<成员>-<模块>`、PR 评审、交叉确认）、规则建模（梯度带、批次数、名额分配与余额结转）与软件质量保证（pytest 回归、不变量、边界与压力测试）的能力。

## 二、课程设计内容

- 设计题目：简化广州中考公办高中录取模拟系统
- 技术栈：Python 3.11+ / FastAPI / SQLAlchemy / SQLite（大规模压测切 PostgreSQL）/ Vue 3 / Vite / Element Plus / ECharts / pytest / Docker Compose

### 2.1 业务对象

| 对象 | 说明 |
|---|---|
| 学校 | 初中（JUNIOR）、高中（HIGH）；高中带统招批次（3/4）、是否可自招 |
| 招生计划 | 每所高中每批次一条；类别 SELF / QUOTA_POOL / UNIFIED；有初始名额与控制线 |
| 名额分配 | 第二批名额池按 `(school_id, junior_id)` 分配给各初中（指标到校） |
| 考生 | 考号、姓名、所属初中、总分、同分序号；志愿按批次、序号填到学校 |

### 2.2 录取规则

1. **梯度带**：以 G1 为第一梯度线，Δ 为间隔向下切带，`=G1` 归第 1 档；末档截至 L；低于 L 不投档（BELOW_L）。
2. **第一批（自主招生）**：须有 PASS 资格、总分 ≥ L、达计划控制线；按校内考核排名 `rank` 升序录取至满额。
3. **第二～四批**：严格按「梯度高→低 → 志愿 1→n → 计划池内总分↓、同分序号↑」投档；第二批按 `(target_school_id, junior_id)` 隔离初中名额，无名额记 NOT_IN_POOL。
4. **余额结转**：第一批剩余 → 本校第三批（BATCH1_ROLLOVER）；第二批按高中汇总各初中池剩余 → 本校第三批（BATCH2_ROLLOVER）；初始化时「第二批总额 − 已分配」→ 本校第三批（INIT_ADJUST）。三、四批不互转，每笔只结转一次。
5. **五条不变量**：唯一录取、不超有效名额、录取资格合规、`initial + in − out == admitted + remain`、账实一致。
6. **控制线比较符**：默认 `>=`，可切换 `>` 验证边界。
7. **比例切分**：第三批高中总计划 400 人 → 自招 40 / 名额分配 200 / 统招 160（10% / 50% / 40%）。

### 2.3 成员分工

| 成员 | 职责 | 负责目录 | 占比 |
|---|---|---|---|
| 组长 | 前端和交互（前端 5 页、Docker/启动脚本、演示脚本与仓库审核） | `frontend/` | 21% |
| 成员 1 | 规则引擎 | `backend/app/engine/`、`docs/rules.md` | 21% |
| 成员 2 | 后端与数据库 | `backend/app/models/`、`api/`、`services/` | 20% |
| 成员 3 | 测试与报告 | `backend/tests/`、`docs/` | 20% |
| 成员 4 | 数据与仿真 | `backend/app/data_io/` | 18% |

### 2.4 成员 3（测试与报告）的交付

1. 小数据集：2 初中（J1/J2）、4 高中（H1 三批全流程、H2 三批纯统招、H3 四批统招、H4 三批无自招）、16 考生；`docs/test_dataset.md`、`backend/tests/golden/small_dataset.json`。
2. 人工推演 + 黄金用例：`docs/manual_dry_run.md`、`backend/tests/golden/T01~T14.json`（golden-frozen）。
3. 自动化回归：`test_engine_golden.py`（37 项）、`test_invariants.py`（19 项）。
4. 两个高分滑档 A/B 案例：`test_cases_ab.py`（4 项）。
5. 异常测试 T11 与《预期与实际对照表》：`docs/test_comparison.md`。
6. 设计报告、个人工作说明、提交清单核对：`docs/design_report.md`、`personal_work.md`、`submission_checklist.md`、`golden_crosscheck.md`。

## 三、项目环境要求

1. 硬件需求：普通 PC（建议 4 核 8GB 以上）
2. 软件需求：Windows / Linux / macOS
3. 运行环境：
   - Python 3.11+，`pip install -r backend/requirements-dev.txt`（pytest）
   - Node.js 20+；`npm --prefix frontend ci && npm --prefix frontend test`
   - 浏览器（Edge / Chrome）打开前端 5 个页面
   - 可选：Docker Compose（前端 8080 / 后端 8000）
4. 开发工具：FastAPI / SQLAlchemy / SQLite（PostgreSQL）/ Vue 3 / Vite / Element Plus / ECharts / pytest / Docker

## 四、功能算法设计

### 4.1 总体架构

```
frontend (Vue3/Vite)  ──HTTP──▶  backend (FastAPI)
  src/api/mock.js（演示引擎）        app/engine/   投档规则（纯函数）
  src/views/*.vue 5 页               app/models/   12 张表（迁移 0003）
  src/api/client.js 接口层           app/services/ 快照、编排、查询
                                     app/data_io/  导入校验、生成、导出
                                     tests/        pytest 黄金用例回归
data/demo/  可复现演示集与脏数据样例
docs/       设计、推演、对照、部署、演示文档
```

**分层原则**：录取逻辑仅存在于 `backend/app/engine/`；`api/` 与 `services/` 不写投档判断。引擎为纯函数：`run_full(snapshot, rule_params)` → `{admissions, logs, transfers, plan_states, invariants, ...}`，不依赖数据库。

### 4.2 engine 模块（成员 1 规则引擎）

| 文件 | 职责 |
|---|---|
| `bands.py` | `build_gradient_bands(g1, delta, l)`、`calc_auto_g1`（前 10% 自动 G1）、`band_of` |
| `plan_split.py` | `split_total_quota`：总计划按 10% / 50% / 余额切分，向下取整，第四批不切前两批 |
| `batch1.py` | 第一批自招：资格 / 控制线 / 排名 |
| `batch234.py` | 第二～四批：梯度→志愿→总分排序；第二批名额隔离；按档/志愿/计划池分桶索引 |
| `rollover.py` | INIT_ADJUST / BATCH1_ROLLOVER / BATCH2_ROLLOVER；显式防重结转校验 |
| `invariants.py` | 五条不变量断言（含逐计划/学校/批次明细、结转流水与余额核对） |
| `runner.py` | `run_full` / `run_batches`（参数解析、续跑与批次校验、快照 `data_version`） |
| `validation.py` | 基础数据与规则校验（issue 带 row / entity / id 定位） |
| `results.py` | 考生级结果与原因码派生（PENDING / NO_VOLUNTEER 等） |
| `stats.py` | 统计口径：最低录取分、末位考生（总分、志愿号、同分序号） |

### 4.3 梯度带与投档算法（默认参数 L=492, G1=712, Δ=40）

- 计划切分：`split_total_quota(T, unified_batch, self_recruit, quota_enabled)` 按 10% / 50% / 余额切分并向下取整，400→40/200/160、405→40/202/163；第四批返回 `(0, 0, T)`。完整规则见 `docs/rules.md`。
- 梯度带：`[712,∞) [672,712) [632,672) [592,632) [552,592) [512,552) [492,512)`
  `=G1` 归第 1 档、`G1−1` 归第 2 档、末档下界为 L、`L−1` 为 BELOW_L。
- 第一批：资格 PASS → 总分 ≥ L → 达计划控制线 → 校内考核排名升序录至满额；无资格 NO_QUALIFICATION、未达线 BELOW_CONTROL、排名靠后 RANK_INSUFFICIENT。
- 第二～四批：外层固定为「梯度带 → 志愿序 → 计划池」；第二批额外按 junior 隔离名额（无名额 NOT_IN_POOL）。同分排序 `key=(-total_score, tie_seq)`。T13 验证「跨梯度多志愿优先」：高梯度第 6 志愿早于低梯度第 1 志愿。实现先按 `(band, vol, plan)` 分桶排序再按同一顺序消费，避免逐计划扫描全体考生。
- 结转：批末先 BATCH1 后 BATCH2，目标为本校 batch=3 的 PLAN 状态；初始化对「第二批总额 − 已分配」执行 INIT_ADJUST；`transferred_out` 非 0 或同源同因重复时 `_assert_transfer_allowed` 报错，流水键集合保证 O(1) 防重；恢复父状态时若流水条数不等于唯一键数抛 `TransferError`。
- 五条不变量：`unique_admission`、`no_over_capacity`、`valid_admission`、`plan_conservation`、`stats_consistent`；除总量核对外，逐计划/学校/批次核对 `admitted` 与录取明细，校验录取 `score/tie_seq/batch/plan_scope/计划学校与类别`，并核对结转流水与来源/目标计划状态、`INIT_ADJUST` 初始化回补与明细不超有效名额；`remain` 合计 == effective − out − admitted，未录取人数 == 考生数 − 录取数。
- 预检/引擎同口径：`runs/validate` 与正式运行共用 `prepare_engine_input` 的字段别名/默认值归一化及 `validate_data` 语义校验；`validation_service` 保留结构校验（ID、空数据等），并补齐学校/考生姓名、名额分配正整数、自招标记、FAIL 资格排名等与引擎一致的规则；新增 `test_engine_audit.py` 22 项回归。
- 续跑校验：全新 BATCH 只能从第 1 批开始（或 FULL 一次跑完）；续跑只能执行 `completed_batch + 1`；越界/跳批/回退/对已完成运行续跑 → `ValidationError(INVALID_BATCH)`；续跑改规则参数 → `ValidationError(RULES_CHANGED)`；引擎独立计算业务数据摘要（忽略输入自带的 `data_version` 字段），与父状态不一致 → `DATA_VERSION_MISMATCH`；非法规则参数统一转 `ValidationError`。
- 日志与统计：ADMIT/SKIP 全量记录批次、档位、志愿、计划、余额；低于 L 的 `BELOW_L` 统一在第一批结束后补记，使 FULL 与逐批运行日志顺序一致；最低录取分与末位考生分别按 `min(score)` 与 `max(admit_order)` 计算，无人录取返回 null（展示为「无」）。

### 4.4 数据模型与接口设计（成员 2）

- 12 张表（Alembic 迁移 `0003`）：`school` / `candidate` / `plan` / `quota_allocation` / `qualification` / `volunteer` / `run` / `run_plan_state` / `admission` / `admission_log` / `transfer_log` / `candidate_result`（不可变考生分页索引表，与录取流水同事务写入，历史运行按 SQL 排序分页）。
- 接口：`POST /api/runs/validate`（运行前体检，校验在落库前完成，避免僵尸记录）、`POST /api/runs`（FULL / BATCH，`parent_run_id`，`AUTO_TOP_10` 经 `.state.json` 检查点恢复父状态续跑）、四维查询（考生轨迹/计划/高中/初中，`/api/schools` 兼容 `type`/`school_type`）、`POST /api/cases/compare`（限定 `FULL` 基准、支持 `replace_all_batches: true` 全量清空志愿）、`data_io` 模板/导入/生成/导出/倒挂分析；最新契约见 `docs/openapi.json`（42 个路径）。
- 统计口径：分列最低录取分与末位考生（总分/志愿号/同分序号），无人录取统一返回 `null`（前端展示为「无」）；`/api/stats/{run_id}` 含 `rule_params` 与按初中派生的 `inversions`。
- 并发与一致性（PR #32/#34）：API 写操作启用跨实例互斥（SQLite `.writer.sqlite3` / PostgreSQL 咨询锁，冲突返回 `503` + `Retry-After: 2`）；快照分析限流（`ANALYSIS_CONCURRENCY` 默认 2，排队 8，超时 30s）且不阻塞健康检查与分页查询；6 类 `PUT` 拒绝未知字段与非法跨关系修改；第二批末位按全局 `admit_order` 统计；运行前预检复用引擎校验。

### 4.5 数据与仿真模块（成员 4）

- 模板：`GET /api/data/template/{entity}?format=csv|xlsx`，6 类基础数据表头与前端模板一致。
- 导入：`POST /api/data/import`，解析 UTF-8 CSV 或 XLSX 首张工作表，code 引用解析为主键，整批校验与回滚，错误返回 `{row, field, code, message}`；`demo_dirty=true` 经真实校验器返回异常清单；异常格式/编码/未知实体统一返回 422。
- 生成：`POST /api/data/generate`，固定 seed LCG 生成器，`small`（16 人，与黄金集完全一致）/ `medium`（2000 人，50 初中 / 20 高中）/ `large`（15 万人，500 初中 / 150 高中，计划 142500）；已有运行记录时拒绝覆盖（409），支持 `persist=false` 仅预览摘要；`bulk_insert_mappings` 分批入库并重置 PostgreSQL 自增序列。
- 导出：`GET /api/export/{run_id}?format=xlsx|csv`，`write_only` 流式 XLSX 或 UTF-8 BOM CSV，输出录取名单、计划完成表、结转流水、统计汇总。
- 倒挂分析：`GET /api/data/inversion/{run_id}`，按高中比较第 2 批名额分配与第 3 批统招最低分（仅统计同时有两批录取的学校）。
- 压测：`tests/test_scale_perf.py`（`-m perf`），实测 3000 档生成 `0.0115s` / 哈希 `0.0218s` / SQLite WAL 入库 `0.3571s` / 引擎投档 `0.0926s`（录取 2664 人）；15 万档生成 `0.5666s` / 哈希 `1.0506s`（入库与投档尚待实测），详见 `docs/data_perf_report.md`。

## 五、模块展示说明

### 5.1 前端 5 页

| 路由 | 页面 | 主要功能 |
|---|---|---|
| `/` | 首页 | 中考录取模拟入口：开始模拟、体验案例、最近模拟 |
| `/data` | 数据与计划管理 | 6 类基础数据页签、模板下载、批量导入与异常拦截、固定 seed 生成虚构数据 |
| `/run` | 投档运行控制台 | 规则参数、运行前体检、完整/按批执行、5 条不变量、结转流水 |
| `/results` | 结果查询与统计看板 | 指标卡、分布图、学校/计划/初中统计、考生轨迹、倒挂清单、导出 |
| `/cases` | 高分滑档 A/B 对照 | 两组经典案例、改志愿重跑对比、A/B 日志 |

> 界面截图见 `docs/screenshots/`（8 张：home、data、run_params、run_snapshot、results、results_trace、compare、cases）。

![模拟首页](screenshots/home.png)

![数据与计划管理](screenshots/data.png)

![投档参数配置](screenshots/run_params.png)

![投档运行快照](screenshots/run_snapshot.png)

![录取结果看板](screenshots/results.png)

![考生投档轨迹](screenshots/results_trace.png)

![滑档案例对比](screenshots/compare.png)

![高分滑档 A/B 对照](screenshots/cases.png)

### 5.2 测试过程与结果

- **策略**：先人工推演 → 冻结黄金期望（golden-frozen）→ 引擎对齐实现 → pytest 回归。不一致先查 `docs/manual_dry_run.md`，禁止用程序输出反填期望。
- **小数据集**：`backend/tests/golden/small_dataset.json`：2 初中（J1/J2）、4 高中（H1 三批全流程、H2 三批纯统招、H3 四批统招、H4 三批无自招）、16 考生、7 计划、4 条名额分配、3 条资格、20 条志愿。
- **黄金场景 T01–T14**：T01 基准全流程；T02 梯度边界；T03 控制线边界；T04 同分序号；T05 第一批自招（含 NO_QUALIFICATION / RANK_INSUFFICIENT）；T06 名额隔离 + INIT_ADJUST；T07/T08 第一批/第二批余额结转；T09 空志愿与待定；T10 志愿序；T11 异常拦截（10 条脏数据）；T12 可重复运行；T13 跨梯度多志愿优先；T14 统计口径。
- **自动化回归**：`test_engine_golden.py` 37 项；`test_invariants.py` 19 项（5 条不变量、边界分数 =L/L-1/=G1/G1-1、名额隔离、幂等结转、可重复运行、规则变体、400 人比例切分 40/200/160、续跑/批次校验、统计口径、issue 定位、防重结转）；`test_cases_ab.py` 4 项（两个高分滑档 A/B 案例）；`test_plan_split.py` 19 项（400/405 比例切分、非整除 floor、第四批不切）；`test_engine_guards.py` 16 项（非法参数统一 ValidationError、独立 `data_version` 摘要、恢复父状态重复流水、BELOW_L 日志时机一致）；`test_engine_audit.py` 22 项（五条不变量漏报与引擎/预检口径回归）；其余为 API/迁移/快照/CRUD/data_io/并发与严格更新集成测试。
- **前端测试**：29 项（node:test）——`adapter.test.js` 7 + `admission.test.js` 13 + `workspace.test.js` 1 + `dataManagement.test.js` 8。
- **结果**：Windows 默认编码执行 `python -m pytest backend/tests -q` → **168 passed, 5 deselected**（另有 `-m perf` 5 项单独通过，含 15 万合成结果 8 并发 100 次分页 `p50=48.1ms / p95=62.8ms / max=68.1ms`）；前端 `npm test` → **29 passed**，`npm run build` 0 报错。不变量在 6 组规则变体下恒成立；最低录取分 711 ≠ 末位考生 718（H1）、最低 632 ≠ 末位 671（PLAN#6）的统计口径由 T14 断言。

### 5.3 部署与运行

- 前端：`npm --prefix frontend ci && npm --prefix frontend test`
- 后端测试：`python -m pytest backend/tests -q`（Python 3.11+、pytest，见 `backend/requirements-dev.txt`）
- 一键：`docker compose up --build -d`（前端 8080 / 后端 8000）；或 `.\scripts\start.ps1`

## 六、课程设计体会

### 6.1 成员 1 个人体会

接手规则引擎时，我首先意识到这份工作的难点不在“写出一个能跑的循环”，而在于把任务书里的每一句话变成可判定、可复核的规则。围绕梯度带、控制线、志愿轮次、同分序号、名额隔离和余额结转，我逐条对照任务书与成员 3 的人工推演，补齐了 `docs/rules.md` 的 R01–R49 与伪代码。把规则写成文字后，我更能理解“同梯度内志愿优先、不同梯度下梯度优先”为什么必须由循环顺序保证，也理解了“不能先按总分从高到低逐人扫描全部志愿”的原因。

在实现和复核过程中，我体会最深的是测试对规则代码的约束。T01–T14 黄金用例来自人工推演，引擎只能去对齐预期，而不能反过来用程序输出修改预期。为了让 400 人计划切分、405 人非整除舍入、第四批不切前两批等边界可验证，我新增了计划切分函数和相应测试；为了拦住续跑时混入修改后的数据，我把快照摘要改为独立计算，不能通过保留旧 `data_version` 绕过；在恢复父状态时还检查结转流水唯一性，避免重复流水被集合合并后漏检。这些修改让我认识到，引擎的正确性不仅取决于主流程，也取决于异常输入、续跑和恢复路径。

评审中成员提出的 `BELOW_L` 日志顺序问题也让我印象深刻。完整运行与逐批运行在录取结果上相同，但全局日志的补记时机不同，导致顺序不一致。我最终把补记统一到第一批结束后，使两种运行方式的日志、录取、计划状态和结转完全一致。这个过程提醒我，“结果一致”需要明确比较范围，不能只看人数和余额。

性能方面，我先把第二至四批按“梯度档、志愿序、计划池”分桶，再做排序和消费；第一批、资格查询、不变量检查和结转防重也改用字典或集合。优化后我用 16 人和 2000 人数据对重构前后的输出逐字节比较，确认投档顺序和日志语义没有改变，并留下可复查的固定 seed 基准脚本。统计口径上，我把引擎字段对齐到 `admitted_count`、`min_score`、`last_admitted` 等 API 名称，无人录取返回 `null` 而不是 `0`，展示层再显示“无”，这让我理解了数据层与展示层职责分离的重要性。

后续评审指出“五条约束存在漏报、引擎与预检口径不一致”，我又做了一轮针对性审计：补上逐计划/学校/批次的明细核对、录取记录的分数/同分/批次/计划归属校验、结转流水与 `INIT_ADJUST` 的互相印证；把预检与运行统一到字段归一化和 `validate_data` 语义校验，并补齐姓名、名额分配、自招标记、FAIL 资格排名等规则。审计回归补充至 22 项，全量后端测试达 168 项。这次整改让我认识到，“不变量通过”不等于“不变量写全了”——断言必须能独立于生成逻辑复核数据关系，并且要为正反例都留下回归。

当然，我也看到自己的不足：对 PostgreSQL、15 万考生完整投档和干净 Docker 环境的验证还不充分，部分接口契约和性能测试依赖其他成员配合。后续我会继续补强数据库性能、并发和部署复现能力，并坚持先把规则和边界写清楚、再用测试证明实现。

### 6.2 成员 4 个人体会

我负责数据与仿真模块（占比 18%），工作集中在 `backend/app/data_io/`：6 类基础数据的模板下载、逐行校验导入、固定 seed 三档生成、结果导出与学校级倒挂分析，以及演示集与压测脚本。动手写代码前，我先把前端已有的 Mock 返回结构当作接口契约来读：导入错误统一返回 `{row, field, code, message}` 并配 HTTP 422，模板列名与各表字段一一对应。这让我少走了不少弯路——数据模块的价值不在功能多，而在于接收什么、拒绝什么都说得清楚。

真正花时间的是导入的细节。CSV 要去掉 UTF-8 BOM，Excel 会把整数存成 `710.0` 这样的浮点文本，同分序号要跨行查重，志愿不能跳号，名额分配不能超过计划池容量。这些规则单看每条都简单，叠在一起就容易顾此失彼，于是我最后把“解析”和“校验”拆开：解析只负责按 `code` / `exam_no` 把引用换成主键，校验再在已有数据与本次新行的合并视角下逐行判断。复审时，队友的演示集重新导入暴露了几处隐蔽错误：`status=true` 被解析成 `False`，`exam_no`、`school_code`、`junior_code` 没有映射到主键，名额分配缺少 `plan_id` 解析——早先的测试只覆盖了考生，另外四类实体的导入其实是坏的。这提醒我：测试要按实体写，凡是“能导入”的承诺，都要有对应实体的用例兜底。

固定 seed 的生成器是另一个收获。为了让同一 seed 每次得到完全相同的数据与哈希，我没有依赖标准随机库的隐式状态，而是自己写了线性同余生成器，把学校、考生、计划、名额分配、资格与志愿的生成顺序固定下来；small 档与黄金集 16 人数据完全一致，medium / large 档按 10% / 50% / 余数切分计划并覆盖全部初中。这样“同 seed 可复现”不再是一句口号，而是可以用哈希直接断言的性质。压测中 15 万考生的纯内存生成约 0.5 秒、哈希约 1 秒，3000 人分批入库约 0.36 秒，数字都落盘在 `data/perf_results.json`，方便随时复跑对照。

复审的三项缺陷让我对“数据状态”多了一层敬畏。第一，生成新年度数据时原实现直接整表 `delete()`，会清空其他年度的基础数据；我改为按 `year` 定向删除，并把生成器的固定 id 重基准到数据库实际 id、改写所有外键，学校作为全局表则按 `code` 复用、不再删除。第二，历史导出与倒挂分析原来读的是当前的学校、考生、计划表，基础数据一改，老运行的导出结果就变了；我改为一律从运行快照 `snapshot_path` 读取，使历史结果可复现。第三，导出里的“统计汇总”原本只有 7 行概览，我改为复用 `/api/stats` 的同一套统计服务，把考生概览、名额周转、分批次（含最低分与末位考生）、分数分布与高中汇总完整导出。修复前我先写回归测试，并把测试拿到旧代码上跑过，确认 5 项全部失败才动手修改——这比“改完自认为对了”可靠得多。

我也清楚自己的不足：15 万规模的完整入库与投档、PostgreSQL 对比、干净 Docker 环境的复现都还没实测，目前只有 3000 规模入库与 15 万纯内存生成的数字；倒挂口径上，后端按高中维度比较第二批名额分配与第三批统招，而前端看板是高中加初中的维度，两者仍需统一。另外，公开仓库必须脱敏，真实姓名、学号与专业年级只能放在线下提交包里，这一点我在所有文档中都严格遵守。这次课程设计让我体会到，数据模块做得好不好，往往不体现在新增了多少接口，而体现在换个年度、换份文件、换批数据之后，结果是否依然可信。

### 6.3 团队体会

- **测试先行**：先按规则手工推演、冻结黄金期望，再让实现对齐；出现不一致先查推演是否正确，不用程序输出反填期望。
- **规则隔离**：录取逻辑只在 `backend/app/engine/`，纯函数、无数据库依赖，便于回归与复用。
- **团队协作**：分支按 `main ← dev ← feat/<成员>-<模块>`，PR 评审；`engine/` 与 `tests/golden/` 的改动须成员 1 与成员 3 交叉确认。
- **不足与改进**：15 万考生批量入库与完整投档、PostgreSQL 对比及 Docker 干净环境复现尚未实测；跨语言口径（Python 引擎与前端 mock）仅验证到测试覆盖场景；后端倒挂接口（高中维度）与前端看板（高中＋初中维度）口径待统一；线下提交包待补齐真实姓名、学号与全员个人体会。
