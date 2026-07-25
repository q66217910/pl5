#!/usr/bin/env python3
"""
排列五 v9 回测 — 最小约束 + 纯频率计数

v8问题：硬约束（和值+奇偶+大小）过滤了太多正确组合，pool=10时in_pool_filtered=299
v9策略：只保留和值硬约束（7-37），不做奇偶比/大小比硬过滤，纯频率计数
"""

import os, sys, csv, json, math
from collections import Counter, defaultdict
from itertools import product
import numpy as np

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
DATA_DIR = os.path.join(SCRIPT_DIR, "..", "data")
DEFAULT_DATA = os.path.join(DATA_DIR, "pl5_history.csv")
OUTPUT_DIR = os.path.join(DATA_DIR, "analysis")


def load_data(csv_path):
    if not os.path.exists(csv_path): sys.exit(1)
    results = []
    with open(csv_path, encoding="utf-8-sig") as f:
        for row in csv.DictReader(f):
            results.append({"期号": row["期号"], "号码": [int(row[f"号码{i}"]) for i in range(1,6)]})
    results.reverse()
    return results


def compute_scores(history, pos):
    total = len(history)
    if total == 0: return {n:0.0 for n in range(10)}
    freq_counter = Counter()
    intervals = defaultdict(list); last_seen = {}
    for i, row in enumerate(history):
        num = row["号码"][pos]; freq_counter[num] += 1
        if num in last_seen: intervals[num].append(i - last_seen[num])
        last_seen[num] = i

    freq_scores = {n: freq_counter.get(n,0)/total for n in range(10)}
    decay = 0.92; recency_scores = {}
    for n in range(10):
        score = 0.0; weight = 1.0; total_weight = 0.0
        for row in reversed(history[-30:]):
            total_weight += weight
            if row["号码"][pos] == n: score += weight
            weight *= decay
        recency_scores[n] = score/total_weight if total_weight>0 else 0

    missing = {}
    for n in range(10):
        gap = 0
        for row in reversed(history):
            if row["号码"][pos] == n: break
            gap += 1
        missing[n] = gap

    missing_vals = list(missing.values())
    mean_miss = np.mean(missing_vals); std_miss = np.std(missing_vals) or 1
    missing_scores = {n: 1.0/(1.0+math.exp(-(missing[n]-mean_miss)/std_miss)) for n in range(10)}

    cycle_scores = {}
    for n in range(10):
        if intervals[n]:
            avg = np.mean(intervals[n])
            cycle_scores[n] = min(missing[n]/avg/3.0, 1.0) if avg>0 else 0.0
        else: cycle_scores[n] = 0.5

    warm_bonus = {n: missing[n]/20.0 if 6<=missing[n]<=20 else 0.0 for n in range(10)}
    freq30 = Counter()
    for row in history[-30:]: freq30[row["号码"][pos]] += 1

    w = (0.20, 0.30, 0.25, 0.15, 0.10)
    final = {}
    for n in range(10):
        s = (w[0]*freq_scores[n] + w[1]*recency_scores[n] + w[2]*missing_scores[n] +
             w[3]*cycle_scores[n] + w[4]*warm_bonus[n])
        if missing[n]==0:
            f30 = freq30.get(n,0)
            if f30>=4: s*=1.0
            elif f30==3: s*=0.85
            else: s*=0.70
        final[n] = s
    return final


def select_v9(history, pool_size=9):
    prev_nums = history[-1]["号码"] if history else None

    # step 1: top-N per position
    per_pos = []
    for pos in range(5):
        scores = compute_scores(history, pos)
        ranked = sorted(range(10), key=lambda n: scores[n], reverse=True)
        per_pos.append(ranked[:pool_size])

    # step 2: all combos, MINIMAL filter (only sum)
    all_combos = list(product(*per_pos))
    surviving = [c for c in all_combos if 7 <= sum(c) <= 37]

    if not surviving:
        preds = [per_pos[p][:4] for p in range(5)]
        return preds, {"surviving": 0, "total": len(all_combos), "fallback": True}

    # step 3: pure frequency count
    preds = []
    for pos in range(5):
        counter = Counter()
        for combo in surviving: counter[combo[pos]] += 1
        ranked = sorted(counter.keys(), key=lambda n: counter[n], reverse=True)
        preds.append(ranked[:4])

    debug = {
        "surviving": len(surviving),
        "total": len(all_combos),
        "rate": round(len(surviving)/len(all_combos)*100, 2) if all_combos else 0,
        "fallback": False,
    }
    return preds, debug


