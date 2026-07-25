#!/usr/bin/env python3
"""
排列五统计分析脚本
对历史开奖数据进行多维度统计分析，输出统计报告和可视化图表。

分析维度：
- 各位置号码频率分布
- 冷热号分析
- 遗漏值分析（含历史平均/最大遗漏）
- 和值趋势
- 跨度分析
- 奇偶比 / 大小比
- 012路分析（除3余数）
- 质合比分析
- 位置转移矩阵
- 趋势信号检测
- 重号、连号模式
- 共识投票预测
"""

import os
import sys
import csv
import json
from collections import Counter, defaultdict
from typing import Optional

import numpy as np

# MATPLOTLIB 中文支持
import matplotlib
matplotlib.use("Agg")  # 非交互式后端
import matplotlib.pyplot as plt
import matplotlib.font_manager as fm

# 尝试设置中文字体
def _setup_chinese_font():
    """尝试查找并使用系统中文字体"""
    # 常见中文字体名称
    candidates = [
        "SimHei", "Microsoft YaHei", "WenQuanYi Micro Hei",
        "Noto Sans CJK SC", "Source Han Sans SC", "PingFang SC",
        "STHeiti", "Heiti SC", "AR PL UMing CN", "WenQuanYi Zen Hei",
        "DejaVu Sans",
    ]
    for name in candidates:
        try:
            fm.findfont(name, fallback_to_default=False)
            plt.rcParams["font.sans-serif"] = [name, "DejaVu Sans"]
            plt.rcParams["axes.unicode_minus"] = False
            return name
        except Exception:
            continue
    plt.rcParams["font.sans-serif"] = ["DejaVu Sans"]
    plt.rcParams["axes.unicode_minus"] = False
    return "DejaVu Sans"

_setup_chinese_font()


SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
DATA_DIR = os.path.join(SCRIPT_DIR, "..", "data")
DEFAULT_DATA = os.path.join(DATA_DIR, "pl5_history.csv")
OUTPUT_DIR = os.path.join(DATA_DIR, "analysis")


def load_data(csv_path: str = DEFAULT_DATA) -> list[dict]:
    """加载历史数据"""
    if not os.path.exists(csv_path):
        print(f"错误：数据文件不存在: {csv_path}")
        print("请先运行 fetch_data.py 获取数据")
        sys.exit(1)

    results = []
    with open(csv_path, "r", encoding="utf-8-sig") as f:
        reader = csv.DictReader(f)
        for row in reader:
            results.append({
                "期号": row["期号"],
                "号码1": int(row["号码1"]),
                "号码2": int(row["号码2"]),
                "号码3": int(row["号码3"]),
                "号码4": int(row["号码4"]),
                "号码5": int(row["号码5"]),
            })
    return results


def ensure_output_dir():
    """确保输出目录存在"""
    os.makedirs(OUTPUT_DIR, exist_ok=True)


# ---- 分析函数 ----

def analyze_position_frequency(data: list[dict]) -> dict:
    """
    分析每个位置的号码频率分布。
    返回 {pos: {num: count}} 结构。
    """
    positions = {1: Counter(), 2: Counter(), 3: Counter(), 4: Counter(), 5: Counter()}
    for row in data:
        for pos in range(1, 6):
            num = row[f"号码{pos}"]
            positions[pos][num] += 1

    total = len(data)
    freq_pct = {}
    for pos in range(1, 6):
        freq_pct[pos] = {num: count / total * 100 for num, count in positions[pos].items()}
        # 补全 0-9
        for i in range(10):
            if i not in freq_pct[pos]:
                freq_pct[pos][i] = 0.0

    return freq_pct


def analyze_hot_cold(data: list[dict], recent_n: int = 30) -> dict:
    """
    冷热号分析。
    - 热号：近N期内出现频率最高的号码
    - 冷号：近N期内出现频率最低的号码
    - 温号：其余号码
    """
    recent = data[:recent_n]  # 最新N期
    positions = {1: Counter(), 2: Counter(), 3: Counter(), 4: Counter(), 5: Counter()}
    for row in recent:
        for pos in range(1, 6):
            num = row[f"号码{pos}"]
            positions[pos][num] += 1

    result = {}
    for pos in range(1, 6):
        counts = positions[pos]
        sorted_nums = sorted(range(10), key=lambda x: counts.get(x, 0), reverse=True)
        hot = sorted_nums[:3]
        cold = sorted_nums[-3:]
        warm = sorted_nums[3:-3]
        result[pos] = {
            "热号": hot,
            "温号": warm,
            "冷号": cold,
            "频率": {n: counts.get(n, 0) for n in range(10)},
        }

    return result


def analyze_missing(data: list[dict]) -> dict:
    """
    遗漏值分析：每个位置每个号码自上次出现以来遗漏了多少期。
    """
    positions = {1: {}, 2: {}, 3: {}, 4: {}, 5: {}}

    for pos in range(1, 6):
        missing = {}
        for num in range(10):
            missing[num] = -1  # -1 表示从未出现

        for i, row in enumerate(data):
            current_num = row[f"号码{pos}"]
            for num in range(10):
                if missing[num] == -1:
                    missing[num] = i if num != current_num else 0
            missing[current_num] = 0
            # 每过一期，未出现的号码遗漏+1
            for num in range(10):
                if num != current_num and missing[num] != -1:
                    missing[num] += 1

        positions[pos] = missing

    return positions


