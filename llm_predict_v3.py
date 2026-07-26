#!/usr/bin/env python3
"""
排列五50期回测 V3 — 配额制
每位置4席 = 1趋势代表 + 1回归代表 + 1短期活跃代表 + 1灵活席
核心理念: 不是比总分，而是确保每种信号类型都有代表
"""
import json, io, sys
from collections import defaultdict

if hasattr(sys.stdout, 'buffer'):
    sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8', errors='replace')

with open('backtest_data.json', 'r', encoding='utf-8') as f:
    data = json.load(f)

def predict_top4_v3(pos_data):
    """V3配额制预测: 结构性地为每种信号类型留出席位"""
    freq = {int(k): v for k, v in pos_data['freq'].items()}
    missing = {int(k): v for k, v in pos_data['missing'].items()}
    recent10 = {int(k): v for k, v in pos_data['recent10'].items()}
    recent7 = {int(k): v for k, v in pos_data['recent7'].items()}
    recovery = pos_data['recovery']
    prev = pos_data['previous_draw']

    # 使用V1原始权重（不过度调参）
    t_score = {}; r_score = {}
    for d in range(10):
        ts = 0
        if d == prev: ts += 8
        ts += recent7.get(d, 0) * 4
        ts += recent10.get(d, 0) * 2
        m = missing[d]
        if m <= 3: ts += 5
        elif m <= 7: ts += 3
        elif m <= 10: ts += 1
        t_score[d] = ts

        rs = 0
        ratio = recovery[str(d)]['ratio']
        if ratio >= 3.0: rs += 20
        elif ratio >= 2.0: rs += 15
        elif ratio >= 1.5: rs += 10
        elif ratio >= 1.0: rs += 5
        f = freq[d]
        if f >= 16: rs += 5
        elif f >= 14: rs += 3
        elif f >= 12: rs += 2
        if f < 8: rs -= 5
        r_score[d] = rs

    selected = set()
    sources = {}

    # === 席位1: 🔥 趋势代表 ===
    # 从t_score最高的数字中选，优先选延续型（频率≥12且遗漏≤7）
    trend_cands = sorted(range(10), key=lambda d: -t_score[d])
    # 优先选延续型
    best_trend = None
    for d in trend_cands:
        if freq[d] >= 12 and missing[d] <= 7:
            best_trend = d; break
    if best_trend is None:
        for d in trend_cands:
            if freq[d] >= 12:
                best_trend = d; break
    if best_trend is None:
        best_trend = trend_cands[0]
    selected.add(best_trend)
    sources[best_trend] = '🔥趋势'

    # === 席位2: ⏳ 回归代表 ===
    # 从回补倍率最高的数字中选，优先倍率≥1.5
    reg_cands = sorted(range(10), key=lambda d: -recovery[str(d)]['ratio'])
    best_reg = None
    for d in reg_cands:
        if d not in selected and recovery[str(d)]['ratio'] >= 1.5:
            best_reg = d; break
    if best_reg is None:
        for d in reg_cands:
            if d not in selected:
                best_reg = d; break
    selected.add(best_reg)
    sources[best_reg] = '⏳回归'

    # === 席位3: 🟢 短期活跃代表 ===
    # 从近7期出现过的数字中选，优先频率<12的（R0保护目标）
    active_cands = sorted(
        [d for d in range(10) if d not in selected and recent7.get(d, 0) > 0],
        key=lambda d: (-recent7.get(d, 0), -recent10.get(d, 0), missing[d])
    )
    best_active = None
    # 优先低频活跃
    for d in active_cands:
        if freq[d] < 12:
            best_active = d; break
    if best_active is None:
        if active_cands:
            best_active = active_cands[0]
    # 如果候选池空了，放宽到近10期出现过
    if best_active is None:
        active_cands2 = sorted(
            [d for d in range(10) if d not in selected and recent10.get(d, 0) > 0],
            key=lambda d: (-recent10.get(d, 0), -recent7.get(d, 0), missing[d])
        )
        if active_cands2:
            for d in active_cands2:
                if freq[d] < 12:
                    best_active = d; break
            if best_active is None:
                best_active = active_cands2[0]
    if best_active is not None:
        selected.add(best_active)
        sources[best_active] = '🟢短期活跃'

    # === 席位4: ⚖️ 灵活席 ===
    # 从剩余数字中选综合最强的（t_score + r_score加权）
    remaining = [d for d in range(10) if d not in selected]
    if remaining:
        # 综合评分: 如果t_score高但还没被选 → 可能是延续型被趋势席挤掉了 → 优先
        # 如果回补倍率高 → 优先
        flex_score = {}
        for d in remaining:
            fs = t_score[d] * 1.0 + r_score[d] * 1.5  # 略偏回归
            # 如果是延续型(频率高+遗漏小) → 额外加分
            if freq[d] >= 12 and missing[d] <= 7:
                fs += 5
            # 回补≥2.0 → 强制加分
            if recovery[str(d)]['ratio'] >= 2.0:
                fs += 10
            flex_score[d] = fs
        best_flex = max(remaining, key=lambda d: flex_score[d])
        selected.add(best_flex)
        sources[best_flex] = '⚖️灵活'

    result = list(selected)
    # 确保有4个
    if len(result) < 4:
        for d in sorted(range(10), key=lambda d: -(t_score[d] + r_score[d])):
            if d not in result:
                result.append(d)
                sources[d] = 'fill'
                if len(result) >= 4: break

    # === 硬约束校验 ===
    # R2: 回补≥2.0必须入选
    for d in range(10):
        if recovery[str(d)]['ratio'] >= 2.0 and d not in result:
            # 替换灵活席或最低优先级的
            if '⚖️灵活' in sources.values():
                for r_d in result:
                    if sources.get(r_d) == '⚖️灵活':
                        result.remove(r_d); result.append(d)
                        sources[d] = 'R2_强制'
                        break
            else:
                # 替换趋势或回归（保留一个）
                trend_in = [x for x in result if sources.get(x) == '🔥趋势']
                reg_in = [x for x in result if sources.get(x) == '⏳回归']
                active_in = [x for x in result if sources.get(x) == '🟢短期活跃']
                # 优先保留活跃，替换趋势或回归
                if len(trend_in) > 0 and len(reg_in) > 0:
                    result.remove(reg_in[0]); result.append(d)
                    sources[d] = 'R2_强制(替回归)'
    
    result = list(dict.fromkeys(result))[:4]
    return result, sources, t_score, r_score


