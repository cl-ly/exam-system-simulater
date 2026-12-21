# 可复现默认演示集

供演示、导入校验与异常对照使用。数据全部虚构，不含真实姓名、考号或个人信息。

## 内容

- `small/`：与 `backend/tests/golden/small_dataset.json`（`small16`）完全对齐的 16 人基准集（2 初中 / 4 高中 / 总计划 12 / 录取 11）。
  - `schools.csv`、`candidates.csv`、`plans.csv`、`quota_allocations.csv`、`qualifications.csv`、`volunteers.csv`：表头与 `GET /api/data/template/{entity}?format=csv` 一致，引用列为 `code` / `exam_no`，可按顺序导入。
  - `snapshot.json`：对应数据库内部 `id` 结构的基准快照。
- `dirty/candidates_dirty.csv`：异常样例 CSV（含非法初中 `J999`、超分 `850`、负分 `-5`、重复考号 `20269902`、同分序号冲突），导入时整批拦截返回 HTTP 422。

## 复现方式

生成器使用固定 seed 线性同余序列（LCG：`a=1664525, c=1013904223, m=2^32`，与前端 `demo.js` 一致）：

- `small` 档位固定与 seed 无关；`medium`（2000 考生 / 50 初中 / 20 高中 / 计划按 10%/50%/40% 切分并覆盖全部初中）与 `large`（150000 考生 / 500 初中 / 150 高中 / 计划 142500）由 seed 决定。

```bash
# 通过接口生成（仅在无运行记录时允许覆盖落库；有运行记录返回 409）
curl -X POST http://localhost:8000/api/data/generate \
  -H 'Content-Type: application/json' \
  -d '{"scale":"small","year":2026,"seed":2026}'

# 本地核对 SHA-256
cd backend
python -c "from app.data_io.generator import generate; print(generate('small', 2026, 2026).data_hash())"
```

`small` 固定哈希：`d950eb6f9f06f49d10aa2b7e40377e6306bb6152e03c9848097d2048fdd26113`

## 导入顺序

`schools → candidates → plans → quota_allocations → qualifications → volunteers`

## 空模板与内置脏数据

- 6 类空白模板（`.csv` 与 `.xlsx`）见 `data/templates/`，与 `GET /api/data/template/{entity}` 产出一致。
- `POST /api/data/import` 传 `demo_dirty=true` 时会将内置脏数据 CSV 送入真实解析与校验流程并返回 HTTP 422。
