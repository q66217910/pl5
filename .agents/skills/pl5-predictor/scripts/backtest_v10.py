#!/usr/bin/env python3
"""
排列五 回测脚本 v10 — 多策略前四位全中率优化

核心改进：
- 支持可配置 pool_size（每位置数字池大小，3~7）
- 多种选号策略对比
- 聚焦前四位全中率（忽略第五位）

策略说明：
  combo_static    组合静态 [4,3,5,2]（固定 pool_size=4）
  freq_static     全历史频率 Top-N
  freq_rolling    滚动窗口频率 Top-N（最近 window 期）
  freq_recency    指数衰减频率 Top-N（越近权重越大）
  freq_first4     前四位联合组合频率映射（考虑位置间关联）

使用方法:
  python backtest_v10.py                        # 默认 100 期，pool_size=4..6
  python backtest_v10.py 200                    # 200 期
  python backtest_v10.py 100 all                # 全窗口扫描
  python backtest_v10.py 100 --pools 3,4,5,6,7  # 指定 pool 大小
"""

import os, sys, csv, json, math
from collections import Counter, defaultdict
import numpy as np

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
DATA_DIR = os.path.join(SCRIPT_DIR, "..", "data")
DEFAULT_DATA = os.path.join(DATA_DIR, "pl5_history.csv")
OUTPUT_DIR = os.path.join(DATA_DIR, "analysis")

# 组合静态 Top-4（所有 sum 7-37 组合中出现频率最高的数字）
STATIC_COMBO_TOP4 = [4, 3, 5, 2]

# ── 数据加载 ──────────────────────────────────────────────────────────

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


# ── 策略实现 ──────────────────────────────────────────────────────────

def predict_combo_static(history: list, pool_size: int = 4) -> list:
    """组合静态策略：始终返回 [4,3,5,2]（或截取前 pool_size 个）"""
    combo = STATIC_COMBO_TOP4[:min(pool_size, 4)]
    if pool_size > 4:
        # 补充下一个频率最高的数字
        extra = [0, 1, 6, 7, 8, 9]  # 按组合频率降序
        combo = combo + extra[:pool_size - 4]
    return [combo[:] for _ in range(5)]


def predict_freq_static(history: list, pool_size: int = 4) -> list:
    """全历史频率静态 Top-N"""
    if len(history) < 10:
        return predict_combo_static(history, pool_size)
    preds = []
    for pos in range(5):
        counter = Counter()
        for row in history:
            counter[row["号码"][pos]] += 1
        ranked = [d for d, _ in counter.most_common(pool_size)]
        preds.append(ranked)
    return preds


def predict_freq_rolling(history: list, pool_size: int = 4, window: int = 100) -> list:
    """滚动窗口频率 Top-N（最近 window 期）"""
    if len(history) < window:
        return predict_freq_static(history, pool_size)
    recent = history[:window]
    preds = []
    for pos in range(5):
        counter = Counter()
        for row in recent:
            counter[row["号码"][pos]] += 1
        ranked = [d for d, _ in counter.most_common(pool_size)]
        preds.append(ranked)
    return preds


def predict_freq_recency(history: list, pool_size: int = 4, decay: float = 0.92) -> list:
    """指数衰减频率 Top-N（越近的期数权重越大）"""
    if len(history) < 10:
        return predict_freq_static(history, pool_size)
    preds = []
    for pos in range(5):
        scores = {n: 0.0 for n in range(10)}
        weight = 1.0
        for row in history:
            num = row["号码"][pos]
            scores[num] += weight
            weight *= decay
        ranked = sorted(range(10), key=lambda x: scores[x], reverse=True)[:pool_size]
        preds.append(ranked)
    return preds


