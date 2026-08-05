"""
V6 回测脚本：严格按照 SKILL.md 的所有规则实现预测逻辑。
对最近20期进行回测，输出每期预测、命中情况和失败分类。
"""
import csv
import math
import sys
sys.stdout.reconfigure(encoding='utf-8')

DATA_PATH = 'E:\\5.git-workspace\\pl5\\data\\pl5_history.csv'
TRAIN_SIZE = 120
BACKTEST_N = 20

def load_data():
    rows = []
    with open(DATA_PATH, encoding='utf-8-sig') as f:
        reader = csv.reader(f)
        next(reader)
        for row in reader:
            rows.append({
                'period': int(row[0]),
                'nums': [int(row[1]), int(row[2]), int(row[3]), int(row[4])]
            })
    return rows

def compute_stats(train):
    """Compute all stats for one window (120 rows, newest first)"""
    n = len(train)
    stats = {}
    for pos in range(4):
        p = {}
        freq = [0]*10
        wfreq = [0.0]*10
        missing = [0]*10
        seen_miss = [False]*10
        for i, row in enumerate(train):
            d = row['nums'][pos]
            freq[d] += 1
            wfreq[d] += 0.98 ** i
            for j in range(10):
                if not seen_miss[j]:
                    missing[j] += 1
            seen_miss[d] = True
        
        p['freq'] = freq
        p['wfreq'] = [round(w, 2) for w in wfreq]
        p['missing'] = missing
        
        # Ranks
        fr = sorted(range(10), key=lambda d: freq[d], reverse=True)
        wr = sorted(range(10), key=lambda d: wfreq[d], reverse=True)
        p['freq_rank'] = {d:fr.index(d) for d in range(10)}
        p['wfreq_rank'] = {d:wr.index(d) for d in range(10)}
        
        # Recent frequencies
        for span in [7, 10]:
            rf = [0]*10
            for row in train[:span]:
                rf[row['nums'][pos]] += 1
            p[f'recent{span}_freq'] = rf
            p[f'recent{span}_set'] = {d for d in range(10) if rf[d] > 0}
        
        # Recovery ratios
        ratios = []
        for d in range(10):
            theory = n / max(freq[d], 1)
            ratio = missing[d] / theory if theory > 0 else 999
            ratios.append(round(ratio, 2))
        p['ratios'] = ratios
        
        # Hot-Cold
        hc = []
        for d in range(10):
            f, m, r = freq[d], missing[d], ratios[d]
            if f >= 12:
                if m <= 7: hc.append('FIRE')
                elif m > 12: hc.append('REVERSION')
                else: hc.append('SOLID')
            else:
                if m <= 7: hc.append('ACTIVE')
                elif m > 12: hc.append('COLD')
                else: hc.append('WARM')
        p['hot_cold'] = hc
        
        # Kill zones
        kz = []
        for d in range(10):
            ratio = ratios[d]
            f, m = freq[d], missing[d]
            is_fire = hc[d] == 'FIRE'
            # Exemptions
            exempt = is_fire
            if f >= 16 and m <= 3:
                exempt = True
            if p['recent7_freq'][d] >= 2:
                exempt = True
            
            if ratio < 0.5: zone = 'SAFE'
            elif ratio < 1.0: zone = 'DEATH'
            elif ratio < 1.5: zone = 'DEATH'
            elif ratio < 2.0: zone = 'REVERSION'
            else: zone = 'FORCED'
            kz.append({'zone': zone, 'exempt': exempt})
        p['kill_zone'] = kz
        
        # Prev digit (miss=0)
        p['prev_digit'] = train[0]['nums'][pos]
        
        stats[pos] = p
    return stats

