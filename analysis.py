# -*- coding: utf-8 -*-
import csv
import sys
sys.stdout.reconfigure(encoding='utf-8')

with open('data/pl5_history.csv', 'r', encoding='utf-8-sig') as f:
    reader = csv.reader(f)
    header = next(reader)
    rows = [row for row in reader]

N = 120
data = [(int(rows[i][0]), [int(rows[i][j]) for j in range(1, 6)]) for i in range(N)]

print('=== Data Loaded ===')
print(f'Latest: {data[0][0]} -> {data[0][1]}')
print(f'Earliest(120th): {data[-1][0]} -> {data[-1][1]}')
print()

# Step 2: Simple frequency
print('=== Step 2: Position Frequency (120 periods) ===')
for pos in range(4):
    freq = {d: 0 for d in range(10)}
    for _, nums in data:
        freq[nums[pos]] += 1
    sf = sorted(freq.items(), key=lambda x: x[1], reverse=True)
    print(f'P{pos+1}: ', end='')
    for d, c in sf:
        print(f'{d}({c:2d})', end='  ')
    print()
    top4 = sf[:4]
    print(f'  Top4: [{", ".join([f"{d}({c})" for d,c in top4])}]')
print()

# Step 3: Weighted Frequency
print('=== Step 3: Weighted Frequency (decay=0.95) ===')
for pos in range(4):
    weighted = {d: 0.0 for d in range(10)}
    simple_freq = {d: 0 for d in range(10)}
    for i, (_, nums) in enumerate(data):
        w = 0.95 ** i
        weighted[nums[pos]] += w
        simple_freq[nums[pos]] += 1

    w_sorted = sorted(weighted.items(), key=lambda x: x[1], reverse=True)
    s_sorted = sorted(simple_freq.items(), key=lambda x: x[1], reverse=True)
    w_rank = {d: r+1 for r, (d, _) in enumerate(w_sorted)}
    s_rank = {d: r+1 for r, (d, _) in enumerate(s_sorted)}

    print(f'P{pos+1} Weighted Top5: ', end='')
    for d, c in w_sorted[:5]:
        print(f'{d}({c:.2f})', end='  ')
    print()

    rises = []
    falls = []
    for d in range(10):
        diff = s_rank[d] - w_rank[d]
        if diff >= 3:
            rises.append((d, diff, s_rank[d], w_rank[d]))
        elif diff <= -3:
            falls.append((d, diff, s_rank[d], w_rank[d]))
    if rises:
        print(f'  [HOT] Weighted rise >=3: ', end='')
        for d, diff, sr, wr in rises:
            print(f'{d}(rank {sr}->{wr})', end='  ')
        print()
    if falls:
        print(f'  [COLD] Weighted drop >=3: ', end='')
        for d, diff, sr, wr in falls:
            print(f'{d}(rank {sr}->{wr})', end='  ')
        print()
print()

# Near 10 periods
print('--- Near 10 Periods Simple Frequency ---')
for pos in range(4):
    near10 = {d: 0 for d in range(10)}
    for _, nums in data[:10]:
        near10[nums[pos]] += 1
    active = [d for d in range(10) if near10[d] >= 1]
    print(f'P{pos+1} near10: ', end='')
    for d, c in sorted(near10.items(), key=lambda x: x[1], reverse=True):
        print(f'{d}({c})', end=' ')
    print(f' -> active: {active}')

print()
print('--- Near 7 Periods ---')
for pos in range(4):
    near7 = set()
    for _, nums in data[:7]:
        near7.add(nums[pos])
    print(f'P{pos+1} near7: {sorted(near7)}')

print()
print('--- Near 30 Periods (R10 cross-check) ---')
for pos in range(4):
    near30 = {d: 0 for d in range(10)}
    for _, nums in data[:30]:
        near30[nums[pos]] += 1
    print(f'P{pos+1} near30: ', end='')
    for d, c in sorted(near30.items(), key=lambda x: x[1], reverse=True):
        print(f'{d}({c})', end=' ')
    print()
