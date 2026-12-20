"""招生总计划切分。

任务书口径：总计划先切第一批自主招生（有自招资格时取 10%），再切总计划的
50% 作为第二批名额分配，剩余为第三批统招；第四批不设第一、二批。比例切分
一律向下取整，余数留给统招。
"""

SELF_RECRUIT_RATIO = 10
QUOTA_ALLOCATION_RATIO = 50


def split_total_quota(total_quota, unified_batch=3, self_recruit=False, quota_enabled=True):
    """返回 {'self', 'quota', 'unified'}，三者之和等于总计划。

    unified_batch=4 时第四批不设自招与名额分配，全部为统招；
    第三批按 self_recruit / quota_enabled 决定是否切出前两批。
    """
    if isinstance(total_quota, bool) or not isinstance(total_quota, int) or total_quota < 0:
        raise ValueError('总计划应为非负整数')
    if unified_batch == 4:
        return {'self': 0, 'quota': 0, 'unified': total_quota}
    if unified_batch != 3:
        raise ValueError('统招接收批次只能为 3 或 4')

    self_quota = total_quota * SELF_RECRUIT_RATIO // 100 if self_recruit else 0
    quota_quota = total_quota * QUOTA_ALLOCATION_RATIO // 100 if quota_enabled else 0
    return {
        'self': self_quota,
        'quota': quota_quota,
        'unified': total_quota - self_quota - quota_quota,
    }