def run_v9(data, n_periods=100, pool_size=9):
    total = len(data)
    start = max(total - n_periods, 300)

    r = {
        "pool": pool_size, "periods": 0,
        "first4_hit_periods": [], "first4_hit": 0, "first4_rate": 0.0,
        "per_pos_hits": [0]*5, "hit_dist": {i:0 for i in range(6)},
        "miss_reasons": defaultdict(int),
        "avg_survival": 0.0, "fallbacks": 0,
    }

    for i, target in enumerate(data[start:]):
        history = data[:start+i]
        actual = target["号码"]; period = target["期号"]
        preds, debug = select_v9(history, pool_size)
        r["avg_survival"] += debug["rate"]
        if debug["fallback"]: r["fallbacks"] += 1

        hit_count = 0
        for pos in range(5):
            if actual[pos] in preds[pos]:
                r["per_pos_hits"][pos] += 1; hit_count += 1
            else:
                scores = compute_scores(history, pos)
                ranked = sorted(range(10), key=lambda n: scores[n], reverse=True)
                rank = ranked.index(actual[pos]) + 1
                in_pool = actual[pos] in ranked[:pool_size]
                if not in_pool: r["miss_reasons"]["not_in_pool"] += 1
                else: r["miss_reasons"]["in_pool_low_freq"] += 1

        r["hit_dist"][hit_count] += 1
        r["periods"] += 1

        if all(actual[p] in preds[p] for p in range(4)):
            r["first4_hit"] += 1
            r["first4_hit_periods"].append(period)

    if r["periods"] > 0:
        r["first4_rate"] = round(r["first4_hit"]/r["periods"]*100, 2)
        r["per_pos_rates"] = [round(r["per_pos_hits"][p]/r["periods"]*100, 2) for p in range(5)]
        r["avg_hits"] = round(sum(i*r["hit_dist"][i] for i in range(6))/r["periods"], 2)
        r["avg_survival"] = round(r["avg_survival"]/r["periods"], 2)
    return r


def print_report(r):
    print(f"\n{'='*70}")
    print(f"  v9 回测 (pool={r['pool']}, 仅和值约束) | {r['periods']}期")
    print(f"{'='*70}")
    print(f"\n  存活率: {r['avg_survival']}% | 回退: {r['fallbacks']}")

    for p in range(5):
        marker = " <<<" if p==4 else ""
        print(f"  第{p+1}位: {r['per_pos_rates'][p]:5.1f}%{marker}")
    print(f"  前4均值: {np.mean(r['per_pos_rates'][:4]):5.1f}%")

    print(f"\n  >> 前四位全中: {r['first4_hit']}/{r['periods']} = {r['first4_rate']}%")
    print(f"  >> 平均命中: {r['avg_hits']}/5")

    dist_parts = [f"{r['hit_dist'][i]:3d}" for i in range(6)]
    print(f"  命中分布: {' '.join(dist_parts)}")

    if r["first4_hit_periods"]:
        print(f"  前四位全中: {', '.join(r['first4_hit_periods'])}")

    print(f"  失手原因: not_in_pool={r['miss_reasons'].get('not_in_pool',0)}, "
          f"in_pool_low_freq={r['miss_reasons'].get('in_pool_low_freq',0)}")


def main():
    csv_path = sys.argv[1] if len(sys.argv) > 1 else DEFAULT_DATA
    n = int(sys.argv[2]) if len(sys.argv) > 2 else 100
    pool = int(sys.argv[3]) if len(sys.argv) > 3 else 9

    data = load_data(csv_path)
    if n > len(data) - 300: n = len(data) - 300

    r = run_v9(data, n, pool)
    print_report(r)

    os.makedirs(OUTPUT_DIR, exist_ok=True)
    r["miss_reasons"] = dict(r["miss_reasons"])
    path = os.path.join(OUTPUT_DIR, f"backtest_v9_pool{pool}_results.json")
    with open(path, "w", encoding="utf-8") as f:
        json.dump(r, f, ensure_ascii=False, indent=2, default=str)
    print(f"\n[JSON] {path}")


if __name__ == "__main__":
    main()
