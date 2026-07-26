#!/usr/bin/env python3
"""
排列五回测统计脚本
为每个目标期生成滚动120期统计数据，供LLM进行预测
"""
import csv
import json
import sys
import io
from collections import defaultdict

# Fix Windows GBK encoding issue
if hasattr(sys.stdout, 'buffer'):
    sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8', errors='replace')

DATA_PATH = ".agents/skills/pl5-predictor/data/pl5_history.csv"
OUTPUT_PATH = "backtest_data.json"

# 回测范围: 26148 - 26197 (共50期)
TARGET_PERIODS = list(range(26148, 26198))

def load_data():
    records = []
    with open(DATA_PATH, 'r', encoding='utf-8-sig') as f:
        reader = csv.DictReader(f)
        for row in reader:
            records.append({
                'period': int(row['期号']),
                'n1': int(row['号码1']),
                'n2': int(row['号码2']),
                'n3': int(row['号码3']),
                'n4': int(row['号码4']),
                'n5': int(row['号码5']),
            })
    # 按期号降序排列（最新在前）
    records.sort(key=lambda x: x['period'], reverse=True)
    return records

def compute_stats(training_data, target_period):
    """为给定训练数据计算所有统计量"""
    n = len(training_data)
    stats = {}
    
    for pos in range(4):  # 位置 1-4 (0-indexed)
        pos_key = f'pos{pos+1}'
        key = f'n{pos+1}'
        
        # === 步骤2: 简单频率 ===
        freq = defaultdict(int)
        for r in training_data:
            freq[r[key]] += 1
        freq_sorted = sorted(freq.items(), key=lambda x: -x[1])
        
        # === 步骤3: 加权频率 ===
        weighted = defaultdict(float)
        for i, r in enumerate(training_data):
            w = 0.98 ** i
            weighted[r[key]] += w
        weighted_sorted = sorted(weighted.items(), key=lambda x: -x[1])
        
        # 加权排名 vs 简单频率排名
        simple_rank = {d: idx for idx, (d, _) in enumerate(freq_sorted)}
        weighted_rank = {d: idx for idx, (d, _) in enumerate(weighted_sorted)}
        
        # 近10期简单频率
        recent10 = defaultdict(int)
        for r in training_data[:10]:
            recent10[r[key]] += 1
        recent7 = defaultdict(int)
        for r in training_data[:7]:
            recent7[r[key]] += 1
        
        # === 步骤4: 遗漏分析 ===
        missing = {}
        for d in range(10):
            miss = 0
            for r in training_data:
                if r[key] == d:
                    break
                miss += 1
            missing[d] = miss
        missing_sorted = sorted(missing.items(), key=lambda x: -x[1])
        
        # === 步骤4.5: Hot-Cold矩阵 ===
        # 频率高(>=12), 遗漏小(<=7), 遗漏中(8-12), 遗漏大(>12)
        hot_cold = {}
        for d in range(10):
            f = freq[d]
            m = missing[d]
            if f >= 12:
                if m <= 7:
                    cat = '延续型'
                elif m <= 12:
                    cat = '稳健候选'
                else:
                    cat = '回补型'
            else:
                if m <= 7:
                    cat = '近期活跃'
                elif m <= 12:
                    cat = '普通热点'
                else:
                    cat = '真冷号'
            hot_cold[d] = {'freq': f, 'missing': m, 'cat': cat}
        
        # === 步骤4.7: 回补倍率 ===
        recovery = {}
        for d in range(10):
            f = freq[d]
            m = missing[d]
            if f > 0:
                theory_interval = n / f
                ratio = m / theory_interval if theory_interval > 0 else 999
            else:
                theory_interval = float('inf')
                ratio = 999
            recovery[d] = {
                'freq': f, 'missing': m,
                'theory_interval': round(theory_interval, 1),
                'ratio': round(ratio, 2)
            }
        
        # 近10期出现计数
        recent10_list = [recent10.get(d, 0) for d in range(10)]
        recent7_list = [recent7.get(d, 0) for d in range(10)]
        
        stats[pos_key] = {
            'freq': {str(d): freq[d] for d in range(10)},
            'freq_sorted': [(d, c) for d, c in freq_sorted],
            'weighted_sorted': [(d, round(w, 2)) for d, w in weighted_sorted],
            'rank_change': {str(d): simple_rank.get(d, 99) - weighted_rank.get(d, 99) for d in range(10)},
            'recent10': {str(d): recent10[d] for d in range(10)},
            'recent7': {str(d): recent7[d] for d in range(10)},
            'missing': {str(d): missing[d] for d in range(10)},
            'missing_sorted': [(d, m) for d, m in missing_sorted],
            'hot_cold': {str(d): hot_cold[d] for d in range(10)},
            'recovery': {str(d): recovery[d] for d in range(10)},
            'previous_draw': training_data[0][key] if training_data else None,
        }
    
    # === 步骤5: 和值与跨度 ===
    sums = []
    spans = []
    for r in training_data:
        nums = [r[f'n{i}'] for i in range(1,5)]
        sums.append(sum(nums))
        spans.append(max(nums) - min(nums))
    
    from collections import Counter
    sum_dist = Counter(sums)
    span_dist = Counter(spans)
    
    stats['sum_span'] = {
        'recent_sums': sums[:10],
        'recent_spans': spans[:10],
        'sum_dist_top': sum_dist.most_common(10),
        'span_dist_top': span_dist.most_common(10),
        'prev_sum': sums[0],
        'prev_span': spans[0],
    }
    
    # 训练数据范围
    stats['meta'] = {
        'target_period': target_period,
        'train_start': training_data[-1]['period'] if training_data else None,
        'train_end': training_data[0]['period'] if training_data else None,
        'train_count': n,
    }
    
    return stats

def main():
    all_records = load_data()
    print(f"总数据量: {len(all_records)} 条")
    print(f"最新期号: {all_records[0]['period']}")
    print(f"最早期号: {all_records[-1]['period']}")
    
    results = {}
    
    for target in TARGET_PERIODS:
        # 找到该期在数据中的位置
        target_idx = None
        for i, r in enumerate(all_records):
            if r['period'] == target:
                target_idx = i
                break
        
        if target_idx is None:
            print(f"[WARN] 期号 {target} 不在数据中，跳过")
            continue
        
        # 训练数据: 该期之前的120期（即从target_idx+1开始取120条）
        train_data = all_records[target_idx+1:target_idx+1+120]
        
        if len(train_data) < 120:
            print(f"[WARN] 期号 {target} 训练数据不足 ({len(train_data)}条)，跳过")
            continue
        
        actual = all_records[target_idx]
        stats = compute_stats(train_data, target)
        stats['actual'] = {
            'n1': actual['n1'],
            'n2': actual['n2'],
            'n3': actual['n3'],
            'n4': actual['n4'],
        }
        
        results[str(target)] = stats
        print(f"[OK] 期号 {target}: 训练数据 {stats['meta']['train_start']}-{stats['meta']['train_end']} ({len(train_data)}条), 实际开奖 {actual['n1']}{actual['n2']}{actual['n3']}{actual['n4']}")
    
    with open(OUTPUT_PATH, 'w', encoding='utf-8') as f:
        json.dump(results, f, ensure_ascii=False, indent=2)
    
    print(f"\n统计数据已保存到 {OUTPUT_PATH}")
    print(f"共处理 {len(results)} 期")

if __name__ == '__main__':
    main()
