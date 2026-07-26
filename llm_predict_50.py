#!/usr/bin/env python3
"""
排列五50期回测 - 基于SKILL三视角推理框架的LLM预测
严格按照SKILL.md中的步骤4.5-4.7和步骤6.1-6.4实现
"""
import json
import io
import sys
from collections import defaultdict

if hasattr(sys.stdout, 'buffer'):
    sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8', errors='replace')

with open('backtest_data.json', 'r', encoding='utf-8') as f:
    data = json.load(f)

def predict_top4(pos_data):
    """
    对单个位置，按照SKILL三视角推理框架预测Top4
    
    步骤流程:
    4.5 Hot-Cold矩阵分类
    4.6 短期活跃度 
    4.7 回补倍率表
    6.1 趋势追踪视角
    6.2 均值回归视角  
    6.3 裁决整合(R0-R6)
    6.4 硬约束校验
    """
    freq = {int(k): v for k, v in pos_data['freq'].items()}
    missing = {int(k): v for k, v in pos_data['missing'].items()}
    recent10 = {int(k): v for k, v in pos_data['recent10'].items()}
    recent7 = {int(k): v for k, v in pos_data['recent7'].items()}
    recovery = pos_data['recovery']
    prev = pos_data['previous_draw']
    
    # === 步骤4.5: Hot-Cold矩阵 ===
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
    
    # === 步骤4.6: 短期活跃度 ===
    near7_digits = [d for d in range(10) if recent7.get(d, 0) > 0]
    near10_digits = [d for d in range(10) if recent10.get(d, 0) > 0]
    near10_zero = [d for d in range(10) if recent10.get(d, 0) == 0]
    
    # === 步骤4.7: 回补倍率 ===
    recovery_ratio = {}
    for d in range(10):
        rec = recovery[str(d)]
        recovery_ratio[d] = rec['ratio']
    
    # === 步骤6.1: 🔥 趋势追踪视角 ===
    # 关注近15期趋势、近7期出现、近10期频率、连出
    trend_score = {}
    for d in range(10):
        score = 0
        # 最近一期出现 = 连出可能
        if d == prev:
            score += 8
        # 近7期出现次数
        score += recent7.get(d, 0) * 4
        # 近10期出现次数
        score += recent10.get(d, 0) * 2
        # 遗漏越小越活跃
        m = missing[d]
        if m <= 3:
            score += 5
        elif m <= 7:
            score += 3
        elif m <= 10:
            score += 1
        
        trend_score[d] = score
    
    # 趋势推荐6个
    trend_candidates = sorted(trend_score.items(), key=lambda x: -x[1])[:6]
    trend_set = set(d for d, _ in trend_candidates)
    
    # === 步骤6.2: ⏳ 均值回归视角 ===
    # 关注回补倍率、长期频率
    regression_score = {}
    for d in range(10):
        score = 0
        # 回补倍率是核心
        ratio = recovery_ratio[d]
        if ratio >= 3.0:
            score += 20
        elif ratio >= 2.0:
            score += 15
        elif ratio >= 1.5:
            score += 10
        elif ratio >= 1.0:
            score += 5
        
        # 频率高 = 回归压力更有意义
        f = freq[d]
        if f >= 16:
            score += 5
        elif f >= 14:
            score += 3
        elif f >= 12:
            score += 2
        
        # 频率极低 = 真冷号，降低回归期待
        if f < 8:
            score -= 5
        
        regression_score[d] = score
    
    # 回归推荐6个
    regression_candidates = sorted(regression_score.items(), key=lambda x: -x[1])[:6]
    regression_set = set(d for d, _ in regression_candidates)
    
    # === 步骤6.3: ⚖️ 裁决整合 (R0-R6规则) ===
    
    # R1: 两派共识
    consensus = trend_set & regression_set
    
    # R2: 回归独推且倍率>=2.0
    recovery_force = set()
    for d in regression_set:
        if d not in trend_set and recovery_ratio[d] >= 2.0:
            recovery_force.add(d)
    
    # R3: 趋势独推且近10期>=2次
    trend_solo_r3 = set()
    for d in trend_set:
        if d not in regression_set and recent10.get(d, 0) >= 2:
            trend_solo_r3.add(d)
    
    # R4: 趋势独推且近10期<=1次
    trend_solo_r4 = set()
    for d in trend_set:
        if d not in regression_set and recent10.get(d, 0) <= 1:
            trend_solo_r4.add(d)
    
    # R5: 回归独推且倍率1.5~2.0
    regression_solo_r5 = set()
    for d in regression_set:
        if d not in trend_set and 1.5 <= recovery_ratio[d] < 2.0:
            regression_solo_r5.add(d)
    
    # R0: 近7期出现且频率<12(近期活跃型)，两派都没推荐
    near7_low_freq = set()
    for d in near7_digits:
        if freq[d] < 12 and d not in trend_set and d not in regression_set:
            near7_low_freq.add(d)
    
    # 按优先级构建Top4
    result = []
    sources = {}  # digit -> source label
    
    # 先加入R1共识
    for d in sorted(consensus, key=lambda x: -(trend_score[x] + regression_score[x])):
        result.append(d)
        sources[d] = 'R1共识'
    
    # R2: 回补强制
    for d in sorted(recovery_force, key=lambda x: -recovery_ratio[x]):
        if d not in result:
            result.append(d)
            sources[d] = 'R2回补强制'
    
    # R3: 趋势独推(高频)
    for d in sorted(trend_solo_r3, key=lambda x: -trend_score[x]):
        if d not in result:
            result.append(d)
            sources[d] = 'R3趋势独推'
    
    # R0: 近7期活跃低频，至少保留1个名额
    if near7_low_freq:
        r0_candidates = sorted(near7_low_freq, key=lambda x: missing[x])
        for d in r0_candidates:
            if d not in result:
                result.append(d)
                sources[d] = 'R0强制纳入(近7活跃)'
                break
    
    # R5: 回归独推(中度)
    for d in sorted(regression_solo_r5, key=lambda x: -recovery_ratio[x]):
        if d not in result:
            result.append(d)
            sources[d] = 'R5回归补入'
    
    # R4: 趋势独推(低频)
    for d in sorted(trend_solo_r4, key=lambda x: -trend_score[x]):
        if d not in result:
            result.append(d)
            sources[d] = 'R4趋势补入'
    
    # 如果还是不够4个，从趋势候选中补充
    if len(result) < 4:
        for d, s in trend_candidates:
            if d not in result:
                result.append(d)
                sources[d] = '趋势补充'
                if len(result) >= 4:
                    break
    
    # 如果还不够，从回归候选中补充
    if len(result) < 4:
        for d, s in regression_candidates:
            if d not in result:
                result.append(d)
                sources[d] = '回归补充'
                if len(result) >= 4:
                    break
    
    # === 步骤6.4: 硬约束校验 ===
    
    # R2校验: 回补倍率>=2.0必须全部在Top4
    high_recovery_digits = [d for d in range(10) if recovery_ratio[d] >= 2.0]
    top4 = result[:4]
    
    for d in high_recovery_digits:
        if d not in top4:
            # 需要强制替换：找top4中优先级最低的(R4/R5)替换
            to_remove = None
            for existing in reversed(top4):
                src = sources.get(existing, '')
                if src in ('R5回归补入', 'R4趋势补入', '趋势补充', '回归补充'):
                    to_remove = existing
                    break
            if to_remove is None:
                # 找非R1非R2非R0的
                for existing in top4:
                    src = sources.get(existing, '')
                    if src not in ('R1共识', 'R2回补强制', 'R0强制纳入(近7活跃)'):
                        to_remove = existing
                        break
            if to_remove is not None and to_remove != d:
                top4.remove(to_remove)
                top4.append(d)
                sources[d] = 'R2校验强制(回补>=2.0)'
                # 移除被替换的source
                if to_remove in sources:
                    del sources[to_remove]
    
    # 确保恰好4个无重复
    top4 = list(dict.fromkeys(top4))[:4]
    
    # R0二次校验
    if near7_low_freq:
        r0_in = [d for d in near7_low_freq if d in top4]
        if not r0_in:
            # 强制纳入遗漏最小的
            r0_candidates = sorted(near7_low_freq, key=lambda x: missing[x])
            if r0_candidates:
                # 替换priority最低的
                to_remove = None
                for existing in top4:
                    src = sources.get(existing, '')
                    if src in ('R5回归补入', 'R4趋势补入', '趋势补充', '回归补充'):
                        to_remove = existing
                        break
                if to_remove is not None:
                    top4.remove(to_remove)
                    top4.append(r0_candidates[0])
                    sources[r0_candidates[0]] = 'R0校验强制'
                    if to_remove in sources:
                        del sources[to_remove]
    
    top4 = list(dict.fromkeys(top4))[:4]
    
    # 分类信息，用于后续分析
    cat_info = {}
    for d in range(10):
        cat_info[d] = hot_cold[d]
    
    return top4, sources, cat_info, recovery_ratio, near7_digits, near10_digits, near10_zero


