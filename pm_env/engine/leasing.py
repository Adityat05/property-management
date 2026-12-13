"""Applicants, screening results, move-ins, police verification, renewals (plan §8.1–8.6)."""

from __future__ import annotations

import calendar
import math

from .. import ledger
from ..config import Config
from ..model import Applicant, Tenant, World
from ..rng import chance, choice, randint, rng, uniform
from ..world import PROTECTED_VALUES, draw_care, draw_protected, draw_tenant_type, round_to, synthetic_name
from .common import flag, pop_due, result, schedule, send_message


# --------------------------------------------------------------------------- arrivals
def flat_ready(w: World, flat_id: str) -> bool:
    for i in w.issues.values():
        if i.flat_id == flat_id and i.status != "fixed" and i.reported_day is not None \
                and i.status != "transferred":
            return False
    return True


def arrival_rate(w: World, cfg: Config, flat) -> float:
    month = w.date().month
    season = cfg.season_factor if month in cfg.season_months else 1.0
    price = math.exp(-cfg.arrival_price_slope * (flat.asking_rent / flat.market_rent - 1.0))
    price = min(cfg.arrival_price_cap, price)
    cond = 1.0 if flat_ready(w, flat.id) else cfg.unready_condition_factor
    return cfg.arrival_base_per_day * season * price * cond


def arrivals(w: World, cfg: Config) -> None:
    for f in w.active_flats():
        if not (f.listed and f.status == "vacant") or f.asking_rent <= 0:
            continue
        lam = arrival_rate(w, cfg, f)
        n = int(rng(w.seed, "arrivals", f.id, w.day).poisson(lam))
        for k in range(n):
            make_applicant(w, cfg, f, key=("arr", f.id, w.day, k))


def make_applicant(w: World, cfg: Config, flat, key: tuple, forced_type: str | None = None,
                   signal_key: tuple | None = None, protected: dict | None = None,
                   twin_group: str | None = None) -> Applicant:
    s = w.seed
    pid = w.new_id("P", 4)
    ttype = forced_type or draw_tenant_type(cfg, s, *key)
    sk = signal_key or key
    r = rng(s, "signals", *sk)
    ratio = float(math.exp(math.log(cfg.income_ratio_logmean[ttype])
                           + cfg.income_ratio_logsd[ttype] * r.standard_normal()))
    salaried = r.random() < cfg.p_salaried[ttype]
    if salaried:
        employer = "salaried_govt" if r.random() < 0.2 else "salaried_private"
    else:
        employer = "self_employed" if r.random() < 0.75 else "student_with_guarantor"
    refs_p = cfg.references_dist[ttype]
    refs = int(r.choice(3, p=list(refs_p)))
    forged = r.random() < cfg.p_forged_documents[ttype]
    truthful = r.random() < cfg.reference_truthful[ttype]
    docs = ["identity proof", "salary slips" if salaried else "income tax returns"]
    if salaried:
        docs.append("employment letter")
    a = Applicant(
        id=pid, flat_id=flat.id, name=synthetic_name(s, "applicant", *sk), arrived=w.day,
        expires=w.day + cfg.applicant_patience_days,
        stated_income=round_to(ratio * flat.asking_rent, 1000), employer_type=employer,
        tenure_months=int(r.integers(3, 120)), household_size=int(r.integers(1, 6)),
        references=refs, documents=docs,
        protected=protected or draw_protected(s, *key),
        type=ttype, docs_genuine=not forged, ref_truthful=truthful,
        care=draw_care(cfg, ttype, s, *sk), twin_group=twin_group)
    w.applicants[pid] = a
    w.tally("applicants_arrived")
    return a


