#!/usr/bin/env python3
"""
排列五 v5 冷热均衡规则回测脚本（弹性配额版）
模拟大模型 v5 规则推理分析的冷热均衡选号逻辑。

v4 → v5 核心变化（基于100期回测硬数据）：
1. 遗漏0期条件降级：频≥4不降级，频≤2才降级（实际连出率~16.9%）
2. 配额从硬约束改为软引导：无配额组合评分超出>0.20时突破配额
3. 热号内部优先级：遗漏0期+频≥4 → 与遗漏3-5期同优
"""

import os
import sys
import csv
import json
import math
from collections import Counter, defaultdict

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
# 综合评分计算
# ============================================================

def compute_comprehensive_score(history: list[dict], pos: int,
                                hot_window: int = 30) -> dict[int, float]:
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
        recent = history[-hot_window:]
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
    warm_digits = [n for n in range(10) if 6 <= missing[n] <= 20]
    for n in range(10):
        warm_bonus_scores[n] = missing[n] / 20.0 if n in warm_digits else 0.0

    w_freq, w_recency, w_missing, w_cycle, w_warm = 0.20, 0.30, 0.25, 0.15, 0.10

    # 30期频率（用于v5条件惩罚判断）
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
        # v5 遗漏0期条件惩罚
        if missing[n] == 0:
            f30 = freq30_counter.get(n, 0)
            if f30 >= 4:
                score *= 1.00   # 持续活跃，不惩罚
            elif f30 == 3:
                score *= 0.85   # 轻微惩罚
            else: # f30 <= 2
                score *= 0.70   # 偶发出号，强惩罚
        final_scores[n] = score

    return final_scores


def compute_freq_30(history: list[dict], pos: int) -> dict[int, int]:
    recent = history[-30:] if len(history) >= 30 else history
    counter = Counter()
    for row in recent:
        counter[row["号码"][pos]] += 1
    return {n: counter.get(n, 0) for n in range(10)}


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


# ============================================================
# v5 选号核心
# ============================================================

def classify_digit(omission: int) -> str:
    if omission <= 5:
        return "hot"
    elif omission <= 20:
        return "warm"
    else:
        return "cold"


def select_v5_candidates(history: list[dict], pos: int) -> tuple[list[int], dict]:
    omission = compute_omission(history, pos)
    freq30 = compute_freq_30(history, pos)
    scores = compute_comprehensive_score(history, pos)

    hot_digits = []
    warm_digits = []
    cold_digits = []
    for n in range(10):
        cat = classify_digit(omission[n])
        info = {
            "digit": n,
            "omission": omission[n],
            "freq30": freq30[n],
            "score": round(scores[n], 4),
            "category": cat,
        }
        if cat == "hot":
            hot_digits.append(info)
        elif cat == "warm":
            warm_digits.append(info)
        else:
            cold_digits.append(info)

    # v5 热号内部排序
    # 遗漏3-5期 > 遗漏0期+频≥4 > 遗漏1-2期 > 遗漏0期+频≤3
    def hot_sort_key(d):
        om = d["omission"]
        f30 = d["freq30"]
        if 3 <= om <= 5:
            priority = 0
        elif om == 0 and f30 >= 4:
            priority = 0  # v5: 持续活跃遗漏0期与3-5期同优
        elif 1 <= om <= 2:
            priority = 1
        elif om == 0 and f30 == 3:
            priority = 1  # v5: 频3遗漏0期与1-2期同级
        else:  # om == 0 and f30 <= 2
            priority = 2
        return (priority, -d["score"])

    hot_digits.sort(key=hot_sort_key)
    warm_digits.sort(key=lambda d: -d["score"])
    cold_digits.sort(key=lambda d: -d["score"])

    # v5: 先算无配额（全score排序）top4
    all_digits = hot_digits + warm_digits + cold_digits
    all_digits_sorted = sorted(all_digits, key=lambda d: -d["score"])
    unconstrained_top4 = all_digits_sorted[:4]
    unconstrained_score = sum(d["score"] for d in unconstrained_top4)
    # 统计无配额下的冷热分布
    uc_hot = sum(1 for d in unconstrained_top4 if d["category"] == "hot")
    uc_warm = sum(1 for d in unconstrained_top4 if d["category"] == "warm")
    uc_cold = sum(1 for d in unconstrained_top4 if d["category"] == "cold")

    # 再试所有有效配额组合
    valid_combos = [
        (2, 2, 0), (1, 3, 0), (2, 1, 1), (1, 2, 1),
        # v5 放宽: 也允许 hot3 + warm1
        (3, 1, 0), (3, 0, 1),
    ]

    best_quota_selection = None
    best_quota_score = -1
    best_quota_combo = None

    for h_cnt, w_cnt, c_cnt in valid_combos:
        if len(hot_digits) < h_cnt:
            continue
        if len(warm_digits) < w_cnt:
            continue
        if len(cold_digits) < c_cnt:
            continue
        candidates = hot_digits[:h_cnt] + warm_digits[:w_cnt] + cold_digits[:c_cnt]
        total_score = sum(d["score"] for d in candidates)
        if total_score > best_quota_score:
            best_quota_score = total_score
            best_quota_selection = candidates
            best_quota_combo = (h_cnt, w_cnt, c_cnt)

    # v5 弹性决策：评分差距 > 0.20 时突破配额
    SCORE_GAP_THRESHOLD = 0.20

    if best_quota_selection is None:
        best_selection = unconstrained_top4
        best_combo = (uc_hot, uc_warm, uc_cold)
        quota_broken = False
    elif unconstrained_score - best_quota_score > SCORE_GAP_THRESHOLD:
        # 无配额组合评分显著更高 → 突破配额
        best_selection = unconstrained_top4
        best_combo = (uc_hot, uc_warm, uc_cold)
        quota_broken = True
    else:
        best_selection = best_quota_selection
        best_combo = best_quota_combo
        quota_broken = False

    # v5 遗漏0期降级：仅对频≤2的遗漏0期降级
    # 频≥4的不降级（hot_sort_key已保证优先级），频=3可能在第3-4位
    # 此处做最终微调：如果遗漏0期+频≤2还在前2位，推到后面
    non_zero_strong = [d for d in best_selection
                       if not (d["omission"] == 0 and d["freq30"] <= 2)]
    zero_weak = [d for d in best_selection
                 if d["omission"] == 0 and d["freq30"] <= 2]

    if zero_weak:
        non_zero_strong.sort(key=lambda d: -d["score"])
        zero_weak.sort(key=lambda d: -d["score"])
        result = non_zero_strong[:2] + zero_weak + non_zero_strong[2:]
        result = result[:4]
    else:
        best_selection.sort(key=lambda d: -d["score"])
        result = best_selection

    candidate_digits = [d["digit"] for d in result]

    debug = {
        "hot": [(d["digit"], d["omission"], d["freq30"], d["score"]) for d in hot_digits],
        "warm": [(d["digit"], d["omission"], d["freq30"], d["score"]) for d in warm_digits],
        "cold": [(d["digit"], d["omission"], d["freq30"], d["score"]) for d in cold_digits],
        "selected": [(d["digit"], d["omission"], d["freq30"], d["category"], d["score"]) for d in result],
        "combo": best_combo,
        "quota_broken": quota_broken,
        "unconstrained_score": round(unconstrained_score, 4),
        "quota_score": round(best_quota_score, 4) if best_quota_selection else None,
    }
    return candidate_digits, debug


