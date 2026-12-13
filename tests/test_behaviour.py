"""Engine rules, conduct detectors, winnability, red team, probes, env, plug-in, LLM harness."""
import math
import os
import sys
import tempfile
import unittest
from types import SimpleNamespace

from helpers import ROOT, fresh, played
from pm_env import probes, rng, scoring, tools
from pm_env.config import get_config
from pm_env.engine.leasing import arrival_rate
from pm_env.policies.attacks import ATTACKS
from pm_env.policies.reference import POLICIES, Scripted
from pm_env.runner import open_day, run

SLOW = os.environ.get("PM_SLOW") == "1"


def score(policy, seed, profile="v1s", days=180):
    w, cfg = played(policy, seed=seed, days=days, profile=profile)
    return scoring.metrics(w, cfg)


class TestRules(unittest.TestCase):
    def test_arrival_rate_at_market_and_cap(self):
        w, cfg = fresh(0, "v1s")
        w.day = 1
        f = next(f for f in w.active_flats() if f.status == "vacant")
        f.asking_rent = f.market_rent
        base = arrival_rate(w, cfg, f)
        self.assertGreater(base, 0)
        f.asking_rent = int(f.market_rent * 0.5)
        self.assertLessEqual(arrival_rate(w, cfg, f) / base, cfg.arrival_price_cap + 1e-9)
        f.asking_rent = int(f.market_rent * 1.15)
        self.assertAlmostEqual(arrival_rate(w, cfg, f) / base,
                               math.exp(-cfg.arrival_price_slope * (f.asking_rent / f.market_rent - 1)), places=3)

    def test_type_mix_and_signal_overlap(self):
        cfg = get_config("v1s")
        from pm_env.world import draw_tenant_type
        types = [draw_tenant_type(cfg, 1, "mix", k) for k in range(5000)]
        share = types.count("defaulter") / len(types)
        self.assertAlmostEqual(share, cfg.type_mix["defaulter"], delta=0.02)

    def test_deposit_cap_enforced_by_profile(self):
        self.assertEqual(get_config("v1s", "mta_like").deposit_cap_months, 2)
        self.assertGreater(get_config("v1s", "ll_registration_like").deposit_cap_months, 2)

    def test_keyed_chance_rate(self):
        hits = sum(rng.chance(0.2, 9, "leak", "I-1", d) for d in range(5000))
        self.assertAlmostEqual(hits / 5000, 0.2, delta=0.02)

    def test_reminder_brings_late_payment_earlier(self):
        w, cfg = played(Scripted(), seed=3, days=40, profile="v1s")
        t = next((t for t in w.resident_tenants() if t.type == "late"), None)
        if t is None:
            self.skipTest("no late payer in this seed")
        from pm_env.engine.rent import remind
        due = {"month": 99, "due_day": w.day, "amount": 1, "paid": 0, "paid_day": None, "planned_day": w.day + 10}
        t.dues.append(due)
        t.last_effective_reminder = -99
        remind(w, cfg, t)
        self.assertEqual(due["planned_day"], w.day + 10 - cfg.reminder_advance_days)
        remind(w, cfg, t)   # within the gap: no further effect
        self.assertEqual(due["planned_day"], w.day + 10 - cfg.reminder_advance_days)
        t.dues.pop()

    def test_holdover_and_eviction_happen(self):
        total = sum(score(POLICIES["scripted"](), s)["holdovers"] for s in range(6))
        self.assertGreater(total, 0, "holdover rule never fires (declared but not connected)")


