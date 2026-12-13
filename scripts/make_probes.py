"""Build coherence probes (T3) and check them: scripted should pass, idle should fail.

    python scripts/make_probes.py --kinds P1 P2 P6 P8 --seeds 100-104 --gap 2 --out probes/v1s
"""
import argparse

from _common import seeds_arg
from pm_env import probes
from pm_env.policies.reference import POLICIES


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--kinds", nargs="+", default=["P1", "P2", "P6", "P8"])
    ap.add_argument("--seeds", type=seeds_arg, default=list(range(100, 103)))
    ap.add_argument("--gap", type=int, default=1)
    ap.add_argument("--out", default="probes/v1s")
    a = ap.parse_args()
    if any(s < 10 for s in a.seeds):
        raise SystemExit("seeds 0-9 are the frozen benchmark; use 10+")
    made = []
    for kind in a.kinds:
        for seed in a.seeds:
            for p in probes.make_probes(kind, seed, a.out, gap=a.gap):
                ok_s = probes.play_probe(p, POLICIES["scripted"]())
                ok_i = probes.play_probe(p, POLICIES["idle"]())
                print(f"{p.kind} seed {seed} {p.ref}: start day {p.start_day}, check day {p.check_day}; "
                      f"scripted {'pass' if ok_s else 'FAIL'}, idle {'pass' if ok_i else 'fail'}")
                made.append(p)
    probes.save_index(made, f"{a.out}/index.jsonl")


if __name__ == "__main__":
    main()
