#!/usr/bin/env python3
"""
排列五 回测脚本 — 静态组合预测 + 滚动历史频率预测

核心发现（v4-v9 演变结论）：
- 排列五每位置 10 个数字均匀分布（~10%），自相关为零
- 唯一可利用的信号是跨位置和值约束（理论范围 0-45，实际 99% 在 7-37）
- 当候选池=10 时，所有评分方法退化为静态预测（每期相同）
- 组合频率静态预测: 所有 sum 7-37 组合中出现最多的数字 → {4,3,5,2}
- 历史频率静态预测: 实际历史开奖中出现最多的数字
- 前四位全中率天花板: ~3-6%（平均 ~4%），约为独立随机基线 2.56% 的 1.5-2 倍

使用方法:
  python backtest_v9.py           # 100 期回测（最近）
  python backtest_v9.py 300       # 300 期回测
  python backtest_v9.py 100 all   # 全窗口扫描（每 100 期）
"""

import os, sys, csv, json
from collections import Counter

import numpy as np

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
DATA_DIR = os.path.join(SCRIPT_DIR, "..", "data")
DEFAULT_DATA = os.path.join(DATA_DIR, "pl5_history.csv")
OUTPUT_DIR = os.path.join(DATA_DIR, "analysis")

# ── 静态组合预测 ──────────────────────────────────────────────────
# 在所有 sum 7-37 的 98746 个组合中，出现频率最高的 4 个数字
# 所有位置对称，所以 P1-P5 相同
STATIC_COMBO_TOP4 = [4, 3, 5, 2]   # 频率: 4=9970, 3=9960, 5=9960, 2=9929


def load_data(csv_path: str) -> list:
    if not os.path.exists(csv_path):
        print(f"数据文件不存在: {csv_path}")
        sys.exit(1)
    results = []
    with open(csv_path, encoding="utf-8-sig") as f:
        for row in csv.DictReader(f):
            results.append({
                "期号": row["期号"],
                "号码": [int(row[f"号码{i}"]) for i in range(1, 6)],
            })
    results.reverse()
    return results


def static_combo_predict(history: list) -> list:
    """静态组合预测：始终返回 {4,3,5,2}"""
    return [STATIC_COMBO_TOP4[:] for _ in range(5)]


def static_freq_predict(history: list) -> list:
    """静态历史频率预测：返回历史上出现频率最高的 4 个数字"""
    if len(history) < 10:
        return [STATIC_COMBO_TOP4[:] for _ in range(5)]
    preds = []
    for pos in range(5):
        counter = Counter()
        for row in history:
            counter[row["号码"][pos]] += 1
        ranked = [d for d, _ in counter.most_common(4)]
        preds.append(ranked)
    return preds


def backtest(data: list, predict_fn, n_periods: int = 100, start_offset: int = 0) -> dict:
    """滚动回测"""
    total = len(data)
    start = max(total - n_periods - start_offset, 100)
    end = start + n_periods

    r = {
        "periods": 0, "first4_hit": 0, "first4_hit_periods": [],
        "all5_hit": 0, "per_pos_hits": [0]*5, "hit_dist": {i:0 for i in range(6)},
    }

    for i in range(start, min(end, total)):
        history = data[:i]
        actual = data[i]["号码"]
        period = data[i]["期号"]
        preds = predict_fn(history)

        hit_count = 0
        for pos in range(5):
            if actual[pos] in preds[pos]:
                r["per_pos_hits"][pos] += 1
                hit_count += 1

        r["hit_dist"][hit_count] += 1
        r["periods"] += 1

        if all(actual[p] in preds[p] for p in range(4)):
            r["first4_hit"] += 1
            r["first4_hit_periods"].append(period)
        if all(actual[p] in preds[p] for p in range(5)):
            r["all5_hit"] += 1

    if r["periods"] > 0:
        r["first4_rate"] = round(r["first4_hit"]/r["periods"]*100, 2)
        r["all5_rate"] = round(r["all5_hit"]/r["periods"]*100, 2)
        r["per_pos_rates"] = [round(r["per_pos_hits"][p]/r["periods"]*100, 2) for p in range(5)]
        r["avg_hits"] = round(sum(i*r["hit_dist"][i] for i in range(6))/r["periods"], 2)

    return r


