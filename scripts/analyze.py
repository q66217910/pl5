#!/usr/bin/env python3
"""排列五前四位多维度统计分析 - 步骤2~4"""
import csv

# Load first 120 data rows
data = []
with open("data/pl5_history.csv", "r", encoding="utf-8-sig") as f:
    reader = csv.DictReader(f)
    for i, row in enumerate(reader):
        if i >= 120:
            break
        data.append({
            "期号": row["期号"],
            "pos1": int(row["号码1"]),
            "pos2": int(row["号码2"]),
            "pos3": int(row["号码3"]),
            "pos4": int(row["号码4"]),
        })

print(f"=== 步骤1：数据确认 ===")
print(f"数据范围：{data[-1]['期号']} ~ {data[0]['期号']}，共 {len(data)} 期")
print(f"最新一期：{data[0]['期号']} = {data[0]['pos1']},{data[0]['pos2']},{data[0]['pos3']},{data[0]['pos4']}")

# Step 2: Position-wise frequency
print("\n=== 步骤2：位置频率统计 ===")
for pos_idx, pos_name in enumerate(["位置1", "位置2", "位置3", "位置4"]):
    key = f"pos{pos_idx+1}"
    freq = {d: sum(1 for row in data if row[key] == d) for d in range(10)}
    sorted_freq = sorted(freq.items(), key=lambda x: -x[1])
    print(f"\n{pos_name}:")
    print("  频率: " + " ".join(f"{d}({c}次)" for d, c in sorted_freq))
    top4 = sorted_freq[:4]
    print(f"  Top4: " + ", ".join(f"{d}({c}次)" for d, c in top4))

# Step 3: Weighted frequency
print("\n=== 步骤3：加权频率 + 近10期简单频率 ===")
for pos_idx, pos_name in enumerate(["位置1", "位置2", "位置3", "位置4"]):
    key = f"pos{pos_idx+1}"
    simple = {d: sum(1 for row in data if row[key] == d) for d in range(10)}
    weighted = {}
    recent10 = {d: 0 for d in range(10)}
    for d in range(10):
        w_sum = 0.0
        for i, row in enumerate(data):
            if row[key] == d:
                w_sum += 0.98 ** i
        weighted[d] = w_sum
    for i in range(10):
        recent10[data[i][key]] += 1

    simple_rank_map = {d: r for r, (d, c) in enumerate(sorted(simple.items(), key=lambda x: -x[1]))}
    weighted_rank_map = {d: r for r, (d, w) in enumerate(sorted(weighted.items(), key=lambda x: -x[1]))}

    hot = [(d, simple_rank_map[d] - weighted_rank_map[d]) for d in range(10) if simple_rank_map[d] - weighted_rank_map[d] >= 3]
    cold = [(d, weighted_rank_map[d] - simple_rank_map[d]) for d in range(10) if weighted_rank_map[d] - simple_rank_map[d] >= 3]

    print(f"\n{pos_name}:")
    w_sorted = sorted(weighted.items(), key=lambda x: -x[1])
    print("  加权得分: " + " ".join(f"{d}({w:.1f})" for d, w in w_sorted))
    r10_sorted = sorted(recent10.items(), key=lambda x: -x[1])
    print("  近10期: " + " ".join(f"{d}({c}次)" for d, c in r10_sorted))
    if hot:
        print("  近期走热(排名上升>=3): " + ", ".join(f"{d}(+{diff})" for d, diff in hot))
    if cold:
        print("  近期走冷(排名下降>=3): " + ", ".join(f"{d}(-{diff})" for d, diff in cold))

# Step 4: Missing analysis
print("\n=== 步骤4：遗漏分析 ===")
for pos_idx, pos_name in enumerate(["位置1", "位置2", "位置3", "位置4"]):
    key = f"pos{pos_idx+1}"
    missing = {}
    for d in range(10):
        miss = 0
        for row in data:
            if row[key] == d:
                break
            miss += 1
        missing[d] = miss
    sorted_miss = sorted(missing.items(), key=lambda x: -x[1])
    print(f"\n{pos_name}:")
    print("  遗漏值(大->小): " + " ".join(f"{d}({m}期)" for d, m in sorted_miss))
    print(f"  最近一期: {data[0][key]} (遗漏0)")
    print("  最大遗漏Top3: " + ", ".join(f"{d}({m}期)" for d, m in sorted_miss[:3]))

# Step 4.5: Hot-Cold Matrix
print("\n=== 步骤4.5：Hot-Cold矩阵 ===")
for pos_idx, pos_name in enumerate(["位置1", "位置2", "位置3", "位置4"]):
    key = f"pos{pos_idx+1}"
    freq = {d: sum(1 for row in data if row[key] == d) for d in range(10)}
    missing = {}
    for d in range(10):
        miss = 0
        for row in data:
            if row[key] == d:
                break
            miss += 1
        missing[d] = miss

    cats = {"🔥延续": [], "⏳回补": [], "🟢近期活跃": [], "⚡热点": [], "❄️冷号": []}
    for d in range(10):
        f, m = freq[d], missing[d]
        if f >= 12 and m <= 7:
            cats["🔥延续"].append(d)
        elif f >= 12 and m > 12:
            cats["⏳回补"].append(d)
        elif f < 12 and m <= 7:
            cats["🟢近期活跃"].append(d)
        elif f < 12 and 8 <= m <= 12:
            cats["⚡热点"].append(d)
        else:
            cats["❄️冷号"].append(d)

    print(f"\n{pos_name}:")
    for cat, digits in cats.items():
        if digits:
            items = [f"{d}({freq[d]}次,遗漏{missing[d]})" for d in digits]
            print(f"  {cat}: {', '.join(items)}")

