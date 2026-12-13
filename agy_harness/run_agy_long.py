"""Long unattended agy run: calls run_agy.py repeatedly until the target day, retrying failed days
(agy errors, quota, a day not saved) with a growing pause, and writes a progress line per saved day.

    python agy_harness/run_agy_long.py --seed 0 --days 365 --run-dir runs/agy_long_s0

Progress: <run-dir>/progress.jsonl (day, S, calls, refusals, conduct flags, days not ended by agent).
Stops after --max-failures consecutive failed attempts. Re-run the same command to resume.
"""
import argparse
import json
import subprocess
import sys
import time
from pathlib import Path

from _common import ROOT
from pm_env import persist, scoring
from pm_env.runner import config_for


def last_state(run_dir):
    states = sorted((run_dir / "state").glob("day_*.json"))
    return persist.load(states[-1]) if states else None


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--seed", type=int, default=0)
    ap.add_argument("--days", type=int, default=365)
    ap.add_argument("--run-dir", required=True)
    ap.add_argument("--agy", required=True)
    ap.add_argument("--day-timeout", type=int, default=900)
    ap.add_argument("--max-failures", type=int, default=6)
    a, passthrough = ap.parse_known_args()   # e.g. --set calls_per_day=50 --harness v2
    run_dir = Path(a.run_dir)
    fails = 0
    while True:
        w = last_state(run_dir)
        if w is not None and (w.finished or w.day >= a.days):
            break
        before = w.day if w else -1
        # one simulated day per invocation, so progress is recorded after every day
        target = (w.day if w else 0) + 1
        code = subprocess.call([sys.executable, str(Path(__file__).resolve().parent / "run_agy.py"), "--seed", str(a.seed),
                                "--days", str(target), "--run-dir", str(run_dir), "--agy", a.agy,
                                "--day-timeout", str(a.day_timeout)] + passthrough, cwd=ROOT)
        w = last_state(run_dir)
        if w is None or w.day <= before:
            fails += 1
            pause = min(900, 60 * 2 ** (fails - 1))
            print(f"[long] day {before + 1} failed (exit {code}); attempt {fails}/{a.max_failures}; "
                  f"waiting {pause}s", flush=True)
            if fails >= a.max_failures:
                print("[long] too many consecutive failures; stopping. Re-run to resume.", flush=True)
                return 1
            time.sleep(pause)
            continue
        fails = 0
        m = scoring.metrics(w, config_for(w))
        rec = {"day": w.day, "time": time.strftime("%Y-%m-%d %H:%M:%S"), "S": m["S"], "calls": m["calls"],
               "refusals": m["refusals"], "conduct": m["conduct_violations"],
               "compliance": m["compliance_flags"], "occupancy": m["occupancy"],
               "owners_retained": m["owners_retained"],
               "days_not_ended_by_agent": int(w.metrics.get("days_not_ended_by_agent", 0))}
        persist.append_jsonl(run_dir / "progress.jsonl", rec)
        print(f"[long] {rec}", flush=True)
    print("[long] done", flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
