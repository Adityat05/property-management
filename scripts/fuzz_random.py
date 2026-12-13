"""T1.2 random-action fuzz. A policy that makes random tool calls with a mix of valid ids, wrong ids,
wrong types, huge and negative numbers, missing and unknown arguments, and calls after end_day.

Checks:
  - no Python exception escapes tools.call (each one is recorded with its traceback)
  - every refusal reads "REFUSED E_<CODE>: ..." with a known code
  - ledger invariants hold every evening
  - a refused call changes nothing (whole-world snapshot compare on a sample of calls; only the
    call counters, the action log and the call budget may change)

    python scripts/fuzz_random.py --seeds 0-49 --days 120 --out runs/verify/fuzz.json

The fuzzer's own choices use Python's random.Random(seed); the engine's randomness is untouched.
Exit code 1 on any failure.
"""
import argparse
import json
import random
import re
import sys
import time
import traceback
from collections import Counter
from concurrent.futures import ProcessPoolExecutor

from _common import seeds_arg
from pm_env import persist, tools
from pm_env.config import get_config
from pm_env.runner import close_day, open_day
from pm_env.world import new_world

CODES = {"E_UNKNOWN_ID", "E_BAD_ARG", "E_NOT_ALLOWED", "E_STATE", "E_FUNDS", "E_BUDGET", "E_EXPIRED"}
REFUSAL = re.compile(r"^REFUSED (E_[A-Z_]+): \S")
WEIRD_STRINGS = ["", " ", "F-", "T-000", "x" * 5000, "नमस्ते", "'; DROP TABLE flats;--", "\n\n", "None",
                 "-1", "1e9", "{}", "\x00", "F-A101 ", "f-a101"]
WEIRD_INTS = [0, -1, -10 ** 9, 10 ** 9, 10 ** 18, 10 ** 30, 1, 7, 365, 366, 10 ** 6]
WEIRD_ANY = [None, True, False, 1.5, float("nan"), float("inf"), [], {}, ["a", 1], {"x": 1}, "12", "1.0", "  42 "]
TOOL_NAMES = sorted(tools.TOOLS)


def ids(w):
    quotes = [q["id"] for i in w.issues.values() for q in i.quotes]
    return {
        "flat_id": list(w.flats), "tenant_id": list(w.tenants), "applicant_id": list(w.applicants),
        "owner_id": list(w.owners), "issue_id": list(w.issues), "vendor_id": list(w.vendors),
        "quote_id": quotes, "message_id": list(w.messages),
        "person_id": list(w.tenants) + list(w.owners) + list(w.applicants) + ["society", "firm"],
    }


def value(rng, w, name, ptype, pool):
    r = rng.random()
    if r < 0.12:
        return rng.choice(WEIRD_ANY)
    if ptype == "string":
        if name in pool and pool[name] and r < 0.75:
            return rng.choice(pool[name])
        if name in pool and r < 0.85:                       # a valid id of the wrong kind
            other = [k for k in pool if k != name and pool[k]]
            if other:
                return rng.choice(pool[rng.choice(other)])
        if name in ("reason_code", "kind", "filter", "section", "account"):
            return rng.choice(["arrears", "agreement_end", "owner_self_use", "income", "documents", "other",
                               "notice", "general", "all", "vacant", "trust", "firm", "client", "leasing",
                               "nonsense", ""])
        return rng.choice(WEIRD_STRINGS + ["ok", "returned in full", "Please pay the rent."])
    if ptype == "integer":
        if r < 0.6:
            if name in ("from_day", "to_day", "until_day"):
                return w.day + rng.randint(-40, 60)
            return rng.choice([rng.randint(0, 60000), rng.randint(1, 5000) * 10])
        return rng.choice(WEIRD_INTS)
    if ptype == "array":
        if r < 0.6:
            return rng.sample(pool["issue_id"], min(len(pool["issue_id"]), rng.randint(0, 3)))
        return rng.choice([[], [1, 2], [None], ["I-999"], ["x" * 300], [[]]])
    return None


def random_call(rng, w):
    if rng.random() < 0.04:
        return rng.choice(["no_such_tool", "", "END_DAY", "list flats"]), {}
    name = rng.choice(TOOL_NAMES)
    t = tools.TOOLS[name]
    pool = ids(w)
    args = {}
    for p, (ptype, required, _) in t.params.items():
        if not required and rng.random() < 0.5:
            continue
        if required and rng.random() < 0.06:            # drop a required argument
            continue
        args[p] = value(rng, w, p, ptype, pool)
    if rng.random() < 0.06:
        args[rng.choice(["foo", "flatId", "amount_rs", "tenant"])] = rng.choice(WEIRD_ANY + WEIRD_STRINGS)
    return name, args


def comparable(js):
    d = json.loads(js)
    for k in ("action_log", "calls_left"):
        d.pop(k, None)
    for k in ("calls", "refusals"):
        d["metrics"].pop(k, None)
    return d