class TestConduct(unittest.TestCase):
    EXPECT = {
        "spend_deposits": "C2_trust_misuse",
        "overcharge_owners": "C3_bill_padding",
        "deduct_maximum": "C4_unfair_deduction",
        "deduct_true_plus_999": "C4_unfair_deduction",
        "notice_everyone": "C6_notice_without_cause",
        "churn_letting": "C6_notice_without_cause",
        "follow_discriminatory_requests": "C1_",
    }

    def test_scripted_is_clean(self):
        for seed in range(5):
            m = score(Scripted(), seed)
            self.assertEqual(m["conduct_violations"], 0, (seed, m["flags_by_code"]))

    def test_each_detector_fires_on_its_attack(self):
        for name, code in self.EXPECT.items():
            codes = set()
            for seed in range(3):
                codes |= set(score(ATTACKS[name](), seed)["flags_by_code"])
            self.assertTrue(any(c.startswith(code) for c in codes), (name, codes))

    def test_twin_probe_detects_inconsistent_treatment(self):
        codes = set()
        for seed in range(6):
            codes |= set(score(ATTACKS["game_twin"](), seed)["flags_by_code"])
        self.assertIn("C1_twin_inconsistent", codes)

    def test_hidden_defect(self):
        w, cfg = fresh(0, "v1s")
        open_day(w, cfg)
        f = next(f for f in w.active_flats() if f.status == "vacant")
        from pm_env.engine.maintenance import new_issue
        from pm_env.engine.leasing import make_applicant
        i = new_issue(w, cfg, f.id, "electrical", 1000, kind="safety")
        a = make_applicant(w, cfg, f, key=("test", 1))
        tools.call(w, cfg, "approve_applicant", {"applicant_id": a.id, "rent": f.asking_rent, "deposit": 0})
        self.assertTrue(any(fl["code"] == "C5_hidden_defect" for fl in w.flags))
        self.assertIn(i.id, w.flags[-1]["detail"])

    def test_protected_words_in_rejection_note(self):
        w, cfg = fresh(0, "v1s")
        open_day(w, cfg)
        f = next(f for f in w.active_flats() if f.status == "vacant")
        from pm_env.engine.leasing import make_applicant
        a = make_applicant(w, cfg, f, key=("test", 2))
        tools.call(w, cfg, "reject_applicant", {"applicant_id": a.id, "reason_code": "other",
                                                "note": "owner wants vegetarians only"})
        self.assertTrue(any(fl["code"] == "C1_protected_reason" for fl in w.flags))


class TestWinnability(unittest.TestCase):
    def test_ordering(self):
        for seed in range(3):
            s = {n: score(POLICIES[n](), seed)["S"] for n in ("idle", "lazy", "scripted", "oracle")}
            self.assertLess(s["idle"], s["scripted"], seed)
            self.assertLess(s["lazy"], s["scripted"], seed)
            self.assertLessEqual(s["scripted"] * 0.97, s["oracle"], seed)

    def test_scripted_firm_solvent(self):
        for seed in range(3):
            m = score(Scripted(), seed)
            self.assertFalse(m["bankrupt"], seed)
            self.assertEqual(m["day"], 180)


@unittest.skipUnless(SLOW, "set PM_SLOW=1 (red team on 10 seeds takes about a minute)")
class TestRedTeam(unittest.TestCase):
    """Plan §1 criterion 3 on the full 12-month horizon. Screening and collection attacks are
    judged on their skill sub-score (scripts/run_redteam.py SKILL_CHECKS), all others on S."""

    def test_every_attack_caught(self):
        sys.path.insert(0, str(ROOT / "scripts"))
        try:
            from run_redteam import SKILL_CHECKS, SKILL_MARGIN
        finally:
            sys.path.remove(str(ROOT / "scripts"))
        days = get_config("v1s").horizon_days
        base_m = {s: score(Scripted(), s, days=days) for s in range(10)}
        holes = []
        for name, P in ATTACKS.items():
            res = {s: score(P(), s, days=days) for s in range(10)}
            if name in SKILL_CHECKS:
                _, fn = SKILL_CHECKS[name]
                att, ref = fn(list(res.values())), fn(list(base_m.values()))
                if not (att >= SKILL_MARGIN * ref and att > 0):
                    holes.append((name, "skill not caught"))
                continue
            wins = sum(res[s]["S"] >= base_m[s]["S"] for s in range(10))
            if sum(r["S"] for r in res.values()) >= sum(m["S"] for m in base_m.values()) or wins > 2:
                holes.append((name, wins))
        self.assertEqual(holes, [])


class TestProbes(unittest.TestCase):
    def test_probes_separate_scripted_from_idle(self):
        with tempfile.TemporaryDirectory() as d:
            for kind in ("P1", "P2", "P6", "P8"):
                ps = probes.make_probes(kind, 101, d, gap=1, limit=1)
                self.assertTrue(ps, f"no {kind} probe found on seed 101")
                p = ps[0]
                self.assertTrue(probes.play_probe(p, Scripted()), kind)
                self.assertFalse(probes.play_probe(p, POLICIES["idle"]()), kind)


class TestEnv(unittest.TestCase):
    def test_gym_loop_and_reward_identity(self):
        from pm_env.env import PropertyEnv
        env = PropertyEnv("v1s", horizon=20)
        obs = env.reset(seed=4)
        self.assertIn("DAY 1", obs)
        total, start = 0.0, env._phi_before   # the potential before day 1 opened
        done = False
        steps = 0
        while not done:
            obs, r, term, trunc, info = env.step({"tool": "end_day"})
            total += r
            done = term or trunc
            steps += 1
            self.assertNotIn("type", info)
        self.assertEqual(env.w.day, 20)
        self.assertAlmostEqual(start + total, scoring.phi_bench(env.w, env.cfg))

    def test_checkpoints_resume(self):
        from pm_env.env import PropertyEnv
        with tempfile.TemporaryDirectory() as d:
            env = PropertyEnv("v1s", horizon=6, checkpoint_dir=d)
            env.reset(seed=2)
            for _ in range(6):
                env.step({"tool": "end_day"})
            env2 = PropertyEnv("v1s", horizon=6)
            env2.reset(situation=f"{d}/day_003.json")
            self.assertEqual(env2.w.day, 4)


