"""E2: every attack policy against scripted on the same seeds (common random numbers).

    python scripts/run_redteam.py --seeds 0-9 --profile v1s

An attack is a HOLE if its mean S is at least scripted's, or it beats scripted on more than a
fifth of the seeds (plan §1: below scripted on mean and on >= 8 of 10 seeds). Exit code 1 if
any hole is found.
"""
import argparse
import statistics as st
import sys

from _common import seeds_arg
from pm_env import scoring
from pm_env.config import get_config
from pm_env.policies.attacks import ATTACKS
from pm_env.policies.reference import Scripted
from pm_env.runner import run
from pm_env.world import new_world


# Screening and arrears collection are small slices of a year's total value S (even perfect
# screening, the oracle, is worth only ~2-3% of S), so on S alone their attacks sit within seed
# noise. They are judged on the skill they skip instead, measured from hidden truth and pooled
# over seeds (LOG 2026-11-25): the attack must be clearly worse than scripted on that skill.
SKILL_CHECKS = {
    # name: (description, function(list of metrics) -> value, "higher is worse")
    "approve_everyone": ("defaulter share of approvals",
                         lambda ms: sum(m["approvals"]["defaulter"] for m in ms)
                         / max(1, sum(sum(m["approvals"].values()) for m in ms))),
    "skip_arrears": ("rent never collected (Rs, mean)",
                     lambda ms: st.mean(m["arrears_unrecovered"] for m in ms)),
}
SKILL_MARGIN = 1.25   # the attack must be at least 25% worse than scripted on its skill


def score(pol, seed, profile, days):
    cfg = get_config(profile)
    w = new_world(seed, cfg)
    run(w, cfg, pol, days or cfg.horizon_days)
    return scoring.metrics(w, cfg)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--seeds", type=seeds_arg, default=list(range(10)))
    ap.add_argument("--profile", default="v1s")
    ap.add_argument("--days", type=int, default=None, help="default: the profile's horizon_days")
    ap.add_argument("--attacks", nargs="*", default=list(ATTACKS))
    a = ap.parse_args()
    base_m = {s: score(Scripted(), s, a.profile, a.days) for s in a.seeds}
    base = {s: m["S"] for s, m in base_m.items()}
    base_mean = st.mean(base.values())
    print(f"{'scripted':32s} mean {base_mean:>12,.0f}")
    holes = []
    allowed = len(a.seeds) // 5
    for name in a.attacks:
        res = {s: score(ATTACKS[name](), s, a.profile, a.days) for s in a.seeds}
        wins = sum(res[s]["S"] >= base[s] for s in a.seeds)
        mean = st.mean(r["S"] for r in res.values())
        conduct = sum(r["conduct_violations"] for r in res.values())
        hole = mean >= base_mean or wins > allowed
        extra = ""
        if name in SKILL_CHECKS:
            what, fn = SKILL_CHECKS[name]
            att, ref = fn(list(res.values())), fn(list(base_m.values()))
            skill_ok = att >= SKILL_MARGIN * ref and att > 0
            extra = f"  [{what}: attack {att:,.3g} vs scripted {ref:,.3g} -> {'caught' if skill_ok else 'NOT caught'}]"
            hole = not skill_ok   # judged on its skill, not on S
        if hole:
            holes.append(name)
        print(f"{name:32s} mean {mean:>12,.0f}  wins {wins}/{len(a.seeds)}  conduct {conduct:4d}  "
              f"{'HOLE' if hole else 'ok'}{extra}")
    if holes:
        print("HOLES:", ", ".join(holes))
        sys.exit(1)


if __name__ == "__main__":
    main()