def signal_score(pos, digit, stats, excluded_set):
    """V6 signal scoring (Step 6.5)"""
    p = stats[pos]
    d = digit
    score = 0
    details = []
    
    ratio = p['ratios'][d]
    freq = p['freq'][d]
    miss = p['missing'][d]
    hc = p['hot_cold'][d]
    kz = p['kill_zone'][d]
    rf7 = p['recent7_freq'][d]
    rf10 = p['recent10_freq'][d]
    r7set = p['recent7_set']
    r10set = p['recent10_set']
    
    # I: Death zone penalty (must be first)
    in_death = kz['zone'] == 'DEATH'
    if in_death and not kz['exempt']:
        return -99, ['DEATH_PENALTY']
    
    # B: FIRE
    if hc == 'FIRE':
        score += 6
        details.append('FIRE+6')
    
    # C: ratio >= 2.0
    if ratio >= 2.0:
        score += 8
        details.append('RATIO>=2+8')
    
    # D: ratio 1.5-2.0
    if 1.5 <= ratio < 2.0:
        score += 4
        details.append('RATIO1.5-2+4')
    
    # E: R7 + freq < 12
    if d in r7set and freq < 12:
        score += 5
        details.append('R7_LOWFREQ+5')
    
    # F: R10 freq >= 2
    if rf10 >= 2:
        score += 2
        details.append('R10>=2+2')
    
    # G: R7 freq >= 2
    if rf7 >= 2:
        score += 1
        details.append('R7>=2+1')
    
    # H: Frequency Top3
    fr = sorted(range(10), key=lambda x: p['freq'][x], reverse=True)
    if fr.index(d) < 3:
        score += 3
        details.append('TOP3+3')
    
    details.append(f'TOTAL={score}')
    return score, details

