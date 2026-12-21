# 个人工作说明（成员 4）

- **身份**：成员 4（公开仓库已脱敏；姓名、学号见线下提交包）
- **角色**：成员 4 — 数据与仿真（占比 18%）
- **负责目录**：`backend/app/data_io/`、`backend/tests/test_data_io.py`、`backend/tests/test_scale_perf.py`、`data/`

## 一、工作内容

1. **导入模板**（`fields.py`、`templates.py`）：统一 6 类实体表头，实现 `GET /api/data/template/{entity}?format=csv|xlsx`（UTF-8 BOM CSV / 加粗表头 XLSX），与前端模板一致。
2. **批量导入与逐行校验**（`importer.py`、`validators.py`）：解析 UTF-8 CSV / XLSX 首张工作表（支持 Excel `710.0` 整数浮点并拒绝小数），严格校验枚举与标记，按 `code` / `exam_no` 解析主键并做跨行/跨表校验；整批回滚并返回 `{row, field, code, message}`；`demo_dirty=true` 走真实校验管线返回异常；非法实体、编码与格式统一返回 422。
3. **固定 seed 数据生成**（`generator.py`、`service.py`）：实现 LCG 固定 seed 三档生成（`small` 与 `golden/small_dataset.json` 完全一致；`medium` 2000 人 / `large` 15 万人按 10%/50%/余数切分并覆盖全部初中）；已有运行记录时返回 409 防止破坏外键与历史快照；支持分批写入与 PostgreSQL 自增序列重置。
4. **结果导出**（`exporter.py`、`query_bridge.py`）：`GET /api/export/{run_id}?format=xlsx|csv` 使用 `write_only` 流式 XLSX 与 UTF-8 BOM CSV，输出录取名单、计划完成表、结转流水与统计汇总。
5. **学校级倒挂分析**（`query_bridge.py`、`api/data.py`）：`GET /api/data/inversion/{run_id}` 按高中比较第 2 批名额分配与第 3 批统招最低分（仅统计同时存在两批录取的高中）。
6. **演示集与压测**（`data/templates/`、`data/demo/`、`test_scale_perf.py`）：提供 6 类空模板、与黄金集一致的 16 人 CSV/快照及 `dirty/candidates_dirty.csv`；`-m perf` 实测结果落盘 `data/perf_results.json`，详见 `docs/data_perf_report.md`。

## 二、复审三项修复（组长群聊清单）

1. **生成数据跨年度清库**：`persist_generated` 原按整表 `delete()`，生成新年度会清空其他年度与历史基础数据。改为按 `year` 定向删除（名额分配→资格/志愿→计划→考生），学校为全局表按 `code` 复用、不删除；新增 `_rebase_generated` 把生成器固定 id 重映射到数据库实际 id，改写全部外键引用，确保跨年度主键/引用一致。覆盖冲突判定也改为按目标年度的 `Run` 判断，其他年度已有运行不再阻塞新年度生成。
2. **历史导出污染**：`collect_export` / `build_inversion` 原读取当前基础表，生成或编辑基础数据后历史运行结果被改写。改为一律从 `Run.snapshot_path` 读取快照中的学校/考生/计划字典，运行记录表（录取/计划状态/结转）仍按 `run_id` 查询，历史导出与倒挂分析可复现。
3. **导出统计不完整**：`build_summary_rows` 原只有 7 行概览。改为复用 `/api/stats` 的 `get_run_stats`，导出包含考生概览、名额周转、分批次（含最低分与末位考生）、分数分布、高中汇总与校验状态，与在线统计同口径。

新增 5 项回归测试，均在原版代码上复现失败、修复后通过：`test_generate_is_year_scoped_and_preserves_other_years`、`test_generate_for_new_year_allowed_when_other_year_has_run`、`test_export_uses_snapshot_not_live_base_tables`、`test_inversion_uses_snapshot_not_live_base_tables`、`test_export_summary_is_complete`。

## 三、测试与依赖

- 全量回归：`python -X utf8 -m pytest -q` → **146 passed, 5 deselected**（含本次 5 项修复回归）。
- 压测：`python -X utf8 -m pytest tests/test_scale_perf.py -m perf -q -s` → **4 passed**（`evidence/perf-output.md`）。
- 依赖：在 `backend/requirements.txt` 与 `backend/pyproject.toml` 同步添加 `python-multipart>=0.0.9`、`openpyxl>=3.1,<4.0`。
- 关闭 Mock 全链路核对：真实 `uvicorn` 进程依次打通模板 → 生成 → 运行 → 导出 → 倒挂 → 脏数据 422；前端 `VITE_USE_MOCK=false` 构建后默认走真实 `/api`，Vite 代理 `/api/health` 与模板下载均为 200，详见 `evidence/data_io-live-smoke.md`。

## 四、报告体会与线下材料

- 个人体会已写入 `docs/design_report.md` §6.2（公开仓库脱敏版），`docs/design_report.docx` 同步更新，原「团队体会」顺延为 §6.3。
- 真实姓名、学号、专业年级与线下版个人体会只放线下提交包，不进入公开仓库（`docs/design_report.md` 与本文均已脱敏）。
