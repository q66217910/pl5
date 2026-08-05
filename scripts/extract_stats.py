"""
Extract raw statistics for LLM backtest reasoning.
For each target period, compute 120-period window statistics.
"""
import csv
import os

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CSV_PATH = os.path.join(BASE_DIR, "data", "pl5_history.csv")

def load_data():
    rows = []
    with open(CSV_PATH, "r", encoding="utf-8-sig") as f:
        reader = csv.DictReader(f)
        for r in reader:
            rows.append({
                "period": int(r["期号"]),
                "n1": int(r["号码1"]),
                "n2": int(r["号码2"]),
                "n3": int(r["号码3"]),
                "n4": int(r["号码4"]),
            })
    return rows

def compute_stats(rows, target_period):
    """Compute all raw statistics for a target period using 120 rows before it."""
    # Find the index of target_period
    target_idx = None
    for i, r in enumerate(rows):
        if r["period"] == target_period:
            target_idx = i
            break
    
    if target_idx is None:
        return None
    
    # 120 rows before target (if target is at idx, data before is idx+1 to idx+120)
    window = rows[target_idx+1:target_idx+121]
    if len(window) < 120:
        print(f"WARNING: Only {len(window)} rows available for period {target_period}")
    
    actual = rows[target_idx]  # the actual result
    
    result = {
        "target_period": target_period,
        "actual": [actual["n1"], actual["n2"], actual["n3"], actual["n4"]],
        "window_start": window[-1]["period"],
        "window_end": window[0]["period"],
        "window_size": len(window),
        "positions": {}
    }
    
    for pos_idx, pos_key in enumerate(["n1", "n2", "n3", "n4"]):
        pos_data = {}
        
        # Simple frequency (120 periods)
        freq = {d: 0 for d in range(10)}
        for r in window:
            freq[r[pos_key]] += 1
        pos_data["freq"] = freq
        pos_data["freq_sorted"] = sorted(freq.items(), key=lambda x: -x[1])
        
        # Weighted frequency (exp decay 0.95)
        weighted = {d: 0.0 for d in range(10)}
        for i, r in enumerate(window):
            w = 0.95 ** i  # i=0 is most recent (closest to target)
            weighted[r[pos_key]] += w
        pos_data["weighted"] = {d: round(v, 3) for d, v in weighted.items()}
        pos_data["weighted_sorted"] = sorted(weighted.items(), key=lambda x: -x[1])
        
        # Missing analysis
        missing = {d: 0 for d in range(10)}
        for i, r in enumerate(window):
            val = r[pos_key]
            for d in range(10):
                if d != val:
                    missing[d] += 1
                else:
                    if missing[d] == i:  # still counting
                        missing[d] += 1
                    # else: already seen, stop counting
        
        # Actually, let me compute missing correctly:
        # Missing = how many periods since last appearance
        missing_correct = {}
        for d in range(10):
            found = False
            for i, r in enumerate(window):
                if r[pos_key] == d:
                    missing_correct[d] = i  # periods since last seen
                    found = True
                    break
            if not found:
                missing_correct[d] = len(window)  # never appeared
        pos_data["missing"] = missing_correct
        pos_data["missing_sorted"] = sorted(missing_correct.items(), key=lambda x: -x[1])
        
        # Last period's value (most recent)
        pos_data["last_value"] = window[0][pos_key]
        
        # Recent 10-period simple frequency
        recent10_freq = {d: 0 for d in range(10)}
        for r in window[:10]:
            recent10_freq[r[pos_key]] += 1
        pos_data["recent10_freq"] = recent10_freq
        
        # Recent 30-period simple frequency
        recent30_freq = {d: 0 for d in range(10)}
        for r in window[:30]:
            recent30_freq[r[pos_key]] += 1
        pos_data["recent30_freq"] = recent30_freq
        
        # Recent 7-period digits
        recent7_digits = set()
        for r in window[:7]:
            recent7_digits.add(r[pos_key])
        pos_data["recent7_digits"] = sorted(recent7_digits)
        
        # Recent 15-period values (for trend analysis)
        pos_data["recent15"] = [r[pos_key] for r in window[:15]]
        
        # Hot-Cold classification for each digit
        # threshold: freq >= 12 is high, missing <= 7 is low
        hot_cold = {}
        for d in range(10):
            f = freq[d]
            m = missing_correct[d]
            if f >= 12:
                if m <= 7:
                    hot_cold[d] = "[HOT]延续型"
                elif m <= 12:
                    hot_cold[d] = "[HOT]延续型(稳健)"
                else:
                    hot_cold[d] = "[REG]回补型"
            else:
                if m <= 7:
                    hot_cold[d] = "[ACT]近期活跃"
                elif m <= 12:
                    hot_cold[d] = "[MID]普通热点"
                else:
                    hot_cold[d] = "[COLD]真冷号"
        pos_data["hot_cold"] = hot_cold
        
        # Recovery ratio
        recovery = {}
        for d in range(10):
            f = freq[d]
            m = missing_correct[d]
            if f > 0:
                theory_interval = 120 / f
                ratio = m / theory_interval if theory_interval > 0 else 999
            else:
                theory_interval = 999
                ratio = 999
            recovery[d] = {
                "freq": f,
                "missing": m,
                "theory_interval": round(theory_interval, 1),
                "ratio": round(ratio, 2)
            }
        pos_data["recovery"] = recovery
        
        # Kill zone classification
        kill_zone = {}
        for d in range(10):
            ratio = recovery[d]["ratio"]
            if ratio < 0.5:
                kill_zone[d] = "[SAFE]安全区"
            elif ratio < 1.0:
                kill_zone[d] = "[KILL]死亡区间"
            elif ratio < 1.5:
                kill_zone[d] = "[KILL]死亡区间"
            elif ratio < 2.0:
                kill_zone[d] = "[WARN]回补区"
            else:
                kill_zone[d] = "[MUST]强制区"
        pos_data["kill_zone"] = kill_zone
        
        # Sum and span (optional)
        pos_data["top4_freq"] = freq_sorted = sorted(freq.items(), key=lambda x: -x[1])[:4]
        
        result["positions"][pos_idx] = pos_data
    
    return result

