#!/usr/bin/env python3
"""Compare LLM predictions against actual results"""
import json
import io
import sys

if hasattr(sys.stdout, 'buffer'):
    sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8', errors='replace')

# LLM predictions for each period: {period: [pos1_top4, pos2_top4, pos3_top4, pos4_top4]}
predictions = {
    "26168": [[0,2,3,5], [1,4,9,0], [2,4,5,8], [3,1,2,4]],
    "26169": [[0,2,3,5], [1,4,9,2], [4,5,8,2], [3,7,1,2]],
    "26170": [[0,2,3,4], [1,4,9,8], [4,5,8,3], [3,7,1,2]],
    "26171": [[0,2,3,4], [1,4,9,5], [4,5,2,8], [3,7,1,4]],
    "26172": [[0,2,4,3], [1,4,9,5], [4,5,7,8], [1,3,7,4]],
    "26173": [[9,2,0,4], [1,4,5,9], [0,3,4,1], [1,3,7,4]],
    "26174": [[9,2,0,4], [1,4,5,9], [0,3,4,1], [1,3,7,4]],
    "26175": [[9,5,2,0], [1,4,5,9], [0,3,4,1], [1,3,7,4]],
    "26176": [[9,2,0,5], [1,4,5,2], [0,3,4,1], [1,7,3,4]],
    "26177": [[9,3,2,0], [1,4,5,9], [0,3,4,1], [1,7,3,2]],
    "26178": [[9,3,2,0], [1,4,5,2], [0,3,5,4], [7,1,3,2]],
    "26179": [[9,3,2,5], [3,2,4,5], [0,3,5,4], [7,1,3,2]],
    "26180": [[9,3,2,0], [3,2,5,9], [0,3,5,4], [7,1,3,4]],
    "26181": [[9,0,3,2], [3,2,5,9], [0,3,5,4], [7,1,3,4]],
    "26182": [[9,0,4,2], [2,3,5,9], [0,3,4,5], [7,4,1,3]],
    "26183": [[9,0,4,2], [2,3,5,9], [0,3,4,5], [7,4,3,1]],
    "26184": [[9,0,4,2], [2,3,5,1], [3,4,5,0], [3,4,7,1]],
    "26185": [[9,0,1,3], [2,3,5,1], [3,4,5,0], [3,4,7,1]],
    "26186": [[9,0,1,3], [2,1,4,5], [3,4,5,0], [3,4,7,1]],
    "26187": [[9,0,2,4], [1,4,5,9], [0,3,4,5], [3,4,7,1]],
    "26188": [[9,0,2,4], [1,4,5,8], [0,3,4,5], [3,7,4,1]],
    "26189": [[9,0,2,4], [1,4,5,8], [0,1,4,5], [3,7,4,1]],
    "26190": [[9,0,3,2], [5,4,8,1], [0,1,4,5], [3,7,4,1]],
    "26191": [[9,0,5,3], [5,4,8,6], [0,4,5,1], [3,7,4,1]],
    "26192": [[9,0,4,2], [5,6,8,4], [0,4,5,6], [3,7,4,1]],
    "26193": [[9,0,4,2], [5,6,8,0], [0,4,5,6], [3,7,1,4]],
    "26194": [[9,0,4,2], [5,8,6,0], [0,4,6,5], [3,7,1,6]],
    "26195": [[9,0,2,4], [5,8,6,0], [0,4,6,5], [3,1,7,6]],
    "26196": [[9,0,5,2], [5,9,8,0], [0,5,4,6], [1,3,7,6]],
    "26197": [[9,0,5,7], [5,9,8,0], [0,5,6,4], [1,3,7,6]],
}

with open('backtest_data.json', 'r', encoding='utf-8') as f:
    data = json.load(f)

total_hits = [0, 0, 0, 0]  # per position
total_all_four = 0
results_detail = []

