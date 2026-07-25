#!/usr/bin/env python3
"""
排列五 v6 跨位置约束优化回测脚本

核心变化（vs v4/v5）：
v4/v5: 按位置独立选号 → 最后校验和值 → 本末倒置
v6:   各位置生成候选池 → 跨位置组合 → 约束过滤 → 按存活频率选号

算法：
1. 每个位置取 top-6 候选（按综合评分）
2. 生成所有 6^5 = 7776 种五位置组合
3. 用跨位置约束过滤（和值/奇偶比/大小比/重号/连号）
4. 统计每个位置在存活组合中的数字频率
5. 每个位置按频率排序取 top-4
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


def load_data(csv_path: str = DEFAULT_DATA) -> list[dict]:
    if not os.path.exists(csv_path):
        print(f"error: data file not found: {csv_path}")
        sys.exit(1)
    results = []
    with open(csv_path, "r", encoding="utf-8-sig") as f:
        reader = csv.DictReader(f)
        for row in reader:
            results.append({
                "期号": row["期号"],
                "号码": [int(row[f"号码{i}"]) for i in range(1, 6)],
            })
    results.reverse()
    return results


def ensure_output_dir():
    os.makedirs(OUTPUT_DIR, exist_ok=True)


# ============================================================
# 综合评分（同 v5：遗漏0期条件惩罚）
# ============================================================

def compute_scores(history: list[dict], pos: int) -> dict[int, float]:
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
        score = 0.0
        weight = 1.0
        total_weight = 0.0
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
            if avg_interval > 0:
                ratio = missing[n] / avg_interval
                cycle_scores[n] = min(ratio / 3.0, 1.0)
            else:
                cycle_scores[n] = 0.0
        else:
            cycle_scores[n] = 0.5

    warm_bonus_scores = {}
    for n in range(10):
        warm_bonus_scores[n] = missing[n] / 20.0 if 6 <= missing[n] <= 20 else 0.0

    w_freq, w_recency, w_missing, w_cycle, w_warm = 0.20, 0.30, 0.25, 0.15, 0.10

    freq30_counter = Counter()
    recent30 = history[-30:] if len(history) >= 30 else history
    for row in recent30:
        freq30_counter[row["号码"][pos]] += 1

    final_scores = {}
    for n in range(10):
        score = (
            w_freq * freq_scores[n] +
            w_recency * recency_scores[n] +
            w_missing * missing_scores[n] +
            w_cycle * cycle_scores[n] +
            w_warm * warm_bonus_scores[n]
        )
        if missing[n] == 0:
            f30 = freq30_counter.get(n, 0)
            if f30 >= 4:
                score *= 1.00
            elif f30 == 3:
                score *= 0.85
            else:
                score *= 0.70
        final_scores[n] = score

    return final_scores


def compute_omission(history: list[dict], pos: int) -> dict[int, int]:
    missing = {}
    for n in range(10):
        gap = 0
        for row in reversed(history):
            if row["号码"][pos] == n:
                break
            gap += 1
        missing[n] = gap
    return missing


def compute_freq_30(history: list[dict], pos: int) -> dict[int, int]:
    recent = history[-30:] if len(history) >= 30 else history
    counter = Counter()
    for row in recent:
        counter[row["号码"][pos]] += 1
    return {n: counter.get(n, 0) for n in range(10)}


# ============================================================
# 跨位置约束
# ============================================================

LARGE_DIGITS = {5, 6, 7, 8, 9}
SMALL_DIGITS = {0, 1, 2, 3, 4}
ODD_DIGITS = {1, 3, 5, 7, 9}
EVEN_DIGITS = {0, 2, 4, 6, 8}


def check_constraints(combo: tuple, prev_nums: list) -> bool:
    """检查一个5位组合是否满足跨位置约束"""
    s = sum(combo)
    # 和值 9-35
    if s < 9 or s > 35:
        return False

    # 奇偶比：排除 0:5 和 5:0
    odd_count = sum(1 for x in combo if x in ODD_DIGITS)
    if odd_count == 0 or odd_count == 5:
        return False

    # 大小比：排除 0:5 和 5:0
    big_count = sum(1 for x in combo if x in LARGE_DIGITS)
    if big_count == 0 or big_count == 5:
        return False

    # 重号：至少1个与上期相同（~95%的期数有重号）
    if prev_nums:
        repeat_count = sum(1 for i in range(5) if combo[i] == prev_nums[i])
        # 不做硬约束，太严格会导致0组合存活
        # 只排除 0 重号 + 5 重号（极罕见）
        if repeat_count == 5:
            return False

    return True


# ============================================================
# v6 选号核心
# ============================================================

def select_v6_candidates(history: list[dict]) -> tuple[list[list[int]], dict]:
    """
    v6 跨位置约束选号。
    返回: (5个位置的候选列表, 调试信息)
    """
    prev_nums = history[-1]["号码"] if history else None

    # Step 1: 每个位置取 top-6 候选
    per_pos_candidates = []
    per_pos_scores = []
    per_pos_info = []
    for pos in range(5):
        scores = compute_scores(history, pos)
        ranked = sorted(range(10), key=lambda n: scores[n], reverse=True)
        top6 = ranked[:6]
        per_pos_candidates.append(top6)
        per_pos_scores.append({n: round(scores[n], 4) for n in top6})

        omission = compute_omission(history, pos)
        freq30 = compute_freq_30(history, pos)
        per_pos_info.append({
            "top6": [(n, omission[n], freq30[n], round(scores[n], 4)) for n in top6],
        })

    # Step 2: 生成所有组合并过滤
    all_combos = list(product(*per_pos_candidates))  # 6^5 = 7776
    surviving = [c for c in all_combos if check_constraints(c, prev_nums)]

    # Step 3: 统计每位置在存活组合中的数字频率
    if not surviving:
        # 极端情况：无组合存活 → 放宽约束
        surviving = [c for c in all_combos if 5 <= sum(c) <= 40]  # 只保留和值约束

    if not surviving:
        # 还是无 → 回退到 v5 按评分选 top4
        preds = []
        for pos in range(5):
            preds.append(per_pos_candidates[pos][:4])
        debug = {
            "surviving_combos": 0,
            "total_combos": len(all_combos),
            "survival_rate": 0,
            "per_pos_freq": None,
            "fallback": True,
        }
        return preds, debug

    per_pos_freq = []
    preds = []
    for pos in range(5):
        counter = Counter()
        for combo in surviving:
            counter[combo[pos]] += 1
        per_pos_freq.append(dict(counter))
        # 按频率排序取 top-4
        ranked = sorted(counter.keys(), key=lambda n: counter[n], reverse=True)
        preds.append(ranked[:4])

    debug = {
        "surviving_combos": len(surviving),
        "total_combos": len(all_combos),
        "survival_rate": round(len(surviving) / len(all_combos) * 100, 2),
        "per_pos_freq": per_pos_freq,
        "per_pos_info": per_pos_info,
        "fallback": False,
    }

    return preds, debug


# ============================================================
# 回测引擎
# ============================================================

def run_v6_backtest(data: list[dict], n_periods: int = 100):
    total_periods = len(data)
    start_idx = max(total_periods - n_periods, 300)

    results = {
        "回测期数": 0,
        "前四位全中期数": [],
        "前四位全中次数": 0,
        "前四位全中率": 0.0,
        "每位置命中次数": [0, 0, 0, 0, 0],
        "命中分布": {i: 0 for i in range(6)},
        "每期详情": [],
        "约束统计": {
            "平均存活率": 0.0,
            "回退次数": 0,
        },
        "失手原因统计": defaultdict(int),
    }

    backtest_periods = data[start_idx:]
    total_survival_rate = 0.0

    for i, target_row in enumerate(backtest_periods):
        history = data[:start_idx + i]
        actual = target_row["号码"]
        period = target_row["期号"]

        preds, debug = select_v6_candidates(history)

        # 约束统计
        total_survival_rate += debug["survival_rate"]
        if debug.get("fallback"):
            results["约束统计"]["回退次数"] += 1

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

                # 检查是否在 top6 候选池中
                scores = compute_scores(history, pos)
                ranked = sorted(range(10), key=lambda n: scores[n], reverse=True)
                in_top6 = actual[pos] in ranked[:6]
                score_rank = ranked.index(actual[pos]) + 1

                # 如果不在 top6 → 根本原因：评分太低
                # 如果在 top6 但不在 top4 → 被跨位置约束改变
                if not in_top6:
                    reason = f"不在top6候选池(综合#{score_rank})"
                    results["失手原因统计"]["不在top6候选池"] += 1
                else:
                    reason = f"在top6但被约束过滤掉(综合#{score_rank})"
                    results["失手原因统计"]["在top6但约束过滤"] += 1

                miss_details.append({
                    "位置": pos + 1,
                    "实际号码": actual[pos],
                    "遗漏": act_omission,
                    "30期频率": act_freq30,
                    "综合排名": score_rank,
                    "在top6": in_top6,
                    "原因": reason,
                })

        results["命中分布"][hit_count] += 1
        results["回测期数"] += 1

        first4_hit = all(actual[p] in preds[p] for p in range(4))
        if first4_hit:
            results["前四位全中次数"] += 1
            results["前四位全中期数"].append(period)

        period_detail = {
            "期号": period,
            "实际号码": actual,
            "预测": [preds[p] for p in range(5)],
            "命中数": hit_count,
            "命中位置": hit_positions,
            "失手位置": miss_positions,
            "前四位全中": first4_hit,
            "失手详情": miss_details,
            "存活组合数": debug["surviving_combos"],
            "存活率": debug["survival_rate"],
            "回退": debug.get("fallback", False),
        }
        results["每期详情"].append(period_detail)

    if results["回测期数"] > 0:
        results["前四位全中率"] = round(
            results["前四位全中次数"] / results["回测期数"] * 100, 2
        )
        results["每位置命中率"] = [
            round(results["每位置命中次数"][p] / results["回测期数"] * 100, 2)
            for p in range(5)
        ]
        results["平均命中位数"] = round(
            sum(i * results["命中分布"][i] for i in range(6)) / results["回测期数"], 2
        )
        results["约束统计"]["平均存活率"] = round(
            total_survival_rate / results["回测期数"], 2
        )

    return results


def print_v6_report(results: dict):
    print("\n" + "=" * 80)
    print("    排列五 v6 回测报告 (跨位置约束优化)")
    print(f"    回测期数: {results['回测期数']} 期")
    print("=" * 80)

    print(f"\n  跨位置约束统计:")
    cs = results["约束统计"]
    print(f"    平均组合存活率: {cs['平均存活率']}%")
    print(f"    回退次数(无存活): {cs['回退次数']}")

    print(f"\n  {'位置':>8s} {'命中率':>8s}")
    print("  " + "-" * 20)
    for pos in range(5):
        rate = results["每位置命中率"][pos] if results["每位置命中率"] else 0
        print(f"    第{pos+1}位    {rate:5.1f}%")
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
    dist = " ".join(f"{results['命中分布'][i]:5d}期" for i in range(6))
    print(f"  {dist}")

    if results["前四位全中期数"]:
        print(f"\n  前四位全中期数 ({len(results['前四位全中期数'])}期):")
        periods = results["前四位全中期数"]
        for i in range(0, len(periods), 10):
            print(f"    {', '.join(periods[i:i+10])}")

    print(f"\n  失手原因统计:")
    print(f"  {'-'*50}")
    for reason, count in sorted(results["失手原因统计"].items(), key=lambda x: -x[1]):
        print(f"  {reason}: {count}次")

    print(f"\n{'='*80}")
    print("  前四位未全中期数详情 (显示前10期)")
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
            fb = " [回退]" if detail["回退"] else ""
            print(f"\n  第{period}期 | 实际: {actual} | 失手: {misses} | 存活{detail['存活组合数']}组{fb}")
            for md in detail["失手详情"]:
                in_pool = "在top6" if md["在top6"] else "不在pool"
                print(f"    P{md['位置']}={md['实际号码']} 遗漏{md['遗漏']}/频{md['30期频率']}/#{md['综合排名']} {in_pool} | {md['原因']}")
                if md["位置"] <= 5:
                    pred = detail["预测"][md["位置"]-1]
                    print(f"      候选: {pred}")


def main():
    csv_path = sys.argv[1] if len(sys.argv) > 1 else DEFAULT_DATA
    n_periods = int(sys.argv[2]) if len(sys.argv) > 2 else 100

    data = load_data(csv_path)
    print(f"load data: {len(data)} ({data[0]['期号']} ~ {data[-1]['期号']})")

    if n_periods > len(data) - 300:
        n_periods = len(data) - 300
        print(f"adjusted to: {n_periods}")

    print(f"running v6 backtest ({n_periods} periods)...")
    results = run_v6_backtest(data, n_periods=n_periods)
    print_v6_report(results)

    ensure_output_dir()
    json_path = os.path.join(OUTPUT_DIR, "backtest_v6_results.json")

    # Convert defaultdict to regular dict
    results["失手原因统计"] = dict(results["失手原因统计"])

    def convert(obj):
        if isinstance(obj, (np.integer,)):
            return int(obj)
        if isinstance(obj, (np.floating,)):
            return float(obj)
        if isinstance(obj, np.ndarray):
            return obj.tolist()
        if isinstance(obj, defaultdict):
            return dict(obj)
        return obj

    with open(json_path, "w", encoding="utf-8") as f:
        json.dump(convert(results), f, ensure_ascii=False, indent=2)

    print(f"\n[JSON] {json_path}")
    print("v6 backtest done!")


if __name__ == "__main__":
    main()
