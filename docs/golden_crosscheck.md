# golden-frozen 交叉确认记录

任务书要求：改动 `engine/` 或 `tests/golden/` 须**成员 1 与成员 3 交叉确认**。
Issue #4 要求：黄金用例补正后**单独打 golden-frozen 标签并留存交叉确认记录**。

## 1. 本轮 golden 补正（按 Issue #4）

| 文件 | 改动 | 依据 |
|---|---|---|
| `T05.json` | `dataset_ops` 增 3 条（c3、c4 的第1批第1志愿；qualification #3 由赵阳(16) 改为周悦(4)）；`assert_logs` 增 c3 `NO_QUALIFICATION`、c4 `RANK_INSUFFICIENT`；title 同步 | 补齐 T05 自招 NO_QUALIFICATION 与 RANK_INSUFFICIENT 分支 |
| `T13.json` + `t13_cross_band_volunteer.json` | 新增：跨梯度多志愿优先（高梯度第 6 志愿先于低梯度第 1 志愿） | 缺失场景 |
| `T14.json` | 新增：统计口径（最低录取分 ≠ 末位考生；无人录取返回「无」） | 缺失场景 |
| `index.json` | 场景索引追加 T13、T14 | — |
| `docs/manual_dry_run.md` §3.2 | 只改正文字推演：黄涛 671 属第 3 档 `[632,672)`；H4 先录第1志愿刘晴(632) 再录第2志愿黄涛(671) | 推演笔误，期望数值不变 |
| `T14.json`（2026-12-19 增补） | 增加 `PLAN #6`（H4 第三批统招）统计断言：最低录取分 632（刘晴）≠ 末位考生 671（黄涛，`vol_seq=2`） | Issue #6 P1；期望来自既有手工推演，成员 3 已复核（2026-12-20） |

**未改**的期望：T01–T04、T06–T12 的 admissions / transfers / 数值型期望逐条复核，未做改动。
T05 的原录取名单、结转等期望文字不变，仅增补分支断言。

## 2. 验证

- 成员 3 交付时验证：`python -m pytest backend/tests -q` → **60 passed**（golden 37 + invariants 19 + cases_ab 4）；成员 1 接管后的当前总数见第 4 节 **111 passed**
- goldens：14 个场景（T01–T14）+ 3 个数据集（small_dataset、t10_volunteer_order、t13_cross_band_volunteer）
- 新增固定断言：400 人比例切分 40 / 200 / 160；续跑 `RULES_CHANGED` / `INVALID_BATCH`；统计口径；validation 的 row/entity/id；防重结转。

## 3. 交叉确认

| 角色 | 确认内容 | 状态 | 日期 |
|---|---|---|---|
| 成员 3（测试与报告） | 上述 golden 补正、手工推演修正与 60 项测试结果已本人核对 | ✅ 已确认 | 2026-12-18 |
| 成员 1（规则引擎） | 复核接管 `backend/app/engine/`、补齐 `docs/rules.md`，并确认本记录所列 golden 补正 | ✅ 已确认 | 2026-12-19 |
| 成员 3（测试与报告） | 复核 2026-12-19 新增的 T14 `PLAN #6` 断言（最低 632 / 末位 671，第二志愿） | ✅ 已确认 | 2026-12-20 |
| 成员 3（测试与报告） | 确认 PR #20（`288deb3`）的 T14 字段口径：`admitted_count`/`min_score`/`min_score_tie_rank`/`last_admitted`（`vol_order`/`tie_rank`/`admit_order`/`plan_admit_order`），无人录取 `null`（展示「无」）；dev 引擎实算与 T14 期望 4/4 一致 | ✅ 已确认 | 2026-12-20 |

## 4. 成员 1 接管复核（2026-12-19）

- 逐条核对 `docs/manual_dry_run.md` 与 T01–T14 黄金期望：梯度边界、同分序号、名额隔离、
  第一批结转、第二批结转与 `INIT_ADJUST` 口径均一致。
- 复核 `backend/app/engine/` 全部模块，补齐 `docs/rules.md`；确认 T05 的
  `NO_QUALIFICATION` / `RANK_INSUFFICIENT`、T13 跨梯度多志愿优先、T14 统计口径期望。
- 按 Issue #6 补 T14 的 `PLAN #6`（H4 第三批统招）断言：最低录取分 632（刘晴）≠
  末位考生 671（黄涛，`vol_seq=2`）；该期望来自既有手工推演，不使用程序输出反填。
- 补齐计划切分生产实现 `plan_split.py`（400→40/200/160、405→40/202/163、第四批不切）
  与规则参数/续跑快照校验；引擎索引重构后用 16 人与 2000 人数据集逐字节比对，
  新旧实现的录取、计划状态、结转、日志完全一致。
- 按 PR #11 评审意见修复：业务数据摘要独立计算（保留旧 `data_version` 改成绩/志愿仍抛
  `DATA_VERSION_MISMATCH`）；恢复父状态时校验结转流水数和唯一键数；`BELOW_L` 统一在第一批
  结束后补记，FULL 与逐批日志顺序一致；补充对应回归测试。
- 验证：`python -X utf8 -m pytest backend/tests -q` → **111 passed**。

## 5. golden-frozen 标签

- 第一版：fork `peng262/exam-system-simulater` 的 `golden-frozen` @ `88d0ed8`（2026-12-17，PR #3 合并前）。
- 2026-12-18 补正已由成员 1、成员 3 交叉确认；2026-12-19 新增的 T14 `PLAN #6` 断言
  已由成员 3 于 2026-12-20 复核确认。因 PR #20（`288deb3`）后续更新了 `T14.json` 字段口径
  （`null` / `vol_order` / `tie_rank`），已由成员 3 于 2026-12-20 复核确认，由维护者在当前 golden 提交上
  **重新打** `golden-frozen` 标签；旧标签不覆盖新补正，避免混淆。