def predict_first4_joint(history: list, pool_size: int = 4) -> list:
    """
    前四位联合频率策略：
    统计前四位组合（10000 种）的近期频率，然后将高频组合映射回
    每位置的数字偏好（加权计数），取 Top-N。
    
    这利用了前四位内部的位置间关联（如果存在的话）。
    """
    if len(history) < 50:
        return predict_freq_static(history, pool_size)
    
    # 用最近 window 期统计前四位组合频率
    window = min(len(history), 200)
    recent = history[:window]
    first4_counter = Counter()
    for row in recent:
        first4 = tuple(row["号码"][:4])
        first4_counter[first4] += 1
    
    # 取频率最高的前 M 个前四位组合
    top_m = min(500, len(first4_counter))
    top_combos = first4_counter.most_common(top_m)
    
    # 加权映射到每个位置的数字偏好
    preds = []
    for pos in range(4):
        scores = {n: 0.0 for n in range(10)}
        for combo, cnt in top_combos:
            scores[combo[pos]] += cnt
        ranked = sorted(range(10), key=lambda x: scores[x], reverse=True)[:pool_size]
        preds.append(ranked)
    
    # 第5位用频率静态
    counter = Counter()
    for row in history:
        counter[row["号码"][4]] += 1
    preds.append([d for d, _ in counter.most_common(pool_size)])
    return preds


def predict_comprehensive(history: list, pool_size: int = 4) -> list:
    """
    综合评分法（复用 analyze.py 逻辑）：
    频率 20% + 近期热度 30% + 遗漏回补 25% + 周期规律 15% + 温号回补 10%
    """
    if len(history) < 10:
        return predict_freq_static(history, pool_size)
    
    total = len(history)
    hot_window = 50
    decay = 0.92
    
    preds = []
    for pos in range(5):
        # 1. 历史频率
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
        
        # 2. 近期热度（指数衰减）
        recency_scores = {}
        for n in range(10):
            score = 0.0
            weight = 1.0
            total_weight = 0.0
            recent = history[:hot_window]
            for row in reversed(recent):
                total_weight += weight
                if row["号码"][pos] == n:
                    score += weight
                weight *= decay
            recency_scores[n] = score / total_weight if total_weight > 0 else 0
        
        # 3. 遗漏分
        missing = {}
        for n in range(10):
            gap = 0
            for row in history:
                if row["号码"][pos] == n:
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
        
        # 4. 周期分
        cycle_scores = {}
        for n in range(10):
            if intervals[n]:
                avg_interval = np.mean(intervals[n])
                if avg_interval > 0:
                    cycle_scores[n] = min(missing[n] / avg_interval / 3.0, 1.0)
                else:
                    cycle_scores[n] = 0.0
            else:
                cycle_scores[n] = 0.5
        
        # 5. 温号回补
        warm_scores = {}
        for n in range(10):
            om = missing[n]
            if 6 <= om <= 20:
                warm_scores[n] = 1.0 - abs(om - 13) / 7.0
            else:
                warm_scores[n] = 0.0
        
        # 加权综合
        final_scores = {}
        for n in range(10):
            final_scores[n] = (
                0.20 * freq_scores[n] +
                0.30 * recency_scores[n] +
                0.25 * missing_scores[n] +
                0.15 * cycle_scores[n] +
                0.10 * warm_scores[n]
            )
        
        # 遗漏=0 惩罚
        for n in range(10):
            if missing[n] == 0:
                final_scores[n] *= 0.70
        
        ranked = sorted(range(10), key=lambda x: final_scores[x], reverse=True)[:pool_size]
        preds.append(ranked)
    
    return preds


# ── 回测引擎 ──────────────────────────────────────────────────────────

def backtest(data: list, predict_fn, n_periods: int = 100,
             start_offset: int = 0, pool_size: int = 4) -> dict:
    """滚动回测，返回前四位全中等指标"""
    total = len(data)
    start = max(total - n_periods - start_offset, 100)
    end = min(start + n_periods, total)
    
    r = {
        "periods": 0, "first4_hit": 0, "first4_hit_periods": [],
        "per_pos_hits": [0]*5, "hit_dist_first4": {i: 0 for i in range(5)},
        "hit_dist_all5": {i: 0 for i in range(6)},
    }
    
    for i in range(start, end):
        history = data[:i]
        actual = data[i]["号码"]
        period = data[i]["期号"]
        preds = predict_fn(history, pool_size=pool_size)
        
        # 前四位命中统计
        first4_hits = sum(1 for p in range(4) if actual[p] in preds[p])
        r["hit_dist_first4"][first4_hits] += 1
        
        # 全部五位统计
        all_hits = sum(1 for p in range(5) if actual[p] in preds[p])
        r["hit_dist_all5"][all_hits] += 1
        
        for pos in range(5):
            if actual[pos] in preds[pos]:
                r["per_pos_hits"][pos] += 1
        
        r["periods"] += 1
        
        if first4_hits == 4:
            r["first4_hit"] += 1
            r["first4_hit_periods"].append(period)
    
    if r["periods"] > 0:
        n = r["periods"]
        r["first4_rate"] = round(r["first4_hit"] / n * 100, 2)
        r["per_pos_rates"] = [round(r["per_pos_hits"][p] / n * 100, 2) for p in range(5)]
        r["avg_first4"] = round(
            sum(i * r["hit_dist_first4"][i] for i in range(5)) / n, 2
        )
        r["avg_all5"] = round(
            sum(i * r["hit_dist_all5"][i] for i in range(6)) / n, 2
        )
    
    return r


