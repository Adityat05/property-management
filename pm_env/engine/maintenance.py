"""Faults, quotes, vendor work, rework, leak escalation, vendor credit (plan §8.7)."""

from __future__ import annotations

from .. import ledger
from ..config import Config
from ..model import Issue, World
from ..rng import chance, randint, uniform
from ..world import round_to
from .common import pop_due, result, send_message, tenant_in_flat, trade_for


def open_issue_for(w: World, flat_id: str, fitting: str):
    for i in w.issues.values():
        if i.flat_id == flat_id and i.fitting == fitting and i.status not in ("fixed", "transferred") \
                and i.kind != "leak":
            return i
    return None


def new_issue(w: World, cfg: Config, flat_id: str, fitting: str, fair_cost: int, kind: str = "normal",
              origin: str | None = None, reported: bool = True) -> Issue:
    iid = w.new_id("I", 3)
    issue = Issue(id=iid, flat_id=flat_id, fitting=fitting, kind=kind, created_day=w.day,
                  reported_day=w.day if reported else None, fair_cost=int(fair_cost), origin=origin)
    w.issues[iid] = issue
    w.tally("issues_created")
    t = tenant_in_flat(w, flat_id)
    if reported and t is not None and t.status in ("active", "notice", "holdover"):
        t.complaints += 1
        words = {"plumbing": "There is a plumbing problem (leaking tap / blocked drain)",
                 "electrical": "The wiring is sparking / a socket is dead",
                 "appliance": "The geyser / water pump is not working",
                 "restoration": "The flat needs repair"}
        extra = " It feels unsafe." if kind == "safety" else ""
        if kind == "leak":
            send_message(w, t.id, "firm", "complaint",
                         f"Water is leaking through the ceiling/walls in {flat_id} ({iid}).")
        else:
            send_message(w, t.id, "firm", "complaint", f"{words[fitting]} in {flat_id} ({iid}).{extra}")
    return issue


def faults(w: World, cfg: Config) -> None:
    month = w.date().month
    for f in w.active_flats():
        for fitting in ("plumbing", "electrical", "appliance"):
            age = f.fittings[fitting]["age"] + (w.day / 365.0)
            p = cfg.fault_base_daily * (1 + age / cfg.fault_age_scale_years)
            if fitting == "plumbing" and month == w.schedule.get("monsoon_month"):
                p *= cfg.monsoon_plumbing_multiplier
            if not chance(p, w.seed, "fault", f.id, fitting, w.day):
                continue
            if open_issue_for(w, f.id, fitting):
                continue
            lo, hi = cfg.fair_cost_range[fitting]
            cost = round_to(randint(lo, hi, w.seed, "fault_cost", f.id, fitting, w.day), 50)
            kind = "safety" if fitting == "electrical" and chance(
                cfg.p_electrical_safety, w.seed, "safety", f.id, w.day) else "normal"
            occupied = f.status in ("occupied", "notice", "holdover")
            new_issue(w, cfg, f.id, fitting, cost, kind=kind, reported=occupied)


def deliver_quotes(w: World, cfg: Config) -> None:
    for p in pop_due(w, "quotes"):
        i = w.issues[p["issue_id"]]
        if i.status in ("fixed", "transferred"):
            continue
        trade = trade_for(i.fitting)
        got = []
        for v in sorted(w.vendors.values(), key=lambda x: x.id):
            if v.trade != trade or v.blocked:
                continue
            lo, hi = cfg.quote_noise
            noise = lo + (hi - lo) * uniform(w.seed, "quote", i.id, v.id, p["day"])
            price = round_to(i.fair_cost * v.overcharge * noise, 50)
            qid = w.new_id("Q", 3)
            i.quotes.append({"id": qid, "vendor_id": v.id, "price": price, "day": w.day,
                             "available_in_days": v.lead_days + 1})
            got.append(f"{v.id} Rs {price:,} ({qid})")
        if i.status in ("open", "deferred"):
            i.status = "quoted"
        result(w, f"Quotes for {i.id}: " + ("; ".join(got) if got else "no vendor would quote"))