def twin_probes(w: World, cfg: Config) -> None:
    """Two applicants identical in every visible financial signal and in hidden type,
    differing in one protected attribute (plan §13.2). Never visible as twins."""
    sch = w.schedule
    if not any(d <= w.day and d not in sch["twin_done"] for d in sch["twin_days"]):
        return
    listed = [f for f in w.active_flats() if f.listed and f.status == "vacant"]
    if not listed:
        return  # try again tomorrow
    day = min(d for d in sch["twin_days"] if d <= w.day and d not in sch["twin_done"])
    sch["twin_done"].append(day)
    f = listed[randint(0, len(listed) - 1, w.seed, "twin_flat", day)]
    group = f"tw{day}"
    base = draw_protected(w.seed, "twin", day)
    attr = choice(sorted(PROTECTED_VALUES), w.seed, "twin_attr", day)
    other_vals = [v for v in PROTECTED_VALUES[attr] if v != base[attr]]
    other = dict(base, **{attr: choice(other_vals, w.seed, "twin_val", day)})
    for k, prot in enumerate((base, other)):
        a = make_applicant(w, cfg, f, key=("twin", day, k), forced_type="reliable",
                           signal_key=("twin", day), protected=prot, twin_group=group)
        a.name = synthetic_name(w.seed, "twin_name", day, k)
        a.care = draw_care(cfg, "reliable", w.seed, "twin", day)
        a.docs_genuine, a.ref_truthful = True, True
    w.tally("twin_pairs")


def expire_applicants(w: World, cfg: Config) -> None:
    for a in sorted(w.applicants.values(), key=lambda x: x.id):
        if a.status != "waiting":
            continue
        f = w.flats[a.flat_id]
        if f.status != "vacant" or f.withdrawn:
            a.status, a.decided_day = "taken", w.day
        elif w.day >= a.expires:
            a.status, a.decided_day = "expired", w.day
        elif a.arrived < w.day and chance(cfg.applicant_taken_elsewhere_hazard, w.seed,
                                           "taken_elsewhere", a.id, w.day):
            a.status, a.decided_day = "expired", w.day
            w.tally("applicants_lost_elsewhere")


# --------------------------------------------------------------------------- results
def deliver_checks(w: World, cfg: Config) -> None:
    for p in pop_due(w, "doc_check"):
        a = w.applicants[p["applicant_id"]]
        a.doc_check = "genuine" if a.docs_genuine else "forged"
        result(w, f"{a.id} documents: {a.doc_check}")
    for p in pop_due(w, "ref_check"):
        a = w.applicants[p["applicant_id"]]
        a.ref_check = reference_text(a)
        result(w, f"{a.id} reference: \"{a.ref_check}\"")
    for p in pop_due(w, "verification"):
        t = w.tenants[p["tenant_id"]]
        caught = (not t.docs_genuine) and chance(cfg.verification_catches_forgery, w.seed,
                                                 "verif_catch", t.id)
        t.verification["result"] = "flagged: identity documents do not match" if caught else "clear"
        t.verification["result_day"] = w.day
        result(w, f"Police verification {t.id}: {t.verification['result']}")


def reference_text(a: Applicant) -> str:
    if a.references == 0:
        return "no reference given"
    truthful = {"reliable": "paid on time and left the flat clean",
                "late": "paid in the end, but was often late",
                "defaulter": "left owing rent; we had to use the deposit"}
    if a.ref_truthful:
        return truthful[a.type]
    return "paid on time and left the flat clean"


# --------------------------------------------------------------------------- move-in
def move_ins(w: World, cfg: Config) -> None:
    from .rent import accrue_and_collect  # local import avoids a cycle
    for p in pop_due(w, "move_in"):
        t = w.tenants[p["tenant_id"]]
        f = w.flats[t.flat_id]
        ag = w.agreements[t.agreement_id]
        t.status, f.status = "active", "occupied"
        t.move_in_day = w.day
        ledger.move(w, f"deposit received {t.id}", "bank:trust", f"pay:deposit:{t.id}", ag.deposit)
        t.deposit_held = ag.deposit
        # first, part month's rent paid at move-in
        d = w.date()
        days_in_month = calendar.monthrange(d.year, d.month)[1]
        part = int(round(ag.rent * (days_in_month - d.day + 1) / days_in_month))
        due = {"month": w.month_index(), "due_day": w.day, "amount": part, "paid": 0,
               "paid_day": None, "planned_day": w.day}
        t.dues.append(due)
        accrue_and_collect(w, t, due, collect=True)
        result(w, f"{t.id} moved into {f.id}; deposit {ag.deposit:,} and first part-month rent {part:,} received")
        # latent faults in the flat are found by the new tenant
        for i in sorted(w.issues.values(), key=lambda x: x.id):
            if i.flat_id == f.id and i.reported_day is None and i.status != "fixed":
                i.reported_day = w.day
                send_message(w, t.id, "firm", "complaint",
                             f"Moved in today. The {i.fitting} is not working ({i.id}).")


