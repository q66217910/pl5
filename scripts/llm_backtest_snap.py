# -*- coding: utf-8 -*-
"""为近10期LLM回测生成每期的训练窗口统计快照。
脚本只做精确算术（频率/加权/遗漏/回补倍率/Hot-Cold/死亡区间），
推理决策完全由 LLM 完成。

注意：加权衰减按 SKILL V5 使用 0.95；死亡区间 P1 收窄为 0.7-1.3。
"""
import csv, json

DATA_PATH = 'data/pl5_history.csv'
OUT_PATH = 'data/backtest_llm/snapshots.json'
N_TARGET = 10  # 回测最新10期
TRAIN = 120

def load():
    rows = list(csv.reader(open(DATA_PATH, encoding='utf-8-sig')))
    return rows[1:]

def freq_table(window, pos):
    f = {d: 0 for d in range(10)}
    for r in window:
        f[int(r[1 + pos])] += 1
    return f

def weighted_freq(window, pos, decay=0.95):
    f = {d: 0.0 for d in range(10)}
    for i, r in enumerate(window):
        f[int(r[1 + pos])] += decay ** i
    return {d: round(v, 2) for d, v in f.items()}

def missing(window, pos):
    m = {}
    for d in range(10):
        miss = 0
        for r in window:
            if int(r[1 + pos]) == d:
                break
            miss += 1
        m[d] = miss
    return m

def hot_cold(f, miss):
    hc = {}
    for d in range(10):
        if f[d] >= 12:
            if miss[d] <= 7:
                hc[d] = 'FIRE'      # 延续型
            elif miss[d] > 12:
                hc[d] = 'REVERSION' # 回补型
            else:
                hc[d] = 'SOLID'     # 稳健
        else:
            if miss[d] <= 7:
                hc[d] = 'ACTIVE'    # 近期活跃
            elif miss[d] > 12:
                hc[d] = 'COLD'      # 真冷号
            else:
                hc[d] = 'WARM'      # 普通热点
    return hc

def kill_zone(f, miss, ratio, pos):
    """死亡区间：P1 收窄为 0.7-1.3，其余位置 0.5-1.5"""
    kz = {}
    lo, hi = (0.7, 1.3) if pos == 0 else (0.5, 1.5)
    for d in range(10):
        r = ratio[d]
        if r is None:
            kz[d] = 'SAFE'
        elif r < lo:
            kz[d] = 'SAFE'
        elif r < hi:
            kz[d] = 'DEATH'
        elif r < 2.0:
            kz[d] = 'REVERSION'
        else:
            kz[d] = 'FORCED'
    return kz

def snapshot(target_idx, data):
    target = data[target_idx]
    win = data[target_idx + 1: target_idx + 1 + TRAIN]
    win30 = data[target_idx + 1: target_idx + 31]
    win10 = data[target_idx + 1: target_idx + 11]
    win7 = data[target_idx + 1: target_idx + 8]
    s = {
        'target_issue': target[0],
        'actual': [int(x) for x in target[1:6]],
        'train_start': win[-1][0] if win else None,
        'train_end': win[0][0] if win else None,
        'n_train': len(win),
        'last_issue': win[0][0] if win else None,
        'last_num': [int(x) for x in win[0][1:5]] if win else None,
        'recent15': [[int(x) for x in r[1:5]] for r in win[:15]],
    }
    for p in range(4):
        f120 = freq_table(win, p)
        w120 = weighted_freq(win, p)
        f30 = freq_table(win30, p)
        f10 = freq_table(win10, p)
        f7 = freq_table(win7, p)
        miss = missing(win, p)
        ratio = {}
        for d in range(10):
            theo = TRAIN / f120[d] if f120[d] > 0 else TRAIN
            ratio[d] = round(miss[d] / theo, 2) if f120[d] > 0 else None
        hc = hot_cold(f120, miss)
        kz = kill_zone(f120, miss, ratio, p)
        s[f'p{p + 1}'] = {
            'f120': f120,
            'w120': w120,
            'f30': f30,
            'f10': f10,
            'f7': f7,
            'miss': miss,
            'ratio': ratio,
            'hot_cold': hc,
            'kill_zone': kz,
        }
    return s

def main():
    data = load()
    out = []
    for i in range(N_TARGET):
        out.append(snapshot(i, data))
    import os
    os.makedirs('data/backtest_llm', exist_ok=True)
    with open(OUT_PATH, 'w', encoding='utf-8') as f:
        json.dump(out, f, ensure_ascii=False, indent=1)
    for s in out:
        print(f"目标期 {s['target_issue']} 实际={s['actual'][:4]} 训练窗口={s['train_end']}~{s['train_start']} n={s['n_train']}")
    print('快照生成完成，共', len(out), '期')

if __name__ == '__main__':
    main()