# ===== 主流程 =====
total_hits = [0, 0, 0, 0]
total_all_four = 0
results_detail = []
cat_stats = {'延续型': [0,0], '回补型': [0,0], '近期活跃': [0,0], 
             '稳健候选': [0,0], '普通热点': [0,0], '真冷号': [0,0]}

for period_str in sorted(data.keys(), key=int):
    period = data[period_str]
    actual = period['actual']
    actual_nums = [actual['n1'], actual['n2'], actual['n3'], actual['n4']]
    
    predictions = []
    all_srcs = []
    for i in range(4):
        pos_key = f'pos{i+1}'
        top4, sources, _, _ = predict_top4_v3(period[pos_key])
        predictions.append(top4)
        all_srcs.append(sources)
    
    hits = []
    miss_reasons = []
    for i in range(4):
        digit = actual_nums[i]
        pos_key = f'pos{i+1}'
        pos_data = period[pos_key]
        hc = pos_data['hot_cold'][str(digit)]
        
        hit = digit in predictions[i]
        hits.append(hit)
        if hit:
            total_hits[i] += 1
            cat_stats[hc['cat']][0] += 1
        else:
            cat_stats[hc['cat']][1] += 1
            rec = pos_data['recovery'][str(digit)]
            r10 = pos_data['recent10'].get(str(digit), 0)
            r7 = pos_data['recent7'].get(str(digit), 0)
            pred_with_src = [f"{d}({all_srcs[i].get(d,'?')})" for d in predictions[i]]
            reason = (f"P{i+1}={digit} cat={hc['cat']} f={hc['freq']} "
                     f"miss={hc['missing']} ratio={rec['ratio']}x "
                     f"r7={r7} r10={r10} → pred={pred_with_src}")
            miss_reasons.append(reason)
    
    all_four_hit = all(hits)
    if all_four_hit: total_all_four += 1
    hit_str = ''.join(['O' if h else 'X' for h in hits])
    
    results_detail.append({
        'period': period_str, 'pred': predictions, 'actual': actual_nums,
        'hits': hits, 'all_four': all_four_hit, 'reasons': miss_reasons,
    })
    
    if not all_four_hit:
        print(f"期{period_str}: 预测{[predictions[i] for i in range(4)]} | 实际{actual_nums} | {hit_str}")
        for r in miss_reasons[:2]: print(f"  → {r}")

