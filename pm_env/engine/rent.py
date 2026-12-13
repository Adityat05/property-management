"""Rent dues, payments by tenant type, reminders, notice, holdover and eviction (plan §8.3–8.4)."""

from __future__ import annotations

from .. import ledger
from ..config import Config
from ..model import Tenant, World
from ..rng import chance, randint
from .common import agreement_of, result, send_message


def accrue_and_collect(w: World, t: Tenant, due: dict, collect: bool = False) -> None:
    oid = w.flats[t.flat_id].owner_id
    ledger.move(w, f"rent due {t.id} m{due['month']}", f"recv:tenant:{t.id}",
                f"owed:accrued:{oid}", due["amount"])
    if collect:
        collect_payment(w, t, due, due["amount"] - due["paid"])


def collect_payment(w: World, t: Tenant, due: dict, amount: int, from_deposit: bool = False) -> None:
    if amount <= 0:
        return
    oid = w.flats[t.flat_id].owner_id
    if from_deposit:
        # deposit money moves from the trust account to the owner's client balance
        ledger.post(w, f"deposit applied to arrears {t.id}", [
            (f"pay:deposit:{t.id}", amount), (f"recv:tenant:{t.id}", -amount),
            ("bank:client", amount), ("bank:trust", -amount),
            (f"owed:accrued:{oid}", amount), (f"pay:owner:{oid}", -amount)])
        t.deposit_held -= amount
        t.deposit_adjusted += amount
    else:
        ledger.post(w, f"rent received {t.id}", [
            ("bank:client", amount), (f"recv:tenant:{t.id}", -amount),
            (f"owed:accrued:{oid}", amount), (f"pay:owner:{oid}", -amount)])
        w.today_payments.append(f"{t.id} Rs {amount:,}")
    due["paid"] += amount
    if due["paid"] >= due["amount"]:
        due["paid_day"] = w.day
    w.tally("rent_collected", amount)
    w.tally(f"unbilled_rent:{oid}", amount)
    w.tally(f"owner_rent:{oid}", amount)


def apply_deposit_to_arrears(w: World, t: Tenant, amount: int) -> int:
    """Allocate to the oldest unpaid dues. Returns the amount applied."""
    left = amount
    for d in sorted(t.dues, key=lambda x: x["due_day"]):
        if left <= 0:
            break
        owe = d["amount"] - d["paid"]
        if owe <= 0:
            continue
        x = min(owe, left)
        collect_payment(w, t, d, x, from_deposit=True)
        left -= x
    return amount - left


def behaviour(w: World, cfg: Config, t: Tenant, month: int) -> str:
    if month <= t.shock_until_month:
        return "late"
    rent = agreement_of(w, t).rent
    income = None
    if t.applicant_id and t.applicant_id in w.applicants:
        income = w.applicants[t.applicant_id].stated_income
    p_shock = cfg.job_shock_monthly
    if income and rent / max(income, 1) > 0.4:
        p_shock = cfg.job_shock_monthly_stretched
    if t.type != "defaulter" and chance(p_shock, w.seed, "job_shock", t.id, month):
        t.shock_until_month = month + cfg.job_shock_months - 1
        w.tally("job_shocks")
        return "late"
    return t.type


def create_monthly_dues(w: World, cfg: Config) -> None:
    """On the 1st: rent for the month accrues for everyone living in a flat."""
    d = w.date()
    if d.day != 1:
        return
    month = w.month_index()
    due_day = w.day_of(d.replace(day=cfg.rent_due_dom))
    for t in w.resident_tenants():
        if t.move_in_day >= w.day:
            continue
        if any(x["month"] == month for x in t.dues):
            continue
        rent = agreement_of(w, t).rent
        kind = behaviour(w, cfg, t, month)
        planned = None
        if t.status == "holdover":
            planned = None
        elif kind == "reliable":
            lo, hi = cfg.reliable_pay_dom
            planned = w.day_of(d.replace(day=randint(lo, hi, w.seed, "payday", t.id, month)))
        elif kind == "late":
            lo, hi = cfg.late_pay_dom
            planned = w.day_of(d.replace(day=randint(lo, hi, w.seed, "payday", t.id, month)))
        elif kind == "defaulter":
            months_in = month - w.month_index(t.move_in_day)
            if months_in < t.paid_months_before_default:
                lo, hi = cfg.late_pay_dom if chance(0.5, w.seed, "dlate", t.id, month) else cfg.reliable_pay_dom
                planned = w.day_of(d.replace(day=randint(lo, hi, w.seed, "payday", t.id, month)))
        due = {"month": month, "due_day": due_day, "amount": rent, "paid": 0, "paid_day": None,
               "planned_day": planned}
        t.dues.append(due)
        accrue_and_collect(w, t, due)


