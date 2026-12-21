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

## 二、测试与依赖

- 全量回归：`python -X utf8 -m pytest -q` → **123 passed, 4 deselected**（`evidence/pytest-output.md`）。
- 压测：`python -X utf8 -m pytest tests/test_scale_perf.py -m perf -q -s` → **4 passed**（`evidence/perf-output.md`）。
- 依赖：在 `backend/requirements.txt` 与 `backend/pyproject.toml` 同步添加 `python-multipart>=0.0.9`、`openpyxl>=3.1,<4.0`。