for period in sorted(predictions.keys(), key=int):
    pred = predictions[period]
    actual = data[period]['actual']
    actual_nums = [actual['n1'], actual['n2'], actual['n3'], actual['n4']]
    
    hits = []
    for i in range(4):
        hit = actual_nums[i] in pred[i]
        hits.append(hit)
        if hit:
            total_hits[i] += 1
    
    all_four_hit = all(hits)
    if all_four_hit:
        total_all_four += 1
    
    hit_str = ''.join(['O' if h else 'X' for h in hits])
    
    # Analyze why missed
    miss_reasons = []
    for i in range(4):
        if not hits[i]:
            pos_key = f'pos{i+1}'
            digit = actual_nums[i]
            hc = data[period][pos_key]['hot_cold'][str(digit)]
            rec = data[period][pos_key]['recovery'][str(digit)]
            r10 = data[period][pos_key]['recent10'].get(str(digit), 0)
            r7 = data[period][pos_key]['recent7'].get(str(digit), 0)
            reason = f"P{i+1}={digit}: {hc['cat']}, freq={hc['freq']}, miss={hc['missing']}, rec_ratio={rec['ratio']}x"
            if r10 > 0 or r7 > 0:
                reason += f", r10={r10}, r7={r7}"
            miss_reasons.append(reason)
    
    results_detail.append({
        'period': period,
        'pred': [pred[i] for i in range(4)],
        'actual': actual_nums,
        'hits': hits,
        'all_four': all_four_hit,
        'reasons': miss_reasons,
    })
    
    print(f"期号{period}: 预测{[pred[i] for i in range(4)]} | 实际{actual_nums} | {hit_str} | 原因: {'; '.join(miss_reasons) if miss_reasons else '全中!'}")

print(f"\n{'='*80}")
print(f"=== 回测结果统计 ===")
print(f"总期数: {len(results_detail)}")
for i in range(4):
    print(f"位置{i+1}命中率: {total_hits[i]}/{len(results_detail)} = {total_hits[i]/len(results_detail)*100:.1f}%")
print(f"四位全中次数: {total_all_four}/{len(results_detail)} = {total_all_four/len(results_detail)*100:.1f}%")

# Category analysis
cat_stats = {'延续型': [0,0], '回补型': [0,0], '近期活跃': [0,0], '稳健候选': [0,0], '普通热点': [0,0], '真冷号': [0,0]}
for r in results_detail:
    for reason in r['reasons']:
        for cat in cat_stats:
            if cat in reason:
                cat_stats[cat][1] += 1  # missed
                break
    for i in range(4):
        if r['hits'][i]:
            pos_key = f'pos{i+1}'
            digit = r['actual'][i]
            hc = data[r['period']][pos_key]['hot_cold'][str(digit)]
            cat_stats[hc['cat']][0] += 1  # hit

print(f"\n=== 按数字分类的命中/未命中分析 ===")
for cat, (hit, miss) in cat_stats.items():
    total_cat = hit + miss
    if total_cat > 0:
        print(f"  {cat}: 命中{hit}/{total_cat}({hit/total_cat*100:.0f}%), 未命中{miss}/{total_cat}")

# Specific analysis: 回补型 with ratio >= 2.0
print(f"\n=== 回补倍率>=2.0的数字处理分析 ===")
rec_high_missed = 0
rec_high_total = 0
for r in results_detail:
    for i in range(4):
        pos_key = f'pos{i+1}'
        digit = r['actual'][i]
        rec = data[r['period']][pos_key]['recovery'][str(digit)]
        if rec['ratio'] >= 2.0:
            rec_high_total += 1
            if not r['hits'][i]:
                rec_high_missed += 1
                print(f"  期号{r['period']} P{i+1}={digit}: 回补{rec['ratio']}x, 未命中(预测: {r['pred'][i]})")
if rec_high_total > 0:
    print(f"  高回补数字总数: {rec_high_total}, 漏掉: {rec_high_missed}")

# 近10期未出现的真冷号
print(f"\n=== 真冷号(近10期0次)分析 ===")
cold_total = 0
cold_missed = 0
for r in results_detail:
    for i in range(4):
        pos_key = f'pos{i+1}'
        digit = r['actual'][i]
        r10 = data[r['period']][pos_key]['recent10'].get(str(digit), 0)
        if r10 == 0:
            cold_total += 1
            if not r['hits'][i]:
                cold_missed += 1
                print(f"  期号{r['period']} P{i+1}={digit}: 近10期0次, 未命中")
if cold_total > 0:
    print(f"  真冷号总数: {cold_total}, 漏掉: {cold_missed}, 命中率: {(cold_total-cold_missed)/cold_total*100:.0f}%")
