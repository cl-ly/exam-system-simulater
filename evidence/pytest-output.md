# pytest 全量回归输出

（已脱敏，移除本地虚拟环境绝对路径；Windows 默认编码，未传 `-X utf8`）

```text
$ python -m pytest -q
........................................................................ [ 57%]
......................................................                   [100%]
126 passed, 4 deselected, 1 warning in 6.77s
```

说明：1 条 warning 为 FastAPI/Starlette `TestClient` 依赖版本提示（`StarletteDeprecationWarning`）。`4 deselected` 为 `-m perf` 大规模压测用例，输出见 `evidence/perf-output.md`。
