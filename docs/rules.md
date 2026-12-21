# 规则引擎说明书

适用任务书：《软件系统开发实践》课程设计任务书——简化广州中考公办高中录取模拟系统
实现目录：`backend/app/engine/`
对应版本：`dev` 分支，成员 1（规则引擎，21%）复核接管版

本文件把任务书第二至四章拆成可判定的编号规则，并给出计划切分、第一批自招、
第二至四批三重循环、余额结转与不变量断言的伪代码。实现与伪代码不一致时，以
本文件的规则编号和人工推演黄金用例为准。

## 1. 规则参数

| 参数 | 含义 | 默认值 | 说明 |
|---|---|---|---|
| `line_min` | 全市公办高中最低控制线 L | 492 | 低于 L 不参与任何批次 |
| `line_g1` | 第一梯度线 G1 | 712 | `g1_mode=AUTO_TOP10` 时由考生分数生成 |
| `line_delta` | 梯度间隔 Δ | 40 | 正整数 |
| `control_line_op` | 计划控制线比较符 | `>=` | 任务书要求；`>` 仅用于边界测试 |
| `g1_mode` | G1 来源 | `MANUAL` | 可选 `AUTO_TOP10` |
| 志愿上限 | 第一批 / 第二批 / 第三批 / 第四批 | 1 / 3 / 6 / 6 | 与任务书一致 |
| 比例 | 自招 / 名额分配 | 10% / 50% | 按总计划向下取整 |

规则参数随快照保存，一次运行内不可变；续跑时传参必须与父运行完全一致。

## 2. 编号规则

### 2.1 计划切分与梯度（R01–R14）

| 编号 | 规则 | 判定 / 输出 | 实现与验证 |
|---|---|---|---|
| R01 | 招生对象与地域简化 | 全部考生具备公办高中资格，只看总分；不区分户籍、随迁、应往届、区内区外 | `validation.py`；T01 |
| R02 | 总计划切分 | 第三批高中：`self=floor(T*10%)`（仅 `self_recruit`）、`quota=floor(T*50%)`、`unified=T-self-quota` | `plan_split.split_total_quota`；`test_plan_split.py` |
| R03 | 第四批不切前两批 | 第四批高中 `self=0`、`quota=0`、`unified=T` | `plan_split.split_total_quota`；`test_plan_split.py` |
| R04 | 取整与守恒 | 一律向下取整，余数归统招；`self+quota+unified=T` | `test_plan_split.py`（400→40/200/160、405→40/202/163） |
| R05 | 最低控制线 L | 总分 `< L` 不投档，记 `BELOW_L`；`= L` 可进入末档 | `bands.band_of`、`runner.py`；T02/T03 |
| R06 | 梯度线 G1 | 默认 712，可按运行参数覆盖 | `runner.resolve_rule_params` |
| R07 | 梯度间隔 Δ | 默认 40；相邻梯度线相差 Δ | `bands.build_gradient_bands`；`test_bands_boundary_values` |
| R08 | 梯度带划分 | `[G1,∞)`，随后 `[G1−Δ,G1)`、…，末档下界为 L；`G1−L` 不是 Δ 整数倍时末档可短于 Δ | `build_gradient_bands` |
| R09 | 边界归高档 | 分数等于某梯度线时归入该线对应的高梯度档；`=G1` 第 1 档、`=L` 末档 | `band_of`；T02（712→1、711→2、672→2、492→7） |
| R10 | 自动 G1（选做） | 按全体考生总分降序取第 `ceil(n*10%)` 名分数；不低于 L；同分边界取该分数，因此同分者同档；无考生时取 L | `bands.calc_auto_g1`；`test_auto_g1_top10_percent`（16 人→第 2 名 722） |
| R11 | 计划控制线 | 每个计划可另设控制线，且不得低于 L；默认按 `>=` 判定，可切 `>` 做边界测试 | `validation.py`、`Sim.meets_control`；T03 |
| R12 | 学校最低录取分来源 | 不得预先把学校录取最低分写入条件；只能由投档后的录取结果统计 | `stats.py`；T14 |
| R13 | 批次与学校 | 第一、二批只在第三批高中设置；每所高中只在第三或第四批之一设统招接收计划 | `validation.validate_data` |
| R14 | 参数冻结 | 同一次运行的 `rule_params` 固定；续跑必须与父运行一致，否则 `RULES_CHANGED` | `runner.run_batches`；`test_resume_rejects_rule_change` |

### 2.2 批次、志愿与投档（R15–R30）

