"""输出每个回测期的原始统计数据，供LLM做预测推理。"""
import csv
import math
import sys
sys.stdout.reconfigure(encoding='utf-8')

def load_data(filepath):
    rows = []
    with open(filepath, encoding='utf-8-sig') as f:
        reader = csv.reader(f)
        header = next(reader)
        for row in reader:
            rows.append({
                '期号': int(row[0]),
                'nums': [int(row[1]), int(row[2]), int(row[3]), int(row[4]), int(row[5])]
            })
    return rows

def freq_table(window, pos):
    freq = [0]*10
    for r in window:
        freq[r['nums'][pos]] += 1
    return freq

def weighted_freq(window, pos):
    scores = [0.0]*10
    for i, r in enumerate(window):
        w = 0.95 ** i
        scores[r['nums'][pos]] += w
    return [round(s, 2) for s in scores]

def missing(window, pos):
    miss = [0]*10
    seen = [False]*10
    for i, r in enumerate(window):
        d = r['nums'][pos]
        for j in range(10):
            if not seen[j]:
                miss[j] += 1
        seen[d] = True
    return miss

def recent_freq(window, pos, n):
    freq = [0]*10
    for r in window[:n]:
        freq[r['nums'][pos]] += 1
    return freq

def recent_seen(window, pos, n):
    return set(r['nums'][pos] for r in window[:n])

def last_num(window, pos):
    return window[0]['nums'][pos]

# read data
data = load_data('E:\\5.git-workspace\\pl5\\data\\pl5_history.csv')

# backtest targets: 26179-26198 (20 periods)
targets = list(range(26190, 26200))