# ===== 汇总 =====
print(f"\n{'='*90}")
print(f"=== 📊 V3(配额制) vs V1 vs V2 对比 ===")
print(f"{'='*90}")

v1_hits = [18, 17, 20, 23]
v1_all4 = 1
v2_hits = [17, 14, 19, 25]
v2_all4 = 1

print(f"\n## 各位置命中率对比")
print(f"  {'位置':<8} {'V1':>8} {'V2':>8} {'V3':>8} {'vsV1':>6}")
for i in range(4):
    v3_rate = total_hits[i] / 50 * 100
    v1_rate = v1_hits[i] / 50 * 100
    delta = v3_rate - v1_rate
    arrow = '↑' if delta > 0 else ('↓' if delta < 0 else '→')
    print(f"  位置{i+1:<6} {v1_hits[i]/50*100:>6.1f}% {v2_hits[i]/50*100:>6.1f}% {v3_rate:>6.1f}% {arrow}{abs(delta):.0f}%")

v3_all4 = total_all_four
print(f"\n## 前四位全中")
print(f"  V1: {v1_all4}/50 = 2.0% | V3: {v3_all4}/50 = {v3_all4/50*100:.1f}%")

# V1 cat stats for comparison
v1_cats = {'延续型': (60, 10), '近期活跃': (4, 37), '回补型': (7, 12), 
           '稳健候选': (1, 16), '普通热点': (0, 17), '真冷号': (6, 30)}

print(f"\n## 按分类命中率对比")
print(f"  {'分类':<12} {'V1命中率':>8} {'V3命中率':>8} {'变化':>6}")
for cat in ['延续型', '近期活跃', '回补型', '稳健候选', '普通热点', '真冷号']:
    hit_c, miss_c = cat_stats[cat]
    total_c = hit_c + miss_c
    v3_rate = hit_c / total_c * 100 if total_c > 0 else 0
    v1_h, v1_m = v1_cats[cat]
    v1_rate = v1_h / (v1_h + v1_m) * 100 if (v1_h + v1_m) > 0 else 0
    delta = v3_rate - v1_rate
    arrow = '↑' if delta > 0 else ('↓' if delta < 0 else '→')
    print(f"  {cat:<12} {v1_rate:>6.0f}% {v3_rate:>6.0f}% {arrow}{abs(delta):.0f}%")

# 命中位数分布
hc_dist = defaultdict(int)
for r in results_detail: hc_dist[sum(r['hits'])] += 1
print(f"\n## 命中位数分布")
for k in range(5):
    pct = hc_dist[k] / 50 * 100
    print(f"  命中{k}位: {hc_dist[k]:2d}期 ({pct:4.1f}%) {'█'*int(pct/2)}")

pos_avg = sum(total_hits) / 200 * 100
print(f"\n{'='*90}")
print(f"=== 最终: 全中率 {v3_all4/50*100:.1f}% | 单位置平均 {pos_avg:.1f}% | V1单位置平均 39.0% ===")
print(f"=== 全中期号: {[r['period'] for r in results_detail if r['all_four']]} ===")
