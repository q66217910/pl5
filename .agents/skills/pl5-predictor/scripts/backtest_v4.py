#!/usr/bin/env python3
"""
排列五 v4 冷热均衡规则回测脚本
模拟大模型推理分析的冷热均衡选号逻辑，对最近 N 期做滚动回测。

核心规则（来自 SKILL.md v4）：
1. 分类：热号(遗漏≤5) / 温号(遗漏6-20) / 极冷号(遗漏>20)
2. 配额：热号1-2个 / 温号2-3个 / 极冷号0-1个
3. 遗漏0期热号 → 强制降级到第3或第4候选
4. 热号内部优先级：遗漏3-5期 > 遗漏1-2期 > 遗漏0期
5. 温号内部按综合评分排序（综合评分已包含遗漏回补+频率+趋势等）
6. 选号后校验冷热配额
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
    """加载历史数据（从旧到新排列）"""
    if not os.path.exists(csv_path):
        print(f"错误：数据文件不存在: {csv_path}")
        sys.exit(1)
    results = []
    with open(csv_path, "r", encoding="utf-8-sig") as f:
        reader = csv.DictReader(f)
        for row in reader:
            results.append({
                "期号": row["期号"],
                "号码": [int(row[f"号码{i}"]) for i in range(1, 6)],
            })
    results.reverse()  # 文件是新→旧，反转为旧→新
    return results


def ensure_output_dir():
    os.makedirs(OUTPUT_DIR, exist_ok=True)


# ============================================================
# 综合评分计算（复刻 analyze.py 的五维度评分）
# ============================================================

def compute_comprehensive_score(history: list[dict], pos: int,
                                hot_window: int = 30) -> dict[int, float]:
    """
    五维度综合评分：频率20% + 近期热度30% + 遗漏回补25% + 周期规律15% + 温号回补10%
    遗漏0期号码自动惩罚 ×0.70（脚本层）
    """
    total = len(history)
    if total == 0:
        return {n: 0.0 for n in range(10)}

    # 1. 频率分 (20%)
    freq_counter = Counter()
    intervals = defaultdict(list)
    last_seen = {}
    for i, row in enumerate(history):
        num = row["号码"][pos]
        freq_counter[num] += 1
        if num in last_seen:
            intervals[num].append(i - last_seen[num])
        last_seen[num] = i

    freq_scores = {}
    for n in range(10):
        freq_scores[n] = freq_counter.get(n, 0) / total

    # 2. 近期热度分 (30%) - 指数衰减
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

    # 3. 遗漏分 (25%)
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

    # 4. 周期分 (15%)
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

    # 5. 温号回补分 (10%) - 遗漏6-20期加分
    warm_bonus_scores = {}
    warm_digits = [n for n in range(10) if 6 <= missing[n] <= 20]
    for n in range(10):
        if n in warm_digits:
            # 遗漏越接近20，回补压力越大
            bonus = missing[n] / 20.0
            warm_bonus_scores[n] = bonus
        else:
            warm_bonus_scores[n] = 0.0

    # 综合
    w_freq, w_recency, w_missing, w_cycle, w_warm = 0.20, 0.30, 0.25, 0.15, 0.10
    final_scores = {}
    for n in range(10):
        final_scores[n] = (
            w_freq * freq_scores[n] +
            w_recency * recency_scores[n] +
            w_missing * missing_scores[n] +
            w_cycle * cycle_scores[n] +
            w_warm * warm_bonus_scores[n]
        )
        # 遗漏0期惩罚 ×0.70
        if missing[n] == 0:
            final_scores[n] *= 0.70

    return final_scores


# ============================================================
# 30期频率计算
# ============================================================

def compute_freq_30(history: list[dict], pos: int) -> dict[int, int]:
    """计算近30期每个号码的出现次数"""
    recent = history[-30:] if len(history) >= 30 else history
    counter = Counter()
    for row in recent:
        counter[row["号码"][pos]] += 1
    return {n: counter.get(n, 0) for n in range(10)}


# ============================================================
# 遗漏值计算
# ============================================================

def compute_omission(history: list[dict], pos: int) -> dict[int, int]:
    """计算每个号码当前遗漏值"""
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
# v4 冷热均衡规则选号（核心）
# ============================================================

def classify_digit(omission: int) -> str:
    """按遗漏值分类"""
    if omission <= 5:
        return "hot"
    elif omission <= 20:
        return "warm"
    else:
        return "cold"


def select_v4_candidates(history: list[dict], pos: int) -> tuple[list[int], dict]:
    """
    按 v4 冷热均衡规则为指定位置选出 4 个候选号码。
    返回: (候选列表, 调试信息)
    """
    omission = compute_omission(history, pos)
    freq30 = compute_freq_30(history, pos)
    scores = compute_comprehensive_score(history, pos)

    # 分类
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

    # 热号内部排序：遗漏3-5期 > 遗漏1-2期 > 遗漏0期，同级按score降序
    def hot_sort_key(d):
        om = d["omission"]
        if 3 <= om <= 5:
            priority = 0  # 最优
        elif 1 <= om <= 2:
            priority = 1
        else:  # om == 0
            priority = 2  # 最差
        return (priority, -d["score"])

    hot_digits.sort(key=hot_sort_key)

    # 温号内部排序：按score降序
    warm_digits.sort(key=lambda d: -d["score"])

    # 极冷号内部排序：按score降序
    cold_digits.sort(key=lambda d: -d["score"])

    # 尝试所有有效配额组合，选总分最高的
    # 有效配额组合：
    #   hot: 1-2, warm: 2-3, cold: 0-1
    #   hot + warm + cold = 4
    valid_combos = [
        (2, 2, 0),  # hot2 + warm2 + cold0
        (1, 3, 0),  # hot1 + warm3 + cold0
        (2, 1, 1),  # hot2 + warm1 + cold1
        (1, 2, 1),  # hot1 + warm2 + cold1
    ]

    best_selection = None
    best_total_score = -1
    best_combo = None

    for h_cnt, w_cnt, c_cnt in valid_combos:
        if len(hot_digits) < h_cnt:
            continue
        if len(warm_digits) < w_cnt:
            continue
        if len(cold_digits) < c_cnt:
            continue

        candidates = []
        candidates.extend(hot_digits[:h_cnt])
        candidates.extend(warm_digits[:w_cnt])
        candidates.extend(cold_digits[:c_cnt])

        total_score = sum(d["score"] for d in candidates)

        if total_score > best_total_score:
            best_total_score = total_score
            best_selection = candidates
            best_combo = (h_cnt, w_cnt, c_cnt)

    # 如果没有任何有效组合（极端情况），退化为按score选top4
    if best_selection is None:
        all_digits = hot_digits + warm_digits + cold_digits
        all_digits.sort(key=lambda d: -d["score"])
        best_selection = all_digits[:4]
        best_combo = (0, 0, 0)

    # 遗漏0期降级：将遗漏0期的号码推到第3或第4候选
    omission0_digits = [d for d in best_selection if d["omission"] == 0]
    if omission0_digits:
        # 按score重新排序，但遗漏0期强制放到最后
        non_zero = [d for d in best_selection if d["omission"] != 0]
        non_zero.sort(key=lambda d: -d["score"])
        omission0_digits.sort(key=lambda d: -d["score"])
        # 遗漏0期最多放到第3位（即有至少2个非0号在前面）
        if len(non_zero) >= 2:
            result = non_zero[:2] + omission0_digits + non_zero[2:]
        else:
            result = non_zero + omission0_digits
        # 保持恰好4个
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
    }
    return candidate_digits, debug


# ============================================================
# 回测引擎
# ============================================================

def run_v4_backtest(data: list[dict], n_periods: int = 100):
    """滚动回测最近 n_periods 期"""

    total_periods = len(data)
    start_idx = max(total_periods - n_periods, 300)  # 至少需要300期训练

    results = {
        "回测期数": 0,
        "前四位全中期数": [],
        "前四位全中次数": 0,
        "前四位全中率": 0.0,
        "每位置命中次数": [0, 0, 0, 0, 0],
        "命中分布": {i: 0 for i in range(6)},  # 0-5位
        "每期详情": [],
        "失手原因统计": {
            "遗漏0期被降级但开出": 0,
            "热号优先但温号开出": 0,
            "热号优先但极冷号开出": 0,
            "极冷号未被选入但开出": 0,
            "温号未被选入但开出": 0,
            "热号未被选入但开出": 0,
            "配额冲突导致正确号码被挤出": 0,
        },
    }

    backtest_periods = data[start_idx:]

    for i, target_row in enumerate(backtest_periods):
        # history = 该期之前的所有数据
        history = data[:start_idx + i]
        actual = target_row["号码"]
        period = target_row["期号"]

        preds = []
        debug_infos = []
        for pos in range(5):
            candidates, debug = select_v4_candidates(history, pos)
            preds.append(candidates)
            debug_infos.append(debug)

        # 统计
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
                # 分析失手原因
                actual_digit = actual[pos]
                omission = compute_omission(history, pos)
                act_omission = omission[actual_digit]
                act_cat = classify_digit(act_omission)
                selected_digits = preds[pos]

                # 获取配额信息
                sel_info = debug_infos[pos]["selected"]
                combo = debug_infos[pos]["combo"]
                hot_sel = sum(1 for d in sel_info if d[3] == "hot")
                warm_sel = sum(1 for d in sel_info if d[3] == "warm")
                cold_sel = sum(1 for d in sel_info if d[3] == "cold")

                # 获取该位置上期号码（用于分析是否上期重复）
                last_digit = history[-1]["号码"][pos] if history else None
                is_repeat = (actual_digit == last_digit)

                # 获取score排名
                scores = compute_comprehensive_score(history, pos)
                score_rank = sorted(range(10), key=lambda n: scores[n], reverse=True)
                actual_score_rank = score_rank.index(actual_digit) + 1

                # 分析原因
                reason = ""
                if act_cat == "hot" and act_omission == 0:
                    reason = "遗漏0期热号被降级"
                    results["失手原因统计"]["遗漏0期被降级但开出"] += 1
                elif act_cat == "hot" and act_omission >= 1:
                    reason = f"热号(遗漏{act_omission}期)未被选入——{reason_why_not_selected(actual_digit, act_cat, debug_infos[pos])}"
                    results["失手原因统计"]["热号未被选入但开出"] += 1
                elif act_cat == "warm":
                    reason = f"温号(遗漏{act_omission}期)未被选入——{reason_why_not_selected(actual_digit, act_cat, debug_infos[pos])}"
                    results["失手原因统计"]["温号未被选入但开出"] += 1
                elif act_cat == "cold":
                    reason = f"极冷号(遗漏{act_omission}期)未被选入——{reason_why_not_selected(actual_digit, act_cat, debug_infos[pos])}"
                    results["失手原因统计"]["极冷号未被选入但开出"] += 1

                miss_details.append({
                    "位置": pos + 1,
                    "实际号码": actual_digit,
                    "分类": f"{'[热]' if act_cat == 'hot' else '[温]' if act_cat == 'warm' else '[极冷]'}",
                    "遗漏": act_omission,
                    "30期频率": compute_freq_30(history, pos)[actual_digit],
                    "综合评分排名": actual_score_rank,
                    "配额": f"热{hot_sel}/温{warm_sel}/极冷{cold_sel}",
                    "原因": reason,
                })

        results["命中分布"][hit_count] += 1
        results["回测期数"] += 1

        # 前四位全中检查（统计位置1-4全部命中）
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


def reason_why_not_selected(digit: int, category: str, debug: dict) -> str:
    """分析某个数字为什么没有被选中"""
    selected = [d[0] for d in debug["selected"]]
    combo = debug["combo"]

    # 查找该digit在分类中的排名
    if category == "hot":
        cat_list = debug["hot"]
    elif category == "warm":
        cat_list = debug["warm"]
    else:
        cat_list = debug["cold"]

    rank_in_cat = None
    for rank, item in enumerate(cat_list):
        if item[0] == digit:
            rank_in_cat = rank + 1
            break

    if rank_in_cat is None:
        return "未在分类列表中找到"

    h_cnt, w_cnt, c_cnt = combo

    if category == "hot" and rank_in_cat > h_cnt:
        return f"热号配额{h_cnt}个，该号在热号中排第{rank_in_cat}位（遗漏{item[1]}期/频{item[2]}/评分{item[3]:.4f}）"
    elif category == "warm" and rank_in_cat > w_cnt:
        return f"温号配额{w_cnt}个，该号在温号中排第{rank_in_cat}位（遗漏{item[1]}期/频{item[2]}/评分{item[3]:.4f}）"
    elif category == "cold":
        return f"极冷号配额{c_cnt}个，该号在极冷号中排第{rank_in_cat}位"
    else:
        return f"配额冲突（配额热{h_cnt}/温{w_cnt}/冷{c_cnt}）"


def print_v4_report(results: dict):
    """打印v4回测报告"""
    print("\n" + "=" * 80)
    print("          排列五 v4 冷热均衡规则回测报告")
    print(f"          回测期数: {results['回测期数']} 期")
    print("=" * 80)

    # 单位置命中率
    print(f"\n{'位置':>8s} {'命中率':>8s}")
    print("-" * 20)
    for pos in range(5):
        rate = results["每位置命中率"][pos] if results["每位置命中率"] else 0
        print(f"  第{pos+1}位    {rate:5.1f}%")
    print("-" * 20)
    print(f"  理论期望    40.0%")

    # 前四位全中
    print(f"\n{'='*40}")
    print(f"  >> 前四位全中次数: {results['前四位全中次数']} / {results['回测期数']}")
    print(f"  >> 前四位全中概率: {results['前四位全中率']}%")
    print(f"  >> 平均命中位数: {results['平均命中位数']} / 5")
    print(f"{'='*40}")

    # 命中分布
    print(f"\n  命中分布:")
    print(f"  {'0位':>6s} {'1位':>6s} {'2位':>6s} {'3位':>6s} {'4位':>6s} {'5位':>6s}")
    print(f"  {'-'*36}")
    dist = " ".join(f"{results['命中分布'][i]:5d}期" for i in range(6))
    print(f"  {dist}")

    # 前四位全中期数
    if results["前四位全中期数"]:
        print(f"\n  前四位全中期数 ({len(results['前四位全中期数'])}期):")
        # 每行10个
        periods = results["前四位全中期数"]
        for i in range(0, len(periods), 10):
            print(f"    {', '.join(periods[i:i+10])}")

    # 失手原因统计
    print(f"\n  失手原因统计:")
    print(f"  {'-'*50}")
    for reason, count in sorted(results["失手原因统计"].items(), key=lambda x: -x[1]):
        if count > 0:
            print(f"  {reason}: {count}次")

    # 详细失手记录（只显示前四位未全中的）
    print(f"\n{'='*80}")
    print("  前四位未全中期数详情（显示前20期）")
    print(f"{'='*80}")
    shown = 0
    for detail in results["每期详情"]:
        if not detail["前四位全中"] and detail["失手详情"]:
            shown += 1
            if shown > 20:
                print(f"  ... 还有 {sum(1 for d in results['每期详情'] if not d['前四位全中']) - 20} 期")
                break
            period = detail["期号"]
            actual = " ".join(str(x) for x in detail["实际号码"])
            misses = detail["失手位置"]
            print(f"\n  第{period}期 | 实际: {actual} | 失手位置: {misses}")
            for md in detail["失手详情"]:
                print(f"    P{md['位置']}={md['实际号码']}({md['分类']} 遗漏{md['遗漏']}期/频{md['30期频率']}/评分#{md['综合评分排名']}) | {md['配额']} | {md['原因']}")
                # 显示预测的4个候选
                pred = detail["预测"][md["位置"]-1]
                print(f"      预测候选: {pred}")


def main():
    csv_path = sys.argv[1] if len(sys.argv) > 1 else DEFAULT_DATA
    n_periods = int(sys.argv[2]) if len(sys.argv) > 2 else 100

    data = load_data(csv_path)
    print(f"加载数据: {len(data)} 期 ({data[0]['期号']} ~ {data[-1]['期号']})")

    if n_periods > len(data) - 300:
        n_periods = len(data) - 300
        print(f"回测期数调整为: {n_periods}")

    print(f"开始 v4 冷热均衡规则滚动回测 ({n_periods}期)...")
    results = run_v4_backtest(data, n_periods=n_periods)
    print_v4_report(results)

    # 保存JSON
    ensure_output_dir()
    json_path = os.path.join(OUTPUT_DIR, "backtest_v4_results.json")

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

    print(f"\n[JSON] 完整结果 → {json_path}")
    print("v4 回测完成！")


if __name__ == "__main__":
    main()