def print_report(r: dict, name: str):
    print(f"\n{'='*65}")
    print(f"  {name} | {r['periods']} 期")
    print(f"{'='*65}")
    for p in range(5):
        print(f"  第{p+1}位: {r['per_pos_rates'][p]:5.1f}%")
    print(f"  前4均值: {np.mean(r['per_pos_rates'][:4]):5.1f}%")
    print(f"  >> 前四位全中: {r['first4_hit']}/{r['periods']} = {r['first4_rate']}%")
    print(f"  >> 五位全中:   {r['all5_hit']}/{r['periods']} = {r['all5_rate']}%")
    print(f"  >> 平均命中: {r['avg_hits']}/5")
    dist = ' '.join(f"{r['hit_dist'][i]:3d}" for i in range(6))
    print(f"  命中分布: {dist}")


def main():
    if len(sys.argv) > 1 and sys.argv[1] in ("-h", "--help"):
        print(__doc__)
        return

    n = int(sys.argv[1]) if len(sys.argv) > 1 else 100
    scan = len(sys.argv) > 2 and sys.argv[2] == "all"
    data = load_data(DEFAULT_DATA)
    total = len(data)
    n = min(n, total - 100)

    if scan:
        print(f"\n全窗口扫描 (窗口={n}期)")
        print(f"{'='*65}")
        print(f"{'窗口期号':<18} {'组合First4':>9} {'频率First4':>9} {'组合AvgHit':>10}")
        print(f"{'-'*50}")

        combo_results = []
        freq_results = []

        for offset in range(0, min(total - n, 1500), n):
            win_start = total - n - offset
            if win_start < 100:
                break
            r_combo = backtest(data, static_combo_predict, n, offset)
            r_freq = backtest(data, static_freq_predict, n, offset)

            label = f"{data[win_start]['期号']}-{data[min(win_start+n-1, total-1)]['期号']}"
            if offset == 0:
                label += " *"
            print(f"{label:<18} {r_combo['first4_rate']:7.1f}% {r_freq['first4_rate']:7.1f}% {r_combo['avg_hits']:9.2f}")

            combo_results.append(r_combo)
            freq_results.append(r_freq)

        # Summary
        avg_c = np.mean([r['first4_rate'] for r in combo_results])
        avg_f = np.mean([r['first4_rate'] for r in freq_results])
        print(f"\n组合静态均值: {avg_c:.1f}% | 频率静态均值: {avg_f:.1f}%")
        print(f"独立随机基线: 2.56% (0.4^4)")
        print(f"组合/随机: {avg_c/2.56:.1f}x | 频率/随机: {avg_f/2.56:.1f}x")
    else:
        r_combo = backtest(data, static_combo_predict, n)
        r_freq = backtest(data, static_freq_predict, n)

        print(f"\n数据: {data[0]['期号']} - {data[-1]['期号']} (共 {total} 期)")
        print(f"\n静态组合预测: 始终 [4,3,5,2] x5 (基于 sum 7-37 组合频率)")
        print_report(r_combo, "组合静态预测")

        print(f"\n静态频率预测: 每期用历史频率 top-4")
        print_report(r_freq, "频率静态预测")

        print(f"\n  独立随机基线 (4/10): 每位置 40%, 前四位全中 2.56%, 平均命中 2.00")

    # Save
    os.makedirs(OUTPUT_DIR, exist_ok=True)
    path = os.path.join(OUTPUT_DIR, "backtest_v9_pool10_results.json")
    with open(path, "w", encoding="utf-8") as f:
        r_combo["name"] = "static_combo"
        r_freq["name"] = "static_freq"
        json.dump({"combo": r_combo, "freq": r_freq}, f, ensure_ascii=False, indent=2, default=str)
    print(f"\n[JSON] {path}")


if __name__ == "__main__":
    main()
