#!/usr/bin/env python3
"""
排列五 v7 回测脚本（候选池扩展 + 软约束评分）

v6 → v7 核心优化：
1. 候选池从 top-6 扩展到 top-7（7^5=16807 组合）
   目标：捕获 v6 中 193 次"不在候选池"的失手
2. 约束从硬过滤改为软评分（不再丢弃任何组合）
   目标：保留 v6 中 97 次"在池中被过滤"的正确号码
3. 按组合一致性得分加权统计每位置数字频率
"""

import os
import sys
import csv
import json
import math
from collections import Counter, defaultdict
from itertools import product

import numpy as np

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
DATA_DIR = os.path.join(SCRIPT_DIR, "..", "data")
DEFAULT_DATA = os.path.join(DATA_DIR, "pl5_history.csv")
OUTPUT_DIR = os.path.join(DATA_DIR, "analysis")

LARGE_DIGITS = {5, 6, 7, 8, 9}
SMALL_DIGITS = {0, 1, 2, 3, 4}
ODD_DIGITS = {1, 3, 5, 7, 9}
EVEN_DIGITS = {0, 2, 4, 6, 8}


def load_data(csv_path):
    if not os.path.exists(csv_path):
        print(f"error: {csv_path}"); sys.exit(1)
    results = []
    with open(csv_path, "r", encoding="utf-8-sig") as f:
        for row in csv.DictReader(f):
            results.append({
                "期号": row["期号"],
                "号码": [int(row[f"号码{i}"]) for i in range(1, 6)],
            })
    results.reverse()
    return results


def compute_scores(history, pos):
    total = len(history)
    if total == 0:
        return {n: 0.0 for n in range(10)}

    freq_counter = Counter()
    intervals = defaultdict(list)
    last_seen = {}
    for i, row in enumerate(history):
        num = row["号码"][pos]
        freq_counter[num] += 1
        if num in last_seen:
            intervals[num].append(i - last_seen[num])
        last_seen[num] = i

    freq_scores = {n: freq_counter.get(n, 0) / total for n in range(10)}

    decay = 0.92
    recency_scores = {}
    for n in range(10):
        score = 0.0; weight = 1.0; total_weight = 0.0
        recent = history[-30:]
        for row in reversed(recent):
            total_weight += weight
            if row["号码"][pos] == n:
                score += weight
            weight *= decay
        recency_scores[n] = score / total_weight if total_weight > 0 else 0

    missing = {}
    for n in range(10):
        gap = 0
        for row in reversed(history):
            if row["号码"][pos] == n:
                break
            gap += 1
        missing[n] = gap

    missing_vals = list(missing.values())
    mean_miss = np.mean(missing_vals)
    std_miss = np.std(missing_vals) if np.std(missing_vals) > 0 else 1

    missing_scores = {}
    for n in range(10):
        z = (missing[n] - mean_miss) / std_miss
        missing_scores[n] = 1.0 / (1.0 + math.exp(-z))

    cycle_scores = {}
    for n in range(10):
        if intervals[n]:
            avg_interval = np.mean(intervals[n])
            cycle_scores[n] = min(missing[n] / avg_interval / 3.0, 1.0) if avg_interval > 0 else 0.0
        else:
            cycle_scores[n] = 0.5

    warm_bonus_scores = {}
    for n in range(10):
        warm_bonus_scores[n] = missing[n] / 20.0 if 6 <= missing[n] <= 20 else 0.0

    freq30_counter = Counter()
    recent30 = history[-30:] if len(history) >= 30 else history
    for row in recent30:
        freq30_counter[row["号码"][pos]] += 1

    w_freq, w_recency, w_missing, w_cycle, w_warm = 0.20, 0.30, 0.25, 0.15, 0.10
    final_scores = {}
    for n in range(10):
        score = (w_freq * freq_scores[n] + w_recency * recency_scores[n] +
                 w_missing * missing_scores[n] + w_cycle * cycle_scores[n] +
                 w_warm * warm_bonus_scores[n])
        if missing[n] == 0:
            f30 = freq30_counter.get(n, 0)
            if f30 >= 4: score *= 1.00
            elif f30 == 3: score *= 0.85
            else: score *= 0.70
        final_scores[n] = score
    return final_scores