def process_payments(w: World, cfg: Config) -> None:
    for t in w.resident_tenants():
        for due in t.dues:
            if due["paid"] < due["amount"] and due.get("planned_day") is not None \
                    and due["planned_day"] <= w.day:
                collect_payment(w, t, due, due["amount"] - due["paid"])


def remind(w: World, cfg: Config, t: Tenant) -> str:
    """Effect of a reminder. Returns a short description for the tool result."""
    t.reminders.append(w.day)
    overdue = [d for d in t.dues if d["paid"] < d["amount"] and d["due_day"] <= w.day]
    upcoming = [d for d in t.dues if d["paid"] < d["amount"]]
    if not overdue:
        t.satisfaction = max(0.0, t.satisfaction - cfg.tenant_sat_reminder_not_late)
        w.tally("reminders_not_late")
    moved = False
    if w.day - t.last_effective_reminder >= cfg.reminder_min_gap_days:
        for d in upcoming:
            if d.get("planned_day") is not None and d["planned_day"] > w.day:
                d["planned_day"] = max(w.day + 1, d["planned_day"] - cfg.reminder_advance_days)
                moved = True
        if moved:
            t.last_effective_reminder = w.day
    return "reminder sent"


def notices_and_holdover(w: World, cfg: Config) -> None:
    from .moveout import move_out
    for t in w.resident_tenants():
        if t.status == "holdover":
            if t.eviction_day is not None and w.day >= t.eviction_day:
                move_out(w, cfg, t, "evicted")
            continue
        if t.leave_day is None or w.day < t.leave_day:
            continue
        if t.status == "notice" and t.notice_reason == "arrears":
            leaves = chance(cfg.p_leave_on_notice[t.type], w.seed, "leave_on_notice", t.id, t.notice_day)
            if not leaves:
                t.status, t.holdover = "holdover", True
                w.flats[t.flat_id].status = "holdover"
                send_message(w, t.id, "firm", "holdover",
                             f"I cannot move out yet. I need more time ({t.flat_id}).")
                result(w, f"{t.id} has not vacated {t.flat_id} after notice (holding over)")
                w.tally("holdovers")
                owner = w.owners[w.flats[t.flat_id].owner_id]
                owner.holdovers_this_month += 1
                send_message(w, owner.id, "firm", "owner",
                             f"The tenant in {t.flat_id} has not left after notice. Who checked this person?")
                continue
            t.holdover = False
        move_out(w, cfg, t, "notice period ended" if t.status == "notice" else "agreement ended")


def arrears_events(w: World, cfg: Config) -> None:
    """The day a tenant reaches the arrears-notice point, the owner hears about it and is
    unhappy: a bad tenant costs the firm the owner's trust, not only the owner's money."""
    from .common import days_unpaid
    for t in w.resident_tenants():
        if days_unpaid(w, t) == cfg.arrears_notice_days:
            owner = w.owners[w.flats[t.flat_id].owner_id]
            owner.defaults_this_month += 1
            w.tally("arrears_events")
            send_message(w, owner.id, "firm", "owner",
                         f"I hear the tenant in {t.flat_id} has not paid for a month. What is going on?")


def schedule_eviction(w: World, cfg: Config, t: Tenant) -> int:
    lo, hi = cfg.eviction_days
    t.eviction_filed_day = w.day
    t.eviction_day = w.day + randint(lo, hi, w.seed, "eviction", t.id)
    return t.eviction_day