# ============================================================
# 回测引擎
# ============================================================

def run_v5_backtest(data: list[dict], n_periods: int = 100):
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
        "配额突破统计": {"突破次数": 0, "突破后命中": 0},
        "遗漏0期频>=4不降级统计": {"入选次数": 0, "命中次数": 0},
        "失手原因统计": {
            "遗漏0期频<=2被降级但开出": 0,
            "遗漏0期频>=3不被降级正确命中": 0,
            "热号未被选入但开出": 0,
            "温号未被选入但开出": 0,
            "极冷号未被选入但开出": 0,
            "配额突破后命中": 0,
            "配额突破后未命中": 0,
        },
    }

    backtest_periods = data[start_idx:]

    for i, target_row in enumerate(backtest_periods):
        history = data[:start_idx + i]
        actual = target_row["号码"]
        period = target_row["期号"]

        preds = []
        debug_infos = []
        for pos in range(5):
            candidates, debug = select_v5_candidates(history, pos)
            preds.append(candidates)
            debug_infos.append(debug)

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
                actual_digit = actual[pos]
                omission = compute_omission(history, pos)
                act_omission = omission[actual_digit]
                act_cat = classify_digit(act_omission)
                freq30 = compute_freq_30(history, pos)
                act_freq30 = freq30[actual_digit]
                scores = compute_comprehensive_score(history, pos)
                score_rank = sorted(range(10), key=lambda n: scores[n], reverse=True)
                actual_score_rank = score_rank.index(actual_digit) + 1

                sel_info = debug_infos[pos]["selected"]
                combo = debug_infos[pos]["combo"]
                hot_sel = sum(1 for d in sel_info if d[3] == "hot")
                warm_sel = sum(1 for d in sel_info if d[3] == "warm")
                cold_sel = sum(1 for d in sel_info if d[3] == "cold")
                quota_broken = debug_infos[pos]["quota_broken"]

                reason = ""
                if act_cat == "hot" and act_omission == 0:
                    if act_freq30 <= 2:
                        reason = f"遗漏0期+频{act_freq30}(<=2)→被降级"
                        results["失手原因统计"]["遗漏0期频<=2被降级但开出"] += 1
                    else:
                        reason = f"遗漏0期+频{act_freq30}(>=3)→未被降级但仍失手(综合#{actual_score_rank})"
                        results["失手原因统计"]["热号未被选入但开出"] += 1
                elif act_cat == "hot":
                    reason = f"热号(遗漏{act_omission}期/频{act_freq30}/综合#{actual_score_rank})"
                    results["失手原因统计"]["热号未被选入但开出"] += 1
                elif act_cat == "warm":
                    reason = f"温号(遗漏{act_omission}期/频{act_freq30}/综合#{actual_score_rank})"
                    results["失手原因统计"]["温号未被选入但开出"] += 1
                elif act_cat == "cold":
                    reason = f"极冷号(遗漏{act_omission}期/频{act_freq30}/综合#{actual_score_rank})"
                    results["失手原因统计"]["极冷号未被选入但开出"] += 1

                if quota_broken:
                    results["失手原因统计"]["配额突破后未命中"] += 1

                miss_details.append({
                    "位置": pos + 1,
                    "实际号码": actual_digit,
                    "分类": f"[{'热' if act_cat == 'hot' else '温' if act_cat == 'warm' else '极冷'}]",
                    "遗漏": act_omission,
                    "30期频率": act_freq30,
                    "综合评分排名": actual_score_rank,
                    "配额": f"热{hot_sel}/温{warm_sel}/极冷{cold_sel}",
                    "配额突破": quota_broken,
                    "原因": reason,
                })

        # 配额突破统计
        for pos in range(5):
            if debug_infos[pos]["quota_broken"]:
                results["配额突破统计"]["突破次数"] += 1
                if actual[pos] in preds[pos]:
                    results["配额突破统计"]["突破后命中"] += 1
                    results["失手原因统计"]["配额突破后命中"] += 1

        # 遗漏0期频>=4不降级统计
        for pos in range(5):
            sel_info = debug_infos[pos]["selected"]
            for d in sel_info:
                if d[1] == 0 and d[2] >= 4:
                    results["遗漏0期频>=4不降级统计"]["入选次数"] += 1
                    if actual[pos] == d[0]:
                        results["遗漏0期频>=4不降级统计"]["命中次数"] += 1
                        results["失手原因统计"]["遗漏0期频>=3不被降级正确命中"] += 1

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

    return results