def compute_omission(history, pos):
    missing = {}
    for n in range(10):
        gap = 0
        for row in reversed(history):
            if row["号码"][pos] == n: break
            gap += 1
        missing[n] = gap
    return missing


def compute_freq_30(history, pos):
    recent = history[-30:] if len(history) >= 30 else history
    counter = Counter()
    for row in recent:
        counter[row["号码"][pos]] += 1
    return {n: counter.get(n, 0) for n in range(10)}


# ============================================================
# v7: 软约束评分（不再硬过滤）
# ============================================================

def combo_coherence_score(combo, prev_nums=None):
    """
    给一个5位组合打分：0-1之间，越接近1越"合理"。
    不丢弃任何组合，只是降权不合理的。
    """
    scores = []

    # 1. 和值得分：高斯分布，中心22.5，sigma=6.4
    s = sum(combo)
    sum_score = math.exp(-((s - 22.5) ** 2) / (2 * 6.4 ** 2))

    # 2. 奇偶比得分：偏好3:2和2:3，惩罚极端
    odd_count = sum(1 for x in combo if x in ODD_DIGITS)
    if odd_count == 2 or odd_count == 3:
        oe_score = 1.0
    elif odd_count == 1 or odd_count == 4:
        oe_score = 0.6
    else:  # 0 or 5
        oe_score = 0.1

    # 3. 大小比得分：同上
    big_count = sum(1 for x in combo if x in LARGE_DIGITS)
    if big_count == 2 or big_count == 3:
        bs_score = 1.0
    elif big_count == 1 or big_count == 4:
        bs_score = 0.6
    else:
        bs_score = 0.1

    # 4. 重号得分：偏好1-2个重号
    if prev_nums:
        repeat_count = sum(1 for i in range(5) if combo[i] == prev_nums[i])
        if repeat_count == 1 or repeat_count == 2:
            rep_score = 1.0
        elif repeat_count == 0 or repeat_count == 3:
            rep_score = 0.5
        else:
            rep_score = 0.2
    else:
        rep_score = 1.0

    # 5. 跨度得分：常见跨度5-9
    span = max(combo) - min(combo)
    if 5 <= span <= 9:
        span_score = 1.0
    elif 3 <= span <= 4:
        span_score = 0.6
    else:
        span_score = 0.3

    # 加权综合
    total = (0.35 * sum_score + 0.20 * oe_score + 0.20 * bs_score +
             0.15 * rep_score + 0.10 * span_score)
    return total


# ============================================================
# v7 选号核心
# ============================================================

def select_v7_candidates(history, pool_size=7):
    prev_nums = history[-1]["号码"] if history else None

    # Step 1: 每个位置取 top-pool_size 候选
    per_pos_candidates = []
    for pos in range(5):
        scores = compute_scores(history, pos)
        ranked = sorted(range(10), key=lambda n: scores[n], reverse=True)
        per_pos_candidates.append(ranked[:pool_size])

    # Step 2: 生成所有组合，计算软约束得分
    all_combos = list(product(*per_pos_candidates))  # 7^5 = 16807

    # Step 3: 加权统计每位置频率
    per_pos_weighted_freq = [defaultdict(float) for _ in range(5)]
    total_weight = 0.0

    for combo in all_combos:
        weight = combo_coherence_score(combo, prev_nums)
        total_weight += weight
        for pos in range(5):
            per_pos_weighted_freq[pos][combo[pos]] += weight

    # Step 4: 按加权频率排序取 top-4
    preds = []
    for pos in range(5):
        ranked = sorted(per_pos_weighted_freq[pos].keys(),
                        key=lambda n: per_pos_weighted_freq[pos][n], reverse=True)
        preds.append(ranked[:4])

    # 调试信息
    # 也计算硬过滤存活数（用于对比）
    hard_surviving = 0
    for combo in all_combos:
        s = sum(combo)
        if s < 9 or s > 35: continue
        odd_count = sum(1 for x in combo if x in ODD_DIGITS)
        if odd_count == 0 or odd_count == 5: continue
        big_count = sum(1 for x in combo if x in LARGE_DIGITS)
        if big_count == 0 or big_count == 5: continue
        hard_surviving += 1

    debug = {
        "pool_size": pool_size,
        "total_combos": len(all_combos),
        "hard_surviving": hard_surviving,
        "hard_survival_rate": round(hard_surviving / len(all_combos) * 100, 2),
        "avg_weight": round(total_weight / len(all_combos), 4) if all_combos else 0,
    }
    return preds, debug


