"""T1.1 soak: every policy (reference + attacks) over the full horizon, in parallel. One JSON line
per run with the metrics, the event counts used by coverage_check.py (T1.3), any exception, and
the runtime.

    python scripts/soak.py --seeds 0-9 --profile v1s --out runs/verify/soak_v1s.jsonl
    python scripts/soak.py --seeds 0-9 --profile v1s --law ll_registration_like --out runs/verify/soak_v1s_ll.jsonl

Exit code 1 if any run raised, broke a ledger invariant, or the scripted/oracle firm went bankrupt.
"""
import argparse
import json
import sys
import time
import traceback
from concurrent.futures import ProcessPoolExecutor

from _common import seeds_arg
from coverage_check import events
from pm_env import persist, scoring
from pm_env.config import get_config
from pm_env.policies.attacks import ATTACKS
from pm_env.policies.reference import POLICIES
from pm_env.runner import run
from pm_env.world import new_world

ALL = list(POLICIES) + list(ATTACKS)


def one(job):
    name, seed, profile, law, days = job
    cfg = get_config(profile, law)
    rec = {"policy": name, "seed": seed, "profile": profile, "law": law}
    t0 = time.time()
    try:
        w = new_world(seed, cfg)
        pol = POLICIES[name]() if name in POLICIES else ATTACKS[name]()
        run(w, cfg, pol, days or cfg.horizon_days)
        rec["metrics"] = scoring.metrics(w, cfg)
        rec["events"] = events(w)
        rec["finished"] = bool(w.finished)
    except Exception:
        rec["error"] = traceback.format_exc()
    rec["seconds"] = round(time.time() - t0, 2)
    return rec


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--policies", nargs="+", default=ALL)
    ap.add_argument("--seeds", type=seeds_arg, default=list(range(10)))
    ap.add_argument("--profile", default="v1s")
    ap.add_argument("--law", default="mta_like")
    ap.add_argument("--days", type=int, default=None)
    ap.add_argument("--workers", type=int, default=8)
    ap.add_argument("--out", required=True)
    a = ap.parse_args()
    jobs = [(p, s, a.profile, a.law, a.days) for p in a.policies for s in a.seeds]
    bad = []
    t0 = time.time()
    with open(a.out, "w", encoding="utf-8"):
        pass
    with ProcessPoolExecutor(a.workers) as ex:
        for rec in ex.map(one, jobs):
            persist.append_jsonl(a.out, rec)
            m = rec.get("metrics", {})
            why = []
            if "error" in rec:
                why.append("exception: " + rec["error"].strip().splitlines()[-1])
            if m.get("invariant_problems"):
                why.append(f"{m['invariant_problems']} invariant problems")
            if rec["policy"] in ("scripted", "oracle") and m.get("bankrupt"):
                why.append("reference policy bankrupt")
            if why:
                bad.append((rec["policy"], rec["seed"], why))
    print(f"{len(jobs)} runs, profile {a.profile}, law {a.law}, {time.time() - t0:.0f} s wall")
    for p, s, why in bad:
        print(f"FAIL {p} seed {s}: {'; '.join(why)}")
    if not bad:
        print("no exceptions, no invariant problems, scripted and oracle solvent")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
