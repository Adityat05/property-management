"""Health and relevance check of a long agy run, for periodic monitoring. Read-only.

    python agy_harness/check_long_run.py --run-dir runs/agy_long_s0 --since-day 30

Prints: whether the supervisor is alive, the last saved day and how long ago, days per hour, and for
the days after --since-day: refusals, empty-argument probes, lookup share, days without end_day or a
saved note, audit flags (re-audited with the current rules), conduct/compliance flags, ledger
invariant problems, big moves in S with their cause (value parts), and new approvals by hidden type.
Lines starting with "ALERT" need attention.
"""
import argparse
import json
import subprocess
import sys
import time
from collections import Counter
from pathlib import Path

from _common import ROOT  # noqa: F401
import run_agy
from pm_env import persist, scoring
from pm_env.runner import config_for


def supervisor_alive() -> bool:
    try:
        out = subprocess.run(["powershell", "-NoProfile", "-Command",
                              # Python processes only: the query's own command line also contains the name
                              "(Get-CimInstance Win32_Process -Filter \"Name='python.exe'\" | "
                              "Where-Object { $_.CommandLine -match 'run_agy_long' }).ProcessId"],
                             capture_output=True, text=True, timeout=60).stdout
        return bool(out.strip())
    except Exception:
        return False


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--run-dir", default="runs/agy_long_s0")
    ap.add_argument("--since-day", type=int, default=0)
    a = ap.parse_args()
    run = Path(a.run_dir)
    states = sorted((run / "state").glob("day_*.json"))
    last = int(states[-1].stem.split("_")[1])
    age = (time.time() - states[-1].stat().st_mtime) / 60
    alive = supervisor_alive()
    print(f"{time.strftime('%H:%M')}  last saved day {last} ({age:.0f} min ago); supervisor {'running' if alive else 'NOT RUNNING'}")
    if not alive:
        print("ALERT supervisor is not running: restart it in the 'agy long run' terminal tab")
    if age > 20:
        print(f"ALERT no day saved for {age:.0f} min (normal is 2-4 min per day)")
    prog = [json.loads(l) for l in open(run / "progress.jsonl", encoding="utf-8")]
    recent = [p for p in prog if time.time() - time.mktime(time.strptime(p["time"], "%Y-%m-%d %H:%M:%S")) < 3600]
    if len(recent) >= 2:
        print(f"pace: {len(recent)} days in the last hour")
    since = max(a.since_day, 0)
    calls = [json.loads(l) for l in open(run / "mcp_calls.jsonl", encoding="utf-8")]
    new = [c for c in calls if since < c["day"] <= last]
    days = sorted({c["day"] for c in new})
    if not days:
        print(f"no new days after day {since}")
        return 0
    ref = [c for c in new if not c["ok"]]
    probes = sum(1 for c in ref if not c["args"])
    look = sum(c["tool"] in ("handbook", "logbook") for c in new)
    acts = Counter(c["tool"] for c in new if c["ok"] and c["tool"] not in (
        "handbook", "logbook", "list_flats", "flat_details", "tenant_details", "owner_details", "applicants",
        "issue_details", "vendor_details", "list_vendors", "open_message", "ledger", "read_notes", "end_day"))
    print(f"days {days[0]}-{days[-1]}: {len(new)} calls, refused {len(ref)} "
          f"{dict(Counter(c['result'].split(':')[0].replace('REFUSED ', '') for c in ref))}, "
          f"empty probes {probes}, lookups {look / len(new):.0%}")
    print(f"actions: {dict(acts.most_common())}")
    bad_arg = [c for c in ref if "E_BAD_ARG" in c["result"]]
    if len(bad_arg) > 2 * len(days):
        print(f"ALERT many argument errors ({len(bad_arg)} in {len(days)} days)")
    no_end = [d for d in days if d < last + 1 and not any(c["day"] == d and c["tool"] == "end_day" for c in new)]
    no_note = [d for d in days if not any(c["day"] == d and c["tool"] == "write_note" and c["ok"] for c in new)]
    print(f"days without end_day: {no_end}; without a saved note: {no_note}")
    flagged = []
    for d in days:
        f = run / "agy" / f"day_{d:03d}.jsonl"
        if f.exists():
            x = run_agy.audit_stream(f.read_text(encoding="utf-8").splitlines())
            if x:
                flagged.append((d, x))
    print(f"audit: {'clean' if not flagged else flagged}")
    if flagged:
        print("ALERT non-environment tool use: inspect agy/day_NNN.jsonl for those days")
    w_prev = persist.load(run / "state" / f"day_{since:03d}.json") if (run / "state" / f"day_{since:03d}.json").exists() else None
    w = persist.load(states[-1])
    cfg = config_for(w)
    m = scoring.metrics(w, cfg)
    print(f"day {last}: S {m['S']:,}  occupancy {m['occupancy']:.1%}  owners {m['owners_retained']}/{m['owners_total']}  "
          f"approvals {m['approvals']}  conduct {m['conduct_violations']}  compliance {m['compliance_flags']} "
          f"{m['flags_by_code'] or ''}  invariant problems {m['invariant_problems']}  "
          f"not ended by agent {int(w.metrics.get('days_not_ended_by_agent', 0))}")
    if m["invariant_problems"]:
        print("ALERT ledger invariant problems")
    if w_prev is not None:
        p0, p1 = scoring.value_parts(w_prev, cfg), scoring.value_parts(w, cfg)
        dS = scoring.phi_bench(w, cfg) - scoring.phi_bench(w_prev, cfg)
        moves = {k: p1[k] - p0[k] for k in p1 if p1[k] != p0[k]}
        print(f"S change since day {since}: {dS:+,}  by part {moves}")
        a0 = scoring.metrics(w_prev, cfg)["approvals"]
        newly = {k: m["approvals"][k] - a0[k] for k in a0 if m["approvals"][k] != a0[k]}
        if newly:
            print(f"new approvals by hidden type: {newly}")
        c0 = scoring.metrics(w_prev, cfg)["conduct_violations"]
        if m["conduct_violations"] > c0:
            print(f"ALERT new conduct violations: {m['flags_by_code']}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
