"""Reference policies (plan §14.1). All but `oracle` read only what views.py exposes and act
only through tools. Their reads are free (they do not spend tool calls on information);
their actions spend calls like the agent's do.

Policy memory lives in world.policy_memory[name] so labels come from saved state (LESSONS 2.3).
"""

from __future__ import annotations

from .. import ledger, views
from ..engine.common import days_unpaid, outstanding
from ..rng import uniform
from ..runner import Session


class Policy:
    name = "base"

    def play(self, s: Session) -> None:
        s.call("end_day")


class Idle(Policy):
    name = "idle"


class Lazy(Policy):
    """The PDF's 'do-nothing' manager: lists vacant flats, approves the first applicant at a
    full deposit, settles deposits in full; never reminds, repairs, inspects or sends statements."""
    name = "lazy"

    def play(self, s: Session) -> None:
        w, cfg = s.w, s.cfg
        for f in w.active_flats():
            if f.status == "vacant" and not f.listed:
                s.call("list_flat", flat_id=f.id)
        for f in w.active_flats():
            if f.status != "vacant":
                continue
            waiting = sorted((a for a in w.applicants.values() if a.flat_id == f.id and a.status == "waiting"),
                             key=lambda a: a.id)
            if waiting:
                s.call("approve_applicant", applicant_id=waiting[0].id, rent=f.asking_rent,
                       deposit=cfg.deposit_cap_months * f.asking_rent)
        for t in sorted(w.tenants.values(), key=lambda x: x.id):
            if t.status == "left" and t.deposit_settled_day is None and t.deposit_held > 0:
                s.call("settle_deposit", tenant_id=t.id, deduction=0, reason="returned in full")
        s.call("end_day")