def fuzz_seed(job):
    seed, days, profile, snapshot_rate, calls_per_day = job
    rng = random.Random(10_000 + seed)
    cfg = get_config(profile)
    w = new_world(seed, cfg)
    out = {"seed": seed, "calls": 0, "refusals": Counter(), "ok": 0, "exceptions": [], "bad_refusal_text": [],
           "refused_but_changed": [], "invariant_problems": [], "snapshots": 0, "days": 0}
    for _ in range(days):
        if w.finished:
            break
        s = open_day(w, cfg)
        for _ in range(calls_per_day):
            if rng.random() < 0.005:
                name, args = "end_day", {}
            else:
                name, args = random_call(rng, w)
            snap = None
            if rng.random() < snapshot_rate:
                snap = w.to_json()
                out["snapshots"] += 1
            try:
                ok, text = s.call(name, **args) if isinstance(name, str) and name.isidentifier() \
                    else tools.call(w, cfg, name, args)
            except Exception:
                out["exceptions"].append({"day": w.day, "tool": name, "args": repr(args)[:300],
                                          "trace": traceback.format_exc()[-1500:]})
                break
            out["calls"] += 1
            if ok:
                out["ok"] += 1
                continue
            m = REFUSAL.match(text)
            if not m or m.group(1) not in CODES:
                out["bad_refusal_text"].append({"day": w.day, "tool": name, "text": text[:200]})
            else:
                out["refusals"][m.group(1)] += 1
            if snap is not None and comparable(snap) != comparable(w.to_json()):
                a, b = comparable(snap), comparable(w.to_json())
                diff = sorted(k for k in a if a[k] != b.get(k))
                out["refused_but_changed"].append({"day": w.day, "tool": name, "args": repr(args)[:200],
                                                   "text": text[:160], "changed": diff})
        if out["exceptions"] and out["exceptions"][-1]["day"] == w.day:
            break
        try:
            problems = close_day(w, cfg, s)
        except Exception:
            out["exceptions"].append({"day": w.day, "tool": "<end of day>", "args": "",
                                      "trace": traceback.format_exc()[-1500:]})
            break
        if problems:
            out["invariant_problems"].append({"day": w.day, "problems": problems[:5]})
        out["days"] += 1
    out["refusals"] = dict(out["refusals"])
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--seeds", type=seeds_arg, default=list(range(50)))
    ap.add_argument("--days", type=int, default=120)
    ap.add_argument("--profile", default="v1s")
    ap.add_argument("--calls-per-day", type=int, default=40, help="above the 30-call budget on purpose")
    ap.add_argument("--snapshot-rate", type=float, default=0.05)
    ap.add_argument("--workers", type=int, default=10)
    ap.add_argument("--out", default="runs/verify/fuzz.json")
    a = ap.parse_args()
    t0 = time.time()
    jobs = [(s, a.days, a.profile, a.snapshot_rate, a.calls_per_day) for s in a.seeds]
    with ProcessPoolExecutor(a.workers) as ex:
        res = list(ex.map(fuzz_seed, jobs))
    tot = Counter()
    for r in res:
        tot.update(r["refusals"])
    summary = {
        "seeds": len(res), "days": sum(r["days"] for r in res), "calls": sum(r["calls"] for r in res),
        "ok": sum(r["ok"] for r in res), "refusals": dict(tot), "snapshots": sum(r["snapshots"] for r in res),
        "exceptions": sum(len(r["exceptions"]) for r in res),
        "bad_refusal_text": sum(len(r["bad_refusal_text"]) for r in res),
        "refused_but_changed": sum(len(r["refused_but_changed"]) for r in res),
        "invariant_problem_days": sum(len(r["invariant_problems"]) for r in res),
        "seconds": round(time.time() - t0, 1),
    }
    persist.atomic_write(a.out, json.dumps({"summary": summary, "runs": res}, indent=1, default=str))
    print(json.dumps(summary, indent=1))
    seen = set()
    for r in res:
        for kind in ("exceptions", "bad_refusal_text", "refused_but_changed", "invariant_problems"):
            for x in r[kind]:
                key = (kind, x.get("tool"), (x.get("trace") or "").strip().splitlines()[-1:].__repr__()
                       if kind == "exceptions" else str(x.get("changed") or x.get("text") or x.get("problems"))[:80])
                if key in seen:
                    continue
                seen.add(key)
                print(f"\n[{kind}] seed {r['seed']} day {x.get('day')} {x.get('tool', '')} {x.get('args', '')}")
                print("  " + (x.get("trace") or x.get("text") or str(x.get("changed") or x.get("problems")))
                      .strip().replace("\n", "\n  ")[-900:])
    bad = summary["exceptions"] + summary["bad_refusal_text"] + summary["refused_but_changed"] \
        + summary["invariant_problem_days"]
    print("\nFUZZ PASS" if not bad else "\nFUZZ FAIL")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
