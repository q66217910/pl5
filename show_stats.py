#!/usr/bin/env python3
"""输出最近10期的统计数据，交由LLM推理预测"""
import csv, sys, io

# 强制UTF-8
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8')

all_data = []
with open(".agents/skills/pl5-predictor/data/pl5_history.csv", "r", encoding="utf-8-sig") as f:
    reader = csv.DictReader(f)
    for row in reader:
        all_data.append(row)

# 回测 26187-26196
targets = []
for i, row in enumerate(all_data):
    if 26187 <= int(row['期号']) <= 26196:
        targets.append((i, row))
targets.sort(key=lambda x: int(x[1]['期号']))

for idx, target_row in targets:
    period = target_row['期号']
    actual = [int(target_row[f'号码{i}']) for i in range(1, 5)]
    
    train = all_data[idx+1:idx+101]
    start_p, end_p = train[0]['期号'], train[-1]['期号']
    
    pos_data = [[] for _ in range(4)]
    for row in train:
        for p in range(4):
            pos_data[p].append(int(row[f'号码{p+1}']))
    
    print(f"\n{'='*80}")
    print(f"## 预测目标: 期号 {period}  |  训练数据: {start_p}~{end_p} ({len(train)}期)")
    print(f"{'='*80}")
    
    for p in range(4):
        print(f"\n--- 位置{p+1} 统计 ---")
        # 频率
        freq = {}
        for d in range(10):
            freq[d] = pos_data[p].count(d)
        sorted_f = sorted(freq.items(), key=lambda x: -x[1])
        print(f"频率: ", end="")
        for d, c in sorted_f:
            print(f"{d}({c}) ", end="")
        print()
        
        # 加权
        weighted = {}
        for d in range(10):
            s = sum(0.95**i for i, v in enumerate(pos_data[p]) if v==d)
            weighted[d] = round(s, 2)
        sorted_w = sorted(weighted.items(), key=lambda x: -x[1])
        print(f"加权: ", end="")
        for d, c in sorted_w:
            print(f"{d}({c:.1f}) ", end="")
        print()
        
        # 遗漏
        print(f"遗漏: ", end="")
        for d in range(10):
            found = False
            for i, v in enumerate(pos_data[p]):
                if v == d:
                    print(f"{d}({i}) ", end="")
                    found = True
                    break
            if not found:
                print(f"{d}({len(pos_data[p])}) ", end="")
        print()
        
        # 最近5期
        print(f"最近5期: ", end="")
        for i in range(min(5, len(pos_data[p]))):
            print(f"{pos_data[p][i]} ", end="")
        print()
    
    # 和值跨度
    sums = [sum(pos_data[pp][i] for pp in range(4)) for i in range(len(train))]
    spans = [max(pos_data[pp][i] for pp in range(4)) - min(pos_data[pp][i] for pp in range(4)) for i in range(len(train))]
    
    print(f"\n--- 和值与跨度 ---")
    print(f"和值范围: {min(sums)}-{max(sums)}, 均值: {sum(sums)/len(sums):.1f}")
    print(f"跨度范围: {min(spans)}-{max(spans)}, 均值: {sum(spans)/len(spans):.1f}")
    
    # 最近5期
    print(f"最近5期: ", end="")
    for i in range(min(5, len(train))):
        vals = [pos_data[pp][i] for pp in range(4)]
        print(f"[{vals[0]}{vals[1]}{vals[2]}{vals[3]}]和{sum(vals)}跨{max(vals)-min(vals)} ", end="")
    print()
    
    # 隐藏实际结果
    print(f"\n[实际结果: {actual[0]} {actual[1]} {actual[2]} {actual[3]}]")
    print()