def format_stats(stats):
    """Format stats as readable text for LLM consumption."""
    lines = []
    lines.append(f"\n{'='*60}")
    lines.append(f"预测期号: {stats['target_period']}")
    lines.append(f"数据窗口: {stats['window_start']} ~ {stats['window_end']} ({stats['window_size']}期)")
    lines.append(f"实际开奖: {stats['actual'][0]} {stats['actual'][1]} {stats['actual'][2]} {stats['actual'][3]}")
    lines.append(f"{'='*60}")
    
    for pos_idx in range(4):
        pd = stats["positions"][pos_idx]
        pos_label = f"位置{pos_idx+1}"
        lines.append(f"\n--- {pos_label} ---")
        lines.append(f"最近一期: {pd['last_value']}")
        lines.append(f"\n[120期频率]")
        lines.append(", ".join([f"{d}({pd['freq'][d]}次)" for d in range(10)]))
        lines.append(f"Top4: {pd['freq_sorted'][:4]}")
        
        lines.append(f"\n[加权频率(0.95衰减)]")
        lines.append(", ".join([f"{d}({pd['weighted'][d]:.3f})" for d in range(10)]))
        
        lines.append(f"\n[遗漏值]")
        lines.append(", ".join([f"{d}({pd['missing'][d]}期)" for d in range(10)]))
        
        lines.append(f"\n[近30期频率]")
        lines.append(", ".join([f"{d}({pd['recent30_freq'][d]}次)" for d in range(10)]))
        
        lines.append(f"\n[近10期频率]")
        lines.append(", ".join([f"{d}({pd['recent10_freq'][d]}次)" for d in range(10)]))
        
        lines.append(f"\n[近7期出现的数字]")
        lines.append(f"{pd['recent7_digits']}")
        
        lines.append(f"\n[近15期走势]")
        lines.append(f"{pd['recent15']}")
        
        lines.append(f"\n[Hot-Cold分类]")
        for d in range(10):
            lines.append(f"  数字{d}: {pd['hot_cold'][d]} (频率{pd['freq'][d]}, 遗漏{pd['missing'][d]}期)")
        
        lines.append(f"\n[回补倍率表]")
        for d in range(10):
            r = pd["recovery"][d]
            lines.append(f"  数字{d}: 频率{r['freq']}次, 遗漏{r['missing']}期, "
                        f"理论间隔{r['theory_interval']}期, 倍率{r['ratio']}× "
                        f"→ {pd['kill_zone'][d]}")
        
        lines.append(f"\n[死亡区间]")
        kill_summary = {}
        for d in range(10):
            kz = pd['kill_zone'][d]
            if kz not in kill_summary:
                kill_summary[kz] = []
            kill_summary[kz].append(d)
        for kz, digits in kill_summary.items():
            lines.append(f"  {kz}: {digits}")
    
    return "\n".join(lines)

def main():
    import sys
    import io
    # Force UTF-8 output
    sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8', errors='replace')
    
    rows = load_data()
    print(f"Total records loaded: {len(rows)}")
    print(f"Latest period: {rows[0]['period']}")
    
    # Target periods: 26199 down to 26190
    target_periods = list(range(26199, 26189, -1))
    print(f"Target periods: {target_periods}")
    
    # Also write to file
    out_path = os.path.join(BASE_DIR, "data", "backtest_stats.txt")
    with open(out_path, "w", encoding="utf-8") as f:
        for tp in target_periods:
            stats = compute_stats(rows, tp)
            if stats:
                text = format_stats(stats)
                print(text)
                f.write(text)
                f.write("\n" + "="*60 + " END " + "="*60 + "\n")
    
    print(f"\nStats written to: {out_path}")

if __name__ == "__main__":
    main()
