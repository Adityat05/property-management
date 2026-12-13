"""E3: run an LLM (any OpenAI-compatible endpoint) as the manager. Saves after every day and
resumes from the last saved day if the run folder already has states.

    python scripts/run_llm.py --model qwen3.5-4b --base-url http://localhost:8000/v1 \
        --seed 0 --days 90 --out runs/qwen4b_s0

An API key, if one is needed, is read from the environment variable PM_API_KEY, never from a
file in the repo. A harness failure (endpoint down) stops the run without advancing the day;
re-run the same command to resume.
"""
import argparse
import json
import os
from pathlib import Path

import _common  # noqa: F401
from pm_env import persist, scoring
from pm_env.agent import HarnessFailure, LLMPolicy
from pm_env.config import get_config
from pm_env.model import World
from pm_env.runner import config_for, play_day
from pm_env.world import new_world


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--model", required=True)
    ap.add_argument("--base-url", default=None)
    ap.add_argument("--seed", type=int, default=0)
    ap.add_argument("--days", type=int, default=90)
    ap.add_argument("--profile", default="v1s")
    ap.add_argument("--temperature", type=float, default=0.0)
    ap.add_argument("--max-tokens", type=int, default=None)
    ap.add_argument("--out", required=True)
    a = ap.parse_args()
    out = Path(a.out)
    states = sorted((out / "state").glob("day_*.json"))
    if states:
        w = persist.load(states[-1])
        cfg = config_for(w)
        print(f"resuming after day {w.day}")
    else:
        cfg = get_config(a.profile)
        w = new_world(a.seed, cfg)
        persist.atomic_write(out / "manifest.json", json.dumps(
            persist.manifest(cfg, a.seed, "llm", model=a.model, base_url=a.base_url, days=a.days), indent=2))
    pol = LLMPolicy(a.model, base_url=a.base_url, api_key=os.environ.get("PM_API_KEY"),
                    temperature=a.temperature, max_tokens=a.max_tokens, trace_path=str(out / "trace.jsonl"))
    while w.day < a.days and not w.finished:
        before = w.to_json()
        try:
            log = play_day(w, cfg, pol)
        except HarnessFailure as e:
            w = World.from_json(before)   # the day did not happen
            print(f"harness failure on day {w.day + 1}: {e}. Re-run the same command to resume.")
            persist.atomic_write(out / "harness_failure.txt", str(e))
            return
        persist.save(w, out / "state" / f"day_{w.day:03d}.json")
        persist.append_jsonl(out / "days.jsonl", {"day": w.day, "reward": log["reward"],
                                                  "phi_bench": log["phi_bench"], "actions": log["actions"]})
        print(f"day {w.day}: reward {log['reward']:,}  calls {len(log['actions'])}")
    m = scoring.metrics(w, cfg)
    m["harness"] = pol.stats
    persist.atomic_write(out / "metrics.json", json.dumps(m, indent=2))
    print(f"S = {m['S']:,}")


if __name__ == "__main__":
    main()
