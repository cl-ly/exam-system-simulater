# 广州中考录取模拟系统 · 后端与数据库

在 backend 目录使用 Python 3.11+，运行以下命令。默认使用 SQLite，设置 DATABASE_URL 可切换 PostgreSQL。

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements-dev.txt
alembic upgrade head
uvicorn app.main:app --reload
```

访问 http://localhost:8000/docs 查看接口，用 `python -m pytest -q` 执行测试。

`app/models` 定义 6 张基础数据表与 5 张运行结果表及 1 张考生分页索引表。`app/services/team_engine.py` 将数据库快照转换为团队引擎输入，并将录取、志愿日志和结转记录映射回数据库。按批续跑读取父快照和引擎状态，仅执行下一批（旧版无状态文件时重建父状态）；不会读取后续修改的基础数据。

`/api/runs` 管理模拟，`/api/results/{run_id}` 下提供考生、计划、高中及初中查询，`/api/stats/{run_id}` 返回统计；模板下载、批量导入、固定种子生成、结果导出与倒挂分析由 `app/data_io` 与 `/api/data/*`、`/api/export/{run_id}` 提供。

## 并发与大数据实验

- 同一数据库的 API 写操作互斥，包括导入、生成、基础数据修改、校验、投档和 A/B 对照。冲突时返回 HTTP 503 和 `Retry-After: 2`。请先检查运行历史，勿自动重复提交非幂等操作。互斥仅防止重叠执行，不去重已完成的请求。
- 文件 SQLite 在数据库旁创建 `.writer.sqlite3` 辅助锁文件，所有实例须共享同一可写目录，使用中不要删除该文件。PostgreSQL 使用独立事务持有咨询锁。离线脚本不经过 API，初始化或迁移应在停止写入后进行。
- 每个应用进程默认允许两个快照分析请求并行，另有 8 个等待位置，等待上限 30 秒。可设置 `ANALYSIS_CONCURRENCY`（1–8）；内存紧张时从 1 开始。健康检查和考生结果分页不占用分析位置。多进程会叠加分析内存开销。
- 在 backend 目录运行 `python -m pytest tests/test_concurrency.py -q` 验证写入互斥和读写并行。`python -m pytest -m perf tests/test_concurrent_pages.py -s -q` 在独立临时数据库插入 15 万条合成结果，以 8 个客户端读取 100 页并逐条核对 ID。耗时包含本机 TestClient 和接口处理，不包含外部网络、数据生成与录取计算。
