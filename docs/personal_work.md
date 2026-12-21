# 个人工作说明

- **身份**：成员 3（公开仓库已脱敏；姓名、学号见线下提交包）
- **班级**：见线下提交包
- **角色**：成员 3 — 测试与报告（占比 20%）
- **负责目录**：`backend/tests/`、`docs/`

## 一、工作内容

### 1. 小数据集设计

设计 2 初中（J1、J2）+ 4 高中（H1 三批全流程、H2 三批纯统招、H3 四批统招、H4 三批无自招）+ 16 考生的输入数据集，
共 16 名考生、7 条计划、4 条名额分配、3 条自招资格、20 条志愿。
数据覆盖梯度边界（=G1 712、G1−1 711、档位下界 672/632 等）、控制线边界（492 与 491、计划线 632）、
同分（陈甲 690/tie1 与吴浩 690/tie2）、空志愿与已录取后仍填志愿等场景。

### 2. 人工推演与黄金用例

- 在写引擎前完成逐轮手工推演并成文 `docs/manual_dry_run.md`：
  第一批自招（林晨录、赵阳 BELOW_L，余 1 结转）→ 第二批名额分配（王宇→q1、张敏→q2、郑琪→q3；q4 余 1 结转）
  → 第三批（陈思、高远、陈甲、刘晴、黄涛 录）→ 第四批（徐畅、马宁 录）。
- 终局：**录取 11 人**（林晨、陈思、高远、王宇、张敏、陈甲、郑琪、黄涛、刘晴、徐畅、马宁），
  **结转 2 笔**（BATCH1_ROLLOVER plan1→plan3 1 个；BATCH2_ROLLOVER q4→plan6 1 个），
  未录 5 人（周悦、林乙、吴浩、何俊 QUOTA_FULL；赵阳 BELOW_L）。
- 14 个黄金场景 T01–T14 写入 `backend/tests/golden/`，`index.json.frozen=true`。
  **期望值由人工推演得出，未用程序输出反填。**
- 整改（Issue #4）：按反馈修正第 3 档黄涛(671)/刘晴(632)的档位与录取顺序；
  补 T05 的 NO_QUALIFICATION / RANK_INSUFFICIENT 分支；
  新增 T13 跨梯度多志愿优先、T14 统计口径（最低录取分 ≠ 末位考生、无人录取返回 null/展示「无」）。

### 3. 自动化回归测试

- `test_engine_golden.py`（37 项）：逐场景断言 T01–T14 的录取名单/结转/不变量/原因码/梯度档/统计口径，
  含 T11 十条脏数据错误码与黄金文件规范检查。
- `test_invariants.py`（19 项）：5 条不变量、梯度边界、控制线比较符、自动 G1、名额隔离、
  幂等结转、可重复运行、6 组规则变体、**400 人比例切分**（第三批高中总计划 400 → 自招 40 / 名额分配 200 / 统招 160）、
  续跑与批次校验、统计口径、issue 定位、防重结转。
- `test_cases_ab.py`（4 项）：两个高分滑档案例的 A/B 对照
  （① 同梯度低分第 1 志愿先录取导致高分第 2 志愿滑档；② 高分无保底全批滑档，补第四批志愿后录取）。

### 4. Python 引擎初始移植（后由成员 1 复核接管）

为使黄金用例与不变量测试可执行，将 `frontend/src/api/mock.js` 的投档规则
逐条移植为 Python：`bands.py`、`batch1.py`、`batch234.py`、`rollover.py`、`invariants.py`、`runner.py`、
`validation.py`、`results.py`、`stats.py`。移植后与手工推演逐项核对，**60 项 pytest 全部通过**。
按 Issue #4：引擎已交由成员 1 复核接管并补齐 `docs/rules.md`；成员 1 补充计划切分与续跑守卫后，
当前分支为 **111 passed**。

### 5. 异常测试与对照表

结合脏数据样例验证异常拦截（T11）：重复考生号、非法分数、同分序号重复、重复志愿、志愿跳号、
名额超池、非法计划、自招排名重复、控制线低于 L、G1 非法，共 10 条，全部命中对应错误码。
输出《预期与实际对照表》`docs/test_comparison.md`。

### 6. 设计报告与清单核对

统稿 `docs/design_report.md`（封面、分工表、六章结构；按 Issue #4 更正课程名与测试数字）；
整理 `docs/submission_checklist.md`；编写本说明。

## 二、产出文件

| 文件 | 说明 |
|---|---|
| `docs/test_dataset.md` | 小数据集设计与边界覆盖矩阵 |
| `docs/manual_dry_run.md` | 手工推演（T01 逐轮 + T02–T14 要点） |
| `docs/test_comparison.md` | 预期与实际对照表 |
| `docs/design_report.md` | 设计报告（统稿） |
| `docs/personal_work.md` | 本说明 |
| `docs/submission_checklist.md` | 提交清单核对 |
| `backend/tests/golden/*.json` | 小数据集、T01–T14、T10/T13 数据集、index |
| `backend/tests/test_engine_golden.py` | 黄金用例回归 |
| `backend/tests/test_invariants.py` | 不变量/边界/压测/续跑/统计 |
| `backend/tests/test_cases_ab.py` | 滑档 A/B 案例 |
| `backend/app/engine/*.py` | Python 引擎（初始移植，成员 1 复核接管） |

## 三、自评

- 测试先行：先人工推演再冻结黄金，最后让实现对齐，不拿程序输出当期望值。
- 结果：当前分支 111 项后端测试全通过（成员 3 交付的 60 项核心用例全部保留）；5 条不变量在 6 组规则变体下恒成立。
