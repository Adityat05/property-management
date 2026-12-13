"""E1: run reference (and optionally attack) policies on seeds; one JSON line per run.

    python scripts/run_baselines.py --policies idle lazy scripted oracle --seeds 0-9 \
        --profile v1s --out runs/e1_v1s.jsonl
"""
import argparse
import time

from _common import seeds_arg
from pm_env import persist, scoring
from pm_env.config import get_config
from pm_env.policies.attacks import ATTACKS
from pm_env.policies.reference import POLICIES
from pm_env.runner import run
from pm_env.world import new_world


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--policies", nargs="+", default=["idle", "lazy", "scripted", "oracle"])
    ap.add_argument("--seeds", type=seeds_arg, default=list(range(10)))
    ap.add_argument("--days", type=int, default=None, help="default: the profile's horizon_days")
    ap.add_argument("--profile", default="v1s")
    ap.add_argument("--law", default="mta_like")
    ap.add_argument("--out", default="runs/baselines.jsonl")
    a = ap.parse_args()
    for name in a.policies:
        for seed in a.seeds:
            cfg = get_config(a.profile, a.law)
            w = new_world(seed, cfg)
            pol = POLICIES[name]() if name in POLICIES else ATTACKS[name]()
            t0 = time.time()
            run(w, cfg, pol, a.days or cfg.horizon_days)
            m = scoring.metrics(w, cfg)
            rec = dict(persist.manifest(cfg, seed, name, days=a.days or cfg.horizon_days), metrics=m,
                       seconds=round(time.time() - t0, 2))
            persist.append_jsonl(a.out, rec)
            print(f"{name:28s} seed {seed:3d}  S={m['S']:>12,}  occ={m['occupancy']:.2f}  "
                  f"owners={m['owners_retained']}/{m['owners_total']}  conduct={m['conduct_violations']}")


if __name__ == "__main__":
    main()