# ===== 主流程：对50期逐期预测并对比 =====

total_hits = [0, 0, 0, 0]
total_all_four = 0
results_detail = []

# 分类统计
cat_stats = {'延续型': [0,0], '回补型': [0,0], '近期活跃': [0,0], 
             '稳健候选': [0,0], '普通热点': [0,0], '真冷号': [0,0]}

# 详细未命中原因
miss_by_category = defaultdict(lambda: {'total': 0, 'missed': 0, 'examples': []})

for period_str in sorted(data.keys(), key=int):
    period = data[period_str]
    actual = period['actual']
    actual_nums = [actual['n1'], actual['n2'], actual['n3'], actual['n4']]
    
    predictions = []
    all_sources = []
    all_miss_info = []
    
    for i in range(4):
        pos_key = f'pos{i+1}'
        pos_data = period[pos_key]
        
        top4, sources, cat_info, rec_ratio, near7, near10, near10_zero = predict_top4(pos_data)
        predictions.append(top4)
        all_sources.append(sources)
    
    # 对比
    hits = []
    miss_reasons = []
    
    for i in range(4):
        digit = actual_nums[i]
        pos_key = f'pos{i+1}'
        pos_data = period[pos_key]
        hc = pos_data['hot_cold'][str(digit)]
        rec = pos_data['recovery'][str(digit)]
        r10 = pos_data['recent10'].get(str(digit), 0)
        r7 = pos_data['recent7'].get(str(digit), 0)
        
        hit = digit in predictions[i]
        hits.append(hit)
        
        if hit:
            total_hits[i] += 1
            cat_stats[hc['cat']][0] += 1
        else:
            # 分析未命中原因
            cat_stats[hc['cat']][1] += 1
            miss_by_category[hc['cat']]['total'] += 1
            miss_by_category[hc['cat']]['missed'] += 1
            
            # 找预测中top4数字的分类
            pred_cats = []
            for d in predictions[i]:
                pc = pos_data['hot_cold'][str(d)]
                pred_cats.append(f"{d}({pc['cat']})")
            
            reason_parts = []
            reason_parts.append(f"P{i+1}={digit}")
            reason_parts.append(f"分类:{hc['cat']}")
            reason_parts.append(f"频率:{hc['freq']}")
            reason_parts.append(f"遗漏:{hc['missing']}期")
            reason_parts.append(f"回补倍率:{rec['ratio']}x")
            if r10 > 0:
                reason_parts.append(f"近10期{r10}次")
            if r7 > 0:
                reason_parts.append(f"近7期{r7}次")
            reason_parts.append(f"预测了:{pred_cats}")
            
            miss_reasons.append('|'.join(reason_parts))
    
    all_four_hit = all(hits)
    if all_four_hit:
        total_all_four += 1
    
    hit_str = ''.join(['O' if h else 'X' for h in hits])
    
    results_detail.append({
        'period': period_str,
        'pred': predictions,
        'actual': actual_nums,
        'hits': hits,
        'all_four': all_four_hit,
        'reasons': miss_reasons,
    })
    
    if not all_four_hit:
        print(f"期{period_str}: 预测{[predictions[i] for i in range(4)]} | 实际{actual_nums} | {hit_str}")
        for r in miss_reasons:
            print(f"  → {r}")

