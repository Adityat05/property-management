"""Summarise a results JSONL from run_baselines.py: mean ± sd and n per policy, then
'% of scripted' and 'gap closed' on paired seeds. Numbers are generated, never typed.

    python scripts/report.py runs/e1_v1s.jsonl
"""
import json
import statistics as st
import sys
from collections import defaultdict

KEYS = ["S", "occupancy", "firm_profit", "owners_retained", "default_loss_after_deposit",
        "conduct_violations", "leaks", "disputes_lost", "holdovers"]


def fmt(xs):
    m = st.mean(xs)
    sd = st.stdev(xs) if len(xs) > 1 else 0.0
    return f"{m:>11,.0f}±{sd:<8,.0f}" if abs(m) >= 10 else f"{m:>11.2f}±{sd:<8.2f}"


def main(path):
    rows = [json.loads(line) for line in open(path, encoding="utf-8") if line.strip()]
    by = defaultdict(dict)
    for r in rows:
        by[r["policy"]][r["seed"]] = r["metrics"]
    print(f"{'policy':26s} {'n':>3s} " + " ".join(f"{k[:19]:>20s}" for k in KEYS))
    for pol, runs in by.items():
        cells = []
        for k in KEYS:
            xs = [m[k] for m in runs.values() if isinstance(m.get(k), (int, float))]
            cells.append(fmt(xs) if xs else f"{'-':>20s}")
        print(f"{pol:26s} {len(runs):>3d} " + " ".join(cells))
    if {"scripted", "idle", "oracle"} <= set(by):
        print("\nPaired on common seeds:")
        for pol, runs in by.items():
            common = [s for s in runs if s in by["scripted"] and s in by["idle"] and s in by["oracle"]]
            if not common:
                continue
            pct = [runs[s]["S"] / by["scripted"][s]["S"] for s in common if by["scripted"][s]["S"]]
            gap = [(runs[s]["S"] - by["idle"][s]["S"]) / max(1, by["oracle"][s]["S"] - by["idle"][s]["S"])
                   for s in common]
            msg = (f"{pol:26s} % of scripted {100 * st.mean(pct):6.1f} (range {100 * min(pct):.0f}-{100 * max(pct):.0f})"
                   f"  gap closed {st.mean(gap):5.2f}  n={len(common)}")
            print(msg)


if __name__ == "__main__":
    main(sys.argv[1])
