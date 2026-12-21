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

`/api/runs` 管理模拟，`/api/results/{run_id}` 下提供考生、计划、高中及初中查询，`/api/stats/{run_id}` 返回统计。前端的文件导入、导出和数据生成接口不在本模块内。
