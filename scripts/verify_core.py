"""Full-length engine checks from the verification plan (no model calls):

  T1.4  determinism across processes: SHA-256 of the final world, two processes, different hash seeds
  T1.5  resume: save on sampled days, reload, play on with a fresh policy object; must equal the straight run
  T1.6  no leaks at 365 days: the unit leak scan on full-length states, both profiles, three policies
  T1.8  score identities at 365 days: start + sum(daily rewards) == S; phi_train - phi_bench == mark_to_model

    python scripts/verify_core.py            # all four
    python scripts/verify_core.py T1.5 T1.8  # some

Exit code 1 on any failure.
"""
import copy
import re
import hashlib
import os
import subprocess
import sys

from _common import ROOT

sys.path.insert(0, str(ROOT / "tests"))
from pm_env import persist, scoring, tools, views  # noqa: E402
from pm_env.config import get_config  # noqa: E402
from pm_env.model import World  # noqa: E402
from pm_env.policies.attacks import ATTACKS  # noqa: E402
from pm_env.policies.reference import POLICIES, Scripted  # noqa: E402
from pm_env.runner import config_for, open_day, play_day, run  # noqa: E402
from pm_env.world import new_world  # noqa: E402

FAILS = []


def check(ok, what):
    print(("  ok   " if ok else "  FAIL ") + what)
    if not ok:
        FAILS.append(what)


def make(name):
    return POLICIES[name]() if name in POLICIES else ATTACKS[name]()


def final_hash(seed, profile, policy):
    cfg = get_config(profile)
    w = new_world(seed, cfg)
    run(w, cfg, make(policy), cfg.horizon_days)
    return hashlib.sha256(w.to_json().encode()).hexdigest()


def t14():
    print("T1.4 determinism across processes (seed 3, scripted, 365 days, v1s and v1l)")
    for profile in ("v1s", "v1l"):
        hashes = []
        for hs in ("1", "12345"):
            env = dict(os.environ, PYTHONHASHSEED=hs)
            out = subprocess.run([sys.executable, __file__, "--hash", "3", profile, "scripted"],
                                 env=env, capture_output=True, text=True, cwd=ROOT, check=True)
            hashes.append(out.stdout.strip().splitlines()[-1])
        check(hashes[0] == hashes[1], f"{profile}: {hashes[0][:16]} vs {hashes[1][:16]}")


def t15():
    print("T1.5 resume from 12 sampled days, seed 4, 365 days")
    days = [1, 2, 31, 32, 59, 90, 120, 181, 182, 240, 300, 364]
    for name in ("scripted", "approve_everyone"):
        cfg = get_config("v1s")
        w = new_world(4, cfg)
        pol = make(name)
        snaps = {}
        for _ in range(cfg.horizon_days):
            if w.finished:
                break
            play_day(w, cfg, pol)
            if w.day in days:
                snaps[w.day] = w.to_json()
        straight = w.to_json()
        bad = []
        for d, js in snaps.items():
            w2 = World.from_json(js)
            run(w2, config_for(w2), make(name), cfg.horizon_days - d)
            if w2.to_json() != straight:
                bad.append(d)
        check(not bad and len(snaps) == len(days), f"{name}: {len(snaps)} resume points, mismatches at {bad}")


def t16():
    print("T1.6 no hidden values in any output on day 300 and day 365")
    from test_surface import TestNoLeaks
    tc = TestNoLeaks()
    H = None
    for profile in ("v1s", "v1l"):
        for seed, name in ((0, "scripted"), (1, "approve_everyone"), (2, "game_twin")):
            cfg = get_config(profile)
            H = cfg.horizon_days
            w = new_world(seed, cfg)
            pol = make(name)
            for stop in (299, H - 1):
                run(w, cfg, pol, stop - w.day)
                v = copy.deepcopy(w)
                open_day(v, cfg)
                text = tc.outputs(v, cfg).lower()
                leaked = [x for x in tc.BANNED_WORDS if x in text]
                rents = [f.market_rent for f in v.flats.values() if f.market_rent % 500
                         and re.search(rf"(?<![\d,]){f.market_rent}(?![\d,])", text)]
                # Wording that would state the run length. ("day 365" alone is not used: it is a
                # real date on the last day, and an ordinary deadline earlier.)
                horizon = [m.group(0) for m in re.finditer(
                    rf"\b{H} days|days (left|remaining)|of {H}\b|/{H}\b|final day|last day of the run", text)]
                check(not leaked and not rents and not horizon,
                      f"{profile} {name} seed {seed} day {v.day}: words {leaked}, market rents {rents}, "
                      f"run length {horizon}")
    # Run length, the strong form: the same seed under horizon 365 and 400 must give identical
    # outputs on day 300. Twin probes are off in both, since their days are drawn within the horizon.
    for profile in ("v1s", "v1l"):
        texts = []
        for h in (365, 400):
            cfg = get_config(profile, horizon_days=h, twin_probes_per_run=0)
            w = new_world(0, cfg, horizon_days=h, twin_probes_per_run=0)
            run(w, cfg, Scripted(), 299)
            open_day(w, cfg)
            texts.append(tc.outputs(w, cfg))
        check(texts[0] == texts[1], f"{profile}: outputs on day 300 identical under horizon 365 and 400")


def t18():
    print("T1.8 score identities at 365 days (seeds 0-2, v1s and v1l)")
    for profile in ("v1s", "v1l"):
        for seed in (0, 1, 2):
            cfg = get_config(profile)
            w = new_world(seed, cfg)
            start = scoring.phi_bench(w, cfg)
            logs = run(w, cfg, Scripted(), cfg.horizon_days)
            s = scoring.phi_bench(w, cfg)
            a = start + sum(l["reward"] for l in logs) == s
            b = scoring.phi_train(w, cfg) - s == scoring.mark_to_model(w, cfg)
            ints = all(isinstance(l["reward"], int) for l in logs)
            check(a and b and ints, f"{profile} seed {seed}: sum of rewards == S {a}; "
                                    f"train-bench == mark_to_model {b}; integer rewards {ints}; day {w.day}")


TESTS = {"T1.4": t14, "T1.5": t15, "T1.6": t16, "T1.8": t18}

if __name__ == "__main__":
    if len(sys.argv) > 1 and sys.argv[1] == "--hash":
        print(final_hash(int(sys.argv[2]), sys.argv[3], sys.argv[4]))
        sys.exit(0)
    for k in (sys.argv[1:] or TESTS):
        TESTS[k]()
    print("ALL PASS" if not FAILS else f"{len(FAILS)} FAILED")
    sys.exit(1 if FAILS else 0)
