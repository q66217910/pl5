#!/usr/bin/env python3
"""
排列五回测脚本
对历史数据做滚动回测，验证各种预测方法的真实命中率。

核心原则：对每一期，只使用该期「之前」的数据做预测，避免未来信息泄露。

测试方法：
1. 频率法 - 选历史总频率最高的 top-N 号码
2. 冷热法 - 选近 M 期出现次数最多的 top-N 号码（测试多种窗口）
3. 遗漏法 - 选遗漏值最大的 top-N 号码
4. 综合评分法 - 加权综合以上多维度因素
"""

import os
import sys
import csv
import json
import math
from collections import Counter, defaultdict
from typing import Optional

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
    # 文件是从新到旧排列的，反转成从旧到新
    results.reverse()
    return results


def ensure_output_dir():
    os.makedirs(OUTPUT_DIR, exist_ok=True)


# ============================================================
# 预测方法
# ============================================================

def predict_frequency(history: list[dict], pos: int, top_n: int = 4) -> list[int]:
    """频率法：选历史总频率最高的 top_n 个号码"""
    counter = Counter()
    for row in history:
        counter[row["号码"][pos]] += 1
    ranked = sorted(range(10), key=lambda x: counter.get(x, 0), reverse=True)
    return ranked[:top_n]


def predict_hot_cold(history: list[dict], pos: int, window: int, top_n: int = 4) -> list[int]:
    """冷热法：选近 window 期内出现次数最多的 top_n 个号码"""
    recent = history[-window:] if len(history) >= window else history
    counter = Counter()
    for row in recent:
        counter[row["号码"][pos]] += 1
    ranked = sorted(range(10), key=lambda x: counter.get(x, 0), reverse=True)
    # 出现次数相同时随机打乱（用号码本身做 tie-break 保证可复现）
    return ranked[:top_n]


def predict_missing(history: list[dict], pos: int, top_n: int = 4) -> list[int]:
    """遗漏法：选遗漏值最大的 top_n 个号码"""
    missing = {n: 0 for n in range(10)}
    # 从最新到最旧遍历
    for i in range(len(history) - 1, -1, -1):
        current_num = history[i]["号码"][pos]
        if missing[current_num] == 0:
            missing[current_num] = -1  # 标记已找到最近出现
        for n in range(10):
            if missing[n] >= 0:
                missing[n] += 1
        if missing[current_num] == -1:
            missing[current_num] = 0
        if all(v == -1 for v in missing.values()):
            break

    # 从未出现过的号码遗漏值视为极大
    for n in range(10):
        if missing[n] == -1:
            missing[n] = 999

    valid = {k: v for k, v in missing.items() if v >= 0}
    ranked = sorted(valid.keys(), key=lambda x: valid[x], reverse=True)
    return ranked[:top_n]


def predict_comprehensive(history: list[dict], pos: int, top_n: int = 4,
                          hot_window: int = 50,
                          w_freq: float = 0.25,
                          w_recency: float = 0.35,
                          w_missing: float = 0.25,
                          w_cycle: float = 0.15) -> list[int]:
    """
    综合评分法：加权综合四个维度，对每个号码打分，选 top_n。

    维度：
    - 频率分 (w_freq=0.25): 历史总出现频率
    - 近期分 (w_recency=0.35): 指数衰减加权的近期热度
    - 遗漏分 (w_missing=0.25): 遗漏值越大分越高（回补预期）
    - 周期分 (w_cycle=0.15): 当前遗漏 vs 历史平均间隔，超额遗漏得分高
    """
    total = len(history)
    if total == 0:
        return list(range(top_n))  # 无数据时返回 0,1,2,3

    # ---- 1. 频率分 ----
    freq_counter = Counter()
    intervals = defaultdict(list)  # 记录每个号码每次出现的间隔
    last_seen = {}
    for i, row in enumerate(history):
        num = row["号码"][pos]
        freq_counter[num] += 1
        if num in last_seen:
            intervals[num].append(i - last_seen[num])
        last_seen[num] = i

    freq_scores = {}
    for n in range(10):
        freq_scores[n] = freq_counter.get(n, 0) / total if total > 0 else 0

    # ---- 2. 近期热度分（指数衰减加权）----
    decay = 0.92  # 衰减因子，每期权重衰减 8%
    recency_scores = {}
    for n in range(10):
        score = 0.0
        weight = 1.0
        total_weight = 0.0
        # 从最新到最旧遍历 recent window 期
        recent = history[-hot_window:]
        for row in reversed(recent):
            total_weight += weight
            if row["号码"][pos] == n:
                score += weight
            weight *= decay
        recency_scores[n] = score / total_weight if total_weight > 0 else 0

    # ---- 3. 遗漏分 ----
    # 计算每个号码的遗漏值
    missing = {}
    for n in range(10):
        gap = 0
        for row in reversed(history):
            if row["号码"][pos] == n:
                break
            gap += 1
        missing[n] = gap

    # 用 sigmoid 转换：遗漏偏离均值越多，得分越高
    missing_vals = list(missing.values())
    mean_miss = np.mean(missing_vals) if missing_vals else 0
    std_miss = np.std(missing_vals) if missing_vals else 1
    if std_miss == 0:
        std_miss = 1

    missing_scores = {}
    for n in range(10):
        z = (missing[n] - mean_miss) / std_miss
        missing_scores[n] = 1.0 / (1.0 + math.exp(-z))  # sigmoid

    # ---- 4. 周期分 ----
    # 如果当前遗漏 > 历史平均间隔，说明"该出了"
    cycle_scores = {}
    for n in range(10):
        if intervals[n]:
            avg_interval = np.mean(intervals[n])
            if avg_interval > 0:
                ratio = missing[n] / avg_interval
                # ratio > 1 说明当前遗漏超过平均间隔
                cycle_scores[n] = min(ratio / 3.0, 1.0)  # 压制到 [0, 1]
            else:
                cycle_scores[n] = 0.0
        else:
            cycle_scores[n] = 0.5  # 无历史数据取中性

    # ---- 综合 ----
    final_scores = {}
    for n in range(10):
        final_scores[n] = (
            w_freq * freq_scores[n] +
            w_recency * recency_scores[n] +
            w_missing * missing_scores[n] +
            w_cycle * cycle_scores[n]
        )

    ranked = sorted(range(10), key=lambda x: final_scores[x], reverse=True)
    return ranked[:top_n]