def analyze_sum_trend(data: list[dict]) -> dict:
    """
    和值分析：每期五个号码之和的趋势。
    和值范围：0-45，理论均值 22.5
    """
    sums = []
    for row in data:
        s = sum(row[f"号码{i}"] for i in range(1, 6))
        sums.append(s)

    arr = np.array(sums)

    # 和值区间分布
    bins = [(0, 10), (11, 15), (16, 20), (21, 25), (26, 30), (31, 35), (36, 45)]
    bin_counts = {}
    for low, high in bins:
        bin_counts[f"{low}-{high}"] = np.sum((arr >= low) & (arr <= high))

    return {
        "最近20期和值": sums[:20][::-1],
        "均值": float(np.mean(arr)),
        "标准差": float(np.std(arr)),
        "最小值": int(np.min(arr)),
        "最大值": int(np.max(arr)),
        "近10期均值": float(np.mean(arr[:10])),
        "区间分布": bin_counts,
        "最新和值": sums[0] if sums else 0,
    }


def analyze_span(data: list[dict]) -> dict:
    """
    跨度分析：每期最大号码 - 最小号码。
    跨度范围：0-9
    """
    spans = []
    for row in data:
        nums = [row[f"号码{i}"] for i in range(1, 6)]
        span = max(nums) - min(nums)
        spans.append(span)

    arr = np.array(spans)
    span_dist = {i: int(np.sum(arr == i)) for i in range(10)}

    return {
        "最近20期跨度": spans[:20][::-1],
        "均值": float(np.mean(arr)),
        "常见跨度": sorted(span_dist.items(), key=lambda x: x[1], reverse=True)[:3],
        "分布": span_dist,
        "最新跨度": spans[0] if spans else 0,
    }


def analyze_odd_even(data: list[dict]) -> dict:
    """
    奇偶比分析。
    """
    ratios = []
    for row in data:
        nums = [row[f"号码{i}"] for i in range(1, 6)]
        odd_count = sum(1 for n in nums if n % 2 == 1)
        ratios.append(f"{odd_count}:{5 - odd_count}")

    ratio_counts = Counter(ratios)

    return {
        "最近20期奇偶比": ratios[:20][::-1],
        "分布": dict(ratio_counts.most_common()),
        "最常见": ratio_counts.most_common(1)[0] if ratio_counts else "",
    }


def analyze_big_small(data: list[dict]) -> dict:
    """
    大小比分析：大号(5-9)，小号(0-4)。
    """
    ratios = []
    for row in data:
        nums = [row[f"号码{i}"] for i in range(1, 6)]
        big_count = sum(1 for n in nums if n >= 5)
        ratios.append(f"{big_count}:{5 - big_count}")

    ratio_counts = Counter(ratios)

    return {
        "最近20期大小比": ratios[:20][::-1],
        "分布": dict(ratio_counts.most_common()),
        "最常见": ratio_counts.most_common(1)[0] if ratio_counts else "",
    }


def analyze_012_road(data: list[dict]) -> dict:
    """
    012路分析（除3余数分类）。
    0路: 0,3,6,9
    1路: 1,4,7
    2路: 2,5,8

    返回每位置各路出现频率、整体路数比分布、最近20期每位置路数序列。
    """
    ROAD_0 = {0, 3, 6, 9}
    ROAD_1 = {1, 4, 7}
    ROAD_2 = {2, 5, 8}

    def get_road(n: int) -> int:
        if n in ROAD_0:
            return 0
        if n in ROAD_1:
            return 1
        return 2

    # 每位置各路计数
    pos_road_counts = {}
    for pos in range(1, 6):
        pos_road_counts[str(pos)] = {0: 0, 1: 0, 2: 0}
        for row in data:
            road = get_road(row[f"号码{pos}"])
            pos_road_counts[str(pos)][road] += 1

    # 整体路数比分布（每位各路统一计数后）
    road_ratio_dist = Counter()
    for row in data:
        roads = [get_road(row[f"号码{p}"]) for p in range(1, 6)]
        rc = Counter(roads)
        ratio_str = f"{rc[0]}:{rc[1]}:{rc[2]}"
        road_ratio_dist[ratio_str] += 1

    # 最近20期每位置的各路数
    recent_roads = {}
    for pos in range(1, 6):
        recent_roads[str(pos)] = [get_road(row[f"号码{pos}"]) for row in data[:20]]

    return {
        "每位置路数计数": pos_road_counts,
        "整体路数比分布": dict(road_ratio_dist.most_common(5)),
        "最近20期路数": recent_roads,
        "分类规则": {"0路": [0, 3, 6, 9], "1路": [1, 4, 7], "2路": [2, 5, 8]},
    }


def analyze_prime_composite(data: list[dict]) -> dict:
    """
    质合比分析。
    质数: 2,3,5,7
    合数: 0,1,4,6,8,9
    """
    PRIMES = {2, 3, 5, 7}

    ratios = []
    for row in data:
        nums = [row[f"号码{i}"] for i in range(1, 6)]
        prime_count = sum(1 for n in nums if n in PRIMES)
        ratios.append(f"{prime_count}:{5 - prime_count}")

    ratio_counts = Counter(ratios)

    return {
        "最近20期质合比": ratios[:20][::-1],
        "分布": dict(ratio_counts.most_common()),
        "最常见": ratio_counts.most_common(1)[0] if ratio_counts else "",
    }


