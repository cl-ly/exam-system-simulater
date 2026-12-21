# pytest 全量回归输出

（已脱敏，移除本地虚拟环境绝对路径；Windows 默认编码，未传 `-X utf8`）

```text
$ python -m pytest -q
........................................................................ [ 42%]
........................................................................ [ 85%]
........................                                                 [100%]
168 passed, 5 deselected, 1 warning in 15.59s
```

说明：1 条 warning 为 FastAPI/Starlette `TestClient` 依赖版本提示（`StarletteDeprecationWarning`）。`5 deselected` 为 `-m perf` 压测用例（`test_scale_perf.py` 4 项与 `test_concurrent_pages.py` 1 项），输出见 `evidence/perf-output.md` 与 `backend/README.md`。