# ============================================================
# 回测引擎
# ============================================================

def run_v7_backtest(data, n_periods=100, pool_size=7):
    total_periods = len(data)
    start_idx = max(total_periods - n_periods, 300)

    results = {
        "回测期数": 0,
        "候选池大小": pool_size,
        "前四位全中期数": [],
        "前四位全中次数": 0,
        "前四位全中率": 0.0,
        "每位置命中次数": [0, 0, 0, 0, 0],
        "命中分布": {i: 0 for i in range(6)},
        "每期详情": [],
        "约束统计": {"平均权重": 0.0, "平均硬存活率": 0.0},
        "失手原因统计": defaultdict(int),
    }

    backtest_periods = data[start_idx:]
    total_avg_weight = 0.0
    total_hard_rate = 0.0

    for i, target_row in enumerate(backtest_periods):
        history = data[:start_idx + i]
        actual = target_row["号码"]
        period = target_row["期号"]

        preds, debug = select_v7_candidates(history, pool_size)
        total_avg_weight += debug["avg_weight"]
        total_hard_rate += debug["hard_survival_rate"]

        hit_count = 0
        hit_positions = []
        miss_positions = []
        miss_details = []

        for pos in range(5):
            if actual[pos] in preds[pos]:
                results["每位置命中次数"][pos] += 1
                hit_count += 1
                hit_positions.append(pos + 1)
            else:
                miss_positions.append(pos + 1)
                omission = compute_omission(history, pos)
                act_omission = omission[actual[pos]]
                freq30 = compute_freq_30(history, pos)
                act_freq30 = freq30[actual[pos]]
                scores = compute_scores(history, pos)
                ranked = sorted(range(10), key=lambda n: scores[n], reverse=True)
                score_rank = ranked.index(actual[pos]) + 1
                in_pool = actual[pos] in ranked[:pool_size]

                if not in_pool:
                    reason = f"不在top{pool_size}候选池(综合#{score_rank})"
                    results["失手原因统计"][f"不在top{pool_size}池"] += 1
                else:
                    # 在候选池但被软约束降权
                    reason = f"在top{pool_size}池但权重不足(综合#{score_rank})"
                    results["失手原因统计"]["在池但权重不足"] += 1

                miss_details.append({
                    "位置": pos + 1,
                    "实际号码": actual[pos],
                    "遗漏": act_omission,
                    "30期频率": act_freq30,
                    "综合排名": score_rank,
                    "在池": in_pool,
                    "原因": reason,
                })

        results["命中分布"][hit_count] += 1
        results["回测期数"] += 1

        first4_hit = all(actual[p] in preds[p] for p in range(4))
        if first4_hit:
            results["前四位全中次数"] += 1
            results["前四位全中期数"].append(period)

        period_detail = {
            "期号": period, "实际号码": actual,
            "预测": [preds[p] for p in range(5)],
            "命中数": hit_count, "命中位置": hit_positions,
            "失手位置": miss_positions, "前四位全中": first4_hit,
            "失手详情": miss_details,
            "总组合": debug["total_combos"],
            "硬存活率": debug["hard_survival_rate"],
        }
        results["每期详情"].append(period_detail)

    if results["回测期数"] > 0:
        results["前四位全中率"] = round(results["前四位全中次数"] / results["回测期数"] * 100, 2)
        results["每位置命中率"] = [
            round(results["每位置命中次数"][p] / results["回测期数"] * 100, 2) for p in range(5)
        ]
        results["平均命中位数"] = round(
            sum(i * results["命中分布"][i] for i in range(6)) / results["回测期数"], 2
        )
        results["约束统计"]["平均权重"] = round(total_avg_weight / results["回测期数"], 4)
        results["约束统计"]["平均硬存活率"] = round(total_hard_rate / results["回测期数"], 2)

    return results