def analyze_missing_enhanced(data: list[dict]) -> dict:
    """
    增强遗漏值分析：当前遗漏 + 历史平均遗漏 + 历史最大遗漏 + 回补压力比。
    """
    positions = {}
    total = len(data)

    for pos in range(1, 6):
        # 记录每个号码每次出现的索引(从新到旧，0=最新)
        all_seen_positions = {n: [] for n in range(10)}
        for i, row in enumerate(data):
            n = row[f"号码{pos}"]
            all_seen_positions[n].append(i)

        result = {}
        for n in range(10):
            seen = all_seen_positions[n]
            current_gap = seen[0] if seen else total  # 当前遗漏：最近一次离现在几期
            if len(seen) < 2:
                avg_gap = None if len(seen) == 0 else current_gap
                max_gap = current_gap
            else:
                gaps = [seen[j] - seen[j + 1] - 1 for j in range(len(seen) - 1)]
                avg_gap = np.mean(gaps) if gaps else current_gap
                max_gap = max(gaps)
            # 回补压力比 = 当前遗漏 / 平均遗漏（>1表示超过平均，可能回补）
            pressure = round(current_gap / avg_gap, 2) if avg_gap and avg_gap > 0 else None

            result[str(n)] = {
                "当前遗漏": current_gap,
                "平均遗漏": round(float(avg_gap), 1) if avg_gap else None,
                "最大遗漏": int(max_gap),
                "回补压力比": pressure,
            }

        positions[str(pos)] = result

    return positions


def analyze_position_transition(data: list[dict]) -> dict:
    """
    位置转移矩阵：对每个位置，统计每个数字出现后下一期同位置出现各数字的频次。
    返回 top-3 后继数字及概率。
    """
    transitions = {}
    total = len(data)

    for pos in range(1, 6):
        # 构建转移计数：{current_num: {next_num: count}}
        trans_count = {n: Counter() for n in range(10)}
        # data[0] 最新，data[total-1] 最旧
        # 从新到旧遍历：data[i] 是 current, data[i+1] 是 prev（即 previous draw, 再往前的）
        for i in range(total - 1):
            current_num = data[i][f"号码{pos}"]
            prev_num = data[i + 1][f"号码{pos}"]
            # 反转视角：prev_num → current_num 是正常的转移方向
            trans_count[prev_num][current_num] += 1

        # 对每个前驱号码，计算 top-3 后继
        top_transitions = {}
        for n in range(10):
            total_trans = sum(trans_count[n].values())
            if total_trans > 0:
                top3 = trans_count[n].most_common(3)
                top_transitions[str(n)] = [
                    {"后继": num, "次数": cnt, "概率": round(cnt / total_trans * 100, 1)}
                    for num, cnt in top3
                ]
            else:
                top_transitions[str(n)] = []

        transitions[str(pos)] = top_transitions

    # 提取最新一期各位置数字的后继推荐
    latest_transition_hints = {}
    if total >= 1:
        for pos in range(1, 6):
            latest_num = data[0][f"号码{pos}"]  # 最新一期的数字
            hints = transitions[str(pos)].get(str(latest_num), [])
            latest_transition_hints[str(pos)] = {
                "上期数字": latest_num,
                "历史后继": hints,
            }

    return {
        "转移矩阵": transitions,
        "最新一期后继提示": latest_transition_hints,
    }