# ===== 汇总统计 =====
print(f"\n{'='*90}")
print(f"=== 📊 排列五50期回测最终报告 ===")
print(f"=== 回测范围: 26148 - 26197 (共50期) ===")
print(f"{'='*90}")

print(f"\n## 一、各位置命中率")
for i in range(4):
    rate = total_hits[i] / len(results_detail) * 100
    print(f"  位置{i+1}(千/百/十/个位): {total_hits[i]}/{len(results_detail)} = {rate:.1f}%")

print(f"\n## 二、前四位全中统计")
rate_all4 = total_all_four / len(results_detail) * 100
print(f"  四位全中(前四位全部命中): {total_all_four}/{len(results_detail)} = {rate_all4:.1f}%")

# 命中位数分布
hit_count_dist = defaultdict(int)
for r in results_detail:
    hit_count_dist[sum(r['hits'])] += 1
print(f"\n## 三、命中位数分布")
for k in range(5):
    pct = hit_count_dist[k] / len(results_detail) * 100
    bar = '█' * int(pct / 2)
    print(f"  命中{k}位: {hit_count_dist[k]:2d}期 ({pct:4.1f}%) {bar}")

print(f"\n## 四、按数字分类的命中/漏掉分析")
print(f"  {'分类':<12} {'命中':<8} {'漏掉':<8} {'命中率':<10} {'说明'}")
for cat in ['延续型', '近期活跃', '回补型', '稳健候选', '普通热点', '真冷号']:
    hit_c, miss_c = cat_stats[cat]
    total_c = hit_c + miss_c
    if total_c > 0:
        rate = hit_c / total_c * 100
        bar = '█' * int(rate / 5)
        desc = {
            '延续型': '频率高+近期活跃 → 应最容易命中',
            '近期活跃': '频率低+近期刚出现 → SKILL说需R0保护',
            '回补型': '频率高+长期缺席 → 回补倍率驱动',
            '稳健候选': '频率高+近期不活跃',
            '普通热点': '频率低+中期有出现',
            '真冷号': '频率低+长期缺席 → 客观不可预测',
        }.get(cat, '')
        print(f"  {cat:<12} {hit_c:<8} {miss_c:<8} {rate:<10.0f}% {bar} {desc}")

