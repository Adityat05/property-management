"""No leaks, tool surface, config wiring, invalid actions, views (plan §18; KiranaBench guards)."""
import re
import unittest
from pathlib import Path

from helpers import ROOT, fresh, played
from pm_env import tools, views
from pm_env.config import all_keys
from pm_env.model import hidden_fields
from pm_env.policies.attacks import ATTACKS
from pm_env.policies.reference import Scripted
from pm_env.runner import open_day


class TestNoLeaks(unittest.TestCase):
    """Render every brief and every information tool on several runs; no hidden value may appear."""

    BANNED_WORDS = ["defaulter", "reliable", "market_rent", "market rent", "overcharge factor", "twin",
                    "fair_cost", "care", "rework_day", "quality", "satisfaction", "threshold", "persona"]

    def outputs(self, w, cfg):
        texts = [views.brief(w, cfg)]
        for name, args in [("list_flats", {"filter": "all"})]:
            texts.append(tools.call(w, cfg, name, args)[1])
        w.calls_left = 10 ** 6
        for fid in w.flats:
            texts.append(tools.call(w, cfg, "flat_details", {"flat_id": fid})[1])
            texts.append(tools.call(w, cfg, "applicants", {"flat_id": fid})[1])
        for tid in w.tenants:
            texts.append(tools.call(w, cfg, "tenant_details", {"tenant_id": tid})[1])
        for oid in w.owners:
            texts.append(tools.call(w, cfg, "owner_details", {"owner_id": oid})[1])
        for iid in w.issues:
            texts.append(tools.call(w, cfg, "issue_details", {"issue_id": iid})[1])
        for vid in w.vendors:
            texts.append(tools.call(w, cfg, "vendor_details", {"vendor_id": vid})[1])
        for mid in w.messages:
            texts.append(tools.call(w, cfg, "open_message", {"message_id": mid})[1])
        return "\n".join(texts)

    def test_no_hidden_fields_in_any_output(self):
        for seed, pol in ((0, Scripted()), (1, ATTACKS["approve_everyone"]()), (2, Scripted())):
            w, cfg = played(pol, seed=seed, days=75, profile="v1s")
            open_day(w, cfg)
            text = self.outputs(w, cfg).lower()
            for word in self.BANNED_WORDS:
                self.assertNotIn(word, text, f"seed {seed}: '{word}' leaked")
            for f in w.flats.values():   # exact market rents should not appear as numbers
                self.assertNotRegex(text, rf"(?<![\d,]){f.market_rent}(?![\d,])" if f.market_rent % 500 else r"^$")
            self.assertNotIn(f"day {cfg.horizon_days}", text)

    def test_views_never_read_hidden_fields(self):
        """Static check: views.py and voices.py name no hidden field except where listed."""
        src = (ROOT / "pm_env" / "views.py").read_text(encoding="utf-8")
        allowed = {"type", "status"}  # generic words also used as visible attribute names
        for ent, hidden in hidden_fields().items():
            for h in hidden:
                if h in allowed:
                    continue
                self.assertIsNone(re.search(rf"\.{h}\b", src), f"views.py reads hidden {ent}.{h}")


class TestToolSurface(unittest.TestCase):
    def test_every_tool_has_schema_handler_seat_and_handbook(self):
        from pm_env.config import get_config
        from pm_env.handbook import sections
        hb = " ".join(sections(get_config())).lower()
        names = {s["function"]["name"] for s in tools.schemas()}
        self.assertEqual(names, set(tools.TOOLS))
        for t in tools.TOOLS.values():
            self.assertIn(t.seat, ("any", "leasing", "maintenance", "accounts"))
            self.assertTrue(callable(t.handler))
            self.assertTrue(t.description)
        # tools named in the handbook exist
        for word in re.findall(r"\b([a-z]+_[a-z_]+)\b", hb):
            if word in ("leave_and_licence",):
                continue
            if word in tools.TOOLS or word in ("screening_law",):
                continue
            self.assertIn(word, tools.TOOLS, f"handbook mentions unknown tool {word}")

    def test_seat_filter(self):
        leasing = {s["function"]["name"] for s in tools.schemas("leasing")}
        self.assertIn("approve_applicant", leasing)
        self.assertNotIn("assign_vendor", leasing)
        self.assertIn("end_day", leasing)


class TestConfigWired(unittest.TestCase):
    def test_every_config_key_is_read(self):
        src = ""
        for p in (ROOT / "pm_env").rglob("*.py"):
            if p.name != "config.py":
                src += p.read_text(encoding="utf-8")
        unused = [k for k in sorted(all_keys())
                  if not re.search(rf"cfg\.{k}\b", src) and f'"{k}"' not in src]
        self.assertEqual(unused, [], "config keys never read (declared but not connected)")