# ── 策略注册 ──────────────────────────────────────────────────────────

STRATEGIES = {
    "freq_rolling": {
        "name": "滚动频率(100期)",
        "fn": predict_freq_rolling,
    },
    "freq_recency": {
        "name": "指数衰减频率",
        "fn": predict_freq_recency,
    },
    "freq_static": {
        "name": "全历史频率",
        "fn": predict_freq_static,
    },
    "comprehensive": {
        "name": "综合评分法",
        "fn": predict_comprehensive,
    },
    "first4_joint": {
        "name": "前四位联合",
        "fn": predict_first4_joint,
    },
    "combo_static": {
        "name": "组合静态[4,3,5,2]",
        "fn": predict_combo_static,
    },
}


# ── 主函数 ────────────────────────────────────────────────────────────

def main():
    import argparse
    
    parser = argparse.ArgumentParser(description="排列五回测 v10 — 多策略前四位全中率优化")
    parser.add_argument("periods", nargs="?", type=int, default=100,
                        help="回测期数（默认 100）")
    parser.add_argument("mode", nargs="?", default="single",
                        choices=["single", "all", "scan"],
                        help="模式: single(单窗口) / all(全窗口扫描)")
    parser.add_argument("--pools", type=str, default="3,4,5,6",
                        help="数字池大小，逗号分隔（默认 3,4,5,6）")
    parser.add_argument("--strategies", type=str, default="freq_rolling,freq_recency,freq_static,comprehensive,first4_joint,combo_static",
                        help="策略列表，逗号分隔")
    
    args = parser.parse_args()
    
    pool_sizes = [int(x.strip()) for x in args.pools.split(",")]
    strategies_to_run = [x.strip() for x in args.strategies.split(",")]
    
    data = load_data(DEFAULT_DATA)
    total = len(data)
    n = min(args.periods, total - 100)
    
    print(f"\n{'='*90}")
    print(f"  排列五回测 v10 — 多策略前四位全中率对比")
    print(f"  数据范围: {data[0]['期号']} - {data[-1]['期号']} (共 {total} 期)")
    print(f"  回测窗口: {n} 期")
    print(f"  数字池: {pool_sizes}")
    print(f"  策略数: {len(strategies_to_run)}")
    print(f"{'='*90}")
    
    if args.mode == "all":
        _run_all_windows(data, total, n, pool_sizes, strategies_to_run)
    else:
        _run_single_window(data, total, n, pool_sizes, strategies_to_run)


