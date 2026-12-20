# 个人工作说明（成员 4）

- **身份**：成员 4（公开仓库已脱敏；姓名、学号见线下提交包）
- **角色**：成员 4 — 数据与仿真（占比 18%）
- **负责目录**：`backend/app/data_io/`、`backend/tests/test_scale_perf.py`

## 一、工作内容

### 1. 导入模板

- 在 `app/data_io/fields.py` 统一 6 类基础数据的模板列，覆盖 school / candidate / plan /
  quota_allocation / qualification / volunteer 六张表。
- `app/data_io/templates.py` 实现 `GET /api/data/template/{entity}`：按 `format=csv|xlsx`
  返回带 UTF-8 BOM 的 CSV 或带加粗表头的 XLSX，列名与前端 Mock 模板完全一致。

### 2. 导入与逐行校验

- `app/data_io/importer.py`：解析 CSV / XLSX 首张工作表，校验表头，逐行把 code 引用
  （school_code / junior_code / target_school_code / exam_no）解析为主键 id，并做字段级校验
  （整数、非空、枚举、分数范围、志愿序号上限）。
- `app/data_io/validators.py`：做跨行/跨表校验——重复考生、同分序号冲突、重复/跳号志愿、
  名额分配超池容、非法计划组合、第四批高中批次越界等。
- 错误严格输出 `{row, field, code, message}`，HTTP 422，与前端导入面板的错误表格契约一致。
- `demo_dirty=true` 内置全异常脏数据样例，供异常拦截演示与成员 3 对照测试。

### 3. 固定 seed 数据生成器

- `app/data_io/generator.py` 用与前端一致的 LCG（线性同余）实现固定 seed 生成，
  同 seed 同配置产出字节级一致的数据，SHA-256 摘要（`data_hash`）可复现。
- 三档规模：small（2 初中 / 4 高中 / 16 考生）、medium（50 初中 / 20 高中 / 2000 考生）、
  large（500 初中 / 150 高中 / 15 万考生）。数据全部虚构，不含真实隐私。
- `POST /api/data/generate` 写入基础表（替换式），保证生成数据通过运行前校验
  （志愿与资格只指向有对应批次计划的学校）。

### 4. 结果导出

- `app/data_io/exporter.py` + `query_bridge.py`：`GET /api/export/{run_id}` 支持
  `format=xlsx|csv`，导出录取名单、计划完成表、结转流水、统计汇总四类数据；XLSX 多工作表，
  CSV 分块拼接，均带 UTF-8 BOM。

### 5. 倒挂分析

- `GET /api/data/inversion/{run_id}`：按高中比较第二批名额分配与第三批统招最低录取分，
  输出最低分倒挂（名额分配最低分高于统招最低分）的学校、分差与汇总。

### 6. 大规模压测

- `backend/tests/test_scale_perf.py`（`perf` 标记，默认跳过，`-m perf` 运行）：实测 2000 与
  15 万考生的生成、哈希与批量入库耗时。实测见 `docs/data_perf_report.md`。

## 二、测试

- 新增 `backend/tests/test_data_io.py`（8 项）：模板（CSV/XLSX）、生成哈希一致性与三档规模、
  生成接口 + 导入落库、逐行错误（含行号/字段/错误码）、表头不匹配、脏数据样例、导出与倒挂。
- 全量回归：**119 passed**（`python -X utf8 -m pytest -q`），perf 压测 3 项 `-m perf` 单独通过。
- 未改动 `engine/` 与 `tests/golden/`，无需成员 1 / 成员 3 交叉确认。

## 三、依赖与规范

- `backend/requirements.txt` / `pyproject.toml` 新增 `openpyxl` 与 `python-multipart`。
- 仅提交源码、测试与正式文档，不提交临时库、个人草稿与本文件以外的临时产物。
