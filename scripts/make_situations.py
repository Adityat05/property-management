"""Save training situations (T1/T2): worlds after warm-up by a policy, at given days.

    python scripts/make_situations.py --seeds 100-119 --days 15 30 60 90 120 \
        --warmup scripted lazy scripted_noisy --out situations/v1s

Seeds 0-9 are the frozen benchmark and are refused here (plan §15.4).
"""
import argparse

from _common import seeds_arg
from pm_env import persist
from pm_env.config import get_config
from pm_env.policies.reference import POLICIES
from pm_env.runner import run
from pm_env.world import new_world


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--seeds", type=seeds_arg, default=list(range(100, 110)))
    ap.add_argument("--days", type=int, nargs="+", default=[15, 30, 60, 90, 120])
    ap.add_argument("--warmup", nargs="+", default=["scripted", "lazy", "scripted_noisy"])
    ap.add_argument("--profile", default="v1s")
    ap.add_argument("--out", default="situations/v1s")
    a = ap.parse_args()
    if any(s < 10 for s in a.seeds):
        raise SystemExit("seeds 0-9 are the frozen benchmark; use 10+ (training 100+)")
    for seed in a.seeds:
        for pol_name in a.warmup:
            cfg = get_config(a.profile)
            w = new_world(seed, cfg)
            pol = POLICIES[pol_name]()
            for d in sorted(a.days):
                run(w, cfg, pol, max(0, d - 1 - w.day))
                path = f"{a.out}/property-s{seed}-d{w.day + 1}-{pol_name}.json"
                persist.save(w, path)
                print(path)


if __name__ == "__main__":
    main()
