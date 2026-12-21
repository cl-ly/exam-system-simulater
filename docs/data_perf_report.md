# 数据与压测报告（成员 4）

## 一、测试环境

- Python 3.12（`requirements-dev.txt`）；SQLite（`PRAGMA foreign_keys=ON`、`journal_mode=WAL`、`synchronous=NORMAL`）；SQLAlchemy 2.x。
- 命令：`python -X utf8 -m pytest tests/test_scale_perf.py -m perf -q -s`。
- 生成器采用固定 seed LCG（`a=1664525, c=1013904223, m=2^32`，与前端 `demo.js` 一致），计划按 `split_total_quota` 10%/50%/余数切分并覆盖全部初中。
- 原始结果落盘于 `data/perf_results.json`，终端摘录见 `evidence/perf-output.md`。

## 二、规模与耗时（SQLite WAL 实测）

| 考生规模 | 初中 | 高中 | 总计划数 | 生成耗时 | SHA-256 耗时 | 批量入库耗时 | 引擎投档耗时 | 录取人数 |
|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| 16（small） | 2 | 4 | 12 | — | — | — | — | 11 |
| 3000 | 50 | 20 | 2850 | 0.0115s | 0.0218s | 0.3571s | 0.0926s | 2664 |
| 150000 | 500 | 150 | 142500 | 0.5666s | 1.0506s | 未纳入默认压测 | 未纳入默认压测 | 未测 |

- `3000` 规模采用 `bulk_insert_mappings` 分批写入，SQLite WAL 入库 `0.36s`，纯引擎完整投档 `0.09s`，五条不变量全通过。
- `150000` 规模纯内存生成 `0.57s`、SHA-256 摘要 `1.05s`；**批量入库与完整投档尚未在当前压测脚本中实测**。
- `3000` 摘要：`2526320f55e18855aa237ee542c1880d02b14e48ceb397a88b58dfc9204ad86e`。
- `150000` 摘要：`2042f0410e0a7009846c70c214192221405d6b1f643e100507f2cc4bc03e983f`。

## 三、SQLite WAL 与 PostgreSQL 对比口径

`app/db/session.py` 根据 `DATABASE_URL` 切换驱动（`postgresql://` 自动转为 `postgresql+psycopg://`）：

```bash
export DATABASE_URL="postgresql://USER:PASS@HOST:5432/DBNAME"
alembic upgrade head
python -X utf8 -m pytest tests/test_scale_perf.py -m perf -q -s
```

- 生成与哈希耗时与数据库无关；差异主要在批量入库阶段。
- 当前环境无 PostgreSQL 实例，**PG 对比数值尚未实测**，不得以估算替代。
- `persist_generated` 已支持 PostgreSQL 写入后重置自增序列，并在存在运行记录时返回 409 拒绝覆盖以保护外键与历史快照。

## 四、倒挂分析口径说明

- 后端新增 `GET /api/data/inversion/{run_id}`：按**高中维度**比较该校第 2 批名额分配最低分与第 3 批统招最低分（仅统计同时存在第 2、3 批录取的高中）；在 `small16` 基准运行下返回 `total_pairs=2`、`inverted_count=1`（`H4`，分差 `40`）。
- 前端看板 `/results` 当前仍由 `adapter.js` 基于 `stats.by_plan` 按 `(高中, 初中)` 维度派生展示倒挂清单；两者口径分别为学校聚合与初中明细。

## 五、交付物

- 6 类空模板：`data/templates/`（CSV + XLSX）
- 可复现 16 人基准集：`data/demo/small/`（与 `golden/small_dataset.json` 完全一致）
- 异常脏数据样例：`data/demo/dirty/candidates_dirty.csv` 与 `demo_dirty=true` 真实校验入口
