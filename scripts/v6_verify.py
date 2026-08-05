# -*- coding: utf-8 -*-
"""V6规则验证脚本：用V6规则对10期回测重新计算Top4池，与V5结果对比。
验证目标：救回4个未命中（26196-P1/26200-P4/26198-P2/26202-P2），且无伤害性改变。
"""
import json, sys
sys.stdout.reconfigure(encoding='utf-8')

SNAP = 'data/backtest_llm/snapshots.json'
data = json.load(open(SNAP, encoding='utf-8'))

# V5结果（回测中LLM的输出）
V5 = {
    26205: [[0,2,7,3],[6,4,7,3],[5,8,9,6],[0,5,2,7]],
    26204: [[0,2,7,3],[6,4,7,3],[5,8,9,4],[6,5,0,7]],
    26203: [[0,2,7,3],[6,4,7,0],[5,8,9,4],[7,5,0,1]],
    26202: [[0,2,7,3],[0,4,7,2],[5,8,9,3],[7,5,0,1]],
    26201: [[0,2,7,3],[1,4,0,7],[5,8,9,3],[2,7,0,1]],
    26200: [[7,2,4,5],[1,4,0,7],[5,8,9,1],[0,7,6,1]],
    26199: [[0,2,4,3],[9,4,0,7],[5,8,9,1],[0,7,6,1]],
    26198: [[3,2,7,5],[9,4,0,7],[5,8,1,9],[4,2,0,1]],
    26197: [[0,2,1,4],[9,4,0,2],[5,8,1,3],[3,2,0,1]],
    26196: [[0,2,6,4],[9,7,0,8],[5,8,1,6],[1,3,0,7]],
}

def norm(ps):
    """将快照中的字符串key字典转为int key（快照JSON的key是字符串）"""
    out = {}
    for k, v in ps.items():
        if isinstance(v, dict):
            out[k] = {int(d): val for d, val in v.items()}
        else:
            out[k] = v
    return out

def fire_top3(ps):
    """120期延续型Top3: f>=12 and miss<=7, 频率降序, 频率并列按miss升序(V6)"""
    cand = [d for d in range(10) if ps['f120'][d] >= 12 and ps['miss'][d] <= 7]
    cand.sort(key=lambda d: (-ps['f120'][d], ps['miss'][d]))
    return cand[:3]

def fire_top3_30(ps):
    """30期延续型Top3: f30>=3 and miss<=7, 频率降序, 频率并列按miss升序(V6)"""
    cand = [d for d in range(10) if ps['f30'][d] >= 3 and ps['miss'][d] <= 7]
    cand.sort(key=lambda d: (-ps['f30'][d], ps['miss'][d]))
    return cand[:3]

def trend_seat(ps, pos):
    """V6趋势席：R10交集 + R9条件D"""
    prev = ps['miss']  # 遗漏为0的是上一期数字
    # 找出miss=0的数字（上一期）
    prev_digit = [d for d in range(10) if ps['miss'][d] == 0]
    prev_digit = prev_digit[0] if prev_digit else None
    # P4连出
    if pos == 3 and prev_digit is not None and ps['f120'][prev_digit] >= 12:
        return prev_digit, 'P4连出'
    f3 = fire_top3(ps)
    f3_30 = fire_top3_30(ps)
    inter = [d for d in f3 if d in f3_30]
    if inter:
        cand = inter[0]  # 频率最高
    else:
        cand = f3_30[0] if f3_30 else (f3[0] if f3 else None)
    if cand is None:
        return None, '无候选'
    # R9去重：候选==上期数字
    if prev_digit is not None and cand == prev_digit and pos != 3:
        # 条件A: near7>=2
        if ps['f7'][cand] >= 2:
            return cand, 'R9-A保留'
        # 条件B: f>=16且near7>=1
        if ps['f120'][cand] >= 16 and ps['f7'][cand] >= 1:
            return cand, 'R9-B保留'
        # 条件D(V6): near10>=2
        if ps['f10'][cand] >= 2:
            return cand, 'R9-D保留'
        # 触发去重，选次高延续型
        rest = [d for d in f3 if d != cand] + [d for d in f3_30 if d != cand]
        rest = list(dict.fromkeys(rest))
        if rest:
            return rest[0], 'R9去重→次优'
        return None, 'R9去重无候选'
    return cand, '正常'

def regression_seat(ps, pos):
    """回归席：倍率>=1.5最高倍率；无则最高倍率。P2门槛：>=2.0或(f>=14且>=1.5)"""
    if pos == 1:  # P2
        cand = [d for d in range(10) if ps['ratio'][d] >= 2.0 or (ps['f120'][d] >= 14 and ps['ratio'][d] >= 1.5)]
        if not cand:
            cand = [d for d in range(10)]
        cand.sort(key=lambda d: -ps['ratio'][d])
        return cand[0]
    cand = [d for d in range(10) if ps['ratio'][d] >= 1.5 and not (ps['f120'][d] < 8 and ps['ratio'][d] < 2.0)]
    if not cand:
        cand = [d for d in range(10)]
        cand.sort(key=lambda d: -ps['ratio'][d])
        return cand[0]
    cand.sort(key=lambda d: -ps['ratio'][d])
    return cand[0]

