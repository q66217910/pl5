#!/usr/bin/env python3
"""分析前四位内部结构"""
import csv, os
from collections import Counter
import numpy as np

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
DATA_DIR = os.path.join(SCRIPT_DIR, "..", "data")
DATA = os.path.join(DATA_DIR, "pl5_history.csv")

rows = []
with open(DATA, encoding='utf-8-sig') as f:
    for r in csv.DictReader(f):
        rows.append([int(r[f'号码{i}']) for i in range(1,6)])
rows.reverse()

total = len(rows)
print(f'总期数: {total}\n')

# 1. 前四位和值分布
first4_sums = []
first4_combos = Counter()
for r in rows:
    f4 = tuple(r[:4])
    first4_sums.append(sum(f4))
    first4_combos[f4] += 1

arr = np.array(first4_sums)
print(f'【前四位和值】')
print(f'  均值: {arr.mean():.1f}  (理论 18.0)')
print(f'  标准差: {arr.std():.1f}')
print(f'  范围: [{arr.min()}, {arr.max()}]')
for lo, hi in [(0,6),(7,11),(12,16),(17,19),(20,24),(25,29),(30,36)]:
    pct = np.sum((arr>=lo)&(arr<=hi))/total*100
    print(f'  [{lo:2d}-{hi:2d}]: {pct:5.1f}%')

# 2. 前四位组合频率
print(f'\n【前四位组合频率(10000种)】')
top50 = first4_combos.most_common(50)
print(f'  Top-1: {top50[0][0]} 出现{top50[0][1]}次 ({top50[0][1]/total*100:.3f}%)')
print(f'  Top-10 累计: {sum(c for _,c in top50[:10])/total*100:.2f}%')
print(f'  Top-50 累计: {sum(c for _,c in top50)/total*100:.2f}%')
print(f'  Top-256 累计: {sum(c for _,c in first4_combos.most_common(256))/total*100:.2f}%')
print(f'  Top-256 占10000种的比例: 2.56%')

# 3. Top-256 组合中每位置的数字分布
top256 = set(c for c,_ in first4_combos.most_common(256))
pos_counts = [Counter() for _ in range(4)]
for c in top256:
    for p in range(4):
        pos_counts[p][c[p]] += 1
print(f'\n【Top-256 组合中每位置数字频率(理论均匀=25.6)】')
for p in range(4):
    ranked = pos_counts[p].most_common()
    nums = [f'{n}:{c}' for n,c in ranked]
    print(f'  P{p+1}: {", ".join(nums)}')

# 4. 位置间相关性
print(f'\n【位置间相关性】')
for p in range(3):
    trans = Counter()
    for r in rows:
        trans[(r[p], r[p+1])] += 1
    diag = sum(trans.get((i,i), 0) for i in range(10))
    print(f'  P{p+1}→P{p+2}: 重号率 {diag/total*100:.1f}% (随机期望 10%)')

# 5. 前四位 vs 总和的关系
print(f'\n【前四位和值 vs 总和】')
sum_data = []
for r in rows:
    f4s = sum(r[:4])
    total_s = sum(r)
    sum_data.append((f4s, total_s))
# 前四位和值和总和的相关系数
f4a = np.array([x[0] for x in sum_data])
ta = np.array([x[1] for x in sum_data])
corr = np.corrcoef(f4a, ta)[0,1]
print(f'  前四位和值 vs 总和相关系数: {corr:.3f}')
print(f'  (预期: 前四位占了5位中的4位，相关系数应该很高)')

# 6. 测试：如果知道前四位和值，能否缩小第五位范围？
print(f'\n【前四位和值 vs 第五位分布】')
for f4_range, label in [((10,14),'低'), ((15,20),'中'), ((21,25),'高')]:
    lo, hi = f4_range
    mask = (f4a >= lo) & (f4a <= hi)
    p5 = [rows[i][4] for i in range(total) if mask[i]]
    c = Counter(p5)
    avg = np.mean(p5)
    print(f'  前四位={label}({lo}-{hi}): 第五位均值={avg:.1f}, 分布={dict(c.most_common(5))}')

# 7. 最重要的：Top-256 联合策略 vs 独立策略的差异
# 独立策略：每位置选4个数字 → 4^4=256 种组合
# Top-256 联合：直接从 10000 种中选频率最高的 256 种
# 两者的交集有多少？
print(f'\n【联合选号 vs 独立选号的差异】')
# 独立策略: P1=[4,3,5,2], P2=[4,3,5,2], P3=[4,3,5,2], P4=[4,3,5,2]
indep_pool = [[4,3,5,2], [4,3,5,2], [4,3,5,2], [4,3,5,2]]
indep_combos = set()
for a in indep_pool[0]:
    for b in indep_pool[1]:
        for c in indep_pool[2]:
            for d in indep_pool[3]:
                indep_combos.add((a,b,c,d))
print(f'  独立策略组合数: {len(indep_combos)} (4^4=256)')
overlap = len(indep_combos & top256)
print(f'  与Top-256的重叠: {overlap}/{len(indep_combos)} ({overlap/len(indep_combos)*100:.1f}%)')
# 独立策略中但不在Top-256的组合的历史命中次数
indep_hits = sum(first4_combos.get(c, 0) for c in indep_combos)
top256_hits = sum(first4_combos.get(c, 0) for c in top256)
print(f'  独立策略256组合历史命中总数: {indep_hits} ({indep_hits/total*100:.2f}%)')
print(f'  Top-256组合历史命中总数: {top256_hits} ({top256_hits/total*100:.2f}%)')

# 8. 滑动窗口验证：Top-256 在不同时期是否稳定？
print(f'\n【Top-256 跨时期稳定性】')
half = total // 2
first_half = first4_combos
# 重新统计后半段
second_combos = Counter()
for r in rows[:half]:
    second_combos[tuple(r[:4])] += 1
top256_first = set(c for c,_ in first_half.most_common(256))
top256_second = set(c for c,_ in second_combos.most_common(256))
overlap_across = len(top256_first & top256_second)
print(f'  前半段与后半段Top-256重叠: {overlap_across}/256 ({overlap_across/256*100:.1f}%)')
print(f'  (如果完全随机，期望重叠约 {256*256/10000:.0f} 个)')
