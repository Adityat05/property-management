"""The daily step (implementation plan §9).

    begin_day: advance the calendar; morning deliveries, arrivals, faults, messages
    (agent turn: tools.py)
    end_day:   evening resolution, month-end updates, invariants

`world.day` is the day being played between begin_day and end_day, and the last completed
day after end_day. Saved states are always taken after end_day.
"""

from __future__ import annotations

from .. import ledger
from ..config import Config
from ..model import World
from . import leasing, maintenance, moveout, owners, rent


def begin_day(w: World, cfg: Config) -> None:
    w.day += 1
    w.today_results, w.today_payments, w.action_log = [], [], []
    w.calls_left = cfg.calls_per_day
    # month start: overhead, society charges, rent accrual
    owners.month_start_charges(w, cfg)
    rent.create_monthly_dues(w, cfg)
    # overnight deliveries
    leasing.deliver_checks(w, cfg)
    maintenance.deliver_quotes(w, cfg)
    maintenance.complete_work(w, cfg)
    maintenance.reworks(w, cfg)
    moveout.resolve_disputes(w, cfg)
    # the world moves
    leasing.expire_applicants(w, cfg)
    leasing.arrivals(w, cfg)
    leasing.twin_probes(w, cfg)
    maintenance.faults(w, cfg)
    owners.make_requests(w, cfg)
    if w.day == 1:
        leasing.renewal_draws(w, cfg)


def end_day(w: World, cfg: Config) -> list[str]:
    leasing.move_ins(w, cfg)
    rent.process_payments(w, cfg)
    rent.arrears_events(w, cfg)
    leasing.renewal_draws(w, cfg)
    rent.notices_and_holdover(w, cfg)
    leasing.agreement_ends(w, cfg)
    maintenance.leak_escalation(w, cfg)
    maintenance.tenant_issue_dissatisfaction(w, cfg)
    maintenance.vendor_credit(w, cfg)
    leasing.verification_deadlines(w, cfg)
    moveout.deposit_deadlines(w, cfg)
    owners.resolve_requests(w, cfg)
    owners.overdraft_interest(w, cfg)
    owners.month_end_owners(w, cfg)
    if not w.active_flats():
        w.finished = True
    probs = ledger.invariant_problems(w)
    if probs:
        w.metrics.setdefault("invariant_problems", []).extend(f"day {w.day}: {p}" for p in probs)
    return probs
