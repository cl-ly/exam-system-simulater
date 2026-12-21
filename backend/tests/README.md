# backend/tests 说明

## 运行

```bash
# 仓库根目录
python -m pytest backend/tests -q
```

需要 Python 3.11+ 与 pytest（`pip install -r backend/requirements-dev.txt`）。

## 目录

| 路径 | 内容 |
|---|---|
| `golden/small_dataset.json` | 小数据集：2 初中、4 高中（H1~H4）、16 考生 |
| `golden/T01.json` ~ `T14.json` | 14 个黄金场景期望（人工推演，已 frozen） |
| `golden/t10_volunteer_order.json` | T10 专用数据集 |
| `golden/t13_cross_band_volunteer.json` | T13 跨梯度多志愿优先数据集 |
| `golden/index.json` | 场景索引（frozen=true） |
| `test_engine_golden.py` | 37 项：T01–T14、T11 脏数据、golden 文件规范、统计口径 |
| `test_invariants.py` | 19 项：不变量、边界、隔离、幂等、可重复、400 人比例切分、续跑校验、统计、row 定位、防重结转 |
| `test_cases_ab.py` | 4 项：两个高分滑档 A/B 案例 |

## 黄金用例约定

- **禁止修改期望值来迁就实现**；不一致时先查 `docs/manual_dry_run.md` 的人工推演。
- 变更 `tests/golden/` 或 `engine/` 需成员 1 与成员 3 交叉确认（Issue #4 后需补交叉确认记录与 `golden-frozen` 标签）。
- 场景文件字段：`id / title / rule_params / dataset / dataset_ops / run / expected`；
  部分场景另有 `expected.stats_checks`（统计口径断言）。
  `run` 取值：`FULL`、`BATCH:1`、`BATCH:1,2`、`REPEAT`、`VALIDATE`。
