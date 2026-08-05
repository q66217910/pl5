# -*- coding: utf-8 -*-
"""为近10期回测生成每期的训练窗口统计快照（脚本只做精确算术，推理由LLM完成）"""
import csv, json, os

def load():
    rows = list(csv.reader(open('data/pl5_history.csv', encoding='utf-8-sig')))
    return rows[1:]

def freq_table(window, pos):
    """window: list of rows (each row has 5 digits str), pos: 0-3"""
    f = {d: 0 for d in range(10)}
    for r in window:
        f[int(r[1+pos])] += 1
    return f

def weighted_freq(window, pos):
    """指数衰减权重 0.95^(i-1), i=1最新"""
    f = {d: 0.0 for d in range(10)}
    for i, r in enumerate(window):
        w = 0.95 ** i
        f[int(r[1+pos])] += w
    return f

def missing(window, pos):
    """遗漏：该数字连续未出现期数（window[0]为最近一期）"""
    m = {}
    for d in range(10):
        miss = 0
        for r in window:
            if int(r[1+pos]) == d:
                break
            miss += 1
        m[d] = miss
    return m

def snapshot(target_idx, data):
    """对 data[target_idx] 期做预测，训练窗口 = data[target_idx+1 : target_idx+121]"""
    target = data[target_idx]
    win = data[target_idx+1 : target_idx+121]
    win30 = data[target_idx+1 : target_idx+31]
    win10 = data[target_idx+1 : target_idx+11]
    win7  = data[target_idx+1 : target_idx+8]
    s = {
        'target_issue': target[0],
        'actual': [int(x) for x in target[1:6]],
        'train_start': win[-1][0] if win else None,
        'train_end': win[0][0] if win else None,
        'n_train': len(win),
        'last_issue': win[0][0] if win else None,   # 最近一期
        'last_num': [int(x) for x in win[0][1:5]] if win else None,
    }
    for p in range(4):
        f120 = freq_table(win, p)
        w = weighted_freq(win, p)
        f30 = freq_table(win30, p)
        f10 = freq_table(win10, p)
        f7  = freq_table(win7, p)
        miss = missing(win, p)
        # 回补倍率
        ratio = {}
        for d in range(10):
            theo = 120.0 / f120[d] if f120[d] > 0 else 120.0
            ratio[d] = round(miss[d] / theo, 2) if f120[d] > 0 else None
        s[f'p{p+1}'] = {
            'f120': f120,
            'w120': {d: round(w[d],1) for d in range(10)},
            'f30': f30, 'f10': f10, 'f7': f7,
            'miss': miss, 'ratio': ratio,
        }
    return s

def main():
    data = load()
    out = []
    for i in range(10):  # 最新10期
        out.append(snapshot(i, data))
    with open('data/backtest_llm/snapshots.json', 'w', encoding='utf-8') as f:
        json.dump(out, f, ensure_ascii=False, indent=1)
    print('生成快照完成，共', len(out), '期')

if __name__ == '__main__':
    main()