| 编号 | 规则 | 判定 / 输出 | 实现与验证 |
|---|---|---|---|
| R15 | 批次顺序 | 严格按第 1→2→3→4 批执行；前批已录取者退出本批及后续批次 | `runner.run_batches`；T06/T12 |
| R16 | 第一批志愿 | 第一批最多 1 个志愿，只处理第 1 批第 1 志愿指向该校的考生 | `batch1.py`；T05 |
| R17 | 第一批资格 | 同时满足：有该校 `PASS` 资格、总分 `>= L`、总分达该计划控制线 | `batch1.py`；T05 |
| R18 | 第一批排序 | 按校内考核排名 `rank` 升序；`rank` 在同一高中内唯一；录满即止 | `batch1.py`；`DUPLICATE_RANK`、T05 |
| R19 | 第一批跳过原因 | 已录 `ALREADY_ADMITTED`；低于 L `BELOW_L`；无资格 `NO_QUALIFICATION`；未达计划线 `BELOW_CONTROL`；排名靠后名额已满 `RANK_INSUFFICIENT` | `batch1.py`；T05 |
| R20 | 第二批志愿 | 第二批最多 3 个志愿；考生只能竞争所属初中获得的 `(高中, 初中)` 名额；无该池记 `NOT_IN_POOL` | `batch234.py`；T06、`test_quota_isolation_by_junior` |
| R21 | 第三、四批志愿 | 第三、四批各最多 6 个志愿；只处理本批统招计划 | `batch234.py`；T01/T09 |
| R22 | 三重循环顺序 | 每批：梯度高→低 → 志愿 1→n → 计划池；不得先对每名考生扫描全部志愿再处理下一人 | `batch234.run_batch234`；T02/T13 |
| R23 | 计划池内排序 | 对报考同一计划且尚未录取的合格考生，按总分降序、同分序号升序录取至满额 | `batch234.py`；T04/T10 |
| R24 | 同分序号 | 同一总分内序号唯一，数值越小越优先；不同总分可重复 | `validation.py`、`batch234.py`；T04 |
| R25 | 志愿优先与梯度优先 | 同梯度内先处理第 1 志愿再处理第 2 志愿，低分第 1 志愿可先于高分第 2 志愿；高梯度第 6 志愿先于低梯度第 1 志愿 | `batch234.py`；T10/T13、两个滑档案例 |
| R26 | 录取唯一性 | 每名考生一次运行最多录取一次；录取后立即退出后续批次 | `Sim.admit`、`invariants.py`；T06/T12 |
| R27 | 前批落选可继续 | 本批未录取的考生继续参加后续批次；不因本批落选被删除 | `batch234.py`；T01 |
| R28 | 名额隔离 | 第二批不同初中的名额不得互相挤占；高分考生也不能占用其他初中名额 | `batch234.py`；T06、`test_quota_isolation_by_junior` |
| R29 | 分批/完整运行 | 首次运行只能是第 1 批或 FULL（第 4 批）；续跑只能执行 `completed_batch+1` | `runner._check_batch_transition`；`test_batch_transition_guard` |
| R30 | 无补录 | 不设退档、放弃、报到注册与补录；录取即终态 | 全引擎；任务书简化边界 |

### 2.3 余额结转与计划账本（R31–R39）

| 编号 | 规则 | 判定 / 输出 | 实现与验证 |
|---|---|---|---|
| R31 | 第一批结转 | 第一批结束后，未完成名额转入本校第三批统招；源计划 `transferred_out` 记金额、`remain=0` | `rollover.rollover_batch1`；T07 |
| R32 | 第二批结转 | 第二批结束后，按高中汇总各初中名额池剩余，转入本校第三批统招；目标计划累加 `transferred_in` 与 `remain` | `rollover.rollover_batch2`；T08 |
| R33 | 只转第三批 | 第一、二批只转本校第三批；第三、四批余缺不互转，最终保留为未完成计划 | `rollover.py`；T01/T08 |
| R34 | 只结转一次 | 源计划 `transferred_out != 0` 或同 `(reason, source_plan_scope, source_plan_id)` 已有流水时抛 `TransferError`；恢复父状态时若流水条数不等于唯一键数同样拒绝 | `rollover._assert_transfer_allowed`、`runner.Sim.__init__`；`test_rollover_duplicate_guard`、`test_resume_rejects_duplicate_transfer_logs` |
| R35 | 结转流水 | 每笔记录来源、去向、批次、学校、初中（若有）、金额与原因 | `runner.Sim.transfers`；T07/T08 |
| R36 | 未分配名额回补 | 第二批池初始名额减去已分配名额的差额，在初始化时回补本校第三批统招一次，记 `INIT_ADJUST` | `rollover.apply_init_adjust`；T06 |
| R37 | 有效名额 | `effective = initial + transferred_in`，录取数不得超过有效名额 | `runner._initial_plan_states`、`rollover._transfer`；不变量② |
| R38 | 计划守恒 | 每条计划状态及学校汇总满足 `initial + transferred_in − transferred_out == admitted + remain` | `invariants.check_invariants`；不变量④ |
| R39 | 目标计划同步 | 批后结转更新目标计划的 `transferred_in`、`effective`、`remain`；初始化回补 `INIT_ADJUST` 增加目标 `initial`，同时更新 `effective`、`remain` | `rollover.py`；T07/T08 |

