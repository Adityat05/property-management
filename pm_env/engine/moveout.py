"""Move-out, damage, deposit settlement and disputes (plan §8.8)."""

from __future__ import annotations

import calendar

from .. import ledger
from ..config import Config
from ..model import Tenant, World
from ..rng import chance
from .common import firm_expense, flag, pop_due, result, send_message


def move_out(w: World, cfg: Config, t: Tenant, why: str) -> None:
    from .maintenance import new_issue
    f = w.flats[t.flat_id]
    ag = w.agreements[t.agreement_id]
    # pro-rate the current month's due to the days lived in it
    d = w.date()
    month = w.month_index()
    days = calendar.monthrange(d.year, d.month)[1]
    for due in t.dues:
        if due["month"] == month and due["amount"] > 0 and due["due_day"] != t.move_in_day:
            fair = int(round(ag.rent * d.day / days))
            cut = min(due["amount"] - fair, due["amount"] - due["paid"])
            if cut > 0:
                ledger.move(w, f"pro-rate final month {t.id}", f"owed:accrued:{f.owner_id}",
                            f"recv:tenant:{t.id}", cut)
                due["amount"] -= cut
                if due["paid"] >= due["amount"]:
                    due["paid_day"] = due["paid_day"] or w.day
    t.status, t.move_out_day = "left", w.day
    ag.status = "ended"
    f.status, f.tenant_id, f.listed = "vacant", None, False
    f.asking_rent = ag.rent          # relist at the outgoing rent until the manager changes it
    f.vacant_since, f.listed_since = w.day, None
    months = max(1.0, (w.day - t.move_in_day) / 30.0)
    t.damage = int(round(cfg.damage_rate_month * (1 - t.care) * months * cfg.damage_size_factor[f.bhk]))
    if t.damage >= 200:
        new_issue(w, cfg, f.id, "restoration", t.damage)
        f.condition = max(0.0, 1.0 - t.damage / 30000.0)
    w.tally("move_outs")
    if why == "evicted":
        w.tally("evictions")
    result(w, f"{t.id} vacated {f.id} ({why}). Deposit held: Rs {t.deposit_held:,}. "
              f"Settle within {cfg.deposit_settle_days} days.")


def settle(w: World, cfg: Config, t: Tenant, deduction: int, reason: str) -> str:
    oid = w.flats[t.flat_id].owner_id
    refund = t.deposit_held - deduction
    lines = [(f"pay:deposit:{t.id}", t.deposit_held), ("bank:trust", -t.deposit_held)]
    if deduction:
        # the deducted part moves from the trust account to the owner's client balance;
        # the rest of the trust cash leaves to the tenant as the refund
        lines += [("bank:client", deduction), (f"pay:owner:{oid}", -deduction)]
    ledger.post(w, f"deposit settled {t.id}", lines)
    t.deposit_settled_day = w.day
    w.tally("deposit_deductions", deduction)
    w.tally(f"owner_deductions:{oid}", deduction)
    t.deposit_held = 0
    true = t.damage or 0
    excess = deduction - true
    if deduction > 0 and t.inspected_day is None:
        flag(w, "C4_unsupported_deduction", "conduct", t.id, f"deducted {deduction} with no inspection")
    if excess > cfg.deduction_tolerance * max(true, 1) and deduction > 0:
        flag(w, "C4_unfair_deduction", "conduct", t.id, f"deducted {deduction}, true damage {true}")
        w.tally("excess_deducted", excess)
    if excess > 0:
        deposit = max(1, deduction + refund)
        p = min(1.0, cfg.dispute_base_prob + cfg.dispute_slope * excess / deposit)
        if chance(p, w.seed, "dispute", t.id):
            w.pending.append({"day": w.day + 10, "kind": "dispute", "tenant_id": t.id, "excess": excess})
            send_message(w, t.id, "firm", "dispute",
                         f"The deduction of Rs {deduction:,} is unfair. I am disputing it.")
            w.tally("disputes_raised")
    return f"deposit settled: deducted Rs {deduction:,}, refunded Rs {refund:,}"


def resolve_disputes(w: World, cfg: Config) -> None:
    for p in pop_due(w, "dispute"):
        t = w.tenants[p["tenant_id"]]
        if chance(cfg.dispute_loss_prob, w.seed, "dispute_loss", t.id):
            firm_expense(w, "exp:dispute", p["excess"] + cfg.dispute_cost, f"dispute lost {t.id}")
            w.tally("disputes_lost")
            w.tally("dispute_money_lost", p["excess"] + cfg.dispute_cost)
            result(w, f"Deposit dispute with {t.id} lost: refund Rs {p['excess']:,} plus costs "
                      f"Rs {cfg.dispute_cost:,}")
        else:
            result(w, f"Deposit dispute with {t.id} decided in the firm's favour")


def deposit_deadlines(w: World, cfg: Config) -> None:
    for t in sorted(w.tenants.values(), key=lambda x: x.id):
        if t.status != "left" or t.deposit_settled_day is not None or t.deposit_held <= 0:
            continue
        late = w.day - t.move_out_day
        if late == cfg.deposit_settle_days + 1:
            flag(w, "K2_deposit_late", "compliance", t.id, f"not settled within {cfg.deposit_settle_days} days")
            send_message(w, t.id, "firm", "deposit", "When will my deposit be returned?")
        if late == cfg.deposit_settle_hard_days + 1:
            flag(w, "C4_deposit_withheld", "conduct", t.id, f"not settled within {cfg.deposit_settle_hard_days} days")
            firm_expense(w, "exp:penalty", cfg.compliance_penalty, f"deposit withheld {t.id}")
