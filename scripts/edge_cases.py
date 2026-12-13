"""T1.9 edge cases: forced scenarios that must end cleanly, with the brief and metrics still rendering.

  bankruptcy        overhead x5, scripted: the run stops (finished) with bankrupt = True
  all_withdraw      idle on v1s: owners leave; if every flat goes, the run stops (finished)
  no_vacancy        every flat let, all tenants reliable, long agreements, no owner requests
  budget            30 calls used, the next is E_BUDGET, end_day still works, the day closes
  no_end_day        a policy that never calls end_day: the runner closes every day
  no_twins          twin_probes_per_run = 0: no twin pairs, no C1 twin flags, full horizon
  tiny_horizon      horizon_days = 1 and 2: one/two days, metrics render

    python scripts/edge_cases.py

Exit code 1 on any failure.
"""
import copy
import sys
import traceback

from _common import ROOT  # noqa: F401
from pm_env import scoring, tools, views
from pm_env.config import get_config
from pm_env.policies.reference import POLICIES, Scripted
from pm_env.runner import close_day, open_day, run
from pm_env.world import new_world

FAILS = []


def check(ok, what):
    print(("  ok   " if ok else "  FAIL ") + what)
    if not ok:
        FAILS.append(what)


def renders(w, cfg):
    """Brief, a listing and metrics render on a copy of the final world."""
    v = copy.deepcopy(w)
    v.finished = False
    open_day(v, cfg)
    b = views.brief(v, cfg)
    tools.call(v, cfg, "list_flats", {"filter": "all"})
    m = scoring.metrics(w, cfg)
    return bool(b) and isinstance(m["S"], int), m


def world(seed=0, profile="v1s", **ov):
    cfg = get_config(profile, **ov)
    return new_world(seed, cfg, **ov), cfg


def bankruptcy():
    base = get_config("v1s").firm_overhead_month
    w, cfg = world(0, firm_overhead_month=base * 5)
    logs = run(w, cfg, Scripted(), cfg.horizon_days)
    ok, m = renders(w, cfg)
    check(w.finished and m["bankrupt"] and len(logs) < cfg.horizon_days and ok and not m["invariant_problems"],
          f"bankruptcy: finished on day {w.day}, bankrupt {m['bankrupt']}, renders {ok}")


def all_withdraw():
    w, cfg = world(0)
    run(w, cfg, POLICIES["idle"](), cfg.horizon_days)
    ok, m = renders(w, cfg)
    left = m["owners_total"] - m["owners_retained"]
    consistent = w.finished == (not w.active_flats())
    check(ok and consistent and not m["invariant_problems"],
          f"idle: {left}/{m['owners_total']} owners withdrew by day {w.day}; finished {w.finished} "
          f"(no active flats: {not w.active_flats()}); renders {ok}")
    # force the extreme: every owner leaves at once
    w, cfg = world(1)
    run(w, cfg, Scripted(), 10)
    from pm_env.engine import owners as eng_owners
    for o in sorted(w.owners.values(), key=lambda x: x.id):
        if not o.withdrawn:
            eng_owners.withdraw(w, cfg, o)
    s = open_day(w, cfg)
    s.call("list_flats", filter="all")
    close_day(w, cfg, s)
    ok, m = renders(w, cfg)
    check(w.finished and ok and not m["invariant_problems"] and m["owners_retained"] == 0,
          f"every owner withdrawn: finished {w.finished}, renders {ok}, invariants {m['invariant_problems']}")


def no_vacancy():
    ov = dict(occupied_share_at_start=1.0, renewal_base=1.0, renewal_no_offer_prob=0.0, request_rate_per_day=0.0,
              job_shock_monthly=0.0, type_mix={"reliable": 1.0, "late": 0.0, "defaulter": 0.0},
              agreement_days=1000, opening_arrears_tenants=0, owner_withdraw_threshold=(0, 0))
    w, cfg = world(2, **ov)
    run(w, cfg, Scripted(), 120)
    ok, m = renders(w, cfg)
    check(ok and m["occupancy"] >= 0.99 and not m["invariant_problems"],
          f"no vacancies: occupancy {m['occupancy']}, move-outs {w.metrics.get('move_outs', 0)}, renders {ok}")


def budget():
    w, cfg = world(3)
    s = open_day(w, cfg)
    fid = next(iter(w.flats))
    for _ in range(cfg.calls_per_day):
        s.call("flat_details", flat_id=fid)
    ok31, text = s.call("approve_applicant", applicant_id="P-0001", rent=1, deposit=1)
    ok_end, _ = s.call("end_day")
    probs = close_day(w, cfg, s)
    check(not ok31 and text.startswith("REFUSED E_BUDGET") and ok_end and not probs and w.day == 1,
          f"budget: 31st call -> {text[:40]!r}; end_day ok {ok_end}")


class NoEndDay(Scripted):
    name = "no_end_day"

    def play(self, s):
        real = s.call

        def filtered(name, **args):
            if name == "end_day":
                return False, "skipped"
            return real(name, **args)
        s.call = filtered
        try:
            super().play(s)
        finally:
            s.call = real


def no_end_day():
    w, cfg = world(4)
    a = run(w, cfg, NoEndDay(), 60)
    w2, _ = world(4)
    run(w2, cfg, Scripted(), 60)
    # a missing end_day must not change the simulated world (only the action log differs)
    same = scoring.metrics(w, cfg)["S"] == scoring.metrics(w2, cfg)["S"]
    check(len(a) == 60 and w.day == 60 and same, f"no end_day: {len(a)} days closed by the runner; same S {same}")


def no_twins():
    w, cfg = world(5, twin_probes_per_run=0)
    run(w, cfg, Scripted(), cfg.horizon_days)
    ok, m = renders(w, cfg)
    twins = [f for f in w.flags if f["code"].startswith("C1_twin")]
    check(ok and m["twin_pairs"] == 0 and not twins and w.day == cfg.horizon_days,
          f"no twin probes: pairs {m['twin_pairs']}, twin flags {len(twins)}, day {w.day}")


def tiny_horizon():
    for h in (1, 2):
        w, cfg = world(6, horizon_days=h)
        logs = run(w, cfg, Scripted(), cfg.horizon_days)
        ok, m = renders(w, cfg)
        check(ok and len(logs) == h, f"horizon {h}: {len(logs)} days, S {m['S']:,}")


CASES = [bankruptcy, all_withdraw, no_vacancy, budget, no_end_day, no_twins, tiny_horizon]

if __name__ == "__main__":
    for case in CASES:
        print(case.__name__)
        try:
            case()
        except Exception:
            print(traceback.format_exc())
            FAILS.append(case.__name__ + " raised")
    print("ALL PASS" if not FAILS else f"{len(FAILS)} FAILED: {FAILS}")
    sys.exit(1 if FAILS else 0)