def print_v7_report(results):
    print("\n" + "=" * 80)
    print(f"    排列五 v7 回测报告 (候选池扩展 + 软约束)")
    print(f"    回测期数: {results['回测期数']} | 候选池: top-{results['候选池大小']}")
    print("=" * 80)

    cs = results["约束统计"]
    print(f"\n  约束统计:")
    print(f"    平均组合权重: {cs['平均权重']}")
    print(f"    平均硬存活率: {cs['平均硬存活率']}%")

    print(f"\n  {'位置':>8s} {'命中率':>8s}")
    print("  " + "-" * 20)
    for pos in range(5):
        print(f"    第{pos+1}位    {results['每位置命中率'][pos]:5.1f}%")
    print("  " + "-" * 20)
    print(f"    理论期望    40.0%")

    print(f"\n  {'='*40}")
    print(f"  >> 前四位全中次数: {results['前四位全中次数']} / {results['回测期数']}")
    print(f"  >> 前四位全中概率: {results['前四位全中率']}%")
    print(f"  >> 平均命中位数: {results['平均命中位数']} / 5")
    print(f"  {'='*40}")

    print(f"\n  命中分布:")
    print(f"  {'0位':>6s} {'1位':>6s} {'2位':>6s} {'3位':>6s} {'4位':>6s} {'5位':>6s}")
    print(f"  {'-'*36}")
    print("  " + " ".join(f"{results['命中分布'][i]:5d}期" for i in range(6)))

    if results["前四位全中期数"]:
        print(f"\n  前四位全中期数 ({len(results['前四位全中期数'])}期):")
        for i in range(0, len(results["前四位全中期数"]), 10):
            print(f"    {', '.join(results['前四位全中期数'][i:i+10])}")

    print(f"\n  失手原因统计:")
    print(f"  {'-'*50}")
    for reason, count in sorted(results["失手原因统计"].items(), key=lambda x: -x[1]):
        print(f"  {reason}: {count}次")

    # 显示前10个未全中详情
    print(f"\n{'='*80}")
    print("  前四位未全中期数详情 (前10期)")
    print(f"{'='*80}")
    shown = 0
    for detail in results["每期详情"]:
        if not detail["前四位全中"] and detail["失手详情"]:
            shown += 1
            if shown > 10:
                remaining = sum(1 for d in results["每期详情"] if not d["前四位全中"]) - 10
                print(f"\n  ... 还有 {remaining} 期")
                break
            period = detail["期号"]
            actual = " ".join(str(x) for x in detail["实际号码"])
            misses = detail["失手位置"]
            print(f"\n  第{period}期 | 实际: {actual} | 失手: {misses} ({detail['命中数']}位命中)")
            for md in detail["失手详情"]:
                in_pool = "在池" if md["在池"] else "不在池"
                print(f"    P{md['位置']}={md['实际号码']} 遗漏{md['遗漏']}/频{md['30期频率']}/综合#{md['综合排名']} {in_pool}")
                print(f"      原因: {md['原因']} | 候选: {detail['预测'][md['位置']-1]}")


def main():
    csv_path = sys.argv[1] if len(sys.argv) > 1 else DEFAULT_DATA
    n_periods = int(sys.argv[2]) if len(sys.argv) > 2 else 100
    pool_size = int(sys.argv[3]) if len(sys.argv) > 3 else 7

    data = load_data(csv_path)
    print(f"load: {len(data)} ({data[0]['期号']}~{data[-1]['期号']})")
    if n_periods > len(data) - 300:
        n_periods = len(data) - 300

    print(f"v7 backtest: {n_periods} periods, pool=top-{pool_size}")
    results = run_v7_backtest(data, n_periods, pool_size)
    print_v7_report(results)

    os.makedirs(OUTPUT_DIR, exist_ok=True)
    tag = f"_pool{pool_size}"
    json_path = os.path.join(OUTPUT_DIR, f"backtest_v7{tag}_results.json")
    results["失手原因统计"] = dict(results["失手原因统计"])
    with open(json_path, "w", encoding="utf-8") as f:
        json.dump(results, f, ensure_ascii=False, indent=2, default=str)
    print(f"\n[JSON] {json_path}")


if __name__ == "__main__":
    main()