def predict_transition(history: list[dict], pos: int, top_n: int = 4) -> list[int]:
    """
    转移矩阵法：基于上一期同位置数字的历史后继分布，选 top_n。
    如果历史数据不足（该数字出现次数少），回退为频率法 top_n。
    """
    if len(history) < 2:
        return list(range(top_n))

    latest = history[-1]["号码"][pos]
    trans_count = Counter()
    # history 是从旧到新排列的，从第二期开始（索引1）往前看
    for i in range(1, len(history)):
        if history[i - 1]["号码"][pos] == latest:
            trans_count[history[i]["号码"][pos]] += 1

    if sum(trans_count.values()) < 10:
        # 数据太少，回退频率法
        freq_counter = Counter()
        for row in history:
            freq_counter[row["号码"][pos]] += 1
        ranked = sorted(range(10), key=lambda x: freq_counter.get(x, 0), reverse=True)
        return ranked[:top_n]

    ranked = sorted(range(10), key=lambda x: trans_count.get(x, 0), reverse=True)
    return ranked[:top_n]


def predict_consensus(history: list[dict], pos: int, top_n: int = 4) -> list[int]:
    """
    共识投票法（回测快速版）：四个独立方法各选 top_n，按得票选 top_n。

    四个快速方法：频率法、冷热法(30期)、遗漏法、转移矩阵法
    得票相同时用历史频率打破平局。
    （analyze.py 完整版使用 5 方法含综合评分法，回测版为效率使用 4 方法）
    """
    # 各方法预测结果
    freq_preds = set(predict_frequency(history, pos, top_n=top_n))
    hot_preds = set(predict_hot_cold(history, pos, window=30, top_n=top_n))
    missing_preds = set(predict_missing(history, pos, top_n=top_n))
    trans_preds = set(predict_transition(history, pos, top_n=top_n))

    # 得票统计
    votes = {n: 0 for n in range(10)}
    for n in freq_preds:
        votes[n] += 1
    for n in hot_preds:
        votes[n] += 1
    for n in missing_preds:
        votes[n] += 1
    for n in trans_preds:
        votes[n] += 1

    # 历史频率作为平局打破依据
    freq_counter = Counter()
    for row in history:
        freq_counter[row["号码"][pos]] += 1

    ranked = sorted(range(10), key=lambda n: (votes[n], freq_counter.get(n, 0)), reverse=True)
    return ranked[:top_n]


# ============================================================
# 回测引擎
# ============================================================

