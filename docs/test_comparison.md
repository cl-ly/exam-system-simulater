# 预期与实际对照表

> 测试对象：`backend/app/engine`（Python 投档引擎；成员 1 复核接管，规则见 `docs/rules.md`）
> 期望来源：`docs/manual_dry_run.md` 的人工推演 + `backend/tests/golden/T01~T14.json`（golden-frozen）
> 实际来源：`python -X utf8 -m pytest backend/tests -v` 的真实运行结果

## 1. 总体结果

| 项目 | 数值 |
|---|---|
| 测试文件 | 后端 `tests/` 全部（核心引擎 3 个 + 计划切分/续跑守卫 + API/迁移/快照） |
| 用例总数 | **111**（核心引擎 60 + 计划切分 19 + 参数/续跑守卫 16 + API/迁移/快照 16） |
| 通过 | **111** |
| 失败 | 0 |
| 运行命令 | `python -X utf8 -m pytest backend/tests -q` |
| 运行结果 | `111 passed` |
| 前端 | 21 项（adapter.test.js 7 + admission.test.js 13 + workspace.test.js 1） |

## 2. 14 个黄金场景：预期 vs 实际

| 编号 | 场景 | 预期（人工推演） | 实际（引擎） | 结论 |
|---|---|---|---|---|
| T01 | 基准全流程 | 录取 11 人（林晨/陈思/高远/王宇/张敏/陈甲/郑琪/黄涛/刘晴/徐畅/马宁），未录 5 人，2 笔结转 | 同上，admissions 11 条、transfers 2 条、不变量 5/5 绿 | ✅ 一致 |
| T02 | 梯度边界 | 7 个梯度带；712→1档、711→2档、672→2档、671→3档、632→3档、592→4档、552→5档、492→7档、491→无档 | bands 7 条、各考生 band_idx 与预期逐一相同 | ✅ 一致 |
| T03 | 控制线 `>` | 仅 492 分马宁由录变不录（BELOW_CONTROL）；录取 10 人 | 录取 10 人，马宁 reason=BELOW_CONTROL，其余不变 | ✅ 一致 |
| T04 | 同分序号 | 陈甲(690,tie1) 录 H2，吴浩(690,tie2) QUOTA_FULL | 陈甲 ADMIT band2 vol1；吴浩 SKIP QUOTA_FULL band2 vol1 | ✅ 一致 |
| T05 | 第一批自招 | 林晨(rank1)、陈思(rank2) 录满 plan1 两个名额；补 NO_QUALIFICATION（高远 718 无 PASS 资格）与 RANK_INSUFFICIENT（周悦 715 排名第 3 超额）分支；无第1批结转 | 同预期；batch1 日志见 c3 NO_QUALIFICATION、c4 RANK_INSUFFICIENT；transfers 只剩 BATCH2_ROLLOVER | ✅ 一致 |
| T06 | 名额隔离 | 删 q1 后：INIT_ADJUST plan2→plan3 1；王宇首条日志 NOT_IN_POOL；plan3 有效 3 录陈思/高远/周悦 | transfers 为 INIT_ADJUST + BATCH1 + BATCH2；王宇 first_log=NOT_IN_POOL；plan3 initial2 in1 effective3 admitted3 remain0 | ✅ 一致 |
| T07 | 第一批结转 | 只跑第1批：录取 1 人；transfers 仅 BATCH1_ROLLOVER 1 笔；plan3 effective 2 remain 2 | 一致 | ✅ 一致 |
| T08 | 第二批结转 | 跑 1→2 批：2 笔结转；plan6 effective 2 remain 2 | 一致 | ✅ 一致 |
| T09 | 空志愿/待定 | 17 号 NO_VOLUNTEER；周悦 PENDING；赵阳 BELOW_L | 一致 | ✅ 一致 |
| T10 | 志愿序 | 乙(730) 录 HX 第1志愿；甲(720) 第1志愿 HX QUOTA_FULL 后第2志愿 HY 录 | 一致（甲 vol_seq=2） | ✅ 一致 |
| T11 | 异常拦截 | 10 条脏数据各命中对应错误码 | 10/10 命中（见下表） | ✅ 一致 |
| T12 | 可重复运行 | 两次 FULL 一致；逐批 == FULL | admissions/transfers/plan_states/logs 全部一致；移除 16 号第1批志愿后 BELOW_L 在 FULL/逐批均排在第 2 条 | ✅ 一致 |
| T13 | 跨梯度多志愿优先 | 甲 720 第 1~6 志愿、乙 690 第 1 志愿都为 S6；甲在梯度带1 的第 6 志愿先录，乙在梯度带2 第 1 志愿 QUOTA_FULL | 甲 ADMIT band1 vol_seq=6，乙 SKIP QUOTA_FULL band2 vol_seq=1 | ✅ 一致 |
| T14 | 统计口径 | H1 最低录取分 711（张敏）≠ 末位考生 718（高远，vol_order 1，tie_rank 1）；PLAN#6 最低 632（刘晴）≠ 末位 671（黄涛，vol_order 2）；QUOTA_ALLOC q4 无录取 → min_score null、last_admitted null（展示为「无」） | 一致 | ✅ 一致 |

## 3. T11 脏数据异常拦截明细（10/10）

