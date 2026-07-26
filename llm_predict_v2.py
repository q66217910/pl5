#!/usr/bin/env python3
"""
排列五50期回测 V2 — 优化版
改进: A.评分权重调整 B.规则参数调整 C.R2校验修复
"""
import json, io, sys
from collections import defaultdict

if hasattr(sys.stdout, 'buffer'):
    sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8', errors='replace')

with open('backtest_data.json', 'r', encoding='utf-8') as f:
    data = json.load(f)

def predict_top4_v2(pos_data):
    """V2优化版预测"""
    freq = {int(k): v for k, v in pos_data['freq'].items()}
    missing = {int(k): v for k, v in pos_data['missing'].items()}
    recent10 = {int(k): v for k, v in pos_data['recent10'].items()}
    recent7 = {int(k): v for k, v in pos_data['recent7'].items()}
    recovery = pos_data['recovery']
    prev = pos_data['previous_draw']

    t_score = {}; r_score = {}
    for d in range(10):
        # === A.趋势评分 (优化权重) ===
        ts = 0
        if d == prev: ts += 8
        ts += recent7.get(d, 0) * 6      # 4→6 增强短期信号
        ts += recent10.get(d, 0) * 3     # 2→3
        m = missing[d]
        if m <= 3: ts += 5
        elif m <= 7: ts += 3
        elif m <= 10: ts += 1
        t_score[d] = ts

        # === A.回归评分 (优化权重) ===
        rs = 0
        ratio = recovery[str(d)]['ratio']
        if ratio >= 3.0: rs += 20
        elif ratio >= 2.0: rs += 15
        elif ratio >= 1.5: rs += 15       # 10→15 增强中期回补信号
        elif ratio >= 1.0: rs += 8        # 5→8
        f = freq[d]
        if f >= 16: rs += 5
        elif f >= 14: rs += 3
        elif f >= 12: rs += 2
        if f < 8: rs -= 3                 # -5→-3 减少对低频的过度惩罚
        r_score[d] = rs

    tr = sorted(range(10), key=lambda d: -t_score[d])
    rr = sorted(range(10), key=lambda d: -r_score[d])
    
    # === B.候选池扩大: Top6→Top7 ===
    t7 = set(tr[:7])
    r7 = set(rr[:7])

    top = []
    sources = {}
    def add(d, src):
        if d not in top: top.append(d); sources[d] = src

    # R1: 共识
    for d in sorted(t7 & r7, key=lambda d: -(t_score[d]+r_score[d])): add(d, 'R1')
    
    # R2: 回归强制 (ratio>=2.0)
    r2_cands = [x for x in r7 if x not in t7 and recovery[str(x)]['ratio'] >= 2.0]
    for d in sorted(r2_cands, key=lambda d: -recovery[str(d)]['ratio']): add(d, 'R2')
    
    # R3: 趋势独推强 (近10期>=2)
    r3_cands = [x for x in t7 if x not in r7 and recent10.get(x,0) >= 2]
    for d in sorted(r3_cands, key=lambda d: -t_score[d]): add(d, 'R3')
    
    # === B.R0: 保留名额 1→2 ===
    r0_cands = [x for x in range(10) if recent7.get(x,0) > 0 and freq[x] < 12 and x not in t7 and x not in r7]
    r0_count = 0
    for d in sorted(r0_cands, key=lambda d: missing[d]):
        if r0_count >= 2: break  # 最多2个R0名额
        add(d, 'R0')
        r0_count += 1
    
    # === B.新规则: 近10期>=2且趋势分>=阈值 → 自动补入 ===
    r_new_cands = [x for x in range(10) if recent10.get(x,0) >= 2 and x not in top]
    for d in sorted(r_new_cands, key=lambda d: -t_score[d]):
        if t_score[d] >= 8:  # 阈值：至少相当于遗漏≤7
            add(d, 'R_new')
    
    # R5: 中度回补
    r5_cands = [x for x in r7 if x not in t7 and 1.5 <= recovery[str(x)]['ratio'] < 2.0]
    for d in sorted(r5_cands, key=lambda d: -recovery[str(d)]['ratio']): add(d, 'R5')
    
    # R4: 趋势弱
    r4_cands = [x for x in t7 if x not in r7 and recent10.get(x,0) <= 1]
    for d in sorted(r4_cands, key=lambda d: -t_score[d]): add(d, 'R4')
    
    # fill
    for d in tr:
        if len(top) >= 4: break
        add(d, 'fill_t')
    for d in rr:
        if len(top) >= 4: break
        add(d, 'fill_r')

    # === C.R2校验修复: 可替换任意非R0/R_new ===
    top4 = top[:4]
    hr = [d for d in range(10) if recovery[str(d)]['ratio'] >= 2.0]
    for d in hr:
        if d not in top4:
            # 优先级: 替换 R4 > R5 > fill_* > 最低分R3 > 最低分R1
            for ex in reversed(top4):
                src = sources.get(ex, '')
                if src in ('R4', 'R5', 'fill_t', 'fill_r'):
                    top4.remove(ex); top4.append(d); sources[d] = 'R2_fix'
                    break
            else:
                # 如果全是R1/R2/R3/R0/R_new, 找最低t_score的非保护数字
                min_score_d = min(
                    [x for x in top4 if sources.get(x,'') not in ('R0', 'R_new')],
                    key=lambda x: t_score[x],
                    default=None
                )
                if min_score_d is not None and min_score_d != d:
                    top4.remove(min_score_d); top4.append(d)
                    sources[d] = 'R2_fix_forced'
    
    top4 = list(dict.fromkeys(top4))[:4]

    # R0二次校验: 至少1个
    if r0_cands:
        r0_in_top4 = [x for x in top4 if x in r0_cands]
        if not r0_in_top4:
            best_r0 = min(r0_cands, key=lambda x: missing[x])
            worst = None
            for ex in top4:
                if sources.get(ex,'') in ('R4','R5','fill_t','fill_r'):
                    worst = ex; break
            if worst is None:
                for ex in top4:
                    if sources.get(ex,'') not in ('R2','R2_fix','R2_fix_forced','R0'):
                        worst = ex; break
            if worst:
                top4.remove(worst); top4.append(best_r0)
                sources[best_r0] = 'R0_fix'

    top4 = list(dict.fromkeys(top4))[:4]
    return top4, t_score, r_score, tr, rr, sources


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
    for i in range(4):
        pos_key = f'pos{i+1}'
        top4, _, _, _, _, _ = predict_top4_v2(period[pos_key])
        predictions.append(top4)
    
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
            pred_cats = [f"{d}({pos_data['hot_cold'][str(d)]['cat']})" for d in predictions[i]]
            reason = (f"P{i+1}={digit} cat={hc['cat']} f={hc['freq']} "
                     f"miss={hc['missing']} ratio={rec['ratio']}x "
                     f"r7={r7} r10={r10} → pred={pred_cats}")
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
print(f"=== 📊 排列五50期回测 V2(优化版) ===")
print(f"=== 回测范围: 26148 - 26197 ===")
print(f"{'='*90}")

