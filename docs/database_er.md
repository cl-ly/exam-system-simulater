# 录取模拟数据库（迁移 0003）

```mermaid
erDiagram
    school ||--o{ candidate : junior_id
    school ||--o{ plan : school_id
    plan ||--o{ quota_allocation : plan_id
    school ||--o{ quota_allocation : junior_id
    school ||--o{ qualification : school_id
    candidate ||--o{ qualification : candidate_id
    candidate ||--o{ volunteer : candidate_id
    school ||--o{ volunteer : target_school_id
    run o|--o{ run : parent_run_id
    run ||--o{ run_plan_state : run_id
    plan ||--o{ run_plan_state : plan_id
    quota_allocation o|--o{ run_plan_state : quota_allocation_id
    run ||--o{ admission : run_id
    run ||--o{ candidate_result : run_id
    candidate ||--o{ admission : candidate_id
    plan ||--o{ admission : plan_id
    run ||--o{ admission_log : run_id
    candidate ||--o{ admission_log : candidate_id
    run ||--o{ transfer_log : run_id
    plan ||--o{ transfer_log : from_plan_id
    plan ||--o{ transfer_log : to_plan_id
```

`run` 保存规则、快照路径和引擎实际校验结果。旧运行没有校验记录时返回空对象。分批运行引用父运行并复用快照。

计划查询中 `original_quota` 为快照原计划数，`init_adjust_out` 为未分配回补数，`init_adjust_in` 为接收回补数。`initial_quota` 为回补后投档起点；后续批次结转另计。

结转按运行和来源计划防重。来源初中非空时将初中也计入唯一键；空值使用独立部分唯一索引。升级前若有重复流水，应先核查原始数据，迁移不会主动删除记录。

迁移 0003 增加 `candidate_result`，与录取流水同事务写入。以运行 ID 和考生 ID 为主键，按成绩降序、同分序号和考生 ID 升序分页。姓名、成绩和最终原因来自该次模拟，不随基础数据修改。迁移前的历史记录保留快照查询方式。备份时请一并保存快照目录中的 `.state.json` 分批状态文件。
