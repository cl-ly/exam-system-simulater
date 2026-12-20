export const REASON_MAP = {
  ADMITTED: { label: '已录取', type: 'success' },
  BELOW_L: { label: '低于最低控制线', type: 'danger' },
  BELOW_CONTROL: { label: '未达计划控制线', type: 'warning' },
  QUOTA_FULL: { label: '计划名额已满', type: 'info' },
  NO_QUALIFICATION: { label: '无自招资格', type: 'danger' },
  RANK_INSUFFICIENT: { label: '自招考核排名不足', type: 'warning' },
  NOT_IN_POOL: { label: '所属初中无该校指标', type: 'info' },
  ALREADY_ADMITTED: { label: '前序批次或志愿已录', type: 'success' },
  PENDING: { label: '所填批次尚未执行', type: 'info' },
  NO_VOLUNTEER: { label: '未填报该批次志愿', type: 'info' }
}

export const BATCH_OPTIONS = [
  { value: 1, label: '第一批（自主招生）' },
  { value: 2, label: '第二批（名额分配）' },
  { value: 3, label: '第三批（示范高中统招）' },
  { value: 4, label: '第四批（公办高中统招）' }
]

export const INVARIANT_LABELS = [
  { key: 'unique_admission', title: '唯一录取', desc: '每名考生每次模拟最多录取一次' },
  { key: 'no_over_capacity', title: '不超计划', desc: '每条计划录取人数不超过有效名额' },
  { key: 'valid_admission', title: '资格合规', desc: '每条录取对应有效志愿、资格与分数要求' },
  { key: 'plan_conservation', title: '名额守恒', desc: '初始 + 转入 - 转出 = 已录 + 剩余' },
  { key: 'stats_consistent', title: '账实一致', desc: '汇总统计与录取明细、余额明细一致' }
]

export function reasonText(code) {
  return REASON_MAP[code]?.label || code || '-'
}

export function reasonTagType(code) {
  return REASON_MAP[code]?.type || 'info'
}