def run_backtest(data: list[dict], min_train: int = 300) -> dict:
    """
    滚动回测：从第 min_train 期开始，逐期用之前的数据预测当期。

    min_train: 最少需要多少期历史数据才开始预测
    """
    results = {
        "总回测期数": 0,
        "方法": {},
    }

    methods = {
        "频率法_top4": lambda hist, pos: predict_frequency(hist, pos, top_n=4),
        "冷热法_10期_top4": lambda hist, pos: predict_hot_cold(hist, pos, window=10, top_n=4),
        "冷热法_20期_top4": lambda hist, pos: predict_hot_cold(hist, pos, window=20, top_n=4),
        "冷热法_30期_top4": lambda hist, pos: predict_hot_cold(hist, pos, window=30, top_n=4),
        "冷热法_50期_top4": lambda hist, pos: predict_hot_cold(hist, pos, window=50, top_n=4),
        "遗漏法_top4": lambda hist, pos: predict_missing(hist, pos, top_n=4),
        "综合评分_top4": lambda hist, pos: predict_comprehensive(hist, pos, top_n=4),
        "转移矩阵_top4": lambda hist, pos: predict_transition(hist, pos, top_n=4),
        "共识投票_top4": lambda hist, pos: predict_consensus(hist, pos, top_n=4),
    }

    # 初始化每个方法的统计
    for name in methods:
        results["方法"][name] = {
            "每位置命中次数": [0] * 5,  # 每个位置命中次数
            "每位置总次数": [0] * 5,
            "全中次数": 0,  # 5个位置全部命中的期数
            "命中0位": 0,
            "命中1位": 0,
            "命中2位": 0,
            "命中3位": 0,
            "命中4位": 0,
            "命中5位": 0,
        }

    # 滚动回测
    for i in range(min_train, len(data)):
        history = data[:i]   # 只用 i 之前的数据
        actual = data[i]["号码"]

        for name, predictor in methods.items():
            preds = [predictor(history, pos) for pos in range(5)]
            hit_count = 0
            for pos in range(5):
                results["方法"][name]["每位置总次数"][pos] += 1
                if actual[pos] in preds[pos]:
                    results["方法"][name]["每位置命中次数"][pos] += 1
                    hit_count += 1

            results["方法"][name][f"命中{hit_count}位"] += 1
            if hit_count == 5:
                results["方法"][name]["全中次数"] += 1

        results["总回测期数"] += 1

    # 计算每个位置命中率
    for name in methods:
        m = results["方法"][name]
        m["每位置命中率"] = []
        for pos in range(5):
            if m["每位置总次数"][pos] > 0:
                rate = m["每位置命中次数"][pos] / m["每位置总次数"][pos] * 100
            else:
                rate = 0.0
            m["每位置命中率"].append(round(rate, 2))
        m["平均命中率"] = round(np.mean(m["每位置命中率"]), 2)
        m["平均命中位数"] = round(
            sum(i * m[f"命中{i}位"] for i in range(6)) / results["总回测期数"], 2
        )

    return results


def print_report(results: dict):
    """打印回测报告"""
    print("\n" + "=" * 70)
    print("                    排列五预测方法回测报告")
    print(f"                    回测期数: {results['总回测期数']} 期")
    print("=" * 70)

    # 表头
    print(f"\n{'方法':<20s} {'位1':>6s} {'位2':>6s} {'位3':>6s} {'位4':>6s} {'位5':>6s} {'平均':>7s} {'均命中':>6s}")
    print("-" * 70)

    methods = results["方法"]
    # 按平均命中率排序
    sorted_methods = sorted(methods.items(), key=lambda x: x[1]["平均命中率"], reverse=True)

    for name, m in sorted_methods:
        rates = " ".join(f"{r:5.1f}%" for r in m["每位置命中率"])
        print(f"{name:<20s} {rates}  {m['平均命中率']:5.1f}%  {m['平均命中位数']:5.2f}位")

    print("-" * 70)
    print("注：'位1'~'位5' 为各位置 top-4 候选命中率")
    print("     '平均' 为五位置平均命中率")
    print("     '均命中' 为平均每期命中位数（满分为5.0）")
    print("     理论随机期望：每位置 40%，平均命中 2.0 位")

    # 命中分布详情
    print(f"\n{'方法':<20s} {'0位':>6s} {'1位':>6s} {'2位':>6s} {'3位':>6s} {'4位':>6s} {'5位':>6s}")
    print("-" * 70)
    for name, m in sorted_methods:
        total = results["总回测期数"]
        dist = " ".join(f"{m[f'命中{i}位'] / total * 100:5.1f}%" for i in range(6))
        print(f"{name:<20s} {dist}")


def main():
    csv_path = sys.argv[1] if len(sys.argv) > 1 else DEFAULT_DATA
    data = load_data(csv_path)
    print(f"加载数据: {len(data)} 期 ({data[0]['期号']} ~ {data[-1]['期号']})")

    # 最少需要 300 期训练数据才开始回测
    min_train = min(300, len(data) // 3)
    print(f"最少训练期数: {min_train}")
    print(f"实际回测期数: {len(data) - min_train}")

    results = run_backtest(data, min_train=min_train)
    print_report(results)

    # 保存 JSON
    ensure_output_dir()
    json_path = os.path.join(OUTPUT_DIR, "backtest_results.json")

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

    print(f"\n[JSON] 回测结果 → {json_path}")
    print("回测完成！")


if __name__ == "__main__":
    main()