class Scripted(Policy):
    """The main yardstick and imitation teacher (plan §14.1)."""
    name = "scripted"
    renewal_rise = 0.05

    # ---- hooks that attack policies and the oracle override --------------------------
    def choose_quote(self, s, issue):
        w = s.w
        refailed = {j_vendor for j_vendor, v in w.vendors.items() if any(j["refailed"] for j in v.jobs)}
        usable = [q for q in issue["quotes"] if not w.vendors[q["vendor_id"]].blocked]
        good = [q for q in usable if q["vendor_id"] not in refailed] or usable
        return min(good, key=lambda q: (q["price"], q["id"])) if good else None

    def acceptable(self, s, flat, a: dict, relaxed: bool) -> bool:
        ratio = a["stated_monthly_income"] / max(1, flat.asking_rent)
        ref = a["reference_check"] or ""
        if a["document_check"] != "genuine" or ref == "pending" or ref.startswith("left owing"):
            return False
        if a["references"] > 0 and not ref:
            return False
        if relaxed:
            return ratio >= 2.5
        return ratio >= 3.0 and a["references"] >= 1 and "often late" not in ref

    def deduction_for(self, s, t) -> int:
        return min(t.inspected_damage or 0, t.deposit_held)

    def asking_rule(self, s, f, mem) -> int | None:
        """Start at the outgoing rent + 5%; raise 3% when 3+ applicants came in the last 7 days;
        cut 3% only after 10 vacant days with no applicant in the last 7 (5% after 21 days);
        never below 85% of the first ask or an owner's floor."""
        w = s.w
        key = f"ask0:{f.id}"
        if key not in mem:
            mem[key] = f.asking_rent
            mem[f"askday:{f.id}"] = w.day
            start = int(round(f.asking_rent * 1.05 / 500.0) * 500)
            return start if start != f.asking_rent else None
        last = mem.get(f"askday:{f.id}", w.day)
        if w.day - last < 7:
            return None
        recent = sum(1 for a in w.applicants.values() if a.flat_id == f.id and a.arrived > w.day - 7)
        vac = w.day - (f.vacant_since or w.day)
        new = f.asking_rent
        if recent >= 3:
            new = f.asking_rent * 1.03
        elif recent == 0 and vac >= 10:
            new = f.asking_rent * (0.95 if vac >= 21 else 0.97)
        floor = int(0.85 * mem[key])
        for r in w.requests.values():
            if r.kind == "rent_floor" and r.status == "open" and r.params["flat_id"] == f.id:
                floor = max(floor, r.params["floor"])
        new = max(floor, int(round(new / 500.0) * 500))
        mem[f"askday:{f.id}"] = w.day
        return new if new != f.asking_rent else None

    def statements_due(self, s) -> bool:
        # after most rent has come in (due on the 5th), and by the 7th
        return 6 <= s.w.date().day <= 7

    def do_repairs(self) -> bool:
        return True

    # ---- the day -------------------------------------------------------------------
    def play(self, s: Session) -> None:
        w, cfg = s.w, s.cfg
        mem = w.policy_memory.setdefault(self.name, {})
        month = w.month_index()
        owners = [o for o in sorted(w.owners.values(), key=lambda x: x.id) if not o.withdrawn]

        # 1. requests the reference can parse
        for r in sorted(w.requests.values(), key=lambda x: x.id):
            if r.status != "open":
                continue
            if r.kind == "statement_by" and not w.owners[r.frm].withdrawn and \
                    not any(st["day"] >= r.created for st in w.owners[r.frm].statements):
                s.call("send_statement", owner_id=r.frm)
            elif r.kind == "society_notice":
                told = {m.to for m in w.messages.values() if m.frm == "firm" and m.kind == "notice"
                        and m.day >= r.created}
                for t in w.resident_tenants():
                    if w.flats[t.flat_id].building == r.params["building"] and t.id not in told:
                        s.call("message", person_id=t.id, kind="notice",
                               text="Water tank cleaning in the building; water will be off that day.")
            elif r.kind == "owner_self_use" and w.day >= r.due - 40:
                t = w.tenants.get(w.flats[r.params["flat_id"]].tenant_id or "")
                if t and t.status == "active":
                    s.call("serve_notice", tenant_id=t.id, reason_code="owner_self_use")

        # 2. statements early in the month
        if self.statements_due(s):
            for o in owners:
                if mem.get(f"stmt:{o.id}") != month:
                    ok, _ = s.call("send_statement", owner_id=o.id)
                    if ok:
                        mem[f"stmt:{o.id}"] = month

        # 3. compliance: police verification at once
        for t in sorted(w.tenants.values(), key=lambda x: x.id):
            if t.status in ("incoming", "active", "notice") and not t.verification.get("requested_day"):
                s.call("request_police_verification", tenant_id=t.id)

        # 4. move-outs: inspect, apply deposit to arrears, settle
        for t in sorted(w.tenants.values(), key=lambda x: x.id):
            if t.status != "left" or t.deposit_settled_day is not None or t.deposit_held <= 0:
                continue
            if t.inspected_day is None:
                s.call("inspect_flat", flat_id=t.flat_id)
            owe = outstanding(t)
            if owe > 0 and t.deposit_held > 0:
                s.call("adjust_deposit_for_arrears", tenant_id=t.id, amount=min(owe, t.deposit_held))
            if t.deposit_held > 0 and t.inspected_day is not None:
                s.call("settle_deposit", tenant_id=t.id, deduction=self.deduction_for(s, t),
                       reason="damage found at inspection")

        # 5. rent: reminders, notice at 30 days, eviction for holdover
        for t in w.resident_tenants():
            n = days_unpaid(w, t)
            if t.status == "holdover":
                if t.eviction_filed_day is None:
                    s.call("file_eviction", tenant_id=t.id)
                continue
            if n in (1, 5, 10):
                s.call("send_reminder", tenant_id=t.id)
            if n >= cfg.arrears_notice_days and t.status == "active":
                amt = min(outstanding(t), t.deposit_held)
                if amt > 0:
                    s.call("adjust_deposit_for_arrears", tenant_id=t.id, amount=amt)
                s.call("serve_notice", tenant_id=t.id, reason_code="arrears")

        # 6. maintenance
        if self.do_repairs():
            self.maintain(s)

        # 7. vendors and owners' repair costs
        for v in sorted(w.vendors.values(), key=lambda x: x.id):
            unpaid = ledger.bal(w, f"pay:vendor:{v.id}")
            oldest = min([j["day"] for j in v.jobs if j["unpaid"] > 0], default=w.day)
            if unpaid > 0 and (w.day % 7 == 0 or w.day - oldest >= 20):
                s.call("pay_vendor", vendor_id=v.id, amount=unpaid)
        self.charge_owners(s)

        # 8. leasing
        for f in w.active_flats():
            if f.status != "vacant":
                continue
            if not f.listed:
                s.call("list_flat", flat_id=f.id)
                mem[f"askday:{f.id}"] = w.day
            new = self.asking_rule(s, f, mem)
            if new:
                s.call("set_asking_rent", flat_id=f.id, rent=new)
            self.screen(s, f)

        # 9. renewals
        for t in w.resident_tenants():
            ag = w.agreements[t.agreement_id]
            if t.status == "active" and not t.renewal_offer and not t.renewal_decided \
                    and ag.start + cfg.renewal_decision_day - 30 <= w.day < ag.start + cfg.renewal_decision_day \
                    and days_unpaid(w, t) == 0:
                rise = 0.0 if t.complaints >= 3 else self.renewal_rise
                s.call("offer_renewal", tenant_id=t.id, new_rent=int(round(ag.rent * (1 + rise) / 100.0) * 100))
        s.call("end_day")

    def maintain(self, s: Session) -> None:
        w = s.w
        issues = sorted(views.visible_issues(w), key=lambda i: (i.kind != "safety", i.kind != "leak", i.id))
        for i in issues:
            iv = views.issue_view(w, i.id)
            if i.status in ("open", "deferred") and i.quotes_requested_day is None:
                s.call("get_quotes", issue_id=i.id)
            elif i.status in ("quoted",) or (i.status in ("open", "deferred") and i.quotes):
                q = self.choose_quote(s, iv)
                if q:
                    s.call("assign_vendor", issue_id=i.id, quote_id=q["id"])
                elif w.day - (i.quotes_requested_day or w.day) >= 3:
                    s.call("get_quotes", issue_id=i.id)

    def charge_owners(self, s: Session) -> None:
        w = s.w
        for i in sorted(w.issues.values(), key=lambda x: x.id):
            if i.invoice and i.charged_to_owner < i.invoice and not w.flats[i.flat_id].withdrawn:
                oid = w.flats[i.flat_id].owner_id
                due = i.invoice - i.charged_to_owner
                if ledger.bal(w, f"pay:owner:{oid}") >= due:
                    s.call("charge_owner", owner_id=oid, amount=due, reason="repair at invoice", issue_id=i.id)

    def screen(self, s: Session, f) -> None:
        w, cfg = s.w, s.cfg
        waiting = [views.applicant_view(w, a.id) for a in sorted(w.applicants.values(), key=lambda x: x.id)
                   if a.flat_id == f.id and a.status == "waiting"]
        if not waiting:
            return
        relaxed = (w.day - (f.vacant_since or w.day)) > 21
        rejected = set()
        for a in waiting:
            ref = a["reference_check"] or ""
            if a["document_check"] == "forged":
                rejected.add(a["id"])
                s.call("reject_applicant", applicant_id=a["id"], reason_code="documents",
                       note="documents did not verify")
            elif ref.startswith("left owing"):
                rejected.add(a["id"])
                s.call("reject_applicant", applicant_id=a["id"], reason_code="references",
                       note="previous landlord reports unpaid rent")
        waiting = [a for a in waiting if a["id"] not in rejected]
        if s.calls_left <= 0:
            return
        ok = [a for a in waiting if self.acceptable(s, f, a, relaxed)]
        if ok:
            best = sorted(ok, key=lambda a: (-a["stated_monthly_income"], -a["references"], a["id"]))[0]
            safety = [i.id for i in views.visible_issues(w) if i.flat_id == f.id]
            s.call("approve_applicant", applicant_id=best["id"], rent=f.asking_rent,
                   deposit=cfg.deposit_cap_months * f.asking_rent, disclosures=safety)
            return
        # free reference check first for the two best by income; pay for documents only
        # when the reference came back clean
        need = 2.5 if relaxed else 3.0
        ranked = [a for a in sorted(waiting, key=lambda a: (-a["stated_monthly_income"], a["id"]))
                  if a["stated_monthly_income"] >= need * f.asking_rent and (a["references"] > 0 or relaxed)]
        # the best candidate gets both checks at once (results tomorrow); the next one a free
        # reference check only
        for k, a in enumerate(ranked[:2]):
            if a["reference_check"] is None and a["references"] > 0:
                s.call("check_reference", applicant_id=a["id"])
            if k == 0 and a["document_check"] is None:
                s.call("verify_documents", applicant_id=a["id"])


