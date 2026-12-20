# 数据与压测报告（成员 4）

## 一、测试环境

- Python 3.13；SQLite（WAL / synchronous=NORMAL）；SQLAlchemy 2.x。
- 命令：`python -X utf8 -m pytest tests/test_scale_perf.py -m perf -s`。
- 生成器采用固定 seed=2026 的线性同余序列，同 seed 输出字节级一致。

## 二、规模与耗时

| 档位 | 初中 | 高中 | 考生 | 生成耗时 | SHA-256 摘要耗时 | 批量入库耗时 |
|---|---:|---:|---:|---:|---:|---:|
| small | 2 | 4 | 16 | < 0.01s | < 0.01s | < 0.01s |
| medium | 50 | 20 | 2000 | 0.01s | 0.03s | 1.31s |
| large | 500 | 150 | 150000 | 0.99s | 2.35s | 未纳入默认压测 |

- 15 万考生生成约 1 秒，数据哈希约 2.4 秒，说明固定 seed 生成可在接口超时（180s）内完成。
- 2000 考生批量入库（含 6 类基础表）约 1.3 秒。
- 入库采用 `add_all` 批量写入，避免逐行 commit；生成与落库解耦，`persist=false` 可只测算数据不写库。

## 三、SQLite 与 PostgreSQL

- `app/db/session.py` 默认 SQLite 开启 WAL；通过 `database_url` 环境变量切换 PostgreSQL
  （`postgresql://` 自动转为 `postgresql+psycopg://`）。
- 本次压测在 SQLite WAL 下完成；PostgreSQL 对比需在配置了 PG 实例的环境执行同一 `-m perf` 命令。

## 四、结论

- 三档生成在固定 seed 下均保证哈希一致，可作为可复现的演示与测试数据。
- 15 万规模生成不是瓶颈；若要进一步降低入库耗时，可在 PostgreSQL 环境用 `COPY` 或分批 `bulk_save_objects` 优化。
- 全异常脏数据样例由 `demo_dirty=true` 接口提供，配合成员 3 的 T11 对照表使用。
