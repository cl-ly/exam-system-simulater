# 提交清单核对

## 1. 任务书「成员 3：测试与报告」六项任务

| # | 任务 | 产出 | 状态 |
|---|---|---|---|
| 1 | 小数据集设计（2 初中 J1/J2、4 高中 H1~H4、16 考生） | `docs/test_dataset.md`、`backend/tests/golden/small_dataset.json` | ✅ |
| 2 | 人工推演与黄金用例（T01–T14，golden-frozen） | `docs/manual_dry_run.md`、`backend/tests/golden/T01~T14.json`、`index.json` | ✅ |
| 3 | 自动化回归测试（14 场景、400 人比例切分、边界分数、名额隔离、幂等结转、可重复、5 条约束） | `backend/tests/test_engine_golden.py`、`backend/tests/test_invariants.py` | ✅ |
| 4 | 高分滑档案例（两个）+ A/B 对照 | `backend/tests/test_cases_ab.py` | ✅ |
| 5 | 异常测试与对照表（T11、docs/test_comparison.md） | `backend/tests/golden/T11.json`（10 条脏数据）、`docs/test_comparison.md` | ✅ |
| 6 | 设计报告、个人工作说明、提交清单核对 | `docs/design_report.md`、`docs/personal_work.md`、本文件 | ✅ |

## 2. 仓库规范核对

| 规范（成员任务文档 · 仓库与代码规范） | 本次提交核对 |
|---|---|
| GitHub 仅提交源码、迁移脚本、测试、演示数据与正式文档 | ✅ 仅提交 `backend/app/engine/*.py`、`backend/tests/*`、`backend/requirements-dev.txt`、`docs/*.md` |
| 不提交个人草稿、本任务文件、临时库或密钥 | ✅ |
| 分支：`main ← dev ← feat/<成员>-<模块>` | PR #3、#5、#7、#9、#10、#11、#13、#19、#20、#23、#25、#26、#27、#28、#31、#32、#33、#34、#35、#36、#37、#38 已合入 `dev`（#15 经 #22 合入）；`golden-frozen` 已打标于 `7a925fd` |
| 改动 `engine/` 或 `tests/golden/` 须成员 1 与成员 3 交叉确认 | ✅ 成员 1 已复核接管 `engine/`、补齐 `docs/rules.md`；2026-12-18 补正已双方签认；2026-12-19 T14 PLAN#6 断言已由成员 3 复核确认（2026-12-20）；PR #20 的 T14 字段口径已由成员 3 复核确认（2026-12-20），补打 `golden-frozen` 标签 |
| 公开仓库脱敏 | ✅ `personal_work.md` 不写真实姓名与学号（真实信息只留线下提交包） |
| 命名、注释、文档、Commit 简短精准 | ✅ 模块按 bands / batch1 / batch234 / rollover / invariants / runner / validation / results / stats 命名 |
| 规则隔离：录取逻辑仅在 `backend/app/engine/`，api/、services/ 不写投档判断 | ✅ 本次未改 api/services |
| 编码 UTF-8 | ✅ |

## 3. 测试执行核对

- 命令：`python -m pytest -q`（在 `backend` 目录，Windows 默认编码）
- 实际结果：**168 passed, 5 deselected**（另有 `-m perf` 5 项单独通过）
- 明细：核心引擎 `test_engine_golden.py` 37 项 + `test_invariants.py` 19 项 + `test_cases_ab.py` 4 项；`test_plan_split.py` 19 项、`test_engine_guards.py` 16 项；`test_data_io.py` 12 项、`test_issue16.py` 3 项、`test_concurrency.py` 4 项、`test_update_and_preflight.py` 11 项、`test_engine_audit.py` 22 项及 API/迁移/快照/CRUD/data_io 集成测试
- 前端：29 项（node:test）——adapter.test.js 7 + admission.test.js 13 + workspace.test.js 1 + dataManagement.test.js 8，`npm run build` 0 报错
- 依赖：Python 3.11+、pytest（`backend/requirements-dev.txt`）

## 4. 尚待其他成员 / 统稿阶段

| 项 | 责任方 | 备注 |
|---|---|---|
| 复核接管 engine 并补齐 `docs/rules.md` | 成员 1 | ✅ 已完成；PR #20 的 T14 字段口径（`null` / `vol_order` / `tie_rank`）已由成员 3 复核确认，`golden-frozen` 已打标于 `7a925fd` |
| `models/`、`api/`、`services/` 实现 | 成员 2 | ✅ 已合入 PR #7、#9、#27、#32、#34（Issue #16 已关；迁移 `0003` 共 12 表，含并发写互斥/分析限流与严格 PUT/预检，OpenAPI 已重导） |
| `data_io/` 导入、导出、压测与脏数据样例 | 成员 4 | ✅ 已合入 PR #25、#26（Issue #17 已关；15 万入库/投档与 PG 对比待实测） |
| 界面截图 | 统稿 | ✅ `docs/screenshots/` 共 8 张均已嵌入 `docs/design_report.md` |
| 按课程报告模板终稿（封面、分工表、六章） | 统稿 | 脱敏版 `docs/design_report.docx` 已入库；待线下补齐真实姓名/学号/专业年级、组长与成员 2 个人体会及 Docker 干净环境实测 |

## 5. 文件清单（成员 3 相关）

```
backend/app/engine/
  __init__.py  bands.py  plan_split.py  batch1.py  batch234.py  rollover.py
  invariants.py  runner.py  validation.py  results.py  stats.py
backend/tests/
  conftest.py  test_engine_golden.py  test_invariants.py  test_cases_ab.py
  test_plan_split.py  test_engine_guards.py
  golden/small_dataset.json  index.json  T01.json … T14.json
  golden/t10_volunteer_order.json  golden/t13_cross_band_volunteer.json
backend/requirements-dev.txt
docs/
  rules.md  personal_work_member1.md  golden_crosscheck.md
  test_dataset.md  manual_dry_run.md  test_comparison.md
  design_report.md  personal_work.md  submission_checklist.md
```