print(f"\n## 各位置命中率")
for i in range(4):
    rate = total_hits[i] / len(results_detail) * 100
    print(f"  位置{i+1}: {total_hits[i]}/{len(results_detail)} = {rate:.1f}%")

rate_all4 = total_all_four / len(results_detail) * 100
print(f"\n## 前四位全中: {total_all_four}/{len(results_detail)} = {rate_all4:.1f}%")

print(f"\n## 命中位数分布")
hc_dist = defaultdict(int)
for r in results_detail: hc_dist[sum(r['hits'])] += 1
for k in range(5):
    pct = hc_dist[k] / len(results_detail) * 100
    print(f"  命中{k}位: {hc_dist[k]:2d}期 ({pct:4.1f}%) {'█'*int(pct/2)}")

print(f"\n## 按数字分类的命中/漏掉")
for cat in ['延续型', '近期活跃', '回补型', '稳健候选', '普通热点', '真冷号']:
    hit_c, miss_c = cat_stats[cat]
    total_c = hit_c + miss_c
    if total_c > 0:
        rate = hit_c / total_c * 100
        v1_rates = {'延续型': 86, '近期活跃': 10, '回补型': 37, '稳健候选': 6, '普通热点': 0, '真冷号': 17}
        delta = rate - v1_rates.get(cat, 0)
        arrow = '↑' if delta > 0 else ('↓' if delta < 0 else '→')
        print(f"  {cat:<12} {hit_c:>2}/{total_c:<3} {rate:>5.0f}% {arrow}{abs(delta):.0f}% (V1:{v1_rates.get(cat,0)}%)")

# 真冷号统计
pure_cold = 0; pure_cold_missed = 0
rec_cold = 0; rec_cold_missed = 0
for r in results_detail:
    for i in range(4):
        d = r['actual'][i]; pk = f'pos{i+1}'
        fq = data[r['period']][pk]['freq'][str(d)]
        r10 = data[r['period']][pk]['recent10'].get(str(d), 0)
        if r10 == 0:
            if fq < 12:
                pure_cold += 1
                if not r['hits'][i]: pure_cold_missed += 1
            else:
                rec_cold += 1
                if not r['hits'][i]: rec_cold_missed += 1

print(f"\n## 系统性天花板")
print(f"  纯真冷号(近10期0次+freq<12): {pure_cold}个, 漏掉{pure_cold_missed}, 占比{pure_cold/(50*4)*100:.1f}%")
print(f"  回补型真冷号(近10期0次+freq>=12): {rec_cold}个, 漏掉{rec_cold_missed}, 命中{(rec_cold-rec_cold_missed)/rec_cold*100:.0f}%" if rec_cold>0 else "")

print(f"\n{'='*90}")
pos_avg = sum(total_hits) / (len(results_detail) * 4) * 100
print(f"=== 最终: 全中率 {rate_all4:.1f}% | 单位置平均 {pos_avg:.1f}% | 纯真冷号 {pure_cold/(50*4)*100:.1f}% ===")
print(f"=== 全中期号: {[r['period'] for r in results_detail if r['all_four']]} ===")