for target in targets:
    target_idx = None
    for i, r in enumerate(data):
        if r['期号'] == target:
            target_idx = i
            break
    
    if target_idx is None:
        print(f"\nTARGET {target} NOT FOUND - SKIPPING")
        continue
    
    window = data[target_idx+1:target_idx+1+120]
    actual = data[target_idx]['nums']
    
    print(f"\n{'='*80}")
    print(f"BACKTEST: {target}  ACTUAL: {actual[0]},{actual[1]},{actual[2]},{actual[3]},{actual[4]}")
    print(f"WINDOW: {window[-1]['期号']} to {window[0]['期号']} ({len(window)} periods)")
    print(f"{'='*80}")
    
    for pos in range(4):
        freq = freq_table(window, pos)
        wfreq = weighted_freq(window, pos)
        miss = missing(window, pos)
        rf10 = recent_freq(window, pos, 10)
        rf7 = recent_freq(window, pos, 7)
        r7set = recent_seen(window, pos, 7)
        r10set = recent_seen(window, pos, 10)
        last = last_num(window, pos)
        
        # Rankings
        freq_rank = sorted(range(10), key=lambda d: freq[d], reverse=True)
        wfreq_rank = sorted(range(10), key=lambda d: wfreq[d], reverse=True)
        freq_rank_map = {d: i for i, d in enumerate(freq_rank)}
        wfreq_rank_map = {d: i for i, d in enumerate(wfreq_rank)}
        
        # Top4 freq
        top4_freq = freq_rank[:4]
        
        print(f"\n--- Pos{pos+1} | Last(miss=0)={last} | Top4 freq: {[(d,freq[d]) for d in top4_freq]} ---")
        print(f"Freq120:     ", end="")
        for d in range(10): print(f"{d}({freq[d]:2d})", end=" ")
        print()
        print(f"Weighted:    ", end="")
        for d in range(10): print(f"{d}({wfreq[d]:4.1f})", end=" ")
        print()
        print(f"Missing:     ", end="")
        for d in range(10): print(f"{d}({miss[d]:2d})", end=" ")
        print()
        print(f"Ratio:       ", end="")
        ratio_vals = []
        for d in range(10):
            theory = 120/max(freq[d],1)
            ratio = miss[d] / theory
            ratio_vals.append(ratio)
            print(f"{d}({ratio:.1f})", end=" ")
        print()
        print(f"Recent10:    ", end="")
        for d in range(10): print(f"{d}({rf10[d]})", end=" ")
        print()
        print(f"Recent7:     ", end="")
        for d in range(10): print(f"{d}({rf7[d]})", end=" ")
        print()
        print(f"FreqRank:    ", end="")
        for d in range(10): print(f"{d}({freq_rank_map[d]})", end=" ")
        print()
        print(f"WfreqRank:   ", end="")
        for d in range(10): print(f"{d}({wfreq_rank_map[d]})", end=" ")
        print()
        print(f"RankChg(+up): ", end="")
        for d in range(10): 
            chg = freq_rank_map[d] - wfreq_rank_map[d]
            print(f"{d}({chg:+d})", end=" ")
        print()
        print(f"Seen7: {sorted(r7set)}  Seen10: {sorted(r10set)}")
        
        # Hot-Cold classification
        print(f"HotCold: ")
        fire = []      # freq>=12, miss<=7
        replenish = [] # freq>=12, miss>12
        stable = []    # freq>=12, miss 8-12
        active = []    # freq<12, miss<=7
        warm = []      # freq<12, miss 8-12
        cold = []      # freq<12, miss>12
        
        kill_zones = {'SAFE':[], 'DEATH':[], 'REVERSION':[], 'FORCED':[]}
        
        for d in range(10):
            theory = 120/max(freq[d],1)
            ratio = miss[d] / theory
            info = (d, freq[d], miss[d], round(ratio,2))
            
            if freq[d] >= 12:
                if miss[d] <= 7:
                    fire.append(info)
                elif miss[d] <= 12:
                    stable.append(info)
                else:
                    replenish.append(info)
            else:
                if miss[d] <= 7:
                    active.append(info)
                elif miss[d] <= 12:
                    warm.append(info)
                else:
                    cold.append(info)
            
            # Kill zones
            if ratio < 0.5:
                kill_zones['SAFE'].append(info)
            elif ratio < 1.5:
                kill_zones['DEATH'].append(info)
            elif ratio < 2.0:
                kill_zones['REVERSION'].append(info)
            else:
                kill_zones['FORCED'].append(info)
        
        print(f"  FIRE(f>=12,m<=7): {fire}")
        print(f"  REPLENISH(f>=12,m>12): {replenish}")
        print(f"  STABLE(f>=12,m8-12): {stable}")
        print(f"  ACTIVE(f<12,m<=7): {active}")
        print(f"  WARM(f<12,m8-12): {warm}")
        print(f"  COLD(f<12,m>12): {cold}")
        print(f"  KillZones: SAFE={[(d,r) for d,_,_,r in kill_zones['SAFE']]} "
              f"DEATH={[(d,r) for d,_,_,r in kill_zones['DEATH']]} "
              f"REVERSION={[(d,r) for d,_,_,r in kill_zones['REVERSION']]} "
              f"FORCED={[(d,r) for d,_,_,r in kill_zones['FORCED']]}")
        
        # Weighted rank changes (>0 = weighted ranks higher = recent hot)
        hot_signals = []
        cold_signals = []
        for d in range(10):
            chg = freq_rank_map[d] - wfreq_rank_map[d]
            if chg >= 3:
                hot_signals.append((d, chg))
            elif chg <= -3:
                cold_signals.append((d, chg))
        if hot_signals:
            print(f"  RecentHOT(wRankUp>=3): {hot_signals}")
        if cold_signals:
            print(f"  RecentCOLD(wRankDown>=3): {cold_signals}")
        
        # Trend direction
        prev_digit = last
        prev_freq = freq[prev_digit]
        prev_miss = miss[prev_digit]
        prev_in_r7 = prev_digit in r7set
        print(f"  PrevDigit({prev_digit}): freq={prev_freq}, miss={prev_miss}, inR7={prev_in_r7} -> trend={'延续强' if prev_freq>=12 and prev_in_r7 else '一般'}")
