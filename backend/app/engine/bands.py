"""梯度带划分：高梯度到低梯度，等于梯度线归高档，末档截至 L，低于 L 记 BELOW_L。

规则与前端 utils/bands.js 对齐：
- 第 1 档：>= G1
- 从 G1 起每档下探 Δ，档位区间 [lower, upper)
- 末档下界为 L；低于 L 的考生不进入任何梯度带（BELOW_L）
"""


def build_gradient_bands(g1, delta, line_min):
    """返回梯度带列表，每项含 idx / min / max / range / label。"""
    g1 = int(g1)
    line_min = int(line_min)
    delta = max(1, int(delta or 40))

    bands = [{
        'idx': 1,
        'min': g1,
        'max': None,   # None 表示正无穷
        'range': '>= %d' % g1,
        'label': '第1档 (>=%d)' % g1,
    }]
    if g1 <= line_min:
        return bands

    upper = g1
    idx = 2
    while upper - delta > line_min:
        lower = upper - delta
        bands.append({
            'idx': idx,
            'min': lower,
            'max': upper,
            'range': '%d–%d' % (lower, upper - 1),
            'label': '第%d档 (%d-%d)' % (idx, lower, upper - 1),
        })
        upper = lower
        idx += 1

    bands.append({
        'idx': idx,
        'min': line_min,
        'max': upper,
        'range': '%d–%d' % (line_min, upper - 1),
        'label': '第%d档 (%d-%d)' % (idx, line_min, upper - 1),
    })
    return bands


def calc_auto_g1(candidates, line_min=492):
    """前 10% 自动梯度线：取第 ceil(n*10%) 名的分数，且不低于最低控制线。

    分数非法或缺失的考生由 validate_data 拦截，这里只参与合法整数分数排序。
    """
    scores = sorted(
        (c['total_score'] for c in candidates
         if isinstance(c.get('total_score'), int)
         and not isinstance(c.get('total_score'), bool)),
        reverse=True)
    if not scores:
        return int(line_min)
    rank_idx = max(0, -(-len(scores) * 10 // 100) - 1)  # ceil(n*0.1)-1
    return max(int(line_min), scores[rank_idx])


def band_of(score, bands, line_min):
    """返回分数所在梯度带 idx；低于 L 返回 None。"""
    if score < line_min:
        return None
    for b in bands:
        if score >= b['min'] and (b['max'] is None or score < b['max']):
            return b['idx']
    return None


BATCH_VOL_LIMIT = {1: 1, 2: 3, 3: 6, 4: 6}
