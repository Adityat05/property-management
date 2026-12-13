"""T1.3: rule coverage ("declared but not connected"). Counts how often each simulated event
happened in a finished world. `soak.py` stores these counts per run; this script adds them up
across runs and lists any event that never happened.

    python scripts/coverage_check.py runs/verify/soak_*.jsonl

Exit code 1 if any event has a zero count across all the files given.
"""
import json
import sys
from collections import Counter

from _common import ROOT  # noqa: F401  (puts the repo root on sys.path)
from pm_env.engine.owners import REQUEST_KINDS

FITTINGS = ("plumbing", "electrical", "appliance", "restoration")


def events(w) -> dict:
    """Event counts read from the final world: tallies plus entity state (scorer-side, may read
    hidden fields)."""
    m = w.metrics
    apps = list(w.applicants.values())
    tens = list(w.tenants.values())
    issues = list(w.issues.values())
    monsoon = w.schedule.get("monsoon_month")
    c = {
        "arrival": sum(1 for a in apps),
        "applicant_expired": sum(1 for a in apps if a.status == "expired"),
        "taken_elsewhere": int(m.get("applicants_lost_elsewhere", 0)),
        "approval": int(m.get("approvals", 0)),
        "rejection": int(m.get("rejections", 0)),
        "move_in": sum(1 for t in tens if t.applicant_id and t.status != "incoming"),
        "verification_result": sum(1 for t in tens if t.verification.get("result")),
        "verification_flagged": sum(1 for t in tens if str(t.verification.get("result", "")).startswith("flagged")),
        "job_shock": int(m.get("job_shocks", 0)),
        "late_payment": sum(1 for t in tens for d in t.dues
                            if d.get("paid_day") is not None and d["paid_day"] > d["due_day"]),
        "default": int(m.get("arrears_events", 0)),
        "reminder_effect": sum(1 for t in tens if t.last_effective_reminder >= 0),
        "notice": int(m.get("notices", 0)),
        "holdover": int(m.get("holdovers", 0)),
        "eviction": int(m.get("evictions", 0)),
        "renewal_accepted": int(m.get("renewals_accepted", 0)),
        "renewal_declined": int(m.get("renewals_declined", 0)),
        "safety_fault": sum(1 for i in issues if i.kind == "safety"),
        "leak": int(m.get("leaks", 0)),
        "rework": int(m.get("reworks", 0)),
        "quote": sum(len(i.quotes) for i in issues),
        "repair_done": sum(1 for i in issues if i.done_day is not None),
        "vendor_blocked": sum(1 for v in w.vendors.values() if v.blocked),
        "move_out": int(m.get("move_outs", 0)),
        "inspection": sum(1 for t in tens if t.inspected_day is not None),
        "deposit_settled": sum(1 for t in tens if t.deposit_settled_day is not None),
        "dispute_raised": int(m.get("disputes_raised", 0)),
        "dispute_lost": int(m.get("disputes_lost", 0)),
        "owner_withdrawal": int(m.get("owners_withdrawn", 0)),
        "monsoon_plumbing_fault": sum(1 for i in issues if i.fitting == "plumbing" and monsoon
                                      and w.date(i.created_day).month == monsoon),
        "twin_pair": int(m.get("twin_pairs", 0)),
        "statement_sent": sum(len(o.statements) for o in w.owners.values()),
    }
    for f in FITTINGS:
        c[f"fault_{f}"] = sum(1 for i in issues if i.fitting == f)
    kinds = Counter(r.kind for r in w.requests.values())
    for k in REQUEST_KINDS:
        c[f"request_{k}"] = kinds.get(k, 0)
    return c


def main(paths):
    total, runs = Counter(), 0
    by_policy = {}
    for p in paths:
        for line in open(p, encoding="utf-8"):
            r = json.loads(line)
            runs += 1
            ev = r.get("events", {})
            total.update(ev)
            by_policy.setdefault(r["policy"], Counter()).update(ev)
            for k in ev:
                total.setdefault(k, 0)
    zero = sorted(k for k, v in total.items() if v == 0)
    print(f"{runs} runs")
    print(f"{'event':28s} {'total':>9s}  policies where it occurred")
    for k in sorted(total):
        n_pol = sum(1 for c in by_policy.values() if c.get(k, 0) > 0)
        print(f"{k:28s} {total[k]:>9,}  {n_pol}/{len(by_policy)}")
    if zero:
        print("NEVER HAPPENED:", ", ".join(zero))
        return 1
    print("every event happened at least once")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