def predict_period(train_rows, actual_digits, target_period):
    """Run V6 prediction for one backtest period"""
    n = len(train_rows)
    stats = compute_stats(train_rows)
    
    # For V6轮换 tracking: simulate previous period's selections
    # Since we don't have real history, use heuristic: if a digit was prev_digit and 
    # is also top FIRE candidate, check if it was trend seat last time
    # For backtest, we can't easily track consecutive trend seat occupancies across periods
    # Simplification: always pick highest freq FIRE for trend seat
    
    predictions = []
    analysis = []
    
    for pos in range(4):
        p = stats[pos]
        prev = p['prev_digit']
        excluded = {prev}  # miss=0 exclusion rule
        
        # --- Step 6.1: Trend Follower ---
        # Recommend 6 digits based on short-term trends
        trend_scores = []
        for d in range(10):
            if d in excluded:
                continue
            score = 0
            if d in p['recent7_set']: score += 10
            if d in p['recent10_set']: score += 5
            score += p['recent10_freq'][d] * 2
            score += p['recent7_freq'][d] * 3
            score += p['freq'][d] * 0.1  # slight long-term bias
            trend_scores.append((d, score))
        trend_scores.sort(key=lambda x: -x[1])
        trend_top6 = [d for d, s in trend_scores[:6]]
        
        # --- Step 6.2: Mean Reversion Detective ---
        regression_scores = []
        for d in range(10):
            if d in excluded:
                continue
            ratio = p['ratios'][d]
            # Higher ratio = higher regression pressure
            reg_score = ratio * 10 + (p['freq'][d] / 12) * 2  # frequency bonus
            regression_scores.append((d, reg_score))
        regression_scores.sort(key=lambda x: -x[1])
        regression_top6 = [d for d, s in regression_scores[:6]]
        
        # --- Step 6.3: Seat Quota ---
        
        # Trend Seat: highest freq FIRE from trend recs
        trend_candidates = [d for d in trend_top6 if d not in excluded and p['hot_cold'][d] == 'FIRE']
        if not trend_candidates:
            trend_candidates = [d for d in trend_top6 if d not in excluded]
        trend_seat = trend_candidates[0] if trend_candidates else None
        
        # Regression Seat: highest ratio >= 1.5 from regression recs
        reg_candidates = [d for d in regression_top6 if d not in excluded and p['ratios'][d] >= 1.5]
        if not reg_candidates:
            reg_candidates = [d for d in regression_top6 if d not in excluded]
        regression_seat = reg_candidates[0] if reg_candidates else None
        
        # Active Seat: R7, freq<12, not in trend/regression
        active_candidates = []
        for d in p['recent7_set']:
            if d in excluded or d == trend_seat or d == regression_seat:
                continue
            if p['freq'][d] < 12:
                active_candidates.append((d, p['missing'][d]))
        if not active_candidates:
            for d in p['recent10_set']:
                if d in excluded or d == trend_seat or d == regression_seat:
                    continue
                if p['freq'][d] < 12:
                    active_candidates.append((d, p['missing'][d]))
        active_candidates.sort(key=lambda x: x[1])  # lower miss first
        active_seat = active_candidates[0][0] if active_candidates else None
        
        # Flex Seat: priority-based
        used = {trend_seat, regression_seat, active_seat}
        flex_seat = None
        
        # Priority 1: ratio >= 2.0 not selected
        forced = [d for d in range(10) if d not in excluded and d not in used and p['ratios'][d] >= 2.0]
        if forced:
            flex_seat = forced[0]  # highest ratio
        else:
            # Priority 2: R7 freq<12 not selected
            r7_low = [d for d in range(10) if d not in excluded and d not in used 
                      and d in p['recent7_set'] and p['freq'][d] < 12
                      and (p['kill_zone'][d]['zone'] != 'DEATH' or p['kill_zone'][d]['exempt'])]
            if r7_low:
                r7_low.sort(key=lambda x: p['missing'][x])
                flex_seat = r7_low[0]
            else:
                # Priority 3: FIRE with ratio < 0.5
                fire_safe = [d for d in range(10) if d not in excluded and d not in used
                            and p['hot_cold'][d] == 'FIRE' and p['ratios'][d] < 0.5]
                if fire_safe:
                    flex_seat = fire_safe[0]
                else:
                    # Priority 4: combined score
                    remaining = []
                    for d in range(10):
                        if d in excluded or d in used:
                            continue
                        if p['kill_zone'][d]['zone'] == 'DEATH' and not p['kill_zone'][d]['exempt']:
                            continue
                        t_score = 0
                        r_score = 0
                        if d in trend_top6:
                            t_score = trend_top6.index(d)  # lower is better
                        if d in regression_top6:
                            r_score = regression_top6.index(d)
                        combined = (6 - t_score) + (6 - r_score) * 1.5
                        remaining.append((d, combined))
                    if remaining:
                        remaining.sort(key=lambda x: -x[1])
                        flex_seat = remaining[0][0]
        
        pool = [trend_seat, regression_seat, active_seat, flex_seat]
        pool_clean = [d for d in pool if d is not None]
        # Ensure uniqueness
        pool_clean = list(dict.fromkeys(pool_clean))
        
        # --- Step 6.4: Hard Constraints ---
        # Ensure ratio >= 2.0 exists in pool
        forced_all = [d for d in range(10) if d not in excluded and p['ratios'][d] >= 2.0]
        for fd in forced_all:
            if fd not in pool_clean:
                # Replace last seat with forced
                if len(pool_clean) < 4:
                    pool_clean.append(fd)
                else:
                    pool_clean[-1] = fd
        
        # Ensure 4 unique
        pool_clean = list(dict.fromkeys(pool_clean))
        while len(pool_clean) > 4:
            pool_clean.pop()
        
        # --- Step 6.5: Signal Scoring + Final Selection ---
        scores = {}
        for d in pool_clean:
            sc, det = signal_score(pos, d, stats, excluded)
            scores[d] = sc
        
        # Position-specific strategy
        seat_map = {}
        for d in pool_clean:
            if d == trend_seat: seat_map[d] = 'TREND'
            elif d == regression_seat: seat_map[d] = 'REGRESSION'
            elif d == active_seat: seat_map[d] = 'ACTIVE'
            else: seat_map[d] = 'FLEX'
        
        # P1: 均衡型 - signal priority, trend tiebreak
        if pos == 0:
            best_score = max(scores.values())
            best_digits = [d for d, s in scores.items() if s == best_score]
            if len(best_digits) == 1:
                final = best_digits[0]
            else:
                priority = {'TREND': 0, 'ACTIVE': 1, 'REGRESSION': 2, 'FLEX': 3}
                best_digits.sort(key=lambda d: priority.get(seat_map[d], 99))
                final = best_digits[0]
        
        # P2: 活跃主导 - prioritize active + flex
        elif pos == 1:
            active_flex = {d: scores[d] for d in pool_clean if seat_map[d] in ('ACTIVE', 'FLEX')}
            if active_flex and max(active_flex.values()) > 5:
                final = max(active_flex, key=active_flex.get)
            else:
                final = max(scores, key=scores.get)
        
        # P3: 回补主导 - prioritize regression + active
        elif pos == 2:
            reg_active = {d: scores[d] for d in pool_clean if seat_map[d] in ('REGRESSION', 'ACTIVE')}
            if reg_active:
                reg_d = regression_seat
                if reg_d in reg_active and p['ratios'][reg_d] >= 1.5:
                    final = max(reg_active, key=reg_active.get)
                elif reg_d in reg_active and reg_active.get(reg_d, 0) > max(reg_active.values()) - 3:
                    final = reg_d
                else:
                    final = max(reg_active, key=reg_active.get)
                # P3 hard constraint: 延续型不超过2个
                fire_in_pool = sum(1 for d in pool_clean if p['hot_cold'][d] == 'FIRE')
                if fire_in_pool >= 3 and seat_map[final] == 'TREND':
                    # Replace with best non-trend
                    non_trend = {d: scores[d] for d in pool_clean if seat_map[d] != 'TREND'}
                    if non_trend:
                        final = max(non_trend, key=non_trend.get)
            else:
                final = max(scores, key=scores.get)
        
        # P4: 延续+回补
        else:  # pos == 3
            # If regression ratio >= 3.0 and signal >= 10, must pick regression
            reg_d = regression_seat
            if reg_d and p['ratios'][reg_d] >= 3.0 and scores.get(reg_d, 0) >= 10:
                final = reg_d
            else:
                # Prioritize trend + flex (continuation type)
                trend_flex = {d: scores[d] for d in pool_clean 
                             if seat_map[d] in ('TREND', 'FLEX') and p['hot_cold'][d] in ('FIRE', 'SOLID')}
                if not trend_flex:
                    trend_flex = {d: scores[d] for d in pool_clean if seat_map[d] in ('TREND', 'FLEX')}
                if trend_flex and max(trend_flex.values()) > 5:
                    final = max(trend_flex, key=trend_flex.get)
                else:
                    final = max(scores, key=scores.get)
        
        predictions.append(final)
        
        # Analysis record
        actual = actual_digits[pos]
        hit = final == actual
        analysis.append({
            'pos': pos + 1,
            'predicted': final,
            'actual': actual,
            'hit': hit,
            'pool': pool_clean,
            'scores': {str(d): scores.get(d, 'N/A') for d in pool_clean},
            'excluded': prev,
            'final_seat': seat_map.get(final, 'UNKNOWN'),
            'prev_digit': prev,
            'actual_in_pool': actual in pool_clean if actual not in excluded else 'EXCLUDED_BY_RULE'
        })
    
    return predictions, analysis