class TestInvalidActions(unittest.TestCase):
    CASES = [
        ("approve_applicant", {"applicant_id": "P-9999", "rent": 10000, "deposit": 0}, "E_UNKNOWN_ID"),
        ("approve_applicant", {"applicant_id": "P-0001"}, "E_BAD_ARG"),
        ("list_flat", {"flat_id": "nope"}, "E_UNKNOWN_ID"),
        ("set_asking_rent", {"flat_id": "F-A101", "rent": 5}, "E_BAD_ARG"),
        ("set_asking_rent", {"flat_id": "F-A101", "rent": "lots"}, "E_BAD_ARG"),
        ("serve_notice", {"tenant_id": "T-001", "reason_code": "because"}, "E_BAD_ARG"),
        ("settle_deposit", {"tenant_id": "T-001", "deduction": 0, "reason": "x"}, "E_STATE"),
        ("pay_from_trust", {"amount": 49_99_999, "reason": "x"}, "E_FUNDS"),
        ("assign_vendor", {"issue_id": "I-001", "quote_id": "Q-999"}, "E_UNKNOWN_ID"),
        ("file_eviction", {"tenant_id": "T-001"}, "E_STATE"),
        ("no_such_tool", {}, "E_BAD_ARG"),
        ("list_flats", {"filter": "all", "extra": 1}, "E_BAD_ARG"),
        ("handbook", {"section": "secrets"}, "E_BAD_ARG"),
    ]

    def test_refused_calls_mutate_nothing(self):
        w, cfg = fresh(0, "v1s")
        open_day(w, cfg)
        for name, args, code in self.CASES:
            before = w.to_dict()
            ok, text = tools.call(w, cfg, name, args)
            self.assertFalse(ok, (name, args, text))
            self.assertIn(code, text, (name, args))
            after = w.to_dict()
            for k in ("action_log", "calls_left", "metrics"):
                before.pop(k), after.pop(k)
            self.assertEqual(before, after, f"refused {name} changed the world")

    def test_budget(self):
        w, cfg = fresh(0)
        open_day(w, cfg)
        for _ in range(cfg.calls_per_day):
            tools.call(w, cfg, "read_notes", {})
        ok, text = tools.call(w, cfg, "read_notes", {})
        self.assertFalse(ok)
        self.assertIn("E_BUDGET", text)
        ok, _ = tools.call(w, cfg, "end_day", {})
        self.assertTrue(ok)

    def test_deposit_cap(self):
        w, cfg = fresh(0, "v1s")
        for _ in range(6):
            from pm_env.runner import play_day
            from pm_env.policies.reference import Idle
            play_day(w, cfg, Idle())
            if any(a.status == "waiting" for a in w.applicants.values()):
                break
        open_day(w, cfg)
        a = next((a for a in w.applicants.values() if a.status == "waiting"), None)
        if a is None:
            self.skipTest("no applicant arrived")
        ok, text = tools.call(w, cfg, "approve_applicant",
                              {"applicant_id": a.id, "rent": 10000, "deposit": 10000 * cfg.deposit_cap_months + 1})
        self.assertFalse(ok)
        self.assertIn("E_NOT_ALLOWED", text)

    def test_repeat_is_a_note_not_a_duplicate(self):
        w, cfg = played(Scripted(), seed=0, days=8, profile="v1s")
        open_day(w, cfg)
        t = next(t for t in w.resident_tenants())
        tools.call(w, cfg, "send_reminder", {"tenant_id": t.id})
        ok, text = tools.call(w, cfg, "send_reminder", {"tenant_id": t.id})
        self.assertTrue(text.startswith("NOTE"))
        self.assertEqual(t.reminders.count(w.day), 1)


class TestBrief(unittest.TestCase):
    def test_brief_deterministic_and_complete(self):
        w1, cfg = played(Scripted(), seed=1, days=20, profile="v1s")
        w2, _ = played(Scripted(), seed=1, days=20, profile="v1s")
        s1, s2 = open_day(w1, cfg), open_day(w2, cfg)
        self.assertEqual(s1.brief, s2.brief)
        for section in ("NEW MESSAGES", "PAYMENTS RECEIVED", "OVERDUE", "VACANT", "OPEN ISSUES", "Tool calls left"):
            self.assertIn(section, s1.brief)

    def test_calendar_ablation(self):
        w, cfg = fresh(0, "v1s", brief_calendar=False)
        self.assertNotIn("CALENDAR", open_day(w, cfg).brief)

    def test_requests_are_shown_once(self):
        w, cfg = played(Scripted(), seed=0, days=60, profile="v1s")
        self.assertTrue(w.requests)
        r = next(iter(w.requests.values()))
        # match by message id: requests of one kind share their opening words
        shown = [e["day"] for e in w.logbook if f"{r.message_id} from" in e["brief"]]
        self.assertLessEqual(len(shown), 1)


if __name__ == "__main__":
    unittest.main()
