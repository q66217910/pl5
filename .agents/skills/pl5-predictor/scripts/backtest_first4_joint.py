#!/usr/bin/env python3
"""
pool=4 前四位联合策略回测
思路：不用独立选号（每位置选4个），而是直接从历史前四位高频组合中反推
"""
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

# 策略：从历史前四位 Top-K 组合中反推每位置数字
def predict_from_top_combos(history, top_m=500):
    """从历史前M个高频组合中反推每位置top-4"""
    first4_counter = Counter()
    for r in history:
        first4_counter[tuple(r[:4])] += 1
    top_combos = first4_counter.most_common(top_m)
    
    preds = []
    for p in range(4):
        scorer = Counter()
        for combo, cnt in top_combos:
            scorer[combo[p]] += cnt
        ranked = [n for n, _ in scorer.most_common(4)]
        preds.append(ranked)
    # P5 随便填（不关心）
    preds.append([4, 3, 5, 2])
    return preds

# 滚动回测
n_test = min(2000, total - 200)
start = total - n_test
print(f'滚动回测: 最近 {n_test} 期 (从第{rows[start][0]}期开始)')
print(f'训练集最小 200 期，逐期扩大')
print()

results = {
    'top100': {'hits': 0, 'periods': []},
    'top256': {'hits': 0, 'periods': []},
    'top500': {'hits': 0, 'periods': []},
    'top1000': {'hits': 0, 'periods': []},
    'combo_static': {'hits': 0, 'periods': []},
}

combo_static = [[4,3,5,2], [4,3,5,2], [4,3,5,2], [4,3,5,2], [4,3,5,2]]

for i in range(start, total):
    history = rows[:i]
    actual = rows[i]
    period = rows[i][0] if isinstance(rows[i][0], str) else str(rows[i][0])
    # 实际上 rows 的元素是 list of ints，第一个是期号... 
    # 等等，rows 的结构是 [[号码1,号码2,...], ...] 还是 [[期号, 号码1,...], ...]?
    pass

# 重新仔细检查数据结构
print(f"rows[0]: {rows[0]}")
print(f"rows[-1]: {rows[-1]}")
print(f"total: {total}")

# rows 是 [[n1,n2,n3,n4,n5], ...] 没有期号
# 需要期号的话从原始数据读取
import csv as csv_module
periods_list = []
with open(DATA, encoding='utf-8-sig') as f:
    for r in csv_module.DictReader(f):
        periods_list.append(r['期号'])
periods_list.reverse()

# 回测
for i in range(start, total):
    history = rows[:i]
    actual = rows[i]
    period = periods_list[i]
    
    for key, top_m in [('top100', 100), ('top256', 256), ('top500', 500), ('top1000', 1000)]:
        preds = predict_from_top_combos(history, top_m)
        if all(actual[p] in preds[p] for p in range(4)):
            results[key]['hits'] += 1
            results[key]['periods'].append(period)
    
    # combo_static
    if all(actual[p] in combo_static[p] for p in range(4)):
        results['combo_static']['hits'] += 1
        results['combo_static']['periods'].append(period)

print(f'\n{"="*60}')
print(f'  pool=4 前四位联合策略 vs 组合静态 (最近{n_test}期滚动回测)')
print(f'{"="*60}')
print(f'  随机基线: 2.56%')
print()

baseline = 0.0256
for key, label in [('combo_static', '组合静态 [4,3,5,2]'),
                    ('top100', 'Top-100 反推'),
                    ('top256', 'Top-256 反推'),
                    ('top500', 'Top-500 反推'),
                    ('top1000', 'Top-1000 反推')]:
    r = results[key]
    rate = r['hits'] / n_test * 100
    ratio = rate / (baseline * 100)
    print(f'  {label:<22}: {r["hits"]:3d}/{n_test} = {rate:.2f}%  ({ratio:.2f}x)')

# 分别看前半段和后半段
print(f'\n{"="*60}')
print(f'  分段验证 (各 {n_test//2} 期)')
print(f'{"="*60}')
half = n_test // 2
for seg_name, seg_start in [('前半段', start), ('后半段', start + half)]:
    print(f'\n  [{seg_name}]')
    seg_end = seg_start + half
    for key, label in [('combo_static', '组合静态'),
                        ('top256', 'Top-256'),
                        ('top500', 'Top-500')]:
        hits = 0
        for i in range(seg_start, seg_end):
            history = rows[:i]
            actual = rows[i]
            if key == 'combo_static':
                preds = combo_static
            else:
                top_m = {'top256': 256, 'top500': 500}[key]
                preds = predict_from_top_combos(history, top_m)
            if all(actual[p] in preds[p] for p in range(4)):
                hits += 1
        rate = hits / half * 100
        print(f'    {label}: {hits}/{half} = {rate:.2f}%')

# 输出 Top-256 反推当前应该选什么
print(f'\n{"="*60}')
print(f'  当前 Top-256 反推推荐数字')
print(f'{"="*60}')
preds = predict_from_top_combos(rows, 256)
for p in range(4):
    print(f'  P{p+1}: {preds[p]}')
print(f'  (对比组合静态: [4, 3, 5, 2])')