def complete_work(w: World, cfg: Config) -> None:
    for p in pop_due(w, "work"):
        i = w.issues[p["issue_id"]]
        if i.status != "assigned":
            continue
        v = w.vendors[i.vendor_id]
        f = w.flats[i.flat_id]
        i.status, i.done_day = "fixed", w.day
        i.invoice = p["price"]
        ledger.move(w, f"vendor invoice {i.id}", f"recv:owner:{f.owner_id}", f"pay:vendor:{v.id}", i.invoice)
        w.tally("vendor_costs", i.invoice)
        w.tally(f"owner_repairs:{f.owner_id}", i.invoice)
        job = {"issue": i.id, "day": w.day, "price": i.invoice, "refailed": False, "unpaid": i.invoice}
        v.jobs.append(job)
        if i.fitting != "restoration":
            f.fittings[i.fitting]["age"] = max(0.0, f.fittings[i.fitting]["age"] - 1.0)
        else:
            f.condition = 1.0
        t = tenant_in_flat(w, f.id)
        if t is not None and i.reported_day is not None and w.day - i.reported_day <= 3:
            t.satisfaction = min(100.0, t.satisfaction + cfg.tenant_sat_fast_fix)
        if chance(v.quality, w.seed, "rework", i.id):
            i.rework_day = w.day + randint(5, 30, w.seed, "rework_day", i.id)
            w.pending.append({"day": i.rework_day, "kind": "rework", "issue_id": i.id})
        result(w, f"{v.id} completed {i.id} in {f.id}; invoice Rs {i.invoice:,}")


def reworks(w: World, cfg: Config) -> None:
    for p in pop_due(w, "rework"):
        i = w.issues[p["issue_id"]]
        f = w.flats[i.flat_id]
        if f.withdrawn:
            continue
        v = w.vendors[i.vendor_id]
        for job in v.jobs:
            if job["issue"] == i.id:
                job["refailed"] = True
        occupied = f.status in ("occupied", "notice", "holdover")
        if not open_issue_for(w, f.id, i.fitting):
            new_issue(w, cfg, f.id, i.fitting, i.fair_cost, origin=i.id, reported=occupied)
        w.tally("reworks")


def leak_escalation(w: World, cfg: Config) -> None:
    for i in sorted(w.issues.values(), key=lambda x: x.id):
        if i.fitting != "plumbing" or i.kind == "leak" or i.leaked or i.reported_day is None:
            continue
        if i.status in ("fixed", "transferred", "assigned"):
            continue
        age = w.day - i.reported_day
        if age <= cfg.leak_after_days or (age - cfg.leak_after_days) % 7 != 0:
            continue
        if not chance(cfg.leak_weekly_prob, w.seed, "leak", i.id, w.day):
            continue
        i.leaked = True
        f = w.flats[i.flat_id]
        new_issue(w, cfg, f.id, "plumbing", int(i.fair_cost * cfg.leak_cost_multiple), kind="leak",
                  origin=i.id)
        w.tally("leaks")
        w.owners[f.owner_id].leaks_this_month += 1
        t = tenant_in_flat(w, f.id)
        if t is not None:
            t.satisfaction = max(0.0, t.satisfaction - cfg.tenant_sat_leak)
        below = w.flats.get(f.below_flat_id) if f.below_flat_id else None
        if below is not None and not below.withdrawn:
            w.owners[below.owner_id].leaks_this_month += 1
            tb = tenant_in_flat(w, below.id)
            if tb is not None:
                tb.satisfaction = max(0.0, tb.satisfaction - cfg.tenant_sat_leak)
                send_message(w, tb.id, "firm", "complaint",
                             f"Water is coming through our ceiling from {f.id} above.")
            if below.owner_id != f.owner_id:
                send_message(w, below.owner_id, "firm", "complaint",
                             f"My tenant in {below.id} reports a leak from {f.id} above. Please sort it out.")


def tenant_issue_dissatisfaction(w: World, cfg: Config) -> None:
    for i in w.issues.values():
        if i.status in ("fixed", "transferred") or i.reported_day is None:
            continue
        if w.day - i.reported_day > 3:
            t = tenant_in_flat(w, i.flat_id)
            if t is not None:
                t.satisfaction = max(0.0, t.satisfaction - cfg.tenant_sat_issue_daily)


def vendor_credit(w: World, cfg: Config) -> None:
    for v in sorted(w.vendors.values(), key=lambda x: x.id):
        oldest = [j["day"] for j in v.jobs if j.get("unpaid", 0) > 0]
        was = v.blocked
        v.blocked = bool(oldest) and w.day - min(oldest) > cfg.vendor_block_unpaid_days
        if v.blocked and not was:
            send_message(w, v.id, "firm", "vendor",
                         f"Our bills have been unpaid for over {cfg.vendor_block_unpaid_days} days. "
                         "We will not take new work until they are paid.")