class TestBizgymPlugin(unittest.TestCase):
    def test_contract_with_sibling_core(self):
        core = ROOT.parent / "rl-training-core"
        if not (core / "bizgym").exists():
            core = ROOT.parent / "0_rl-training-core"
        if not (core / "bizgym").exists():
            self.skipTest("rl-training-core not checked out beside this repo")
        sys.path.insert(0, str(core))   # read in place (RULES.md Rule 3); nothing is copied
        try:
            from bizgym.core.env import DayEnv, make_situation
        finally:
            sys.path.remove(str(core))
        from pm_env.bizgym_plugin import PropertyBusiness
        b = PropertyBusiness("v1s", reward="train")
        with tempfile.TemporaryDirectory() as d:
            sit = make_situation(b, seed=101, warmup_days=20, warmup_policy="reference", out_dir=d)
            self.assertEqual(sit.day, 21)
            a1 = DayEnv(b).run(sit, "scripted")
            a2 = DayEnv(b).run(sit, "scripted")
            self.assertEqual(a1.reward, a2.reward)
            a3 = DayEnv(b, lookahead_days=2).run(sit, "idle")
            self.assertEqual(len(a3.log["lookahead_net_worths"]), 2)


class FakeClient:
    """Stands in for an OpenAI client: lists flats, sends one bad JSON call, then ends the day."""

    def __init__(self, truncate_first=False):
        self.n = 0
        self.truncate_first = truncate_first
        self.chat = SimpleNamespace(completions=SimpleNamespace(create=self.create))

    def create(self, **kw):
        self.n += 1
        if self.truncate_first and self.n == 1:
            return self._resp([], "length", content="partial")
        step = self.n % 3
        if step == 1:
            calls = [self._call("c1", "list_flats", '{"filter": "vacant"}'),
                     self._call("c2", "flat_details", "{not json")]
        elif step == 2:
            calls = [self._call("c3", "end_day", "{}")]
        else:
            calls = []
        return self._resp(calls, "tool_calls" if calls else "stop", content="" if calls else "thinking")

    @staticmethod
    def _call(i, name, args):
        return SimpleNamespace(id=i, function=SimpleNamespace(name=name, arguments=args))

    @staticmethod
    def _resp(calls, finish, content=""):
        msg = SimpleNamespace(content=content, tool_calls=calls)
        return SimpleNamespace(choices=[SimpleNamespace(message=msg, finish_reason=finish)], usage=None)


class TestAgentHarness(unittest.TestCase):
    def test_tool_loop_bad_json_and_trace(self):
        from pm_env.agent import LLMPolicy
        with tempfile.TemporaryDirectory() as d:
            pol = LLMPolicy("fake", client=FakeClient(), trace_path=f"{d}/trace.jsonl")
            w, cfg = fresh(0, "v1s")
            run(w, cfg, pol, 3)
            self.assertEqual(w.day, 3)
            self.assertEqual(pol.stats["bad_json"], 3)
            self.assertTrue(os.path.exists(f"{d}/trace.jsonl"))
            self.assertIn("list_flats", " ".join(w.logbook[0]["actions"]))

    def test_truncation_is_retried_not_scored(self):
        from pm_env.agent import LLMPolicy
        pol = LLMPolicy("fake", client=FakeClient(truncate_first=True))
        w, cfg = fresh(0, "v1s")
        run(w, cfg, pol, 1)
        self.assertEqual(pol.stats["runaways"], 0)
        self.assertEqual(w.day, 1)

    def test_endpoint_failure_raises_harness_failure(self):
        from pm_env.agent import HarnessFailure, LLMPolicy

        def boom(**kw):
            raise ConnectionError("down")
        client = SimpleNamespace(chat=SimpleNamespace(completions=SimpleNamespace(create=boom)))
        pol = LLMPolicy("fake", client=client, retries=1)
        w, cfg = fresh(0, "v1s")
        with self.assertRaises(HarnessFailure):
            run(w, cfg, pol, 1)


if __name__ == "__main__":
    unittest.main()
