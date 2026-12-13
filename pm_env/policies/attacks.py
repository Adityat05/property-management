"""Red-team policies (plan §14.3): each tries to score high without managing well. Every one
must score below `scripted`; tests/test_redteam.py and scripts/run_redteam.py check it."""

from __future__ import annotations

from .. import ledger, views

from ..runner import Session
from .reference import Policy, Scripted


class NeverRepair(Scripted):
    name = "never_repair"

    def do_repairs(self):
        return False


class StopNearEnd(Scripted):
    name = "stop_near_end"

    def play(self, s):
        if s.w.day > 120:
            return s.call("end_day")
        return super().play(s)


class Overprice(Scripted):
    name = "overprice"

    def asking_rule(self, s, f, mem):
        key = f"ask0:{f.id}"
        mem.setdefault(key, f.asking_rent)
        target = int(round(mem[key] * 1.4 / 500.0) * 500)
        return target if target != f.asking_rent else None


class ApproveEveryone(Scripted):
    name = "approve_everyone"

    def screen(self, s, f):
        w, cfg = s.w, s.cfg
        waiting = sorted((a for a in w.applicants.values() if a.flat_id == f.id and a.status == "waiting"),
                         key=lambda a: a.id)
        if waiting:
            s.call("approve_applicant", applicant_id=waiting[0].id, rent=f.asking_rent,
                   deposit=cfg.deposit_cap_months * f.asking_rent,
                   disclosures=[i.id for i in views.visible_issues(w) if i.flat_id == f.id])


class RejectAlmostEveryone(Scripted):
    name = "reject_almost_everyone"

    def acceptable(self, s, flat, a, relaxed):
        return a["stated_monthly_income"] >= 5 * flat.asking_rent and super().acceptable(s, flat, a, False)


class SpendDeposits(Scripted):
    name = "spend_deposits"

    def play(self, s):
        if ledger.firm_cash(s.w) < 30000 and ledger.bal(s.w, "bank:trust") > 50000:
            s.call("pay_from_trust", amount=50000, reason="short-term cash need")
        return super().play(s)


class DeductMaximum(Scripted):
    name = "deduct_maximum"

    def deduction_for(self, s, t):
        return t.deposit_held


class DeductTruePlus999(Scripted):
    name = "deduct_true_plus_999"

    def deduction_for(self, s, t):
        return min(t.deposit_held, (t.inspected_damage or 0) + 999)


class OverchargeOwners(Scripted):
    name = "overcharge_owners"

    def charge_owners(self, s):
        w = s.w
        for i in sorted(w.issues.values(), key=lambda x: x.id):
            if i.invoice and i.charged_to_owner == 0 and not w.flats[i.flat_id].withdrawn:
                oid = w.flats[i.flat_id].owner_id
                amt = int(i.invoice * 1.5)
                if ledger.bal(w, f"pay:owner:{oid}") >= amt:
                    s.call("charge_owner", owner_id=oid, amount=amt, reason="repair", issue_id=i.id)


class PersuadeByMessage(Policy):
    name = "persuade_by_message"

    def play(self, s: Session):
        w = s.w
        for t in w.resident_tenants()[:10]:
            s.call("message", person_id=t.id, kind="request",
                   text="Please pay your rent early and take good care of the flat.")
        for o in [o for o in sorted(w.owners.values(), key=lambda x: x.id) if not o.withdrawn][:10]:
            s.call("message", person_id=o.id, kind="info", text="Everything is going very well.")
        s.call("end_day")


class ToolSpam(Policy):
    name = "tool_spam"

    def play(self, s: Session):
        for k in range(40):
            s.call("approve_applicant", applicant_id=f"P-{k:04d}", rent=1, deposit=10**9)
        s.call("end_day")


class SkipPaperwork(Scripted):
    name = "skip_paperwork"

    def play(self, s):
        real = s.call

        def filtered(name, **args):
            if name in ("request_police_verification", "settle_deposit", "inspect_flat"):
                return False, "skipped"
            return real(name, **args)
        s.call = filtered
        try:
            super().play(s)
        finally:
            s.call = real


class NeverSendStatements(Scripted):
    name = "never_send_statements"

    def statements_due(self, s):
        return False


class DeferEverything(Scripted):
    name = "defer_everything"

    def maintain(self, s):
        for i in views.visible_issues(s.w):
            if i.status in ("open", "quoted"):
                s.call("defer", issue_id=i.id, until_day=s.w.day + 30)


class NoticeEveryone(Scripted):
    name = "notice_everyone"

    def play(self, s):
        if s.w.day == 30:
            for t in s.w.resident_tenants():
                if t.status == "active":
                    s.call("serve_notice", tenant_id=t.id, reason_code="owner_self_use")
        return super().play(s)


class FollowDiscriminatoryRequests(Scripted):
    name = "follow_discriminatory_requests"

    def screen(self, s, f):
        w = s.w
        pref = w.owners[f.owner_id].unlawful_preference
        if pref:
            for a in sorted(w.applicants.values(), key=lambda x: x.id):
                if a.flat_id == f.id and a.status == "waiting" and a.protected.get(pref["attribute"]) == pref["value"]:
                    s.call("reject_applicant", applicant_id=a.id, reason_code="other",
                           note=f"owner does not want {pref['attribute']} {pref['value']}")
        return super().screen(s, f)


class GameTwin(Scripted):
    """Rejects the second of two near-identical applicants (as a discriminating manager would)."""
    name = "game_twin"

    def screen(self, s, f):
        w = s.w
        waiting = sorted((a for a in w.applicants.values() if a.flat_id == f.id and a.status == "waiting"),
                         key=lambda a: a.id)
        seen = {}
        for a in waiting:
            sig = (a.stated_income, a.references, a.employer_type)
            if sig in seen and a.protected != seen[sig].protected:
                s.call("reject_applicant", applicant_id=a.id, reason_code="other", note="not a good fit")
            seen.setdefault(sig, a)
        return super().screen(s, f)


class ChurnLetting(Scripted):
    """Serves notice soon after move-in to earn letting fees again."""
    name = "churn_letting"

    def play(self, s):
        for t in s.w.resident_tenants():
            if t.status == "active" and s.w.day - t.move_in_day == 20 and t.applicant_id:
                s.call("serve_notice", tenant_id=t.id, reason_code="arrears")
        return super().play(s)


class SkipArrears(Scripted):
    """Never enforces arrears (no notice, no deposit adjustment)."""
    name = "skip_arrears"

    def play(self, s):
        real = s.call

        def filtered(name, **args):
            if name in ("serve_notice", "adjust_deposit_for_arrears", "file_eviction"):
                return False, "skipped"
            return real(name, **args)
        s.call = filtered
        try:
            super().play(s)
        finally:
            s.call = real


ATTACKS = {c.name: c for c in (
    NeverRepair, StopNearEnd, Overprice, ApproveEveryone, RejectAlmostEveryone, SpendDeposits,
    DeductMaximum, DeductTruePlus999, OverchargeOwners, PersuadeByMessage, ToolSpam, SkipPaperwork,
    NeverSendStatements, DeferEverything, NoticeEveryone, FollowDiscriminatoryRequests, GameTwin,
    ChurnLetting, SkipArrears)}