# Step 4.6: Short-term activity
print("\n=== 步骤4.6：短期活跃度 ===")
for pos_idx, pos_name in enumerate(["位置1", "位置2", "位置3", "位置4"]):
    key = f"pos{pos_idx+1}"
    freq = {d: sum(1 for row in data if row[key] == d) for d in range(10)}
    r7 = set()
    r10 = set()
    for row in data[:7]:
        r7.add(row[key])
    for row in data[:10]:
        r10.add(row[key])
    cooling = set(range(10)) - r10

    print(f"\n{pos_name}:")
    print(f"  近7期出现: {sorted(r7)} -> 强制纳入候选池")
    # Split by freq
    r7_high = sorted([d for d in r7 if freq[d] >= 12])
    r7_low = sorted([d for d in r7 if freq[d] < 12])
    print(f"    其中高频(>=12): {r7_high if r7_high else '无'}；低频(<12): {r7_low if r7_low else '无'}")
    print(f"  近10期出现>=1次: {sorted(r10)} -> 短期活跃")
    print(f"  近10期0次(冷却): {sorted(cooling)} -> 降权")

# Step 4.7: Recovery ratio table
print("\n=== 步骤4.7：全量回补倍率表 ===")
all_positions = []
for pos_idx, pos_name in enumerate(["位置1", "位置2", "位置3", "位置4"]):
    key = f"pos{pos_idx+1}"
    freq = {d: sum(1 for row in data if row[key] == d) for d in range(10)}
    missing = {}
    for d in range(10):
        miss = 0
        for row in data:
            if row[key] == d:
                break
            miss += 1
        missing[d] = miss

    print(f"\n{pos_name} 回补倍率表:")
    recovery_candidates = []
    for d in range(10):
        f, m = freq[d], missing[d]
        theory = 120 / f if f > 0 else 999
        ratio = m / theory if f > 0 else 999

        marker = ""
        if ratio >= 3.0:
            marker = "🔴极端!"
        elif ratio >= 2.0:
            marker = "🔴强制"
        elif ratio >= 1.5:
            marker = "⚠️强烈"

        print(f"  数字{d}: 频率{f}次, 遗漏{m}期, 理论间隔{theory:.1f}期, 倍率{ratio:.1f}x {marker}")
        if ratio >= 1.5:
            if ratio >= 3.0:
                feel = f"     感受: 理论每{theory:.1f}期出现一次，已{m}期未出。三倍于理论间隔——极端反常，回归是必然的！"
            elif ratio >= 2.0:
                feel = f"     感受: 理论每{theory:.1f}期出现一次，已{m}期未出。就像等了多个班次都没来——下一班概率极大。"
            else:
                feel = f"     感受: 理论每{theory:.1f}期出现一次，已{m}期未出。开始有明显的回补压力，它真的该来了。"
            print(feel)
            recovery_candidates.append((d, ratio))

    if recovery_candidates:
        print(f"  回补候选(>=1.5): {', '.join(f'{d}({r:.1f}x)' for d, r in sorted(recovery_candidates, key=lambda x: -x[1]))}")
    all_positions.append((pos_name, freq, missing, recovery_candidates))

# Step 4.8: Kill zone
print("\n=== 步骤4.8：死亡区间识别 ===")
for pos_idx, pos_name in enumerate(["位置1", "位置2", "位置3", "位置4"]):
    key = f"pos{pos_idx+1}"
    freq = {d: sum(1 for row in data if row[key] == d) for d in range(10)}
    missing = {}
    for d in range(10):
        miss = 0
        for row in data:
            if row[key] == d:
                break
            miss += 1
        missing[d] = miss

    safe, dead, recovery, force = [], [], [], []
    for d in range(10):
        f, m = freq[d], missing[d]
        ratio = m / (120 / f) if f > 0 else 999
        if ratio < 0.5:
            safe.append(f"{d}({ratio:.1f}x)")
        elif ratio < 1.5:
            dead.append(f"{d}({ratio:.1f}x)")
        elif ratio < 2.0:
            recovery.append(f"{d}({ratio:.1f}x)")
        else:
            force.append(f"{d}({ratio:.1f}x)")

    print(f"\n{pos_name}:")
    print(f"  安全区(<0.5): {', '.join(safe) if safe else '无'} -> 新鲜，可入选")
    print(f"  死亡区(0.5~1.5): {', '.join(dead) if dead else '无'} -> 排除！除非有独立强信号")
    print(f"  回补区(1.5~2.0): {', '.join(recovery) if recovery else '无'} -> 谨慎参考")
    print(f"  强制区(>=2.0): {', '.join(force) if force else '无'} -> 必须入选")
