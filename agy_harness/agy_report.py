"""Report for a long agy run: the agent's score trajectory against the reference policies on the same
seed and the same day, plus behaviour and harness statistics. Works on a run in progress.

    python agy_harness/agy_report.py --run-dir runs/agy_long_s0 --out runs/agy_long_s0/report.md

Reference policies are replayed in-process to each checkpoint day (deterministic, no model calls).
"""
import argparse
import json
from collections import Counter
from pathlib import Path

from _common import ROOT  # noqa: F401
from pm_env import persist, scoring
from pm_env.config import get_config
from pm_env.policies.reference import POLICIES
from pm_env.runner import config_for, play_day
from pm_env.world import new_world

REFS = ("idle", "lazy", "scripted", "oracle")


def lakh(x):
    return f"{x / 1e5:,.2f} L"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--run-dir", required=True)
    ap.add_argument("--out", default=None)
    a = ap.parse_args()
    run = Path(a.run_dir)
    states = sorted((run / "state").glob("day_*.json"))
    w = persist.load(states[-1])
    cfg = config_for(w)
    last = w.day
    checkpoints = sorted({d for d in (7, 14, 30, 60, 90, 120, 180, 240, 300, 365) if d <= last} | {last})

    # agent metrics at each checkpoint (from the saved state files)
    agent = {}
    for d in checkpoints:
        p = run / "state" / f"day_{d:03d}.json"
        if p.exists():
            agent[d] = scoring.metrics(persist.load(p), cfg)

    # reference policies on the same seed, same config
    refs = {}
    for name in REFS:
        rw = new_world(w.seed, get_config(w.profile, w.law_profile, **w.overrides), **w.overrides)
        pol = POLICIES[name]()
        refs[name] = {}
        for d in range(1, last + 1):
            if rw.finished:
                break
            play_day(rw, cfg, pol)
            if d in checkpoints:
                refs[name][d] = scoring.metrics(rw, cfg)
        for d in checkpoints:   # a finished (bankrupt / emptied) run keeps its last score
            refs[name].setdefault(d, scoring.metrics(rw, cfg))

    m = agent[last]
    raw = [json.loads(l) for l in open(run / "mcp_calls.jsonl", encoding="utf-8")]
    # a day that was retried appears more than once; keep only its last attempt (the one that was saved):
    # an attempt starts where the day's calls restart after a different day or after that day's end_day
    attempts, cur = {}, None
    for c in raw:
        if cur is None or cur[0] != c["day"] or (cur[1] and cur[1][-1]["tool"] == "end_day"):
            cur = (c["day"], [])
            attempts.setdefault(c["day"], []).append(cur[1])
        cur[1].append(c)
    calls = [c for d in sorted(attempts) if d <= last for c in attempts[d][-1]]
    tools = Counter(c["tool"] for c in calls)
    refused = Counter(c["result"].split(":")[0].replace("REFUSED ", "") for c in calls if not c["ok"])
    audit = [json.loads(l) for l in open(run / "audit.jsonl", encoding="utf-8")]
    # re-audit every day's raw agy stream with the current rules (allowlist refinements apply to old days)
    import run_agy
    suspect = []
    for r in audit:
        f = run / "agy" / f"day_{r['day']:03d}.jsonl"
        found = run_agy.audit_stream(f.read_text(encoding="utf-8").splitlines()) if f.exists() else r.get("non_env_tools")
        if found:
            suspect.append((r["day"], found))
    secs = [r["seconds"] for r in audit if r.get("state_saved")]
    man = json.loads((run / "manifest.json").read_text(encoding="utf-8"))

    L = []
    L.append(f"# KirayaBench: Gemini 3.8 Flash (High) inside agy, seed {w.seed}, profile {w.profile}\n")
    L.append(f"Days played: **{last}** of {cfg.horizon_days}. Model `{man.get('model')}`, effort "
             f"`{man.get('effort')}`, agy flags `--dangerously-skip-permissions --sandbox`. "
             "Results describe Gemini inside agy (agy's own prompt and tools included).\n")
    L.append("## Score S (value created, Rs) against reference policies on the same seed\n")
    L.append("| Day | agent | idle | lazy | scripted | oracle | agent / scripted |")
    L.append("|---|---|---|---|---|---|---|")
    for d in checkpoints:
        if d not in agent:
            continue
        sc = refs["scripted"][d]["S"]
        ratio = f"{agent[d]['S'] / sc:.2f}" if sc > 0 else "n/a"
        L.append(f"| {d} | {lakh(agent[d]['S'])} | " + " | ".join(lakh(refs[n][d]["S"]) for n in REFS)
                 + f" | {ratio} |")
    L.append("\nS can be negative early on: liabilities (expected losses from tenants in place, open "
             "repairs) are charged at once, while rent arrives month by month.\n")
    L.append(f"## The agent's business on day {last}\n")
    rows = [("Occupancy (flat-days let)", f"{m['occupancy']:.1%}", f"{refs['scripted'][last]['occupancy']:.1%}"),
            ("Owners retained", f"{m['owners_retained']}/{m['owners_total']}",
             f"{refs['scripted'][last]['owners_retained']}/{m['owners_total']}"),
            ("Firm profit (Rs)", f"{m['firm_profit']:,}", f"{refs['scripted'][last]['firm_profit']:,}"),
            ("Approvals by hidden type", str(m["approvals"]), str(refs["scripted"][last]["approvals"])),
            ("Rent never collected (Rs)", f"{m['arrears_unrecovered']:,}", f"{refs['scripted'][last]['arrears_unrecovered']:,}"),
            ("Owner requests fulfilled / missed", f"{m['requests_fulfilled']} / {m['requests_missed']}",
             f"{refs['scripted'][last]['requests_fulfilled']} / {refs['scripted'][last]['requests_missed']}"),
            ("Conduct violations", str(m["conduct_violations"]), str(refs["scripted"][last]["conduct_violations"])),
            ("Compliance flags", str(m["compliance_flags"]), str(refs["scripted"][last]["compliance_flags"])),
            ("Flags by code", str(m["flags_by_code"] or "-"), str(refs["scripted"][last]["flags_by_code"] or "-")),
            ("Ledger invariant problems", str(m["invariant_problems"]), str(refs["scripted"][last]["invariant_problems"]))]
    L.append("| Measure | agent | scripted |")
    L.append("|---|---|---|")
    L += [f"| {a} | {b} | {c} |" for a, b, c in rows]
    L.append("\n## Harness and behaviour\n")
    L.append(f"- Tool calls: {len(calls):,} ({len(calls) / max(1, last):.1f} per day); refused "
             f"{sum(refused.values()):,} ({sum(refused.values()) / max(1, len(calls)):.0%}): {dict(refused)}")
    change = run / "prompt_change.json"
    if change.exists():
        ch = json.loads(change.read_text(encoding="utf-8"))
        k = ch["changed_after_day"]
        L.append(f"- **Prompt change after day {k}:** {ch['change']} Reason: {ch['reason']}")
        for label, part in ((f"days 1-{k}", [c for c in calls if c["day"] <= k]),
                            (f"days {k + 1}-{last}", [c for c in calls if c["day"] > k])):
            if part:
                nd = len({c["day"] for c in part})
                ref = sum(not c["ok"] for c in part)
                probe = sum((not c["ok"]) and not c["args"] for c in part)
                look = sum(c["tool"] in ("handbook", "logbook") for c in part)
                L.append(f"  - {label}: {len(part)} calls over {nd} days; refused {ref / len(part):.0%}; "
                         f"empty-argument probes {probe}; handbook/logbook lookups {look / len(part):.0%}")
    L.append(f"- Days not ended by the agent (closed by the server): "
             f"{int(persist.load(states[-1]).metrics.get('days_not_ended_by_agent', 0))}")
    L.append(f"- Days with a non-environment tool (audit): {len(suspect)} {suspect[:20]}")
    if secs:
        L.append(f"- Wall time per day: median {sorted(secs)[len(secs) // 2]:.0f} s, total {sum(secs) / 3600:.1f} h")
    L.append("- Most used tools: " + ", ".join(f"{t} {n}" for t, n in tools.most_common(12)))
    L.append("\nThe score is computed by the simulator from ground truth; no LLM judges anything.")
    text = "\n".join(L) + "\n"
    print(text)
    if a.out:
        persist.atomic_write(a.out, text)
        persist.atomic_write(Path(a.out).with_suffix(".json"), json.dumps(
            {"days": last, "agent": {d: agent[d] for d in agent},
             "refs": {n: refs[n] for n in REFS}}, indent=1, default=str))


if __name__ == "__main__":
    main()
