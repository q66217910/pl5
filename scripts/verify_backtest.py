# -*- coding: utf-8 -*-
"""核验大模型回测结果：位置命中 + 四位全中率"""
# (期号, P1预测池, P2预测池, P3预测池, P4预测池) —— 由大模型推理得出
predictions = {
    '26205': ([0,2,7,9], [6,4,7,0], [5,9,7,4], [0,2,6,7]),
    '26204': ([0,2,7,9], [6,4,7,0], [5,4,9,1], [7,2,0,6]),
    '26203': ([0,2,7,9], [6,4,7,0], [5,4,9,1], [7,2,0,4]),
    '26202': ([0,2,7,9], [0,4,7,6], [5,4,1,2], [7,2,0,4]),
    '26201': ([0,2,7,9], [0,4,7,1], [5,4,1,7], [1,7,0,4]),
    '26200': ([0,2,4,5], [0,4,7,2], [5,4,1,3], [0,7,6,4]),
    '26199': ([0,2,4,3], [0,4,7,2], [5,4,9,3], [0,7,6,4]),
    '26198': ([0,2,7,3], [0,4,2,7], [5,4,9,3], [1,7,0,4]),
    '26197': ([0,2,1,4], [0,4,2,8], [4,3,9,6], [3,7,0,1]),
    '26196': ([0,2,7,4], [0,1,6,8], [6,3,9,5], [1,3,0,6]),
}

import csv, json
rows = list(csv.reader(open('data/pl5_history.csv', encoding='utf-8-sig')))[1:]
actual = {r[0]: [int(x) for x in r[1:5]] for r in rows}

print(f"{'期号':<8}{'实际(P1-P4)':<16}{'命中位置':<10}{'结果':<8}")
print('-'*50)
total_hits = 0
total_pos = 0
full_hit_periods = 0
miss_reasons = {}
for issue, pools in predictions.items():
    act = actual[issue]
    hits = []
    for i in range(4):
        hit = act[i] in pools[i]
        hits.append(hit)
        total_hits += 1 if hit else 0
        total_pos += 1
    n_hit = sum(hits)
    full = n_hit == 4
    if full:
        full_hit_periods += 1
    status = '✅ 全中' if full else f'❌ 中{n_hit}'
    print(f"{issue:<8}{str(act):<16}{str(hits):<10}{status}")

print('-'*50)
print(f"单位置命中: {total_hits}/{total_pos} = {total_hits/total_pos*100:.1f}%")
print(f"四位全中期数: {full_hit_periods}/10 = {full_hit_periods/10*100:.1f}%")
print(f"平均每期命中位置数: {total_hits/10:.1f}")
