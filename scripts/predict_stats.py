# -*- coding: utf-8 -*-
"""生成下一期(26206)的预测统计快照：训练窗口 = 最新120期"""
import csv, json

def load():
    rows = list(csv.reader(open('data/pl5_history.csv', encoding='utf-8-sig')))
    return rows[1:]

def freq_table(window, pos):
    f = {d: 0 for d in range(10)}
    for r in window:
        f[int(r[1+pos])] += 1
    return f

def weighted_freq(window, pos):
    f = {d: 0.0 for d in range(10)}
    for i, r in enumerate(window):
        f[int(r[1+pos])] += 0.95 ** i
    return {d: round(f[d], 1) for d in range(10)}

def missing(window, pos):
    m = {}
    for d in range(10):
        miss = 0
        for r in window:
            if int(r[1+pos]) == d:
                break
            miss += 1
        m[d] = miss
    return m

def main():
    data = load()
    win = data[:120]      # 最新120期（26205~26086）
    win30 = data[:30]
    win10 = data[:10]
    win7  = data[:7]
    s = {'target_issue': '26206', 'train_start': win[-1][0], 'train_end': win[0][0],
         'n_train': len(win), 'last_issue': win[0][0], 'last_num': [int(x) for x in win[0][1:5]]}
    for p in range(4):
        f120 = freq_table(win, p)
        w = weighted_freq(win, p)
        f30 = freq_table(win30, p)
        f10 = freq_table(win10, p)
        f7  = freq_table(win7, p)
        miss = missing(win, p)
        ratio = {}
        for d in range(10):
            theo = 120.0 / f120[d] if f120[d] > 0 else 120.0
            ratio[d] = round(miss[d] / theo, 2) if f120[d] > 0 else None
        s[f'p{p+1}'] = {'f120': f120, 'w120': w, 'f30': f30, 'f10': f10, 'f7': f7, 'miss': miss, 'ratio': ratio}
    json.dump(s, open('data/backtest_llm/predict_26206.json', 'w', encoding='utf-8'), ensure_ascii=False, indent=0)
    print('预测快照已生成:', s['target_issue'], '训练', s['train_start'], '-', s['train_end'])

if __name__ == '__main__':
    main()
