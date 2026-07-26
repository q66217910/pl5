#!/usr/bin/env python3
"""10期回测：每位置Top4预测 vs 实际"""
import csv, sys, io
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8')

all_data = []
with open(".agents/skills/pl5-predictor/data/pl5_history.csv", "r", encoding="utf-8-sig") as f:
    for row in csv.DictReader(f):
        all_data.append(row)

targets = []
for i, row in enumerate(all_data):
    if 26187 <= int(row['期号']) <= 26196:
        targets.append((i, row))
targets.sort(key=lambda x: int(x[1]['期号']))

print("期号 | 实际 | 位置1_Top4 | 位置2_Top4 | 位置3_Top4 | 位置4_Top4 | 命中")
print("-"*120)

# LLM预测的Top4（由大模型推理选出，下面手工填入）
predictions = {
    # Each entry: period -> [pos1_top4, pos2_top4, pos3_top4, pos4_top4]
}

for idx, row in targets:
    period = row['期号']
    actual = [int(row[f'号码{i}']) for i in range(1, 5)]
    
    train = all_data[idx+1:idx+101]
    pos_data = [[] for _ in range(4)]
    for tr in train:
        for p in range(4):
            pos_data[p].append(int(tr[f'号码{p+1}']))
    
    # Print data for LLM analysis
    print(f"\n=== {period} (train: {train[0]['期号']}~{train[-1]['期号']}) ===")
    for p in range(4):
        freq = {}
        for d in range(10):
            freq[d] = pos_data[p].count(d)
        weighted = {}
        for d in range(10):
            weighted[d] = round(sum(0.95**i for i,v in enumerate(pos_data[p]) if v==d), 2)
        missing = {}
        for d in range(10):
            for i,v in enumerate(pos_data[p]):
                if v==d:
                    missing[d]=i
                    break
            if d not in missing:
                missing[d]=len(pos_data[p])
        
        print(f"P{p+1} freq: {dict(sorted(freq.items(),key=lambda x:-x[1]))}")
        print(f"P{p+1} wgt:  {dict(sorted(weighted.items(),key=lambda x:-x[1]))}")
        print(f"P{p+1} miss: {dict(sorted(missing.items(),key=lambda x:-x[1]))}")
        print(f"P{p+1} rec5: {pos_data[p][:5]}")
    print(f"ACTUAL: {actual}")