def analyze_trend_signals(data: list[dict], window: int = 30) -> dict:
    """
    趋势信号检测：对每个位置每个数字，基于最近 window 期的出现模式判定趋势。
    返回 ↑上升 / ↓下降 / →平稳。
    """
    signals = {}

    for pos in range(1, 6):
        pos_signals = {}
        for n in range(10):
            # 将 window 期分为前半和后半，比较频率
            if len(data) < window:
                half = len(data) // 2
                first = data[:half]
                second = data[half:]
            else:
                first = data[window // 2 : window]
                second = data[: window // 2]

            first_count = sum(1 for row in first if row[f"号码{pos}"] == n)
            second_count = sum(1 for row in second if row[f"号码{pos}"] == n)

            if second_count > first_count + 1:
                trend = "↑上升"
            elif first_count > second_count + 1:
                trend = "↓下降"
            else:
                trend = "→平稳"

            pos_signals[str(n)] = {
                "趋势": trend,
                "前半频率": first_count,
                "后半频率": second_count,
            }

        signals[str(pos)] = pos_signals

    return signals


def analyze_repeat_pattern(data: list[dict]) -> dict:
    """
    重号分析：与上一期相比重复的号码个数。
    """
    repeats = []
    for i in range(len(data) - 1):
        current = {data[i][f"号码{j}"] for j in range(1, 6)}
        prev = {data[i + 1][f"号码{j}"] for j in range(1, 6)}
        repeat_count = len(current & prev)
        repeats.append(repeat_count)

    dist = Counter(repeats)

    return {
        "最近20期重号数": repeats[:20][::-1] if repeats else [],
        "分布": {k: dist.get(k, 0) for k in range(6)},
        "最常见重号数": dist.most_common(1)[0][0] if dist else 0,
        "平均重号数": np.mean(repeats) if repeats else 0,
    }


def analyze_consecutive(data: list[dict]) -> dict:
    """
    连号分析：是否有连续号码出现（如 3,4 或 7,8）。
    """
    has_consecutive = []
    for row in data:
        nums = sorted(row[f"号码{i}"] for i in range(1, 6))
        found = False
        for j in range(len(nums) - 1):
            if nums[j + 1] - nums[j] == 1:
                found = True
                break
        has_consecutive.append(1 if found else 0)

    total = len(has_consecutive)
    yes_count = sum(has_consecutive)

    return {
        "最近20期是否有连号": has_consecutive[:20][::-1],
        "出现连号比例": f"{yes_count / total * 100:.1f}%" if total > 0 else "N/A",
        "连号期数": yes_count,
        "总期数": total,
    }


def analyze_last_n_draws(data: list[dict], n: int = 30) -> list:
    """返回最近N期的号码摘要"""
    return [
        {
            "期号": d["期号"],
            "号码": [d["号码1"], d["号码2"], d["号码3"], d["号码4"], d["号码5"]],
            "和值": sum(d[f"号码{i}"] for i in range(1, 6)),
        }
        for d in data[:n]
    ]


# ---- 综合评分预测 ----

def predict_comprehensive(data: list[dict], top_n: int = 4) -> dict:
    """
    综合评分法：对每个位置每个号码进行多维度加权打分，选出 top_n 个候选。

    评分维度及权重（基于回测优化）：
    - 历史频率分 (25%): 该号码在全部历史数据中的出现频率
    - 近期热度分 (35%): 指数衰减加权的近期出现频率（越近权重越大）
    - 遗漏回补分 (25%): 遗漏值偏离均值越多，回补概率越高
    - 周期规律分 (15%): 当前遗漏 vs 历史平均间隔的比值

    回测结论：7370 期滚动验证，所有方法（包括本方法）每位置命中率均
    在 39%-41% 之间，与理论随机期望 40% 一致。排列五本质随机，预测
    结果仅供 LLM 分析参考，不能作为选号保证。

    返回结构：
    {
        "方法": "综合评分法",
        "回测说明": "...",
        "各位置候选": {
            "1": [{"号码": 5, "得分": 0.85}, ...],  # 按得分降序
            ...
        }
    }
    """
    import math
    from collections import defaultdict

    total = len(data)
    hot_window = 50  # 近期热度窗口
    decay = 0.92     # 指数衰减因子

    w_freq = 0.20
    w_recency = 0.30
    w_missing = 0.25
    w_cycle = 0.15
    w_warm = 0.10       # 新增：温号回补奖励（遗漏6-20期锥形加分）

    position_candidates = {}

    for pos in range(1, 6):
        # ---- 1. 历史频率 ----
        freq_counter = Counter()
        intervals = defaultdict(list)
        last_seen = {}
        for i, row in enumerate(data):
            num = row[f"号码{pos}"]
            freq_counter[num] += 1
            if num in last_seen:
                intervals[num].append(i - last_seen[num])
            last_seen[num] = i

        freq_scores = {}
        for n in range(10):
            freq_scores[n] = freq_counter.get(n, 0) / total if total > 0 else 0

        # ---- 2. 近期热度（指数衰减） ----
        recency_scores = {}
        for n in range(10):
            score = 0.0
            weight = 1.0
            total_weight = 0.0
            recent = data[-hot_window:]
            for row in reversed(recent):
                total_weight += weight
                if row[f"号码{pos}"] == n:
                    score += weight
                weight *= decay
            recency_scores[n] = score / total_weight if total_weight > 0 else 0

        # ---- 3. 遗漏分（sigmoid 归一化） ----
        # v4修复：从最新期向前迭代（data[0]=最新），匹配 analyze_missing 逻辑
        missing = {}
        for n in range(10):
            gap = 0
            for row in data:
                if row[f"号码{pos}"] == n:
                    break
                gap += 1
            missing[n] = gap

        missing_vals = list(missing.values())
        mean_miss = np.mean(missing_vals)
        std_miss = np.std(missing_vals) if np.std(missing_vals) > 0 else 1.0

        missing_scores = {}
        for n in range(10):
            z = (missing[n] - mean_miss) / std_miss
            missing_scores[n] = 1.0 / (1.0 + math.exp(-z))

        # ---- 4. 周期分 ----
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

        # ---- 5. 温号回补奖励（v4新增）----
        warm_scores = {}
        for n in range(10):
            om = missing[n]
            if 6 <= om <= 20:
                # 锥形加分：遗漏13期（温区中央）得满分1.0，向两端线性衰减
                warm_scores[n] = 1.0 - abs(om - 13) / 7.0
            else:
                warm_scores[n] = 0.0

        # ---- 加权综合 ----
        final_scores = {}
        for n in range(10):
            final_scores[n] = round(
                w_freq * freq_scores[n] +
                w_recency * recency_scores[n] +
                w_missing * missing_scores[n] +
                w_cycle * cycle_scores[n] +
                w_warm * warm_scores[n], 4
            )

        # ---- 遗漏=0 惩罚因子（v4新增）：上期刚出的号码自动降级 ----
        om0_penalty = 0.70
        for n in range(10):
            if missing[n] == 0:
                final_scores[n] = round(final_scores[n] * om0_penalty, 4)

        # 排序取 top_n
        ranked = sorted(range(10), key=lambda x: final_scores[x], reverse=True)
        position_candidates[str(pos)] = [
            {"号码": n, "得分": final_scores[n]} for n in ranked[:top_n]
        ]

    return {
        "方法": "综合评分法（频率20% + 近期热度30% + 遗漏回补25% + 周期规律15% + 温号回补10%；遗漏0期自动惩罚×0.70）",
        "回测说明": (
            "7370期滚动回测：每位置 top-4 命中率 ~40%（= 理论随机期望），"
            "平均每期命中 2.0 位。所有统计方法均无法超越随机基线，"
            "预测仅供参考，不能作为选号保证。"
        ),
        "各位置候选": position_candidates,
    }


def predict_consensus(data: list[dict], top_n: int = 4) -> dict:
    """
    共识投票法：同时运行六个独立方法（v4新增温号回补法），按得票数选出 top_n。

    六个方法：
    1. 频率法（全历史）
    2. 冷热法（近30期）
    3. 遗漏法
    4. 综合评分法
    5. 转移矩阵法（基于上一期数字的历史后继 top-2）
    6. 温号回补法（遗漏6-20期按遗漏降序）

    每位置对每个数字统计被多少方法选中，按票数选 top_n。
    得票相同时用综合评分法得分打破平局。
    """
    total = len(data)

    # 获取各方法预测结果
    def _freq_top4(history, pos):
        counter = Counter()
        for row in history:
            counter[row[f"号码{pos}"]] += 1
        ranked = sorted(range(10), key=lambda x: counter.get(x, 0), reverse=True)
        return ranked[:top_n]

    def _hot_top4(history, pos, window=30):
        recent = history[:window]
        counter = Counter()
        for row in recent:
            counter[row[f"号码{pos}"]] += 1
        ranked = sorted(range(10), key=lambda x: counter.get(x, 0), reverse=True)
        return ranked[:top_n]

    def _missing_top4(history, pos):
        missing = {n: 0 for n in range(10)}
        for row in history:
            current_num = row[f"号码{pos}"]
            for n in range(10):
                if n != current_num:
                    missing[n] += 1
                else:
                    missing[n] = 0
        ranked = sorted(range(10), key=lambda x: missing[x], reverse=True)
        return ranked[:top_n]

    def _transition_top4(history, pos):
        if len(history) < 2:
            return list(range(top_n))
        latest = history[0][f"号码{pos}"]
        # 统计该数字的历史后继
        trans_count = Counter()
        for i in range(len(history) - 1):
            if history[i + 1][f"号码{pos}"] == latest:
                trans_count[history[i][f"号码{pos}"]] += 1
        ranked = sorted(range(10), key=lambda x: trans_count.get(x, 0), reverse=True)
        # 如果转移数据太少，补充频率法 top
        if sum(trans_count.values()) < 10:
            ranked = ranked[:2] + [n for n in _freq_top4(history, pos) if n not in ranked[:2]]
            ranked = ranked[:top_n]
        return ranked[:top_n]

    def _warm_recovery_top4(history, pos):
        """温号回补法（v4新增）：遗漏6-20期中按遗漏值降序取top-4"""
        missing = {n: 0 for n in range(10)}
        for row in history:
            current_num = row[f"号码{pos}"]
            for n in range(10):
                if n != current_num:
                    missing[n] += 1
                else:
                    missing[n] = 0
        # 筛选遗漏6-20的温号，遗漏越大越优先
        warm_candidates = [(n, missing[n]) for n in range(10) if 6 <= missing[n] <= 20]
        warm_candidates.sort(key=lambda x: x[1], reverse=True)
        result = [n for n, _ in warm_candidates[:top_n]]
        # 如果温号不足4个，用遗漏法补足
        if len(result) < top_n:
            missing_ranked = sorted(range(10), key=lambda x: missing[x], reverse=True)
            for n in missing_ranked:
                if n not in result:
                    result.append(n)
                if len(result) >= top_n:
                    break
        return result[:top_n]

    # 综合评分法排序（用于平局打破）
    comp_pred = predict_comprehensive(data, top_n=top_n)
    comp_scores = {}
    for pos_str in ["1", "2", "3", "4", "5"]:
        comp_scores[pos_str] = {c["号码"]: c["得分"] for c in comp_pred["各位置候选"][pos_str]}

    position_candidates = {}
    vote_details = {}

    for pos in range(1, 6):
        pos_str = str(pos)
        # 六个方法各自投票（v4新增：温号回补法）
        methods = {
            "频率法": _freq_top4(data, pos),
            "冷热法(30期)": _hot_top4(data, pos),
            "遗漏法": _missing_top4(data, pos),
            "综合评分法": [c["号码"] for c in comp_pred["各位置候选"][pos_str]],
            "转移矩阵法": _transition_top4(data, pos),
            "温号回补法": _warm_recovery_top4(data, pos),
        }

        # 统计每个数字得票
        votes = {n: 0 for n in range(10)}
        voter_list = {n: [] for n in range(10)}
        for method_name, candidates in methods.items():
            for n in candidates:
                votes[n] += 1
                voter_list[n].append(method_name)

        # 按得票数排序，票数相同按综合评分
        ranked = sorted(range(10), key=lambda n: (votes[n], comp_scores[pos_str].get(n, 0)), reverse=True)
        position_candidates[pos_str] = [
            {"号码": n, "得票": votes[n], "方法": voter_list[n]} for n in ranked[:top_n]
        ]
        vote_details[pos_str] = {
            "各方法候选": methods,
            "各数字得票": {str(n): votes[n] for n in range(10)},
        }

    return {
        "方法": "共识投票法（6方法等权投票：频率+冷热+遗漏+综合评分+转移矩阵+温号回补）",
        "各位置候选": position_candidates,
        "投票详情": vote_details,
    }


# ---- 可视化 ----

def plot_frequency_heatmap(freq: dict, total: int):
    """绘制频率热力图"""
    fig, axes = plt.subplots(1, 5, figsize=(16, 4), sharey=True)
    fig.suptitle(f"各位置号码频率分布 (共{total}期)", fontsize=14, fontweight="bold")

    for pos in range(1, 6):
        ax = axes[pos - 1]
        nums = list(range(10))
        freqs = [freq[pos].get(i, 0) for i in nums]
        colors = plt.cm.RdYlGn(np.array(freqs) / max(freqs) if max(freqs) > 0 else 0)
        ax.bar(nums, freqs, color=colors, edgecolor="gray", linewidth=0.5)
        ax.set_title(f"第{pos}位", fontsize=12)
        ax.set_xticks(nums)
        ax.set_xlabel("号码")
        if pos == 1:
            ax.set_ylabel("频率(%)")

    plt.tight_layout()
    path = os.path.join(OUTPUT_DIR, "frequency.png")
    plt.savefig(path, dpi=150, bbox_inches="tight")
    plt.close()
    print(f"  [图表] 频率分布图 → {path}")


def plot_sum_trend(sums: list):
    """绘制和值趋势图"""
    fig, ax = plt.subplots(figsize=(14, 5))
    x = list(range(len(sums)))
    ax.plot(x, sums, color="#2196F3", linewidth=1, alpha=0.8)
    ax.axhline(y=22.5, color="red", linestyle="--", alpha=0.5, label="理论均值 22.5")
    ax.fill_between(x, sums, 22.5, alpha=0.1, color="#2196F3")
    ax.set_title("和值趋势", fontsize=14, fontweight="bold")
    ax.set_xlabel("期数(从新到旧)")
    ax.set_ylabel("和值")
    ax.legend()
    ax.grid(True, alpha=0.3)
    plt.tight_layout()
    path = os.path.join(OUTPUT_DIR, "sum_trend.png")
    plt.savefig(path, dpi=150, bbox_inches="tight")
    plt.close()
    print(f"  [图表] 和值趋势图 → {path}")


def plot_missing_heatmap(missing: dict):
    """绘制遗漏值热力图"""
    fig, axes = plt.subplots(1, 5, figsize=(16, 4), sharey=True)
    fig.suptitle("各位置号码遗漏值", fontsize=14, fontweight="bold")

    for pos in range(1, 6):
        ax = axes[pos - 1]
        nums = list(range(10))
        vals = [missing[pos].get(i, -1) for i in nums]
        # 用颜色深浅表示遗漏期数
        max_val = max(v for v in vals if v >= 0) if any(v >= 0 for v in vals) else 1
        colors = [plt.cm.Reds(v / max_val if v >= 0 and max_val > 0 else 0) for v in vals]
        ax.bar(nums, [max(v, 0) for v in vals], color=colors, edgecolor="gray", linewidth=0.5)
        ax.set_title(f"第{pos}位")
        ax.set_xticks(nums)
        if pos == 1:
            ax.set_ylabel("遗漏期数")
        # 标注数值
        for i, v in enumerate(vals):
            if v >= 0:
                ax.text(i, v + 0.3, str(v), ha="center", fontsize=8)

    plt.tight_layout()
    path = os.path.join(OUTPUT_DIR, "missing.png")
    plt.savefig(path, dpi=150, bbox_inches="tight")
    plt.close()
    print(f"  [图表] 遗漏值图 → {path}")


def plot_hot_cold(hot_cold: dict):
    """绘制冷热号图"""
    fig, axes = plt.subplots(1, 5, figsize=(16, 4))
    fig.suptitle("冷热号分析 (近30期)", fontsize=14, fontweight="bold")

    for pos in range(1, 6):
        ax = axes[pos - 1]
        for num, count in hot_cold[pos]["频率"].items():
            if num in hot_cold[pos]["热号"]:
                color = "#F44336"  # 红=热
            elif num in hot_cold[pos]["冷号"]:
                color = "#2196F3"  # 蓝=冷
            else:
                color = "#9E9E9E"  # 灰=温
            ax.bar(num, count, color=color, edgecolor="gray", linewidth=0.5)
        ax.set_title(f"第{pos}位")
        ax.set_xticks(range(10))

    plt.tight_layout()
    path = os.path.join(OUTPUT_DIR, "hot_cold.png")
    plt.savefig(path, dpi=150, bbox_inches="tight")
    plt.close()
    print(f"  [图表] 冷热号图 → {path}")


# ---- 报告输出 ----


def _build_warm_ranking(data: list[dict], hot_cold: dict, trend_info: dict) -> dict:
    """
    v4新增：构建温号排名，帮助LLM快速识别"临界温号"。

    对每个位置，列出遗漏6-20期的所有温号，按遗漏值降序排列。
    包含：号码、遗漏值、30期频率、趋势信号。
    """
    warm_ranking = {}
    for pos in range(1, 6):
        pos_str = str(pos)
        # 从 hot_cold 中获取温号列表和频率（注意：hot_cold key 是整数）
        warm_list = hot_cold[pos].get("温号", [])
        freq_map = hot_cold[pos].get("频率", {})

        # 计算精确遗漏值（从最新期向前迭代，匹配 analyze_missing 逻辑）
        missing = {}
        for n in range(10):
            gap = 0
            for row in data:
                if row[f"号码{pos}"] == n:
                    break
                gap += 1
            missing[n] = gap

        warm_items = []
        for n in warm_list:
            om = missing.get(n, 0)
            if 6 <= om <= 20:
                trend = trend_info.get(pos_str, {}).get(str(n), {}).get("趋势", "?")
                warm_items.append({
                    "号码": n,
                    "遗漏": om,
                    "30期频率": freq_map.get(str(n), freq_map.get(n, 0)),
                    "趋势": trend,
                })

        # 按遗漏值降序
        warm_items.sort(key=lambda x: x["遗漏"], reverse=True)
        warm_ranking[pos_str] = warm_items

    return warm_ranking


def print_report(data: list[dict]):
    """打印完整的统计分析报告"""
    print("\n" + "=" * 60)
    print("           排列五统计分析报告")
    print(f"           数据范围: {data[-1]['期号']} - {data[0]['期号']}")
    print(f"           共 {len(data)} 期")
    print("=" * 60)

    # 1. 频率分析
    freq = analyze_position_frequency(data)
    print("\n【一、各位置号码频率分布】")
    print("-" * 40)
    for pos in range(1, 6):
        sorted_freq = sorted(freq[pos].items(), key=lambda x: x[1], reverse=True)
        top3 = ", ".join(f"{n}({p:.1f}%)" for n, p in sorted_freq[:3])
        print(f"  第{pos}位 TOP3: {top3}")

    # 2. 冷热号
    hot_cold = analyze_hot_cold(data)
    print("\n【二、冷热号分析 (近30期)】")
    print("-" * 40)
    for pos in range(1, 6):
        hc = hot_cold[pos]
        print(f"  第{pos}位: 热号={hc['热号']} | 冷号={hc['冷号']}")

    # 3. 遗漏值（增强版）
    missing_enhanced = analyze_missing_enhanced(data)
    print("\n【三、遗漏值分析（含历史对比）】")
    print("-" * 40)
    for pos in range(1, 6):
        pos_str = str(pos)
        items = []
        for n in range(10):
            info = missing_enhanced[pos_str][str(n)]
            pressure = info.get("回补压力比")
            p_str = f"压力={pressure}" if pressure is not None else "N/A"
            items.append((n, info["当前遗漏"], p_str))
        items.sort(key=lambda x: x[1], reverse=True)
        top3_str = ", ".join(f"{n}({v}期,{p})" for n, v, p in items[:3])
        print(f"  第{pos}位 遗漏最大: {top3_str}")

    # 4. 和值
    sum_info = analyze_sum_trend(data)
    print("\n【四、和值分析】")
    print("-" * 40)
    print(f"  最新和值: {sum_info['最新和值']}")
    print(f"  整体均值: {sum_info['均值']:.1f}")
    print(f"  近10期均值: {sum_info['近10期均值']:.1f}")
    print(f"  区间分布: {sum_info['区间分布']}")

    # 5. 跨度
    span_info = analyze_span(data)
    print("\n【五、跨度分析】")
    print("-" * 40)
    print(f"  最新跨度: {span_info['最新跨度']}")
    print(f"  平均跨度: {span_info['均值']:.1f}")
    print(f"  常见跨度: {span_info['常见跨度']}")

    # 6. 奇偶比
    oe_info = analyze_odd_even(data)
    print("\n【六、奇偶比分析】")
    print("-" * 40)
    print(f"  最常见奇偶比: {oe_info['最常见']}")
    print(f"  分布: {oe_info['分布']}")

    # 7. 大小比
    bs_info = analyze_big_small(data)
    print("\n【七、大小比分析】")
    print("-" * 40)
    print(f"  最常见大小比: {bs_info['最常见']}")
    print(f"  分布: {bs_info['分布']}")

    # 8. 012路
    road_info = analyze_012_road(data)
    print("\n【八、012路分析】")
    print("-" * 40)
    print(f"  分类: 0路(0,3,6,9) 1路(1,4,7) 2路(2,5,8)")
    print(f"  最常见路数比: {road_info['整体路数比分布']}")

    # 9. 质合比
    pc_info = analyze_prime_composite(data)
    print("\n【九、质合比分析】")
    print("-" * 40)
    print(f"  质数(2,3,5,7) 合数(0,1,4,6,8,9)")
    print(f"  最常见质合比: {pc_info['最常见']}")

    # 10. 重号
    repeat_info = analyze_repeat_pattern(data)
    print("\n【十、重号模式】")
    print("-" * 40)
    print(f"  平均重号数: {repeat_info['平均重号数']:.1f}")
    print(f"  最常见: {repeat_info['最常见重号数']}个")

    # 11. 连号
    cons_info = analyze_consecutive(data)
    print("\n【十一、连号模式】")
    print("-" * 40)
    print(f"  连号出现比例: {cons_info['出现连号比例']}")

    # 12. 转移矩阵
    trans_info = analyze_position_transition(data)
    print("\n【十二、位置转移矩阵（最新一期后继提示）】")
    print("-" * 40)
    for pos in range(1, 6):
        pos_str = str(pos)
        hint = trans_info["最新一期后继提示"][pos_str]
        successors = hint["历史后继"]
        s_str = ", ".join(f"{s['后继']}({s['概率']}%)" for s in successors)
        print(f"  第{pos}位 上期={hint['上期数字']} → 历史后继: {s_str}")

    # 13. 趋势信号
    trend_info = analyze_trend_signals(data)
    print("\n【十三、趋势信号检测】")
    print("-" * 40)
    for pos in range(1, 6):
        pos_str = str(pos)
        trending_up = [n for n in range(10) if trend_info[pos_str][str(n)]["趋势"] == "↑上升"]
        trending_down = [n for n in range(10) if trend_info[pos_str][str(n)]["趋势"] == "↓下降"]
        print(f"  第{pos}位: ↑上升={trending_up} | ↓下降={trending_down}")

    # 14. 综合评分预测
    print("\n【十四、综合评分预测（供大模型分析参考）】")
    print("-" * 40)
    pred = predict_comprehensive(data)
    print(f"  方法: {pred['方法']}")
    for pos_str in ["1", "2", "3", "4", "5"]:
        candidates = pred["各位置候选"][pos_str]
        nums_str = " ".join(f"{c['号码']}({c['得分']:.3f})" for c in candidates)
        print(f"  第{pos_str}位: {nums_str}")

    # 15. 共识投票
    consensus = predict_consensus(data)
    print("\n【十五、共识投票预测（6方法综合）】")
    print("-" * 40)
    for pos_str in ["1", "2", "3", "4", "5"]:
        candidates = consensus["各位置候选"][pos_str]
        nums_str = " ".join(f"{c['号码']}({c['得票']}票)" for c in candidates)
        print(f"  第{pos_str}位: {nums_str}")

    # v4新增：温号排名
    warm_rank = _build_warm_ranking(data, hot_cold, trend_info)
    print("\n【十六、温号排名（v4新增：遗漏6-20期）】")
    print("-" * 40)
    for pos_str in ["1", "2", "3", "4", "5"]:
        items = warm_rank[pos_str]
        nums_str = " ".join(
            f"{w['号码']}(遗{w['遗漏']}期,频{w['30期频率']},{w['趋势']})" for w in items
        )
        print(f"  第{pos_str}位: {nums_str}")

    print("\n" + "=" * 60)

    # 生成图表（使用简单遗漏格式做热力图）
    missing_simple = analyze_missing(data)
    print("\n生成分析图表...")
    ensure_output_dir()
    plot_frequency_heatmap(freq, len(data))
    plot_missing_heatmap(missing_simple)
    plot_hot_cold(hot_cold)
    plot_sum_trend(sum_info["最近20期和值"])

    # 保存 JSON 报告
    report = {
        "数据范围": {
            "起始期号": data[-1]["期号"],
            "结束期号": data[0]["期号"],
            "总期数": len(data),
        },
        "频率分布": freq,
        "冷热号": hot_cold,
        "遗漏值": missing_enhanced,
        "和值": sum_info,
        "跨度": span_info,
        "奇偶比": oe_info,
        "大小比": bs_info,
        "012路": road_info,
        "质合比": pc_info,
        "重号": repeat_info,
        "连号": cons_info,
        "转移矩阵": trans_info,
        "趋势信号": trend_info,
        "综合评分预测": pred,
        "共识投票预测": consensus,
        "温号排名": _build_warm_ranking(data, hot_cold, trend_info),
        "最近30期": analyze_last_n_draws(data),
    }

    json_path = os.path.join(OUTPUT_DIR, "report.json")
    # 将不可序列化的类型处理
    def convert(obj):
        if isinstance(obj, np.integer):
            return int(obj)
        if isinstance(obj, np.floating):
            return float(obj)
        if isinstance(obj, np.ndarray):
            return obj.tolist()
        if isinstance(obj, dict):
            return {str(k): convert(v) for k, v in obj.items()}
        if isinstance(obj, list):
            return [convert(i) for i in obj]
        return obj

    with open(json_path, "w", encoding="utf-8") as f:
        json.dump(convert(report), f, ensure_ascii=False, indent=2)

    print(f"\n[JSON] 完整报告 → {json_path}")
    print("分析完成！")


def main():
    csv_path = sys.argv[1] if len(sys.argv) > 1 else DEFAULT_DATA
    data = load_data(csv_path)
    print_report(data)


if __name__ == "__main__":
    main()