### 2.4 校验、日志与统计（R40–R49）

| 编号 | 规则 | 判定 / 输出 | 实现与验证 |
|---|---|---|---|
| R40 | 运行前校验 | 拦截重复考生号、非法分数、重复同分序号、重复/跳号志愿、无效计划、名额超池、非法批次组合、重复自招排名、控制线低于 L 等；每条 issue 带 `row/entity/id/field/code/message`。预检与运行共用 `prepare_engine_input` 的字段归一化和 `validate_data` 语义校验；`validation_service` 只保留结构校验，避免两套口径分别放行/拦截 | `validation.validate_data`、`services/validation_service.py`、`services/team_engine.py`；T11、`test_engine_audit.py` |
| R41 | 五条系统不变量 | ①唯一录取（考生与 `admit_order` 唯一）②不超有效名额（计划账本与实际录取明细均 `<= effective` 且 `remain >= 0`）③录取均对应有效分数/志愿/计划/批次/资格 ④名额守恒（逐计划 + 学校平衡 + 结转流水核对）⑤计划/学校/批次汇总与明细一致；任一条失败即标记运行失败 | `invariants.check_invariants`；`test_five_invariants_on_baseline`、`test_engine_audit.py` |
| R42 | 原因码字典 | `BELOW_L`、`BELOW_CONTROL`、`NO_QUALIFICATION`、`RANK_INSUFFICIENT`、`NOT_IN_POOL`、`QUOTA_FULL`、`ALREADY_ADMITTED`、`NO_VOLUNTEER`、`PENDING` 等；查询与统计共用 | `batch1.py`、`batch234.py`、`results.py`；T01/T09 |
| R43 | 全量日志 | 每次 ADMIT/SKIP 记录序号、批次、梯度档、志愿序、学校、初中、考生、原因码、操作前后余额 | `Sim.log`、`runner.py`；T01/T12 |
| R44 | 最低录取分 | `min_score` 为该计划已录取考生总分的最小值，`min_score_tie_rank` 为最低分考生中最大的同分序号；无人录取返回 `null`（展示层显示「无」），不得用 0 代替 | `stats._scope_stats`；T01/T14 |
| R45 | 末位考生 | `last_admitted` 取 `admit_order` 最大的录取记录，输出 `candidate_id`、`total_score`、`vol_order`、`tie_rank`、`admit_order`、`plan_admit_order`；与最低录取分分别计算 | `stats.py`；T01/T14（H1 711 vs 718；PLAN#6 632 vs 671） |
| R46 | 统计范围 | 学校总体统计与分批、分类计划统计分开；计划维度按 `(plan_scope, ref_plan_id)` 区分统招计划与名额分配子计划；字段名与 API 统计接口对齐（`admitted_count` / `min_score` / `last_admitted`） | `stats.py`；T14 |
| R47 | 可重复运行 | 同一快照、同一参数两次 FULL 的录取、结转、计划状态、日志完全一致；逐批 1→4 与 FULL 的录取、结转、计划状态、日志完全一致（`BELOW_L` 统一在第一批结束后补记，避免记录时机差） | `test_repeatable_runs`、`test_below_l_log_order_matches_full_and_batches`、T12 |
| R48 | 快照一致性 | 引擎独立计算业务数据规范化摘要（忽略输入自带的 `data_version` 字段）；续跑时与父状态不一致抛 `DATA_VERSION_MISMATCH`，不能通过保留旧版本号绕过 | `runner.compute_data_version`；`test_engine_guards.py` |
| R49 | 性能实现 | 先按「梯度档、志愿序、计划池」分桶并排序，再按三重循环顺序处理；不改变投档顺序与日志语义。2000 人基准可复查：`python backend/scripts/bench_engine.py --candidates 2000 --juniors 50 --highs 20 --seed 2026` → `admitted=1707 invariants=True`（本机 `run≈0.12s`，计时随机器变化） | `batch234.py` 索引实现、`backend/scripts/bench_engine.py`；16 人与 2000 人新旧实现输出逐字节一致 |

