import csv

rows = []
with open('data/pl5_history.csv', 'r', encoding='utf-8-sig') as f:
    reader = csv.reader(f)
    header = next(reader)
    for row in reader:
        if len(rows) < 120:
            rows.append(row)

print(f'Loaded {len(rows)} rows')
print(f'Latest: {rows[0][0]} -> {rows[0][1]},{rows[0][2]},{rows[0][3]},{rows[0][4]}')
print(f'Prev:   {rows[1][0]} -> {rows[1][1]},{rows[1][2]},{rows[1][3]},{rows[1][4]}')

# Step 2: Position-wise frequency
print('\n=== STEP 2: POSITION FREQUENCY (120 rows) ===')
for pos in range(1, 5):
    freq = {d: 0 for d in range(10)}
    for row in rows:
        d = int(row[pos])
        freq[d] += 1
    sorted_freq = sorted(freq.items(), key=lambda x: x[1], reverse=True)
    top4 = sorted_freq[:4]
    print(f'位置{pos}: ', end='')
    print(' '.join([f'{d}({n}次)' for d, n in sorted_freq]))
    print(f'  Top4: {[d for d, n in top4]}')

# Step 3: Weighted frequency
print('\n=== STEP 3: WEIGHTED FREQUENCY (decay=0.95) ===')
for pos in range(1, 5):
    freq_simple = {d: 0 for d in range(10)}
    freq_weighted = {d: 0.0 for d in range(10)}
    for i, row in enumerate(rows):
        d = int(row[pos])
        freq_simple[d] += 1
        freq_weighted[d] += 0.95 ** i
    sorted_w = sorted(freq_weighted.items(), key=lambda x: x[1], reverse=True)
    sorted_s = sorted(freq_simple.items(), key=lambda x: x[1], reverse=True)
    w_rank = {d: r for r, (d, s) in enumerate(sorted_w)}
    s_rank = {d: r for r, (d, n) in enumerate(sorted_s)}

    print(f'位置{pos} 加权:')
    for d, s in sorted_w:
        rank_diff = s_rank[d] - w_rank[d]
        marker = ''
        if rank_diff >= 3:
            marker = ' [HOT_UP]'
        elif rank_diff <= -3:
            marker = ' [COLD_DOWN]'
        print(f'  {d}: w={s:.2f}, s={freq_simple[d]}, s_rank={s_rank[d]}, w_rank={w_rank[d]}, diff={rank_diff}{marker}')

    # Near10
    freq_n10 = {d: 0 for d in range(10)}
    for row in rows[:10]:
        d = int(row[pos])
        freq_n10[d] += 1
    n10_str = ' '.join([f'{d}({n})' for d, n in sorted(freq_n10.items()) if n > 0])
    print(f'  近10期: {n10_str}')

    # Near30
    freq_n30 = {d: 0 for d in range(10)}
    for row in rows[:30]:
        d = int(row[pos])
        freq_n30[d] += 1
    n30_str = ' '.join([f'{d}({n})' for d, n in sorted(freq_n30.items()) if n > 0])
    print(f'  近30期: {n30_str}')

    # Near7
    freq_n7 = {d: 0 for d in range(10)}
    for row in rows[:7]:
        d = int(row[pos])
        freq_n7[d] += 1
    n7_list = [d for d, n in sorted(freq_n7.items()) if n > 0]
    print(f'  近7期: {n7_list}')

# Step 4: Missing analysis
print('\n=== STEP 4: MISSING ANALYSIS ===')
for pos in range(1, 5):
    missing = {}
    for d in range(10):
        miss = 0
        for row in rows:
            if int(row[pos]) == d:
                break
            miss += 1
        missing[d] = miss

    sorted_miss = sorted(missing.items(), key=lambda x: x[1], reverse=True)
    print(f'位置{pos} 遗漏: ', end='')
    print(' '.join([f'{d}({m}期)' for d, m in sorted_miss]))
    print(f'  最大遗漏Top3: {[(d, m) for d, m in sorted_miss[:3]]}')
    latest_num = int(rows[0][pos])
    print(f'  最近一期(热号): {latest_num}')

