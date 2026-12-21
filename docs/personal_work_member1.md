# 个人工作说明（成员 1）

- **身份**：成员 1（公开仓库已脱敏；姓名、学号见线下提交包）
- **角色**：成员 1 — 规则引擎（占比 21%）
- **负责目录**：`backend/app/engine/`、`docs/rules.md`
- **交叉评审**：`backend/tests/golden/` 改动与成员 3 交叉确认

## 一、工作内容

### 1. 规则清单与算法说明

- 编写 `docs/rules.md`，把任务书第二至四章拆成 R01–R49 编号规则，覆盖计划切分、
  梯度带边界、第一批自招、第二至四批三重循环、名额隔离、余额结转、不变量、原因码与统计口径。
- 写明计划切分、自招、三重循环、结转和不变量的伪代码；明确控制线默认按 `>=` 执行，
  `>` 仅用于边界测试；明确不能“按总分从高到低逐人扫描全部志愿”。

### 2. 规则引擎复核与接管

- 逐模块复核 `backend/app/engine/`：`bands.py`、`batch1.py`、`batch234.py`、
  `rollover.py`、`invariants.py`、`runner.py`、`validation.py`、`results.py`、`stats.py`。
- 与成员 3 的 `docs/manual_dry_run.md` 及 T01–T14 黄金期望逐项核对：梯度边界、
  同分序号、名额隔离、第一/二批结转、`INIT_ADJUST`、最低录取分与末位考生口径均一致。
- 在 `docs/golden_crosscheck.md` 完成成员 1 签认，确认 T05、T13、T14 补正；
  按 Issue #6 补 T14 的 `PLAN #6` 断言（最低 632 / 末位 671，志愿号 2），期望来自既有手工推演。

### 3. 计划切分生产实现

- 新增 `backend/app/engine/plan_split.py` 的 `split_total_quota`：
  - 第三批：自招 `floor(T*10%)`（仅 `self_recruit`）、名额分配 `floor(T*50%)`、统招取余额；
  - 第四批：不设第一、二批，返回 `(0, 0, T)`；
  - 400→40/200/160，405→40/202/163，余数归统招。
- 新增 `backend/tests/test_plan_split.py`（19 项）覆盖整除、非整除、无自招、无名额、第四批与非法输入。

### 4. 入口守卫加固

- `runner.resolve_rule_params`：非法非整数参数（如 `line_min='abc'`、`None`、`True`）
  统一抛 `ValidationError`，错误码为 `INVALID_L` / `INVALID_G1` / `INVALID_DELTA` /
  `INVALID_OP` / `INVALID_MODE`，不再泄漏原生 `ValueError`。
- `runner.compute_data_version`：独立计算业务数据规范化摘要（忽略调用方自带的 `data_version` 字段）；
  续跑时与父状态比较，不一致抛 `DATA_VERSION_MISMATCH`，保留旧版本号改成绩/志愿同样被拦截。
- 恢复父状态时校验结转流水条数与唯一键数，重复流水抛 `TransferError`，保留后续 O(1) 索引查重。
- 保留续跑批次守卫：首次只能第 1 批或 FULL；续跑只能 `completed_batch+1`；
  改规则参数抛 `RULES_CHANGED`。
- `BELOW_L` 统一在第一批结束后补记，使 FULL 与逐批 1→4 的日志顺序一致。
- 新增 `backend/tests/test_engine_guards.py`（16 项）覆盖参数校验、快照篡改、重复流水与日志时机。

### 5. 大规模内存查找优化

- `batch234.py`：先按 `(梯度档, 志愿序, 计划池)` 分桶并排序，再按“梯度→志愿→计划”
  顺序消费，去掉每个计划对全体考生的重复扫描。
- `batch1.py`：按第 1 批志愿预先分桶，资格改为字典查找。
- `invariants.py`：资格集合与计划状态字典化，避免录取记录反复全表扫描。
- `rollover.py`：用结转键集合做 O(1) 防重，避免每次结转扫描全部流水。
- `runner.py`：志愿索引改用 `(candidate_id, batch, seq)` 元组键；低于 L 的补记日志改为集合判断。
- 等价性核对：用同一份 16 人数据和 2000 人/20 高中/2.4 万志愿数据分别运行重构前、
  重构后引擎，录取、计划状态、结转与完整日志逐字节一致。
- 2000 人基准已入仓，可复查：`python backend/scripts/bench_engine.py --candidates 2000 --juniors 50 --highs 20 --seed 2026`；
  本机结果 `build≈0.02s run≈0.12s admitted=1707 invariants=True`（计时随机器变化）。
- 统计口径与 API 字段名对齐：`admitted_count`、`min_score`、`min_score_tie_rank`、
  `last_admitted`（`vol_order` / `tie_rank` / `admit_order` / `plan_admit_order`）；无人录取返回 `null`，展示层显示「无」。
  T14 黄金期望已同步为 null，需成员 3 重新签认后再打 `golden-frozen` 标签。

### 6. 联调与回归

- 通过 T01–T14 全部黄金用例；通过五条系统不变量、名额隔离、结转幂等、续跑/批次校验、
  两个滑档 A/B 案例与后端 API 集成测试。
- 当前分支：`python -X utf8 -m pytest backend/tests -q` → **111 passed**。

## 二、产出文件

| 文件 | 说明 |
|---|---|
| `docs/rules.md` | 规则编号、伪代码、参数与原因码说明 |
| `docs/personal_work_member1.md` | 本说明 |
| `docs/golden_crosscheck.md` | 成员 1 交叉确认记录 |
| `backend/app/engine/plan_split.py` | 总计划切分生产实现 |
| `backend/app/engine/batch1.py`、`batch234.py` | 自招与二至四批投档、分桶索引 |
| `backend/app/engine/rollover.py` | 结转与 O(1) 防重 |
| `backend/app/engine/invariants.py` | 五条不变量断言 |
| `backend/app/engine/runner.py` | 运行入口、参数校验、`data_version`、续跑守卫 |
| `backend/app/engine/bands.py` | 梯度带与自动 G1 |
| `backend/app/engine/stats.py` | 统计口径：`min_score` / `last_admitted`，无人录取 null |
| `backend/tests/test_plan_split.py` | 计划切分测试（19 项） |
| `backend/tests/test_engine_guards.py` | 参数、快照摘要、重复流水与日志时机测试（16 项） |
| `backend/scripts/bench_engine.py` | 2000 人固定 seed 性能基准脚本 |
| `backend/tests/golden/T14.json` | 补 PLAN#6 统计口径断言 |

## 三、自评

- 规则先文档化再对照黄金用例：`docs/rules.md` 的每条规则都能在代码与测试中找到落点。
- 修正入口参数异常与续跑快照一致性，使“已完成运行的输入不得静默修改”在引擎层有硬拦截。
- 索引重构保持输出完全一致，并用新旧实现对比验证，而不是只看结果数量。
- 不足：15 万考生规模尚待验证；`data_io` 生成器与导入校验由成员 4 继续接入。
