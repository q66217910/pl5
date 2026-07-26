#!/usr/bin/env python3
"""
深度分析每个漏掉数字在评分和决策链中的具体位置 — 找出优化方向
完全自包含，不依赖 llm_predict_50
"""
import json, io, sys
from collections import defaultdict

if hasattr(sys.stdout, 'buffer'):
    sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8', errors='replace')

with open('backtest_data.json', 'r', encoding='utf-8') as f:
    data = json.load(f)

def do_predict(pos_data):
    """完全内联的预测逻辑，返回(top4, t_score, r_score, trend_rank, reg_rank, sources)"""
    freq = {int(k): v for k, v in pos_data['freq'].items()}
    missing = {int(k): v for k, v in pos_data['missing'].items()}
    recent10 = {int(k): v for k, v in pos_data['recent10'].items()}
    recent7 = {int(k): v for k, v in pos_data['recent7'].items()}
    recovery = pos_data['recovery']
    prev = pos_data['previous_draw']

    t_score = {}; r_score = {}
    for d in range(10):
        ts = 0
        if d == prev: ts += 8
        ts += recent7.get(d, 0) * 4
        ts += recent10.get(d, 0) * 2
        m = missing[d]
        if m <= 3: ts += 5
        elif m <= 7: ts += 3
        elif m <= 10: ts += 1
        t_score[d] = ts

        rs = 0
        ratio = recovery[str(d)]['ratio']
        if ratio >= 3.0: rs += 20
        elif ratio >= 2.0: rs += 15
        elif ratio >= 1.5: rs += 10
        elif ratio >= 1.0: rs += 5
        f = freq[d]
        if f >= 16: rs += 5
        elif f >= 14: rs += 3
        elif f >= 12: rs += 2
        if f < 8: rs -= 5
        r_score[d] = rs

    tr = sorted(range(10), key=lambda d: -t_score[d])
    rr = sorted(range(10), key=lambda d: -r_score[d])
    t6 = set(tr[:6]); r6 = set(rr[:6])

    top = []
    sources = {}
    def add(d, src):
        if d not in top: top.append(d); sources[d] = src

    for d in sorted(t6 & r6, key=lambda d: -(t_score[d]+r_score[d])): add(d, 'R1')
    for d in sorted([x for x in r6 if x not in t6 and recovery[str(x)]['ratio']>=2.0], key=lambda d: -recovery[str(d)]['ratio']): add(d, 'R2')
    for d in sorted([x for x in t6 if x not in r6 and recent10.get(x,0)>=2], key=lambda d: -t_score[d]): add(d, 'R3')
    nl = [x for x in range(10) if recent7.get(x,0)>0 and freq[x]<12 and x not in t6 and x not in r6]
    if nl:
        for d in sorted(nl, key=lambda d: missing[d]): add(d, 'R0'); break
    for d in sorted([x for x in r6 if x not in t6 and 1.5<=recovery[str(x)]['ratio']<2.0], key=lambda d: -recovery[str(d)]['ratio']): add(d, 'R5')
    for d in sorted([x for x in t6 if x not in r6 and recent10.get(x,0)<=1], key=lambda d: -t_score[d]): add(d, 'R4')
    for d in tr:
        if len(top) >= 4: break
        add(d, 'fill_t')
    for d in rr:
        if len(top) >= 4: break
        add(d, 'fill_r')

    # R2校验
    top4 = top[:4]
    hr = [d for d in range(10) if recovery[str(d)]['ratio'] >= 2.0]
    for d in hr:
        if d not in top4:
            for ex in reversed(top4):
                if sources.get(ex,'') in ('R5','R4','fill_t','fill_r'):
                    top4.remove(ex); top4.append(d); sources[d]='R2_fix'; break
    top4 = list(dict.fromkeys(top4))[:4]
    return top4, t_score, r_score, tr, rr, sources

# === 主流程 ===
miss_detail = []
total_miss = 0

for period_str in sorted(data.keys(), key=int):
    period = data[period_str]
    actual = period['actual']
    actual_nums = [actual['n1'], actual['n2'], actual['n3'], actual['n4']]

    for i in range(4):
        pos_key = f'pos{i+1}'
        pos_data = period[pos_key]
        digit = actual_nums[i]
        
        top4, t_score, r_score, tr, rr, sources = do_predict(pos_data)
        if digit in top4:
            continue
        
        total_miss += 1
        freq = {int(k): v for k, v in pos_data['freq'].items()}
        missing = {int(k): v for k, v in pos_data['missing'].items()}
        recent10 = {int(k): v for k, v in pos_data['recent10'].items()}
        recent7 = {int(k): v for k, v in pos_data['recent7'].items()}
        recovery = pos_data['recovery']
        cat = pos_data['hot_cold'][str(digit)]['cat']
        ratio = recovery[str(digit)]['ratio']

        t_rank = tr.index(digit) + 1
        r_rank = rr.index(digit) + 1
        in_t6 = digit in set(tr[:6])
        in_r6 = digit in set(rr[:6])

        rescue = []
        if in_t6 and in_r6: rescue.append("R1_共识")
        if in_r6 and not in_t6 and ratio >= 2.0: rescue.append("R2_回补≥2")
        if in_t6 and not in_r6 and recent10.get(digit,0) >= 2: rescue.append("R3_趋势独推强")
        if recent7.get(digit,0) > 0 and freq[digit] < 12: rescue.append("R0_近7低频")
        if in_r6 and not in_t6 and 1.5 <= ratio < 2.0: rescue.append("R5_中度回补")
        if in_t6 and not in_r6 and recent10.get(digit,0) <= 1: rescue.append("R4_趋势弱")
        if not rescue: rescue.append("无可救")

        top4_cats = [f"{d}({pos_data['hot_cold'][str(d)]['cat']},T{t_score[d]},R{r_score[d]})" for d in top4]

        miss_detail.append({
            'period': period_str, 'pos': i+1, 'digit': digit,
            'cat': cat, 'freq': freq[digit], 'missing': missing[digit],
            'ratio': ratio, 'r7': recent7.get(digit,0), 'r10': recent10.get(digit,0),
            't_score': t_score[digit], 't_rank': t_rank,
            'r_score': r_score[digit], 'r_rank': r_rank,
            'rescue': '+'.join(rescue), 'top4': top4, 'top4_cats': top4_cats,
            'in_t6': in_t6, 'in_r6': in_r6,
        })

