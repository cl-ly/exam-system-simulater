# 压测输出证据（3000 / 15万）

（已脱敏，移除本地虚拟环境绝对路径）

```text
$ python -X utf8 -m pytest tests/test_scale_perf.py -m perf -q -s
[3000] 生成 0.01s, 哈希 0.02s, sha256=2526320f55e1
.
[150000] 生成 0.57s, 哈希 1.05s, sha256=2042f0410e0a
.
[3000] 批量入库(SQLite WAL) 0.36s, 引擎投档 0.09s, 录取 2664
..
4 passed, 1 warning in 2.34s
```

原始精确数值见 `data/perf_results.json`，口径见 `docs/data_perf_report.md`。