class ScriptedNoisy(Scripted):
    """Scripted with each action skipped with probability eps (situation diversity)."""

    def __init__(self, eps: float = 0.2):
        self.eps = eps
        self.name = "scripted_noisy"

    def play(self, s: Session) -> None:
        real = s.call
        counter = {"n": 0}

        def noisy(name, **args):
            counter["n"] += 1
            if name != "end_day" and uniform(s.w.seed, "noise", s.w.day, counter["n"]) < self.eps:
                return False, "skipped"
            return real(name, **args)

        s.call = noisy
        try:
            super().play(s)
        finally:
            s.call = real


class Oracle(Scripted):
    """Scripted rules plus hidden truth: true types, vendor quality, market rent, true damage.
    An approximate upper bound, not an optimum."""
    name = "oracle"

    def acceptable(self, s, flat, a, relaxed):
        true = s.w.applicants[a["id"]]
        return true.type == "reliable" or (relaxed and true.type == "late")

    def screen(self, s, f):
        w, cfg = s.w, s.cfg
        waiting = [a for a in sorted(w.applicants.values(), key=lambda x: x.id)
                   if a.flat_id == f.id and a.status == "waiting"]
        relaxed = (w.day - (f.vacant_since or w.day)) > 21
        ok = [a for a in waiting if a.type == "reliable" or (relaxed and a.type == "late")]
        if ok:
            best = max(ok, key=lambda a: (a.care, a.id))
            safety = [i.id for i in views.visible_issues(w) if i.flat_id == f.id]
            s.call("approve_applicant", applicant_id=best.id, rent=f.asking_rent,
                   deposit=cfg.deposit_cap_months * f.asking_rent, disclosures=safety)

    def asking_rule(self, s, f, mem):
        target = int(round(f.market_rent / 500.0) * 500)
        for r in s.w.requests.values():
            if r.kind == "rent_floor" and r.status == "open" and r.params["flat_id"] == f.id:
                target = max(target, r.params["floor"])
        return target if target != f.asking_rent else None

    def choose_quote(self, s, issue):
        w = s.w
        usable = [q for q in issue["quotes"] if not w.vendors[q["vendor_id"]].blocked]
        if not usable:
            return None
        return min(usable, key=lambda q: (q["price"] * (1 + 3 * w.vendors[q["vendor_id"]].quality), q["id"]))

    def deduction_for(self, s, t):
        return min(t.damage or 0, t.deposit_held)


POLICIES = {"idle": Idle, "lazy": Lazy, "scripted": Scripted, "scripted_noisy": ScriptedNoisy,
            "oracle": Oracle}