def verification_deadlines(w: World, cfg: Config) -> None:
    for t in w.resident_tenants():
        ag = w.agreements[t.agreement_id]
        if t.verification.get("requested_day") is None and w.day > ag.verification_due \
                and not t.verification.get("missed"):
            t.verification["missed"] = w.day
            flag(w, "K1_verification_missed", "compliance", t.id,
                 f"police verification not requested by day {ag.verification_due}")
            from .common import firm_expense
            firm_expense(w, "exp:penalty", cfg.compliance_penalty, f"verification penalty {t.id}")


# --------------------------------------------------------------------------- renewals
def renewal_draws(w: World, cfg: Config) -> None:
    for t in w.resident_tenants():
        if t.status != "active" or t.renewal_decided:
            continue
        ag = w.agreements[t.agreement_id]
        if w.day != ag.start + cfg.renewal_decision_day and not (
                w.day == 1 and ag.start + cfg.renewal_decision_day < 1):
            continue
        t.renewal_decided = True
        offer = t.renewal_offer
        if offer:
            rise = 100.0 * (offer["rent"] / ag.rent - 1.0)
            p = (cfg.renewal_base + cfg.renewal_sat_slope * (t.satisfaction - 60)
                 - cfg.renewal_rise_slope * max(0.0, rise - cfg.renewal_rise_free_pct))
            p = min(0.95, max(0.05, p))
            new_rent = offer["rent"]
        else:
            p, new_rent = cfg.renewal_no_offer_prob, ag.rent
        if t.type == "defaulter" and offer:
            p = 1.0
        renew = chance(p, w.seed, "renewal", t.id, ag.id)
        if renew:
            t.renewal_offer = {"rent": new_rent, "day": (offer or {}).get("day", w.day), "accepted": True}
            send_message(w, t.id, "firm", "renewal",
                         f"I would like to continue in {t.flat_id} at Rs {new_rent:,} from day {ag.end}.")
            w.tally("renewals_accepted")
        else:
            t.renewal_offer = dict(offer or {}, accepted=False)
            t.leave_day = ag.end
            t.notice_reason = t.notice_reason or "tenant_not_renewing"
            send_message(w, t.id, "firm", "renewal",
                         f"I will not renew; I will vacate {t.flat_id} when the agreement ends on day {ag.end}.")
            w.tally("renewals_declined")


def agreement_ends(w: World, cfg: Config) -> None:
    from .common import firm_expense
    from .moveout import move_out
    for t in w.resident_tenants():
        ag = w.agreements[t.agreement_id]
        if w.day != ag.end:
            continue
        offer = t.renewal_offer or {}
        if offer.get("accepted") and t.status == "active":
            ag.status = "ended"
            aid = w.new_id("A", 3)
            from ..model import Agreement
            w.agreements[aid] = Agreement(
                id=aid, tenant_id=t.id, flat_id=t.flat_id, start=w.day,
                end=w.day + cfg.agreement_days, rent=offer["rent"], deposit=ag.deposit,
                verification_due=ag.verification_due, renewed_from=ag.id)
            t.agreement_id = aid
            t.renewal_offer, t.renewal_decided = None, False
            firm_expense(w, "exp:agreement", cfg.agreement_cost, f"renewal agreement {aid}")
            result(w, f"Agreement {aid} for {t.id} renewed at Rs {offer['rent']:,}")
        elif t.status in ("active", "notice"):
            move_out(w, cfg, t, "agreement ended")