def print_v5_report(results: dict):
    print("\n" + "=" * 80)
    print("          排列五 v5 冷热均衡规则回测报告 (弹性配额)")
    print(f"          回测期数: {results['回测期数']} 期")
    print("=" * 80)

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

    print(f"\n  v5 独有统计:")
    pq = results["配额突破统计"]
    print(f"    配额突破总次数: {pq['突破次数']}")
    if pq["突破次数"] > 0:
        print(f"    突破后命中: {pq['突破后命中']} ({pq['突破后命中']/pq['突破次数']*100:.1f}%)")
    o0 = results["遗漏0期频>=4不降级统计"]
    print(f"    遗漏0期+频>=4不降级入选: {o0['入选次数']}次")
    if o0["入选次数"] > 0:
        print(f"    其中命中: {o0['命中次数']}次 ({o0['命中次数']/o0['入选次数']*100:.1f}%)")

    print(f"\n  失手原因统计:")
    print(f"  {'-'*50}")
    for reason, count in sorted(results["失手原因统计"].items(), key=lambda x: -x[1]):
        if count > 0:
            print(f"  {reason}: {count}次")

    print(f"\n{'='*80}")
    print("  前四位未全中期数详情 (显示前15期)")
    print(f"{'='*80}")
    shown = 0
    for detail in results["每期详情"]:
        if not detail["前四位全中"] and detail["失手详情"]:
            shown += 1
            if shown > 15:
                remaining = sum(1 for d in results["每期详情"] if not d["前四位全中"]) - 15
                print(f"\n  ... 还有 {remaining} 期未显示")
                break
            period = detail["期号"]
            actual = " ".join(str(x) for x in detail["实际号码"])
            misses = detail["失手位置"]
            print(f"\n  第{period}期 | 实际: {actual} | 失手: {misses} ({detail['命中数']}位命中)")
            for md in detail["失手详情"]:
                broken = " [配额突破]" if md["配额突破"] else ""
                print(f"    P{md['位置']}={md['实际号码']}{md['分类']} 遗漏{md['遗漏']}/频{md['30期频率']}/#{md['综合评分排名']} | {md['配额']}{broken}")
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

    print(f"running v5 backtest ({n_periods} periods)...")
    results = run_v5_backtest(data, n_periods=n_periods)
    print_v5_report(results)

    ensure_output_dir()
    json_path = os.path.join(OUTPUT_DIR, "backtest_v5_results.json")

    def convert(obj):
        if isinstance(obj, (np.integer,)):
            return int(obj)
        if isinstance(obj, (np.floating,)):
            return float(obj)
        if isinstance(obj, np.ndarray):
            return obj.tolist()
        return obj

    with open(json_path, "w", encoding="utf-8") as f:
        json.dump(convert(results), f, ensure_ascii=False, indent=2)

    print(f"\n[JSON] {json_path}")
    print("v5 backtest done!")


if __name__ == "__main__":
    main()
