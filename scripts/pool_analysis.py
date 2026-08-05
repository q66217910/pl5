"""Analyze pool coverage of actual results in backtest."""
import csv

DATA_PATH = 'E:\\5.git-workspace\\pl5\\data\\pl5_history.csv'

def load_data():
    rows = []
    with open(DATA_PATH, encoding='utf-8-sig') as f:
        reader = csv.reader(f)
        next(reader)
        for row in reader:
            rows.append({'period': int(row[0]), 
                        'nums': [int(row[1]), int(row[2]), int(row[3]), int(row[4])]})
    return rows

def compute_stats(train):
    n = len(train)
    stats = {}
    for pos in range(4):
        p = {}
        freq = [0]*10
        missing = [0]*10
        seen_miss = [False]*10
        for i, row in enumerate(train):
            d = row['nums'][pos]
            freq[d] += 1
            for j in range(10):
                if not seen_miss[j]:
                    missing[j] += 1
            seen_miss[d] = True
        p['freq'] = freq
        p['missing'] = missing
        for span in [7, 10]:
            rf = [0]*10
            for row in train[:span]:
                rf[row['nums'][pos]] += 1
            p[f'recent{span}_freq'] = rf
            p[f'recent{span}_set'] = {d for d in range(10) if rf[d] > 0}
        ratios = []
        for d in range(10):
            theory = n / max(freq[d], 1)
            ratios.append(round(missing[d] / theory, 2))
        p['ratios'] = ratios
        hc = []
        for d in range(10):
            f, m = freq[d], missing[d]
            if f >= 12:
                if m <= 7: hc.append('FIRE')
                elif m > 12: hc.append('REVERSION')
                else: hc.append('SOLID')
            else:
                if m <= 7: hc.append('ACTIVE')
                elif m > 12: hc.append('COLD')
                else: hc.append('WARM')
        p['hot_cold'] = hc
        p['prev_digit'] = train[0]['nums'][pos]
        stats[pos] = p
    return stats

data = load_data()
print('Period | Actual  | Prev     | PrevMatch | P1 category         | P2 category         | P3 category         | P4 category')
print('-' + '-' * 120)

cats = {'FIRE':0,'SOLID':0,'REVERSION':0,'ACTIVE':0,'WARM':0,'COLD':0}
total_excl = 0
total_death = 0
total_in_pool_actual = 0

for target_period in range(26179, 26199):
    target_idx = None
    for i, r in enumerate(data):
        if r['period'] == target_period:
            target_idx = i
            break
    if target_idx is None:
        continue
    
    train = data[target_idx+1:target_idx+1+120]
    actual = data[target_idx]['nums']
    prev = data[target_idx+1]['nums']
    stats = compute_stats(train)
    
    cat_strs = []
    pmatch = 0
    for pos in range(4):
        p = stats[pos]
        d = actual[pos]
        hc = p['hot_cold'][d]
        ratio = p['ratios'][d]
        freq = p['freq'][d]
        miss = p['missing'][d]
        in_r7 = d in p['recent7_set']
        in_r10 = d in p['recent10_set']
        is_death = 0.5 <= ratio < 1.5 and hc != 'FIRE'
        is_excl = (d == prev[pos])
        
        if is_excl: total_excl += 1
        if is_death: total_death += 1
        cats[hc] += 1
        if is_excl: pmatch += 1
        
        flags = []
        if is_death: flags.append('DEATH')
        if is_excl: flags.append('EXCL')
        if in_r7: flags.append('R7')
        if in_r10: flags.append('R10')
        
        cat_strs.append(f'{hc}(f{freq},m{miss},r{ratio:.1f})[{",".join(flags)}]' if flags else f'{hc}(f{freq},m{miss},r{ratio:.1f})')
    
    print(f'{target_period} | {",".join(str(d) for d in actual)} | {",".join(str(d) for d in prev)} | {pmatch}/4       | {cat_strs[0]:30s} | {cat_strs[1]:30s} | {cat_strs[2]:30s} | {cat_strs[3]}')

print()
print('='*80)
print('ACTUAL DIGIT CATEGORY DISTRIBUTION (80 positions)')
print('='*80)
for c in ['FIRE','SOLID','REVERSION','ACTIVE','WARM','COLD']:
    bar = '█' * (cats[c] // 2)
    print(f'  {c:12s}: {cats[c]:2d} ({cats[c]/80*100:5.1f}%) {bar}')
print(f'  {"EXCL(prev)":12s}: {total_excl:2d} ({total_excl/80*100:5.1f}%)  ← miss=0 rule would exclude')
print(f'  {"DEATH ZONE":12s}: {total_death:2d} ({total_death/80*100:5.1f}%)  ← 0.5<=ratio<1.5, non-FIRE')
print()
print('Pool-predictable categories (FIRE + ACTIVE + REVERSION + SOLID w/o death):')
predictable = cats['FIRE'] + cats['ACTIVE'] + cats['REVERSION'] + cats['SOLID'] - total_death
print(f'  {predictable}/80 = {predictable/80*100:.1f}%')
print()
print('Hard ceiling (excluding DEATH + EXCL + COLD + WARM):')
ceiling_hits = cats['FIRE'] + cats['ACTIVE'] + cats['REVERSION']
print(f'  {ceiling_hits}/80 = {ceiling_hits/80*100:.1f}% (FIRE+ACTIVE+REVERSION, excluding SOLID/WARM/COLD)')
