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

print(f'Latest: {data[0][0]} -> {data[0][1]}')
print(f'Data range: {data[0][0]} ~ {data[-1][0]} ({N} periods)')
print()

# Compute frequency + missing (consecutive absence from latest)
for pos in range(4):
    freq = {d: 0 for d in range(10)}
    missing = {}
    
    for _, nums in data:
        freq[nums[pos]] += 1
    
    # calculate missing
    for d in range(10):
        miss = 0
        for _, nums in data:
            if nums[pos] == d:
                break
            miss += 1
        missing[d] = miss
    
    avg_freq = N / 10  # 12
    
    print(f'=== P{pos+1} Full Analysis ===')
    print(f'Latest number: {data[0][1][pos]}')
    # Simple freq sorted
    sf = sorted(freq.items(), key=lambda x: x[1], reverse=True)
    print(f'Freq: ', end='')
    for d, c in sf:
        print(f'{d}({c:2d})', end='  ')
    print()
    
    # Missing sorted (largest first)
    ms = sorted(missing.items(), key=lambda x: x[1], reverse=True)
    print(f'Missing(absent periods): ', end='')
    for d, m in ms:
        print(f'{d}({m:2d})', end='  ')
    print()
    
    # Hot-Cold Matrix
    print(f'Hot-Cold Matrix (freq_threshold=12, miss_low<=7, miss_mid=8-12, miss_high>12):')
    hot_continue = []  # freq>=12, miss<=7
    mid_continue = []  # freq>=12, miss 8-12
    return_type = []   # freq>=12, miss>12
    recent_active = [] # freq<12, miss<=7
    normal_hot = []    # freq<12, miss 8-12
    true_cold = []     # freq<12, miss>12
    
    for d in range(10):
        f = freq[d]
        m = missing[d]
        if f >= 12:
            if m <= 7:
                hot_continue.append((d, f, m))
            elif m <= 12:
                mid_continue.append((d, f, m))
            else:
                return_type.append((d, f, m))
        else:
            if m <= 7:
                recent_active.append((d, f, m))
            elif m <= 12:
                normal_hot.append((d, f, m))
            else:
                true_cold.append((d, f, m))
    
    print(f'  [CONT] Continue (f>=12,miss<=7): {hot_continue}')
    print(f'  [MID] Mid-warm (f>=12,miss 8-12): {mid_continue}')
    print(f'  [RETURN] Return-type (f>=12,miss>12): {return_type}')
    print(f'  [ACTIVE] Recent Active (f<12,miss<=7): {recent_active}')
    print(f'  [NORMAL] Normal (f<12,miss 8-12): {normal_hot}')
    print(f'  [COLD] True Cold (f<12,miss>12): {true_cold}')
    
    # Recovery ratio table
    print(f'Recovery Ratio Table:')
    ratio_candidates = []
    for d in range(10):
        f = freq[d]
        m = missing[d]
        if f > 0:
            theory_interval = N / f
            ratio = m / theory_interval
        else:
            theory_interval = float('inf')
            ratio = 0
        if ratio >= 1.5:
            ratio_candidates.append((d, f, m, theory_interval, ratio))
        label = ''
        if ratio >= 2.0:
            label = '[EXTREME]'
        elif ratio >= 1.5:
            label = '[URGENT]'
        elif ratio >= 1.0:
            label = '[moderate]'
        else:
            label = '[fresh]'
        print(f'  D{d}: freq={f:2d}, miss={m:2d}, interval={theory_interval:.1f}, ratio={ratio:.2f}x {label}')
    
    if ratio_candidates:
        print(f'  Recovery candidates (ratio>=1.5):')
        for d, f, m, ti, r in sorted(ratio_candidates, key=lambda x: x[4], reverse=True):
            extreme = '[MUST_INCLUDE]' if r >= 2.0 else ''
            print(f'    D{d}: ratio={r:.1f}x (freq={f}, miss={m}, interval={ti:.1f}) {extreme}')
    
    # Kill zone
    print(f'Kill Zone (ratio 0.5~1.5, P1 narrowed to 0.7~1.3):')
    lo = 0.7 if pos == 0 else 0.5  # P1 narrowed
    hi = 1.3 if pos == 0 else 1.5
    for d in range(10):
        f = freq[d]
        m = missing[d]
        if f > 0:
            ti = N / f
            ratio = m / ti
        else:
            ratio = 0
        zone = ''
        if ratio < 0.5:
            zone = 'SAFE(fresh)'
        elif lo <= ratio <= hi:
            zone = 'KILL ZONE'
        elif ratio > 1.5:
            zone = 'RECOVERY ZONE' if ratio < 2.0 else 'FORCE ZONE(>=2.0)'
        else:
            zone = 'EDGE'
        print(f'  D{d}: ratio={ratio:.2f}x -> {zone}')
    
    # Short-term activity
    near7 = set()
    near10_count = {d: 0 for d in range(10)}
    for i, (_, nums) in enumerate(data[:7]):
        near7.add(nums[pos])
    for _, nums in data[:10]:
        near10_count[nums[pos]] += 1
    print(f'Short-term: near7={sorted(near7)}, near10_active={[d for d in range(10) if near10_count[d]>0]}')
    
    # Near 10 >1 counts
    near10_multi = [d for d in range(10) if near10_count[d] >= 2]
    print(f'  near10 >=2: {near10_multi}')
    print()