def _run_single_window(data, total, n, pool_sizes, strategies_to_run):
    """单窗口回测"""
    
    # 计算理论基线
    baselines = {ps: round((ps/10)**4 * 100, 2) for ps in pool_sizes}
    
    # 表头
    header = f"{'策略':<20}"
    for ps in pool_sizes:
        header += f" {'pool=' + str(ps):>10}"
    header += f" {'单号命中':>10}"
    print(f"\n{header}")
    print(f"{'─'*len(header)}")
    
    # 理论基线行
    bline = f"{'随机基线':<20}"
    for ps in pool_sizes:
        bline += f" {str(baselines[ps]) + '%':>10}"
    bline += f" {'—':>10}"
    print(bline)
    print(f"{'─'*len(header)}")
    
    best_result = None
    best_rate = 0
    
    for strategy_key in strategies_to_run:
        if strategy_key not in STRATEGIES:
            continue
        strat = STRATEGIES[strategy_key]
        
        for ps in pool_sizes:
            # combo_static 只在 pool_size=4 时有意义
            if strategy_key == "combo_static" and ps != 4:
                continue
            
            predict_fn = strat["fn"]
            r = backtest(data, predict_fn, n, pool_size=ps)
            
            if r['first4_rate'] > best_rate:
                best_rate = r['first4_rate']
                best_result = {
                    'strategy': strat['name'],
                    'pool_size': ps,
                    'rate': r['first4_rate'],
                    'avg_hits': r['avg_first4'],
                    'per_pos': r['per_pos_rates'][:4],
                }
    
    # 逐行输出
    for strategy_key in strategies_to_run:
        if strategy_key not in STRATEGIES:
            continue
        strat = STRATEGIES[strategy_key]
        line = f"{strat['name']:<20}"
        
        for ps in pool_sizes:
            if strategy_key == "combo_static" and ps != 4:
                line += f" {'—':>10}"
                continue
            
            predict_fn = strat["fn"]
            r = backtest(data, predict_fn, n, pool_size=ps)
            rate = r['first4_rate']
            line += f" {rate:>9.1f}%"
        
        # 取 pool_size=4 时再算一次平均单号命中
        r4 = backtest(data, strat["fn"], n, pool_size=4)
        avg_pos = np.mean(r4['per_pos_rates'][:4])
        line += f" {avg_pos:>9.1f}%"
        
        # 高亮最佳
        marker = ""
        if best_result and strat['name'] == best_result['strategy']:
            marker = " ★"
        print(line + marker)
    
    print(f"{'─'*len(header)}")
    
    # 最佳结果详情
    if best_result:
        print(f"\n  ★ 最佳策略: {best_result['strategy']} | pool={best_result['pool_size']}")
        print(f"    前四位全中率: {best_result['rate']}%")
        print(f"    随机基线: {round((best_result['pool_size']/10)**4 * 100, 2)}%")
        print(f"    提升倍数: {best_result['rate'] / ((best_result['pool_size']/10)**4 * 100):.2f}x")
        print(f"    前四位平均命中: {best_result['avg_hits']}/4")
        print(f"    各位置命中率: {best_result['per_pos']}")
    
    # 详细输出最佳策略的分布
    print(f"\n{'─'*90}")
    print(f"  详细分布 (最佳策略: {best_result['strategy']}, pool={best_result['pool_size']})")
    print(f"{'─'*90}")
    for strategy_key in strategies_to_run:
        if strategy_key not in STRATEGIES:
            continue
        strat = STRATEGIES[strategy_key]
        if strat['name'] != best_result['strategy']:
            continue
        
        r = backtest(data, strat["fn"], n, pool_size=best_result['pool_size'])
        print(f"  前四位命中分布:")
        for h in range(5):
            bar = '█' * r['hit_dist_first4'][h]
            pct = r['hit_dist_first4'][h] / r['periods'] * 100
            print(f"    命中{h}个: {r['hit_dist_first4'][h]:3d} 期 ({pct:5.1f}%) {bar}")
        print(f"  前四位全中期号: {r['first4_hit_periods']}")


def _run_all_windows(data, total, n, pool_sizes, strategies_to_run):
    """全窗口扫描"""
    print(f"\n  全窗口扫描模式 (每 {n} 期一个窗口)")
    
    # 先跑一个单窗口结果
    _run_single_window(data, total, n, pool_sizes, strategies_to_run)
    
    # 选择最佳策略做全窗口扫描
    # 简化：只用 freq_rolling + pool=5
    print(f"\n{'─'*90}")
    print(f"  全窗口汇总 (策略: 滚动频率100期, pool=5)")
    print(f"{'─'*90}")
    
    results = []
    for offset in range(0, min(total - n, 3000), n):
        win_start = total - n - offset
        if win_start < 100:
            break
        r = backtest(data, predict_freq_rolling, n, offset, pool_size=5)
        label = f"{data[win_start]['期号']}-{data[min(win_start+n-1, total-1)]['期号']}"
        marker = " *" if offset == 0 else ""
        print(f"  {label:<18} First4={r['first4_rate']:5.1f}%  AvgFirst4={r['avg_first4']:.2f}  "
              f"PerPos={[round(x,1) for x in r['per_pos_rates'][:4]]}{marker}")
        results.append(r)
    
    avg_rate = np.mean([r['first4_rate'] for r in results])
    print(f"\n  全窗口前四位全中率均值: {avg_rate:.1f}%")
    print(f"  随机基线 (pool=5): 6.25% (0.5^4)")
    print(f"  提升倍数: {avg_rate/6.25:.2f}x")


if __name__ == "__main__":
    main()