| 编号 | 脏数据 | 期望错误码 | 实际 |
|---|---|---|---|
| D01 | 重复考生号 20260001 | DUPLICATE_EXAM_NO | ✅ 命中 |
| D02 | 总分 850（超 0~810） | INVALID_SCORE | ✅ 命中 |
| D03 | 690 分同分序号 1 重复 | DUPLICATE_TIE_SEQ | ✅ 命中 |
| D04 | 同考生同批重复填同一高中 | DUPLICATE_VOLUNTEER | ✅ 命中 |
| D05 | 志愿序号 1→3 跳号 | VOLUNTEER_GAP | ✅ 命中 |
| D06 | 名额分配 2 > 名额池 2 已分配 1 | QUOTA_OVERFLOW | ✅ 命中 |
| D07 | 第三批志愿填只有第四批计划的学校 | INVALID_PLAN | ✅ 命中 |
| D08 | 自招校内考核排名重复 | DUPLICATE_RANK | ✅ 命中 |
| D09 | 计划控制线 491 < 本次最低控制线 492 | BELOW_MIN | ✅ 命中 |
| D10 | G1=400 < 最低控制线 492 | INVALID_G1 | ✅ 命中 |

## 4. 不变量 / 边界 / 压测类测试

| 测试 | 预期 | 实际 | 结论 |
|---|---|---|---|
| 5 条系统不变量（基准） | unique_admission / no_over_capacity / valid_admission / plan_conservation / stats_consistent 全 True | 5/5 True；admitted 合计 11 == admissions 11 | ✅ |
| `=L / L-1 / =G1 / G1-1` 边界 | band_of(712)=1、711=2、672=2、671=3、492=7、491=None | 一致 | ✅ |
| 控制线 `>=` vs `>` | `>=` 时马宁 492 录；`>` 时 BELOW_CONTROL | 一致 | ✅ |
| 自动 G1（前10%）| 16 人 → 第 2 名 = 722 | 722 | ✅ |
| 名额隔离（构造 J1/J2 两池）| 甲(J2,720)→q2；乙(J1,700)→q1；删 J2 池后甲 NOT_IN_POOL | 一致 | ✅ |
| 幂等结转 | 第1批结转只 1 笔；重复续跑不新增；plan3 有效始终 2 | 一致 | ✅ |
| 可重复运行 | 两次 FULL 的 admissions/transfers/plan_states/logs 完全相同 | 一致 | ✅ |
| 规则变化下 5 条不变量 | 6 组规则变体全部 True | 6/6 True | ✅ |
| **400 人计划比例切分**（任务书第 1 页）| 第三批高中总计划 400 人 → 自招 40 / 名额分配 200 / 统招 160；400 名考生按 40/200/160 三轮录满，各池 remain 0 | 一致：batch1 40 人、batch2 200 人（QUOTA_ALLOC 200）、batch3 160 人；共 400 全录 | ✅ |
| 续跑改规则参数 | `run_batches(prev=批1, raw={'line_g1':700})` → ValidationError `RULES_CHANGED` | 一致 | ✅ |
| 批次校验 | 越界 / 首次跳批 / 回退 / 跳批 / 对已完成运行续跑 → ValidationError `INVALID_BATCH` | 一致 | ✅ |
| 统计口径 | 无人录取 → min_score/last_admitted null（展示为「无」）；最低录取分 711 ≠ 末位考生 718（总分/vol_order/tie_rank） | 一致 | ✅ |
| validation issue 定位 | INVALID_SCORE → row=1, entity=candidates, id=1；VOLUNTEER_GAP → row=最后一条, id=99 | 一致 | ✅ |
| 防重结转 | 已结转源计划（transferred_out=1）再次 `_assert_transfer_allowed` → TransferError；整轮结转流水无重复 | 一致 | ✅ |
| 续跑快照摘要 | 保留旧 `data_version` 但改成绩/志愿 → `DATA_VERSION_MISMATCH`；原快照可正常续跑 | 一致（两种篡改均拦截） | ✅ |
| 恢复父状态重复流水 | 父状态 `transfers` 追加重复记录 → `TransferError`；正常四批仍只有 2 条流水 | 一致 | ✅ |
| BELOW_L 记录时机 | 移除 16 号第1批志愿后，FULL 与逐批的日志、录取、计划状态、结转完全一致 | 一致 | ✅ |
| 案例一 A（原志愿）| 林乙(710) 滑档 QUOTA_FULL；陈甲(690) 录 H2 | 一致 | ✅ |
| 案例一 B（改志愿）| 林乙录 H2 第1志愿；陈甲未录；其余人不变 | 一致 | ✅ |
| 案例二 A（原志愿）| 周悦(715) 全部批次未录，QUOTA_FULL | 一致 | ✅ |
| 案例二 B（补保底）| 周悦录 H3 第4批；徐畅、马宁仍录，plan7 3/3；其余不变 | 一致 | ✅ |

## 5. 差异与说明

- **无预期不符项**。
- 两处实现口径说明（均与前端 `mock.js` 保持一致，不视为缺陷）：
  1. `ALREADY_ADMITTED` 日志：只给「前序批已录、又填了本批志愿」的考生补记，band_idx 为 null；
  2. 考生级原因码：取该考生**最后一条** SKIP 日志的 reason_code（如王宇在 T06 中先 NOT_IN_POOL、后 QUOTA_FULL，最终显示 QUOTA_FULL，但首条日志仍为 NOT_IN_POOL）。
