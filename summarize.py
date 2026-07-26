#!/usr/bin/env python3
"""生成紧凑摘要供LLM阅读预测"""
import json
import io
import sys

if hasattr(sys.stdout, 'buffer'):
    sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8', errors='replace')

with open('backtest_data.json', 'r', encoding='utf-8') as f:
    data = json.load(f)

for period in sorted(data.keys()):
    d = data[period]
    actual = d['actual']
    
    print(f"\n{'='*80}")
    print(f"=== 预测目标期: {period} | 实际开奖: {actual['n1']}{actual['n2']}{actual['n3']}{actual['n4']} ===")
    print(f"{'='*80}")
    print(f"训练数据: {d['meta']['train_start']}-{d['meta']['train_end']}")
    
    for pos in ['pos1','pos2','pos3','pos4']:
        p = d[pos]
        prev = p['previous_draw']
        
        # 频率排序
        freq_items = p['freq_sorted']
        print(f"\n  [{pos}] 上期: {prev} | 频率Top4: {freq_items[:4]}")
        
        # 近10期/7期
        r10 = {k:v for k,v in p['recent10'].items() if v>0}
        r7 = {k:v for k,v in p['recent7'].items() if v>0}
        print(f"    近7期出现: {r7} | 近10期出现: {r10}")
        
        # Hot-Cold 分类
        cats = {'延续型':[],'稳健候选':[],'回补型':[],'近期活跃':[],'普通热点':[],'真冷号':[]}
        for digit, info in p['hot_cold'].items():
            cats[info['cat']].append(f"{digit}({info['freq']}次,遗漏{info['missing']})")
        for cat, items in cats.items():
            if items:
                print(f"    [{cat}]: {', '.join(items)}")
        
        # 回补倍率 (只显示>=1.0的)
        recs = []
        for digit, info in p['recovery'].items():
            if info['ratio'] >= 0.8:
                recs.append((digit, info['ratio'], info['freq'], info['missing']))
        recs.sort(key=lambda x: -x[1])
        if recs:
            high_recs = [f"{d}({r}x,f={f},miss={m})" for d,r,f,m in recs if r >= 1.0]
            if high_recs:
                print(f"    回补压力(>=1.0x): {', '.join(high_recs[:8])}")
        
        # 加权排名变化
        rc = {k:v for k,v in p['rank_change'].items() if abs(v) >= 3}
        if rc:
            print(f"    排名变化(显著): {rc}")

    # 和值/跨度
    ss = d['sum_span']
    print(f"\n  [和值] 上期: {ss['prev_sum']} | 近10期: {ss['recent_sums']}")
    print(f"  [跨度] 上期: {ss['prev_span']} | 近10期: {ss['recent_spans']}")
    print(f"    和值分布Top: {ss['sum_dist_top'][:5]}")
    print(f"    跨度分布Top: {ss['span_dist_top'][:5]}")
