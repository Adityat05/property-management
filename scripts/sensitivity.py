"""E9: which placeholder numbers matter most? Scale each one by -30% and +30% and measure how far
the scripted manager's score S moves (seeds paired, 365 days). Parameters that move S most should
be sourced first (RULES.md Rule 6); ones that barely move it can stay placeholders for longer.

    python scripts/sensitivity.py --seeds 0-2 --out runs/sensitivity.json
"""
import argparse
import json
import statistics as st
import sys

from _common import seeds_arg
from pm_env import persist, scoring
from pm_env.config import BASE, LAW_PROFILES, get_config
from pm_env.policies.reference import POLICIES, Scripted
from pm_env.runner import run
from pm_env.world import new_world

PARAMS = [
    "market_rent_base", "mgmt_fee_rate", "letting_fee_months", "firm_overhead_month",
    "society_charge_month", "arrival_base_per_day", "arrival_price_slope", "applicant_taken_elsewhere_hazard",
    "job_shock_monthly", "eviction_days", "eviction_cost", "fault_base_daily", "fair_cost_range",
    "leak_weekly_prob", "renewal_base", "damage_rate_month", "dispute_loss_prob", "agreement_cost",
    "deposit_cap_months", "owner_withdraw_threshold",
]
SPECIAL = {"type_mix_defaulter"}   # shifts the defaulter share, taking it from reliable


def scale(v, f):
    if isinstance(v, bool):
        return v
    if isinstance(v, int):
        return max(0, int(round(v * f)))
    if isinstance(v, float):
        return v * f
    if isinstance(v, tuple):
        return tuple(scale(x, f) for x in v)
    if isinstance(v, dict):
        return {k: scale(x, f) for k, x in v.items()}
    return v


def default(name):
    if name in BASE:
        return BASE[name].value
    return LAW_PROFILES["mta_like"][name].value


def overrides(name, f):
    if name == "type_mix_defaulter":
        mix = dict(BASE["type_mix"].value)
        d = mix["defaulter"] * f
        mix["reliable"] += mix["defaulter"] - d
        mix["defaulter"] = d
        return {"type_mix": mix}
    return {name: scale(default(name), f)}


def score(seed, ov, policy="scripted"):
    cfg = get_config("v1s", **ov)
    w = new_world(seed, cfg, **ov)
    run(w, cfg, Scripted() if policy == "scripted" else POLICIES[policy](), cfg.horizon_days)
    return scoring.metrics(w, cfg)["S"]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--seeds", type=seeds_arg, default=[0, 1, 2])
    ap.add_argument("--step", type=float, default=0.3)
    ap.add_argument("--out", default="runs/sensitivity.json")
    ap.add_argument("--check-order", action="store_true",
                    help="T1.11: also check scripted beats lazy and idle on every seed at both ends of each range")
    a = ap.parse_args()
    if a.check_order:
        return check_order(a)
    base = {s: score(s, {}) for s in a.seeds}
    rows = []
    for name in PARAMS + sorted(SPECIAL):
        eff = {}
        for f in (1 - a.step, 1 + a.step):
            ov = overrides(name, f)
            eff[f] = st.mean((score(s, ov) - base[s]) / abs(base[s]) for s in a.seeds)
        swing = abs(eff[1 + a.step] - eff[1 - a.step])
        rows.append({"param": name, "minus": round(100 * eff[1 - a.step], 1),
                     "plus": round(100 * eff[1 + a.step], 1), "swing": round(100 * swing, 1)})
    rows.sort(key=lambda r: -r["swing"])
    print(f"{'parameter':34s} {'-' + str(int(a.step * 100)) + '%':>8s} {'+' + str(int(a.step * 100)) + '%':>8s} {'swing':>7s}  (change in scripted S, %)")
    for r in rows:
        print(f"{r['param']:34s} {r['minus']:>8.1f} {r['plus']:>8.1f} {r['swing']:>7.1f}")
    persist.atomic_write(a.out, json.dumps({"seeds": a.seeds, "step": a.step, "rows": rows}, indent=2))


def check_order(a):
    bad = []
    for name in PARAMS + sorted(SPECIAL):
        for f in (1 - a.step, 1 + a.step):
            ov = overrides(name, f)
            for s in a.seeds:
                sc = {p: score(s, ov, p) for p in ("scripted", "lazy", "idle")}
                if sc["scripted"] <= max(sc["lazy"], sc["idle"]):
                    bad.append((name, f, s, sc))
    n = len(PARAMS + sorted(SPECIAL)) * 2 * len(a.seeds)
    print(f"policy order scripted > lazy, idle: held in {n - len(bad)}/{n} (parameter, end, seed) cases")
    for b in bad:
        print("  BROKEN", b)
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