## 3. 关键伪代码

### 3.1 计划切分

```text
function split_total_quota(T, unified_batch, self_recruit, quota_enabled):
    if unified_batch == 4: return {self: 0, quota: 0, unified: T}
    self  = floor(T * 10 / 100) if self_recruit else 0
    quota = floor(T * 50 / 100) if quota_enabled else 0
    unified = T - self - quota
    return {self, quota, unified}
```

### 3.2 运行入口

```text
function run_batches(snapshot, raw_params, target_batch, prev_state):
    check target_batch in [1..4] and transition(prev_state, target_batch)
    data_version = snapshot_data_version(snapshot)
    if prev_state != null and prev_state.data_version != data_version:
        raise ValidationError(DATA_VERSION_MISMATCH)
    if prev_state != null:
        if raw_params != null and resolve(raw_params) != prev_state.rule_params:
            raise ValidationError(RULES_CHANGED)
        rules = resolve(prev_state.rule_params)
    else:
        rules = resolve(raw_params)
    reject(validate_data(snapshot, rules))
    sim = Sim(snapshot, rules, prev_state)
    if prev_state == null: apply_init_adjust(sim)
    for batch = sim.completed_batch + 1 .. target_batch:
        if batch == 1: run_batch1(sim)
        else: run_batch234(sim, batch)
        sim.completed_batch = batch
        if batch == 1: append global BELOW_L logs once
    return {completed_batch, data_version, rule_params, bands,
            plan_states, admissions, logs, transfers, invariants}
```

### 3.3 第一批自主招生

```text
function meets_control(score, line, op):
    return score > line if op == '>' else score >= line

function run_batch1(sim):
    for plan in sim.plan_states where plan.batch == 1:
        eligible = []
        for c in candidates with 第1批第1志愿 == plan.school:
            if c already admitted:        log SKIP ALREADY_ADMITTED; continue
            if c.score < L:               log SKIP BELOW_L; continue
            if qualification(c, plan.school).status != PASS:
                                          log SKIP NO_QUALIFICATION; continue
            if not meets_control(c.score, plan.control_line, control_line_op):
                                          log SKIP BELOW_CONTROL; continue
            eligible.append((c, qualification.rank))
        sort eligible by rank ascending
        for (c, rank) in eligible:
            if plan.remain > 0: admit(c, plan, batch=1, vol_seq=1); log ADMIT
            else:               log SKIP RANK_INSUFFICIENT
    rollover_batch1(sim)
```

### 3.4 第二至四批三重循环

```text
function run_batch234(sim, batch):
    for band in bands ordered high to low:              # ① 梯度优先
        for vol in 1 .. max_vol(batch):                 # ② 同梯度内志愿优先
            for plan in plans of this batch:            # ③ 计划池维度
                pool = applicants of plan at vol, not yet admitted,
                       score in band,
                       meets_control(score, plan.control_line, control_line_op),
                       batch != 2 or candidate.junior == plan.junior
                sort pool by (-score, tie_seq)           # ④ 分数、同分序号
                for c in pool:
                    if plan.remain > 0: admit(c, plan, batch, vol); log ADMIT
                    else:               log SKIP QUOTA_FULL
    if batch == 2: rollover_batch2(sim)
```

说明：第二批的 `plan` 是 `QUOTA_ALLOC` 状态，键为 `(school_id, junior_id)`；无对应池的
第二批志愿记 `NOT_IN_POOL`。实现先按 `(band, vol, plan)` 分桶排序，再按同样的三重循环
顺序消费，因此与“边扫描全体考生边处理”的结果和日志顺序一致。

### 3.5 余额结转

```text
function _transfer(sim, source, target, amount, reason):
    require amount > 0 and amount == source.remain and source.transferred_out == 0
    require (reason, source.scope, source.id) not in transfer_keys
    source.transferred_out += amount; source.remain = 0
    target.transferred_in += amount
    target.effective = target.initial + target.transferred_in
    target.remain += amount
    append transfer_log(source, target, amount, reason)

function rollover_batch1(sim):
    for source in plans where batch == 1 and remain > 0:
        target = same school's plan where batch == 3
        _transfer(sim, source, target, source.remain, "BATCH1_ROLLOVER")

function rollover_batch2(sim):
    for source in QUOTA_ALLOC states where remain > 0:
        target = same school's plan where batch == 3
        _transfer(sim, source, target, source.remain, "BATCH2_ROLLOVER")

function apply_init_adjust(sim):                         # 仅全新运行时执行一次
    for pool in plans where batch == 2:
        amount = pool.initial - sum(quota_allocations of pool)
        if amount > 0: target.batch3.initial += amount; log INIT_ADJUST
```