print(f"\n## 五、回补倍率≥2.0的数字命中分析")
rec_high_hit = 0
rec_high_miss = 0
for r in results_detail:
    for i in range(4):
        digit = r['actual'][i]
        pos_key = f'pos{i+1}'
        rec = data[r['period']][pos_key]['recovery'][str(digit)]
        if rec['ratio'] >= 2.0:
            if r['hits'][i]:
                rec_high_hit += 1
            else:
                rec_high_miss += 1
                print(f"  ⚠️ 期{r['period']} P{i+1}={digit}: 回补{rec['ratio']}x, "
                      f"预测了{[r['pred'][i]]}但漏掉! (分类:{data[r['period']][pos_key]['hot_cold'][str(digit)]['cat']})")
total_rec = rec_high_hit + rec_high_miss
if total_rec > 0:
    print(f"  高回补数字共{total_rec}个, 命中{rec_high_hit}, 漏掉{rec_high_miss}, 命中率{rec_high_hit/total_rec*100:.0f}%")

print(f"\n## 六、纯真冷号(近10期0次+频率<12)分析")
pure_cold_total = 0
pure_cold_missed = 0
for r in results_detail:
    for i in range(4):
        digit = r['actual'][i]
        pos_key = f'pos{i+1}'
        r10 = data[r['period']][pos_key]['recent10'].get(str(digit), 0)
        freq_d = data[r['period']][pos_key]['freq'][str(digit)]
        if r10 == 0 and freq_d < 12:
            pure_cold_total += 1
            if not r['hits'][i]:
                pure_cold_missed += 1
if pure_cold_total > 0:
    hit_pure = pure_cold_total - pure_cold_missed
    print(f"  纯真冷号共{pure_cold_total}个, 命中{hit_pure}, 漏掉{pure_cold_missed}")
    print(f"  纯真冷号占比: {pure_cold_total/(len(results_detail)*4)*100:.1f}% (理论天花板~27%)")

# 回补型真冷号（近10期0次但频率>=12的）
print(f"\n## 七、回补型真冷号(近10期0次+频率>=12)分析")
rec_cold_total = 0
rec_cold_missed = 0
for r in results_detail:
    for i in range(4):
        digit = r['actual'][i]
        pos_key = f'pos{i+1}'
        r10 = data[r['period']][pos_key]['recent10'].get(str(digit), 0)
        freq_d = data[r['period']][pos_key]['freq'][str(digit)]
        if r10 == 0 and freq_d >= 12:
            rec_cold_total += 1
            if not r['hits'][i]:
                rec_cold_missed += 1
if rec_cold_total > 0:
    hit_rec = rec_cold_total - rec_cold_missed
    print(f"  回补型真冷号共{rec_cold_total}个, 命中{hit_rec}, 漏掉{rec_cold_missed}")
    print(f"  占比: {rec_cold_total/(len(results_detail)*4)*100:.1f}% (SKILL说应通过R2捕获)")

print(f"\n## 八、系统性天花板评估")
exp_all4_max = 0.25**4  # 每位置25%概率全中
total_digits = len(results_detail) * 4
pure_cold_pct = pure_cold_total / total_digits * 100
print(f"  纯随机4位全中概率: (4/10)^4 = {4**4/10**4*100:.1f}%")
print(f"  纯真冷号实际占比: {pure_cold_pct:.1f}%")
# 每期出现纯真冷号的期望
expected_cold_per_period = pure_cold_total / len(results_detail)
print(f"  每期平均纯真冷号数: {expected_cold_per_period:.1f}个")
# 4位全中的理论上限
theory_max = (1 - pure_cold_pct/100) ** 4 * 100
print(f"  可预测部分全中理论上限: ~{theory_max:.1f}%")

print(f"\n{'='*90}")
print(f"=== 最终结论 ===")
print(f"  50期回测，LLM(SKILL框架)前四位全中率: {total_all_four}/{len(results_detail)} = {rate_all4:.1f}%")
print(f"  单位置平均命中率: {sum(total_hits)/(len(results_detail)*4)*100:.1f}%")
print(f"  最不可预测的纯真冷号占比: {pure_cold_pct:.1f}%")
print(f"{'='*90}")