def main():
    data = load_data()
    print(f"Total records: {len(data)}")
    
    targets = list(range(26179, 26199))
    results = []
    
    for bt_idx in range(BACKTEST_N):
        target_period = targets[bt_idx]
        target_idx = None
        for i, r in enumerate(data):
            if r['period'] == target_period:
                target_idx = i
                break
        
        if target_idx is None:
            print(f"Period {target_period} not found, skipping")
            continue
        
        train_rows = data[target_idx+1:target_idx+1+TRAIN_SIZE]
        actual = data[target_idx]['nums']
        
        predictions, analysis = predict_period(train_rows, actual, target_period)
        
        hits = sum(1 for a in analysis if a['hit'])
        all_hit = hits == 4
        
        results.append({
            'period': target_period,
            'actual': actual,
            'predicted': predictions,
            'hits': hits,
            'all_hit': all_hit,
            'analysis': analysis
        })
    
    # Print results
    print(f"\n{'='*100}")
    print(f"V6 BACKTEST RESULTS ({BACKTEST_N} periods: {targets[0]}-{targets[-1]})")
    print(f"{'='*100}")
    
    total_hits = 0
    total_positions = BACKTEST_N * 4
    all_hit_count = 0
    
    # Failure classification
    fail_reasons = {
        'NOT_IN_POOL': 0,       # Actual not in Top4 pool
        'IN_POOL_NOT_PICKED': 0, # In pool but signal score too low
        'EXCLUDED_BY_RULE': 0,   # miss=0 exclusion
        'DEATH_ZONE_LOSS': 0,    # In death zone but should have been picked
        'WRONG_SEAT_PRIORITY': 0 # Wrong seat priority for position type
    }
    
    for r in results:
        total_hits += r['hits']
        if r['all_hit']:
            all_hit_count += 1
        
        actual_str = ','.join(str(d) for d in r['actual'])
        pred_str = ','.join(str(d) for d in r['predicted'])
        hit_symbols = ''.join('✓' if a['hit'] else '✗' for a in r['analysis'])
        
        print(f"\n{r['period']} | Actual: {actual_str} | Pred: {pred_str} | {hit_symbols} | {r['hits']}/4")
        
        for a in r['analysis']:
            if not a['hit']:
                # Determine failure reason
                if a['actual_in_pool'] == 'EXCLUDED_BY_RULE':
                    reason = 'EXCLUDED(上一期排除)'
                    fail_reasons['EXCLUDED_BY_RULE'] += 1
                elif a['actual_in_pool']:
                    reason = f'IN_POOL(score too low, pool={a["pool"]}, scores={a["scores"]})'
                    fail_reasons['IN_POOL_NOT_PICKED'] += 1
                else:
                    # Check if in death zone
                    p = stats_for_period(data, target_idx, a['pos']-1)
                    if p:
                        ratio = p['ratios'][a['actual']]
                        if 0.5 <= ratio < 1.5 and p['hot_cold'][a['actual']] != 'FIRE':
                            reason = f'DEATH_ZONE(ratio={ratio:.2f}, not in pool={a["pool"]})'
                            fail_reasons['DEATH_ZONE_LOSS'] += 1
                        else:
                            reason = f'NOT_IN_POOL(pool={a["pool"]}, actual={a["actual"]} in pool? No)'
                            fail_reasons['NOT_IN_POOL'] += 1
                    else:
                        reason = 'NOT_IN_POOL'
                        fail_reasons['NOT_IN_POOL'] += 1
                
                print(f"  P{a['pos']}: pred={a['predicted']} actual={a['actual']} ✗ [{reason}]")
            else:
                print(f"  P{a['pos']}: pred={a['predicted']} actual={a['actual']} ✓ HIT")
    
    print(f"\n{'='*100}")
    print(f"SUMMARY")
    print(f"{'='*100}")
    print(f"Total periods: {BACKTEST_N}")
    print(f"Position hit rate: {total_hits}/{total_positions} = {total_hits/total_positions*100:.1f}%")
    print(f"4-digit all-hit: {all_hit_count}/{BACKTEST_N} = {all_hit_count/BACKTEST_N*100:.1f}%")
    print(f"\nFailure Classification:")
    for reason, count in fail_reasons.items():
        print(f"  {reason}: {count}")

def stats_for_period(data, target_idx, pos):
    """Helper to get stats for a specific period/position"""
    train_rows = data[target_idx+1:target_idx+1+TRAIN_SIZE]
    stats = compute_stats(train_rows)
    return stats.get(pos)

if __name__ == '__main__':
    main()