# Step 4.5: Hot-Cold Matrix
print('\n=== STEP 4.5: HOT-COLD MATRIX ===')
# Threshold: frequency >= 12 = high, missing <= 7 = small, >12 = large
for pos in range(1, 5):
    freq = {d: 0 for d in range(10)}
    missing = {}
    for row in rows:
        d = int(row[pos])
        freq[d] += 1
    for d in range(10):
        miss = 0
        for row in rows:
            if int(row[pos]) == d:
                break
            miss += 1
        missing[d] = miss

    categories = {'fire': [], 'revive': [], 'active': [], 'warm': [], 'cold': []}
    for d in range(10):
        f = freq[d]
        m = missing[d]
        if f >= 12 and m <= 7:
            categories['fire'].append((d, f, m))
        elif f >= 12 and m > 12:
            theoretical = 120 / f
            ratio = m / theoretical
            categories['revive'].append((d, f, m, theoretical, ratio))
        elif f < 12 and m <= 7:
            categories['active'].append((d, f, m))
        elif f >= 12 and 8 <= m <= 12:
            categories['warm'].append((d, f, m))
        elif f < 12 and 8 <= m <= 12:
            categories['warm'].append((d, f, m))
        else:
            categories['cold'].append((d, f, m))

    print(f'位置{pos} Hot-Cold:')
    if categories['fire']:
        items = [f'{d}({f}次,遗漏{m})' for d, f, m in categories['fire']]
        print(f'  FIRE 延续型: {items}')
    if categories['revive']:
        items = [f'{d}({f}次,遗漏{m},ratio={ratio:.1f}x)' for d, f, m, _, ratio in categories['revive']]
        print(f'  REVIVE 回补型: {items}')
    if categories['active']:
        items = [f'{d}({f}次,遗漏{m})' for d, f, m in categories['active']]
        print(f'  ACTIVE 近期活跃: {items}')
    if categories['warm']:
        items = [f'{d}({f}次,遗漏{m})' for d, f, m in categories['warm']]
        print(f'  WARM 普通: {items}')
    if categories['cold']:
        items = [f'{d}({f}次,遗漏{m})' for d, f, m in categories['cold']]
        print(f'  COLD 真冷: {items}')

# Step 4.7: Full Recovery Ratio Table
print('\n=== STEP 4.7: RECOVERY RATIO TABLE ===')
for pos in range(1, 5):
    freq = {d: 0 for d in range(10)}
    missing = {}
    for row in rows:
        d = int(row[pos])
        freq[d] += 1
    for d in range(10):
        miss = 0
        for row in rows:
            if int(row[pos]) == d:
                break
            miss += 1
        missing[d] = miss

    print(f'\n位置{pos} 回补倍率表:')
    candidates = []
    for d in range(10):
        f = freq[d]
        m = missing[d]
        theoretical = 120 / f if f > 0 else float('inf')
        ratio = m / theoretical if theoretical != float('inf') else float('inf')
        level = ''
        if ratio >= 2.0:
            level = 'RED_EXTREME'
        elif ratio >= 1.5:
            level = 'WARN_HIGH'
        elif ratio >= 1.0:
            level = 'MODERATE'
        else:
            level = 'NORMAL'
        print(f'  数字{d}: 频率{f}次, 遗漏{m}期, 理论间隔{theoretical:.1f}期, 倍率{ratio:.1f}x -> {level}')
        if ratio >= 1.5:
            candidates.append((d, ratio, f, m))

    print(f'  回补候选(倍率>=1.5): {[(d, f"{ratio:.1f}x") for d, ratio, f, m in candidates]}')

# Step 4.8: Kill zone
print('\n=== STEP 4.8: KILL ZONE ===')
for pos in range(1, 5):
    freq = {d: 0 for d in range(10)}
    missing = {}
    freq_n7 = {d: 0 for d in range(10)}
    for row in rows[:7]:
        d = int(row[pos])
        freq_n7[d] += 1

    for row in rows:
        d = int(row[pos])
        freq[d] += 1
    for d in range(10):
        miss = 0
        for row in rows:
            if int(row[pos]) == d:
                break
            miss += 1
        missing[d] = miss

    latest_num = int(rows[0][pos])
    kill_low = 0.5
    kill_high = 1.5
    if pos == 1:  # P1: narrow kill zone to 0.7-1.3
        kill_low = 0.7
        kill_high = 1.3

    safe = []
    kill = []
    caution = []
    forced = []
    for d in range(10):
        f = freq[d]
        m = missing[d]
        theoretical = 120 / f if f > 0 else float('inf')
        ratio = m / theoretical if theoretical != float('inf') else 999

        # Check exceptions
        is_exception = False
        if d == latest_num:
            is_exception = True
        if f >= 16 and m <= 3:
            is_exception = True
        if freq_n7[d] >= 2:
            is_exception = True

        if ratio < kill_low:
            safe.append((d, ratio))
        elif kill_low <= ratio <= kill_high:
            if is_exception:
                safe.append((d, ratio))
            else:
                kill.append((d, ratio))
        elif kill_high < ratio < 2.0:
            caution.append((d, ratio))
        else:
            forced.append((d, ratio))

    print(f'位置{pos} 死亡区间(KILL {kill_low}-{kill_high}):')
    print(f'  安全(<{kill_low}): {[(d, f"{r:.1f}x") for d, r in safe]}')
    print(f'  死亡({kill_low}-{kill_high}): {[(d, f"{r:.1f}x") for d, r in kill]}')
    print(f'  回补({kill_high}-2.0): {[(d, f"{r:.1f}x") for d, r in caution]}')
    print(f'  强制(>=2.0): {[(d, f"{r:.1f}x") for d, r in forced]}')