# === 分组统计 ===
print("=" * 110)
print(f"=== 深度分析：{total_miss}个未命中数字的故障定位 ===\n")

groups = defaultdict(list)
for m in miss_detail:
    groups[f"{m['cat']}|{m['rescue']}"].append(m)

for key in sorted(groups.keys(), key=lambda k: -len(groups[k])):
    items = groups[key]
    cat, rescue = key.split('|', 1)
    print(f"\n【{cat}】救:{rescue} ({len(items)}个)")
    for m in items[:4]:
        print(f"  期{m['period']} P{m['pos']}={m['digit']}: "
              f"f={m['freq']} miss={m['missing']} ratio={m['ratio']}x "
              f"r7={m['r7']} r10={m['r10']} | "
              f"T#{m['t_rank']}({m['t_score']}分) R#{m['r_rank']}({m['r_score']}分) | "
              f"Top4={m['top4']} | {m['top4_cats']}")
    if len(items) > 4:
        print(f"  ... 还有{len(items)-4}个")

# === 故障模式统计 ===
print(f"\n\n{'='*110}")
print("=== 故障模式定量统计 ===\n")

mode_stats = {
    'R1共识_挤': lambda m: 'R1_共识' in m['rescue'] and not m['in_t6'],
    'R1共识_名额不足': lambda m: 'R1_共识' in m['rescue'] and m['in_t6'],
    'R2应强制_挤': lambda m: 'R2_回补≥2' in m['rescue'],
    'R0候选_不足': lambda m: 'R0_近7低频' in m['rescue'],
    'R3趋势_挤': lambda m: 'R3_趋势独推强' in m['rescue'],
    'R5回补_挤': lambda m: 'R5_中度回补' in m['rescue'],
    'R4趋势弱_挤': lambda m: 'R4_趋势弱' in m['rescue'],
    '无可救_近10有': lambda m: '无可救' in m['rescue'] and m['r10'] > 0,
    '无可救_完全冷': lambda m: '无可救' in m['rescue'] and m['r10'] == 0,
}

for name, fn in mode_stats.items():
    cnt = sum(1 for m in miss_detail if fn(m))
    if cnt > 0:
        print(f"  {name}: {cnt}个 ({cnt/total_miss*100:.0f}%)")

# === 优化方案 ===
print(f"\n\n{'='*110}")
print("=== 📋 系统性优化方案 ===\n")

# 关键数字
r1_crowd = sum(1 for m in miss_detail if 'R1_共识' in m['rescue'])
r2_miss = sum(1 for m in miss_detail if 'R2_回补≥2' in m['rescue'])
r0_miss = sum(1 for m in miss_detail if 'R0_近7低频' in m['rescue'])
no_rule = sum(1 for m in miss_detail if '无可救' in m['rescue'])

print(f"""
数据基础: {total_miss}个未命中数字

故障分布:
  R1共识但名额不足: {r1_crowd}个 → 共识数字>4个时，逐出的是低分共识
  R2回补>=2被挤: {r2_miss}个 → 校验逻辑有漏洞
  R0近7低频但没名额: {r0_miss}个 → 近期活跃型是#1漏掉源
  两派都cover不到: {no_rule}个 → 候选池不够大

三大优化方向:

A. 评分参数调整 (让小信号能被听见):
  ✅ 近7期权重 4→6 (当前4与"上一期出现=8"比例不对等)
  ✅ 近10期权重 2→3 (一个近10期出现两次的数字应当≈上一期出现一次)
  ✅ 回补ratio>=1.5 权重 10→15 (与>=2.0的15分应有更好梯度)

B. 规则参数调整 (给弱势信号保留空间):
  ✅ R0保留名额 1→2 (37个近期活跃漏掉，必须保留至少2个名额)
  ✅ 趋势Top6→Top7, 回归Top6→Top7 (扩大候选池覆盖更多可能)
  ✅ 新增"近10期≥2次+t_score≥阈值"自动补入规则

C. R2校验修复 (让回补强制真的强制):
  ✅ 当前R2只替换R4/R5/fill，但R1共识挤满时需替换最低分R1
  ✅ 改为: 回补>=2.0必须进Top4，如有必要挤出最低分的非R0数字
""")