### 3.6 五条不变量

```text
function check_invariants(sim):
    unique_admission  = 录取明细中 candidate_id 不重复，admit_order 为正整数且不重复
    no_over_capacity  = 每个计划 0 <= admitted <= effective，且 remain >= 0
    valid_admission   = 每条录取有有效志愿、score >= L、score >= control_line，
                        录取的 score/tie_seq 与考生一致，
                        batch、plan_scope、计划学校/类别与计划状态一致，
                        第一批有 PASS 资格，第二批 junior 与名额池匹配
    plan_conservation = 每个计划 initial + in - out == admitted + remain，
                        且学校层面的总名额收支平衡；
                        结转流水与来源/目标计划状态、INIT_ADJUST 初始化回补互相核对
    stats_consistent  = 每个计划 admitted == 该计划录取明细数，
                        学校/批次 admitted 汇总 == 对应明细数，
                        remain 合计 == effective 合计 - out 合计 - admitted 合计，
                        未录取人数 == 考生总数 - 录取明细数
```

## 4. 原因码

| 原因码 | 含义 |
|---|---|
| `ALREADY_ADMITTED` | 前批已经录取，后续批次不再投档 |
| `BELOW_L` | 总分低于全市最低控制线 L |
| `BELOW_CONTROL` | 总分未达该计划控制线 |
| `NO_QUALIFICATION` | 无自主招生 PASS 资格或资格不通过 |
| `RANK_INSUFFICIENT` | 自招考核排名靠后，名额已满 |
| `NOT_IN_POOL` | 所属初中未获得该高中的名额分配池 |
| `QUOTA_FULL` | 目标计划池名额已满 |
| `NO_VOLUNTEER` | 没有填报任何志愿 |
| `PENDING` | 按批运行尚未执行到后续批次 |
| `ADMITTED` | 已录取（日志 action=ADMIT） |

## 5. 实现文件映射

| 文件 | 职责 | 对应规则 |
|---|---|---|
| `bands.py` | 梯度带构建、分档、自动 G1 | R05–R10 |
| `plan_split.py` | 总计划切分 | R02–R04 |
| `batch1.py` | 第一批自主招生 | R16–R19 |
| `batch234.py` | 第二至四批三重循环、名额隔离、日志 | R20–R28 |
| `rollover.py` | 初始化回补、第一/二批结转、防重校验 | R31–R39 |
| `validation.py` | 运行前基础数据与规则校验 | R11、R13、R40 |
| `runner.py` | 运行入口、参数解析、快照版本、续跑守卫 | R14、R29、R48 |
| `invariants.py` | 五条系统不变量 | R41、R38 |
| `results.py` | 考生结果与原因码派生 | R42 |
| `stats.py` | 最低录取分、末位考生、学校/计划/初中统计 | R44–R46 |

## 6. 验证

在仓库根目录执行：

```bash
python -X utf8 -m pytest backend/tests -q
```

当前分支验证结果：**168 passed, 5 deselected**，包括 T01–T14 黄金用例、五条不变量、
边界分数、名额隔离、结转幂等、400/405 人计划切分、滑档 A/B 对照、参数校验、
续跑快照一致性，以及 22 项不变量/预检口径审计回归（`test_engine_audit.py`）。

关键验证点：

- T01：16 人小数据集完整四批，录取 11 人、结转 2 笔、5 条不变量全部为真；
- T02/T13：`=G1` 归第 1 档、`G1−1` 归第 2 档、`=L` 入末档、`L−1` 为 `BELOW_L`，跨梯度多志愿优先；
- T05：自招无资格、未达控制线、排名靠后三类跳过；
- T06/T07/T08：名额隔离、`INIT_ADJUST`、第一/二批结转与防重；
- T11：脏数据异常拦截；
- T12：同快照重复运行及逐批 1→4 与 FULL 一致；
- T14：最低录取分与末位考生分开统计（H1 711 vs 718；PLAN#6 632 vs 671），无人录取返回 `null`（展示层显示「无」）。