def active_seat(ps, pos, used):
    """V6活跃席：严格近7期f<12，near7>=2优先→near10次数→miss"""
    pool = [d for d in range(10) if ps['f7'][d] > 0 and ps['f120'][d] < 12 and d not in used]
    if not pool:
        pool = [d for d in range(10) if ps['f10'][d] > 0 and ps['f120'][d] < 12 and d not in used]
    if not pool:
        return None
    pool.sort(key=lambda d: (-ps['f7'][d], -ps['f10'][d], ps['miss'][d]))
    return pool[0]

def flex_seat(ps, pos, used, trend, regression, active):
    """V6灵活席：1.回补>=2.0 → 1.5.R10交集延续(P1) → 1.6.低频回补保护 → 2.near7低频活跃 → 3.新鲜延续 → 4.兜底"""
    def not_used(d):
        return d not in used
    # 1. 回补>=2.0
    for d in sorted(range(10), key=lambda x: -ps['ratio'][x]):
        if not_used(d) and ps['ratio'][d] >= 2.0:
            return d, '回补>=2.0'
    # 1.5. R10交集延续型(P1)
    if pos == 0:
        f3 = fire_top3(ps)
        f3_30 = fire_top3_30(ps)
        inter = [d for d in f3 if d in f3_30 and not_used(d)]
        inter.sort(key=lambda d: -ps['f120'][d])
        if inter:
            return inter[0], 'R10交集延续'
    # 1.6. 低频回补保护（V6）——按频率降序优先
    cand16 = [d for d in range(10) if not_used(d) and 1.5 <= ps['ratio'][d] < 2.0
              and ps['f120'][d] >= 10 and ps['miss'][d] > 12]
    cand16.sort(key=lambda d: -ps['f120'][d])
    if cand16:
        return cand16[0], '低频回补保护1.6'
    # 2. 近7期f<12低频活跃
    pool = [d for d in range(10) if ps['f7'][d] > 0 and ps['f120'][d] < 12 and not_used(d)]
    pool.sort(key=lambda d: ps['miss'][d])
    if pool:
        return pool[0], 'near7低频活跃'
    # 3. 新鲜延续型
    pool = [d for d in range(10) if ps['f120'][d] >= 12 and ps['ratio'][d] < 0.5 and not_used(d)]
    pool.sort(key=lambda d: -ps['f120'][d])
    if pool:
        return pool[0], '新鲜延续'
    # 4. 兜底
    return None, '兜底'

def predict_v6(s):
    pools = []
    notes = []
    for pos in range(4):
        ps = norm(s[f'p{pos+1}'])
        t, t_note = trend_seat(ps, pos)
        r, r_note = regression_seat(ps, pos), '回归'
        used = {t, r}
        a = active_seat(ps, pos, used)
        a_note = '活跃'
        if a is not None:
            used.add(a)
        f, f_note = flex_seat(ps, pos, used, t, r, a)
        pool = [d for d in [t, r, a, f] if d is not None]
        pool = list(dict.fromkeys(pool))
        pools.append(pool)
        notes.append(f"趋势={t}({t_note}) 回归={r} 活跃={a}({a_note}) 灵活={f}({f_note})")
    return pools, notes

print(f"{'期号':<7}{'V5池':<34}{'V6池':<34}{'实际':<10}{'V5命中':<8}{'V6命中':<8}{'变化'}")
print('-'*140)
total_v5 = total_v6 = 0
gains = []
losses = []
for s in data:
    issue = int(s['target_issue'])
    actual = s['actual'][:4]
    v5 = V5[issue]
    v6, notes = predict_v6(s)
    hit5 = sum(1 for i in range(4) if actual[i] in v5[i])
    hit6 = sum(1 for i in range(4) if actual[i] in v6[i])
    total_v5 += hit5
    total_v6 += hit6
    changed = '=' if v5 == v6 else '!'
    print(f"{issue:<7}{str(v5):<34}{str(v6):<34}{str(actual):<10}{hit5}/4{'':<5}{hit6}/4{'':<5}{changed}")
    # 找出具体变化
    for i in range(4):
        if v5[i] != v6[i]:
            print(f"    P{i+1}: V5={v5[i]} → V6={v6[i]} | {notes[i]}")
    if hit6 > hit5:
        gains.append(issue)
    if hit6 < hit5:
        losses.append(issue)
print('-'*140)
print(f"V5 位置命中: {total_v5}/40 = {total_v5/40*100:.0f}%")
print(f"V6 位置命中: {total_v6}/40 = {total_v6/40*100:.0f}%")
print(f"救回: {gains}")
print(f"损失: {losses if losses else '无'}")
