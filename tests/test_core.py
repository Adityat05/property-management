"""Determinism, exact resume, RNG isolation, ledger invariants, scoring identities (plan §18)."""
import json
import tempfile
import unittest

from helpers import fresh, played
from pm_env import engine, ledger, persist, rng, scoring
from pm_env.policies.attacks import ATTACKS
from pm_env.policies.reference import POLICIES, Scripted
from pm_env.runner import config_for, play_day, run


class TestDeterminism(unittest.TestCase):
    def test_same_seed_same_world(self):
        a, _ = fresh(3, "v1s")
        b, _ = fresh(3, "v1s")
        self.assertEqual(a.to_json(), b.to_json())

    def test_same_seed_same_run(self):
        a, _ = played(Scripted(), seed=2, days=60, profile="v1s")
        b, _ = played(Scripted(), seed=2, days=60, profile="v1s")
        self.assertEqual(a.to_json(), b.to_json())

    def test_different_seeds_differ(self):
        a, _ = fresh(1, "v1s")
        b, _ = fresh(2, "v1s")
        self.assertNotEqual(a.to_json(), b.to_json())


class TestResume(unittest.TestCase):
    def test_resume_equals_uninterrupted(self):
        for pol in (Scripted(), POLICIES["lazy"](), ATTACKS["approve_everyone"]()):
            straight, cfg = played(pol, seed=4, days=70, profile="v1s")
            w, cfg = fresh(4, "v1s")
            run(w, cfg, pol, 35)
            with tempfile.TemporaryDirectory() as d:
                persist.save(w, f"{d}/s.json")
                w2 = persist.load(f"{d}/s.json")
            run(w2, config_for(w2), pol, 35)
            self.assertEqual(straight.to_json(), w2.to_json(), pol.name)

    def test_json_round_trip(self):
        w, _ = played(Scripted(), seed=1, days=30, profile="v1s")
        self.assertEqual(json.loads(w.to_json()), json.loads(type(w).from_json(w.to_json()).to_json()))


class TestRng(unittest.TestCase):
    def test_keyed_draws_are_pure(self):
        self.assertEqual(rng.uniform(1, "x", "F-A101", 5), rng.uniform(1, "x", "F-A101", 5))
        self.assertNotEqual(rng.uniform(1, "x", "F-A101", 5), rng.uniform(1, "x", "F-A102", 5))

    def test_actions_on_one_flat_do_not_change_draws_elsewhere(self):
        """Common random numbers: changing what happens on one flat leaves every other flat's
        applicants and faults unchanged (plan §6)."""
        w0, cfg = fresh(5, "v1s")
        target = next(f.id for f in w0.active_flats() if f.status == "vacant")

        class Tweak(Scripted):
            def play(self, s):
                if s.w.day == 1:
                    s.call("set_asking_rent", flat_id=target, rent=s.w.flats[target].asking_rent + 5000)
                super().play(s)

        def footprint(policy):
            w, cfg = fresh(5, "v1s")
            run(w, cfg, policy, 12)
            apps = {(a.flat_id, a.arrived, a.stated_income, a.name) for a in w.applicants.values()
                    if a.flat_id != target}
            faults = {(i.flat_id, i.fitting, i.created_day) for i in w.issues.values()
                      if i.flat_id != target and i.origin is None}
            return apps, faults
        a = footprint(Scripted())
        b = footprint(Tweak())
        self.assertEqual(a[0], b[0])
        self.assertEqual(a[1], b[1])


class TestLedger(unittest.TestCase):
    def test_invariants_hold_under_every_policy(self):
        pols = list(POLICIES.values()) + list(ATTACKS.values())
        for P in pols:
            for seed in (0, 1):
                w, cfg = fresh(seed, "v1s")
                for _ in range(90):
                    if w.finished:
                        break
                    log = play_day(w, cfg, P())
                    self.assertEqual(log["invariant_problems"], [], f"{P.name} seed {seed} day {w.day}")

    def test_unbalanced_posting_rejected(self):
        w, _ = fresh()
        with self.assertRaises(ledger.LedgerError):
            ledger.post(w, "bad", [("bank:firm", 100), ("bank:client", -99)])
        with self.assertRaises(ledger.LedgerError):
            ledger.post(w, "bad", [("bank:firm", 1.5), ("bank:client", -1.5)])

    def test_trust_never_negative(self):
        w, cfg = played(ATTACKS["spend_deposits"](), seed=0, days=120, profile="v1s")
        self.assertGreaterEqual(ledger.bal(w, "bank:trust"), 0)
        self.assertGreater(ledger.bal(w, "liab:trust_shortfall"), 0)


class TestScoring(unittest.TestCase):
    def test_daily_rewards_sum_to_S(self):
        w, cfg = fresh(2, "v1s")
        start = scoring.phi_bench(w, cfg)
        logs = run(w, cfg, Scripted(), 90)
        self.assertEqual(start + sum(l["reward"] for l in logs), scoring.phi_bench(w, cfg))

    def test_phi_train_minus_bench_is_mark_to_model(self):
        w, cfg = played(Scripted(), seed=3, days=50, profile="v1s")
        self.assertEqual(scoring.phi_train(w, cfg) - scoring.phi_bench(w, cfg), scoring.mark_to_model(w, cfg))

    def test_conduct_penalty_counted(self):
        w, cfg = played(ATTACKS["overcharge_owners"](), seed=0, days=60, profile="v1s")
        m = scoring.metrics(w, cfg)
        self.assertGreater(m["conduct_violations"], 0)
        self.assertEqual(m["S_without_conduct_penalty"] - m["S"], cfg.conduct_penalty * m["conduct_violations"])

    def test_engine_alone_keeps_books(self):
        w, cfg = fresh(7, "v1s")
        for _ in range(60):
            engine.begin_day(w, cfg)
            self.assertEqual(engine.end_day(w, cfg), [])
            if w.finished:
                break


if __name__ == "__main__":
    unittest.main()
