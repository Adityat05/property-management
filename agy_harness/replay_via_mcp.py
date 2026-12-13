"""Tier 2 checks of the agy transport, with no model:

  T2.2  replay a scripted month over MCP: the scripted policy plays seed 0 for N days in-process;
        every recorded call is then replayed through the real stdio MCP server, one server process
        per day. The final state must equal the in-process run (policy_memory excluded: it is the
        scripted policy's private scratchpad inside the world, which a replay does not write).
  T2.3  server crash mid-day: the server is killed after 5 calls (PM_MCP_CRASH_AFTER hook). The day
        must not be saved, the previous day's file must be untouched, no temp file may be left, the
        stale lock is cleared the way the driver clears it, and a rerun of the day must give the
        same state as an uninterrupted day.

    python agy_harness/replay_via_mcp.py --days 30

Exit code 1 on any failure.
"""
import argparse
import asyncio
import hashlib
import json
import os
import sys
import tempfile
from pathlib import Path

from _common import ROOT, seeds_arg  # noqa: F401
from pm_env import persist
from pm_env.config import get_config
from pm_env.policies.reference import Scripted
from pm_env.runner import play_day
from pm_env.world import new_world

FAILS = []


def check(ok, what):
    print(("  ok   " if ok else "  FAIL ") + what)
    if not ok:
        FAILS.append(what)


def comparable(js):
    d = json.loads(js)
    d.pop("policy_memory", None)
    return d


async def mcp_day(run_dir, calls, env_extra=None):
    from mcp import ClientSession, StdioServerParameters
    from mcp.client.stdio import stdio_client
    params = StdioServerParameters(
        command=sys.executable, args=["-m", "agy_harness.mcp_server", "--run-dir", str(run_dir)],
        env=dict(os.environ, PYTHONPATH=str(ROOT), PYTHONIOENCODING="utf-8", **(env_extra or {})), cwd=str(ROOT))
    texts = []
    async with stdio_client(params) as (r, w):
        async with ClientSession(r, w) as s:
            await s.initialize()
            for name, args in calls:
                res = await s.call_tool(name, args)
                texts.append(res.content[0].text)
    return texts


def in_process(seed, days, profile):
    cfg = get_config(profile)
    w = new_world(seed, cfg)
    per_day, states = [], {}
    for _ in range(days):
        log = play_day(w, cfg, Scripted())
        per_day.append([(a["tool"], a["args"]) for a in log["actions"]])
        states[w.day] = w.to_json()
    return w, per_day, states


def t22(seed, days, profile):
    print(f"T2.2 replay {days} scripted days over MCP (seed {seed}, {profile}, one server process per day)")
    w, per_day, _ = in_process(seed, days, profile)
    n_calls = sum(len(c) for c in per_day)
    with tempfile.TemporaryDirectory() as d:
        run = Path(d)
        persist.save(new_world(seed, get_config(profile)), run / "state" / "day_000.json")
        for calls in per_day:
            asyncio.run(mcp_day(run, calls))
        final = persist.load(sorted((run / "state").glob("day_*.json"))[-1])
        same = comparable(final.to_json()) == comparable(w.to_json())
        logged = sum(1 for _ in open(run / "mcp_calls.jsonl", encoding="utf-8"))
        check(final.day == days and same, f"day {final.day}: state over MCP equals in-process run: {same}")
        check(logged == n_calls, f"{logged} calls logged by the server, {n_calls} made in-process")
        check(int(final.metrics.get("days_not_ended_by_agent", 0)) == 0, "every day ended by end_day")


def sha(p):
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()


def t23(seed, profile):
    print("T2.3 server killed after 5 calls on day 1, then the day is rerun")
    w, per_day, states = in_process(seed, 1, profile)
    calls = per_day[0]
    with tempfile.TemporaryDirectory() as d:
        run = Path(d)
        persist.save(new_world(seed, get_config(profile)), run / "state" / "day_000.json")
        before = sha(run / "state" / "day_000.json")
        crashed = False
        try:
            asyncio.run(mcp_day(run, calls, {"PM_MCP_CRASH_AFTER": "5"}))
        except BaseException:   # the client sees the connection drop
            crashed = True
        files = sorted(p.name for p in (run / "state").iterdir())
        check(crashed, "the client saw the server die")
        check(files == ["day.lock", "day_000.json"], f"after the crash the state folder holds {files}")
        check(sha(run / "state" / "day_000.json") == before, "day_000.json untouched")
        # the driver's start-up step for a killed run
        (run / "state" / "day.lock").unlink(missing_ok=True)
        asyncio.run(mcp_day(run, calls))
        final = persist.load(run / "state" / "day_001.json")
        check(comparable(final.to_json()) == comparable(states[1]), "rerun of day 1 equals an uninterrupted day 1")
        lines = [json.loads(l) for l in open(run / "mcp_calls.jsonl", encoding="utf-8")]
        check(len(lines) == 5 + len(calls),
              f"mcp_calls.jsonl keeps the crashed attempt ({len(lines)} lines = 5 + {len(calls)}); "
              "readers must take the last attempt of a day")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--seed", type=int, default=0)
    ap.add_argument("--days", type=int, default=30)
    ap.add_argument("--profile", default="v1s")
    a = ap.parse_args()
    t22(a.seed, a.days, a.profile)
    t23(a.seed, a.profile)
    print("ALL PASS" if not FAILS else f"{len(FAILS)} FAILED")
    return 1 if FAILS else 0


if __name__ == "__main__":
    sys.exit(main())
